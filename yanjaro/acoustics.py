"""Read-only projection of Personal Acoustic Index stream records. No media access."""
from contextlib import closing, contextmanager
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import stat

from .providers import Track

SCHEMA = 'pi610-lab-timbre85-energy10.acoustic-v1'
BLOCKS = {**{f'periodicity_{i}': 128 for i in range(4)}, 'intervals': 32,
          'density': 2, 'tempo': 64, 'timbre': 85, 'energy': 10}
HISTOGRAMS = BLOCKS.keys() - {'density', 'energy', 'timbre'}


def unit(x):
    return min(1., max(0., x))


@dataclass(frozen=True)
class Sound:
    blocks: dict
    digest: str
    group: str
    caution: bool = False

    @property
    def energy(self):
        # Lab mean RMS / 60 / 3. Map -48..-6 dB to the visual/control range.
        v = self.blocks['energy']
        return unit((180 * v[0] + 48) / 42) if v else None


def normalize(profile, caution=False):
    """Check fixed-scale vectors once. Cache square roots for Hellinger distances."""
    if (profile['feature_schema'] != SCHEMA or profile['blocks'].keys() != BLOCKS.keys()
            or not re.fullmatch('[a-f0-9]{64}', profile['audio_sha256'])
            or not isinstance(profile['recording_group'], str) or not profile['recording_group']):
        raise ValueError('schema')
    blocks = {}
    for key, n in BLOCKS.items():
        v = profile['blocks'][key]
        if v is None:
            if not profile['missing_reasons'].get(key):
                raise ValueError('missing reason')
            blocks[key] = None
            continue
        low = -1 if key in ('energy', 'timbre') else 0
        if not isinstance(v, list) or len(v) != n or not all(type(x) in (float, int) and low <= x <= 1 for x in v):
            raise ValueError('range')
        if key in HISTOGRAMS:
            if abs(sum(v) - 1) > 1e-9:
                raise ValueError('mass')
            v = map(math.sqrt, v)
        blocks[key] = tuple(v)
    return Sound(blocks, profile['audio_sha256'], profile['recording_group'], caution)


def _label(value):
    if (not isinstance(value, str) or len(value) > 256 or not value.isprintable()
            or re.search(r'://|bearer |oauth|token=', value, re.I)):
        raise ValueError('label')
    return value


def _stream(key, record):
    schema = record['schema']
    if schema not in ('yanjaro.personal-acoustic-index.v2', 'yanjaro.personal-acoustic-index.v3'):
        raise ValueError('version')
    binding, capture, p = record['identity'], record['capture'], record['profile']
    meta = capture['metadata']
    tid = binding['requested_id']
    if (not re.fullmatch('[1-9][0-9]{0,19}', tid) or tid != binding['observed_id'] or tid != meta['id']
            or binding['observed_id_reason'] != 'AUTHORIZED_API_TRACK_ID'
            or key != 'yandex-stream-' + tid or p['id'] != key or p['recording_group'] != key
            or capture['method'] != 'authorized-yandex-stream-ffmpeg' or capture['extractor_schema'] != SCHEMA
            or not 10 <= capture['seconds'] <= 15 or not 0 <= capture['start_seconds'] <= 60
            or p['sample_rate'] != 48000 or p['start_sample'] != 0
            or p['end_sample_exclusive'] != round(capture['seconds'] * 48000)
            or not capture['start_seconds'] + capture['seconds'] <= meta['duration_seconds'] <= 86400
            or p['title'] != meta['title'] or record['artists'] != meta['artists']
            or not isinstance(meta['artists'], list) or len(meta['artists']) > 10
            or meta['album_id'] is not None and not re.fullmatch('[1-9][0-9]{0,19}', meta['album_id'])):
        raise ValueError('binding')
    caution = True
    if schema.endswith('v3'):
        quality = record['quality']
        if quality['policy'] != 'observed-pcm-v2' or quality['status'] not in ('ACCEPTED', 'ACCEPTED_WITH_CAUTION'):
            raise ValueError('quality')
        caution = quality['status'] != 'ACCEPTED'
    artists = ', '.join(map(_label, meta['artists']))
    track = Track(tid, _label(meta['title']), artists, meta['duration_seconds'], True,
                  meta['album_id'] or '', album_title=_label(meta['album_title']))
    return normalize(p, caution), dict(track.row(), unverified=True)


@contextmanager
def _database(filename, cancel):
    if os.name == 'nt':
        raise ValueError('POSIX private index required')
    path = Path(filename).absolute()
    for item, mode in ((path.parent, stat.S_IFDIR | 0o700), (path, stat.S_IFREG | 0o600)):
        info = item.lstat()
        if info.st_uid != os.getuid() or info.st_mode != mode:
            raise ValueError('private index required')
    if info.st_nlink != 1 or info.st_size > 64 * 1024**2:
        raise ValueError('file')
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro&immutable=1', uri=True, timeout=.5)) as db:
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('PRAGMA query_only=ON')
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 65536)
        db.set_progress_handler(lambda: int(cancel.is_set()), 1000)
        if (db.execute('PRAGMA user_version').fetchone()[0] not in (1, 2, 3)
                or db.execute("SELECT name,type FROM sqlite_master WHERE name='records'").fetchall() != [('records','table')]):
            raise ValueError('index')
        if db.execute('PRAGMA quick_check(1)').fetchone() != ('ok',):
            raise ValueError('integrity')
        yield db


def discover(cancel):
    """Only inspect the PI application's own directory. Do not materialize songs before consent."""
    if os.name == 'nt':
        return []
    roots = {Path.home()/'.local/share', Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share')}
    found = []
    for base in sorted(roots):
        root = base/'yanjaro-personal-acoustic'
        if not base.is_absolute() or root.is_symlink() or not root.is_dir():
            continue
        for path in root.glob('*/index.sqlite3'):
            if cancel.is_set():
                return []
            try:
                with _database(path,cancel) as db:
                    count, usable = db.execute("""
                        SELECT count(*),sum(json_extract(payload,'$.source')='yandex_stream'
                          AND json_extract(payload,'$.schema') IN
                            ('yanjaro.personal-acoustic-index.v2','yanjaro.personal-acoustic-index.v3')
                          AND json_extract(payload,'$.profile.feature_schema')=?
                          AND json_extract(payload,'$.identity.requested_id')=json_extract(payload,'$.identity.observed_id')
                          AND json_extract(payload,'$.identity.observed_id_reason')='AUTHORIZED_API_TRACK_ID')
                        FROM (SELECT payload FROM records LIMIT 1001)""",(SCHEMA,)).fetchone()
                    if usable and count <= 1000:
                        found.append((path,usable))
            except (OSError, sqlite3.Error, ValueError):
                continue
    return sorted(found, key=lambda x:(-x[1],x[0]))


def read_index(filename, cancel):
    sounds, rows = {}, {}
    with _database(filename,cancel) as db:
        for n, (key, payload) in enumerate(db.execute('SELECT id,payload FROM records LIMIT 1001')):
            if n >= 1000 or cancel.is_set():
                raise ValueError('limit')
            record = json.loads(payload)
            if record['source'] != 'yandex_stream':
                continue  # Local files and MPRIS hashes are not provider identity.
            sound, row = _stream(key, record)
            if row['id'] in sounds:
                raise ValueError('duplicate')
            sounds[row['id']], rows[row['id']] = sound, row
    return sounds, rows
