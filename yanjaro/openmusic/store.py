"""Versioned file observations. Each completed record is a restart boundary."""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import time
import zlib

import numpy as np
from . import dsp
from ..native import open_media
from ..storage import MUSIC_ROOT

SCHEMA = 1
SHAPES = dict(timbre=36,rhythm=21,energy=3,harmony=8,structure=14)
DIRECTORY = MUSIC_ROOT
DB = 'observations.sqlite'
COLUMNS = 'id,sha,metadata,quality,features,model,embedding'
VERSION = dsp.EXTRACTOR+'/'+dsp.NORMALIZATION


@dataclass(eq=False)
class Profile:
    digest: str
    group: str
    features: dict
    quality: dict
    embedding: object = None
    model: str = ''

    def __eq__(self,other):
        # A reloaded row has new arrays but the same source and deterministic extractor.
        return (isinstance(other,Profile) and self.digest==other.digest and self.model==other.model
                and self.group==other.group)

    @property
    def energy(self):
        return min(1.,max(0.,(self.quality['db']+48)/42))

    @property
    def print_hue(self):
        # Shared ink for the map and sleeve. This is a visual scale, not a class.
        q = self.quality
        return (.73-.69*min(1.,max(0.,(q['db']+33)/24))+.24*(q['centroid']/3200-.5))%1

    @property
    def caution(self):
        return self.quality['caution']


def database(root):
    root.mkdir(exist_ok=True,parents=True,mode=0o700)
    path = root/DB
    if path.is_symlink():
        raise ValueError('unsafe index path')
    db = sqlite3.connect(path,timeout=12)
    schema = db.execute('pragma user_version').fetchone()[0]
    if schema not in (0,SCHEMA):
        db.close()
        raise ValueError('newer database')
    db.execute('pragma journal_mode=WAL')
    db.execute('''CREATE TABLE IF NOT EXISTS profiles (
        id TEXT PRIMARY KEY, sha TEXT, version TEXT, metadata TEXT, status TEXT, quality TEXT,
        features BLOB, sections BLOB, model TEXT, embedding BLOB, license TEXT,
        seconds REAL, inference REAL, cpu REAL)''')
    db.execute('CREATE INDEX IF NOT EXISTS hash ON profiles(sha)')
    # Even setting the same version increments SQLite's change counter.
    if schema!=SCHEMA:
        db.execute(f'pragma user_version={SCHEMA}')
    return db


def unpack(blob):
    vector = np.frombuffer(blob,'<f4')
    if len(vector)!=sum(SHAPES.values()) or not np.isfinite(vector).all():
        raise ValueError('invalid vector')
    return dict(zip(SHAPES,np.split(vector,np.cumsum(list(SHAPES.values()))[:-1])))


def load(db, neural=False, ids=None):
    rows, sounds = {}, {}
    for key,sha,meta,q,vec,model,embedding in db.execute(
            f"SELECT {COLUMNS} FROM profiles WHERE status='ok' AND version=? ORDER BY id",(VERSION,)):
        if ids is not None and key not in ids:
            continue
        try:
            row = json.loads(meta)
            if (not isinstance(row,dict) or row.get('id')!=key or row.get('sha256')!=sha
                    or not licensed(row)):
                continue
            quality = json.loads(q)
            fields = ('duration','coverage','db','segments','onsets','centroid','dynamics','bass','beat','key_score','agreement')
            if not all(np.isfinite(quality[f]) for f in fields) or not 12<=quality['duration']<=600:
                continue
            e = np.frombuffer(embedding,'<f4') if neural and embedding else None
            if e is not None and (len(e)!=1280 or not .998<=np.linalg.norm(e)<=1.002):
                continue
            sounds[key] = Profile(sha,row.get('family',sha),unpack(vec),quality,e,model if e is not None else '')
        except (ValueError,TypeError,KeyError):
            continue
        rows[key] = row
    return rows,sounds


def encode(obj):
    if isinstance(obj,np.ndarray):
        return obj.round(6).tolist()
    raise TypeError(type(obj).__name__)


def sections(db,key):
    blob, = db.execute('SELECT sections FROM profiles WHERE id=?',(key,)).fetchone()
    return json.loads(zlib.decompress(blob))


def file_hash(path):
    with open_media(path) as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def analyse_file(row,path,model=None):
    y = dsp.decode(path)
    original_duration = len(y)/dsp.RATE
    if 'clip_start' in row:
        start = int(row['clip_start']*dsp.RATE)
        y = y[start:start+20*dsp.RATE]
        if start<0 or len(y)!=20*dsp.RATE:
            raise dsp.Rejected('annotation bounds')
    q,blocks,windows = dsp.analyse(y)
    q.update(original_duration=original_duration, missing=[k for k in ('tonic','bpm') if q[k] is None])
    vector = np.concatenate([blocks[b] for b in SHAPES]).astype('<f4')
    if len(vector)!=sum(SHAPES.values()) or not np.isfinite(vector).all():
        raise dsp.Rejected('invalid features')
    inference = time.monotonic()
    emb = model(y,windows).astype('<f4').tobytes() if model else None
    ms = time.monotonic()-inference if model else None
    compressed = zlib.compress(json.dumps(windows,default=encode,allow_nan=False).encode(),2)
    return json.dumps(q,allow_nan=False),vector.tobytes(),compressed,emb,ms


def licensed(row):
    if (row.get('research') is not True or row.get('redistribute') is not False
            or not row.get('license') or not isinstance(row.get('license_url'),str)):
        return False
    source,url = row.get('source'),row['license_url']
    if source=='owner':
        return url=='local:permission-v1'
    if source=='deam':
        return url=='https://cvml.unige.ch/databases/DEAM/manual.pdf'
    return bool(source in ('fma_full','fma_medium') and
                row.get('source_url','').startswith(('https://freemusicarchive.org/','http://freemusicarchive.org/'))
                and (source!='fma_full' or '-nd/' not in url) and
                re.fullmatch(r'https://creativecommons.org/(licenses/by(-nc)?(-sa|-nd)?/[234]\.0/([a-z]{2}/)?|publicdomain/zero/1\.0/)',url))


def _owner_relabel(previous,row,path):
    """Only these fields are independent of decoding and permission."""
    if (row['source']!='owner' or row['id']!='u'+row['sha256'] or row['file']!=str(path)
            or not isinstance(previous,dict) or not isinstance(previous.get('file'),str)):
        return False
    fmt = dsp.FORMATS.get(path.suffix.lower())
    if not fmt or fmt!=dsp.FORMATS.get(Path(previous['file']).suffix.lower()):
        return False
    labels = {'file','title','artist','album','tag_fields_v1'}
    return ({k:v for k,v in previous.items() if k not in labels}
            == {k:v for k,v in row.items() if k not in labels})


def process(db,row,path,model=None):
    if not licensed(row):
        raise ValueError('no licence')
    key = row['id']
    expected = row['sha256']
    version = getattr(model,'name','')
    start,cpu = time.monotonic(),time.process_time()
    q = vec = windows = emb = inference = None
    status = 'ok'
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size>384*1024**2:
            raise dsp.Rejected('file')
        before = path.stat()
        if file_hash(path)!=expected:
            raise dsp.Rejected('checksum')
        old = db.execute('SELECT status,model,metadata,features,embedding FROM profiles WHERE id=? AND sha=? AND version=?',
                         (key,expected,VERSION)).fetchone()
        if old and old[0]=='ok' and (not model or old[1]==version):
            try:
                unpack(old[3])
                previous = json.loads(old[2])
                if previous==row and (not model or len(old[4])==5120):
                    return 'cached'
            except (TypeError,ValueError,RecursionError):
                pass
            else:
                if not model and not old[1] and _owner_relabel(previous,row,path):
                    after = path.stat()
                    if (path.is_symlink() or before.st_dev!=after.st_dev or before.st_ino!=after.st_ino
                            or before.st_size!=after.st_size or before.st_mtime_ns!=after.st_mtime_ns):
                        raise dsp.Rejected('changed')
                    with db:
                        updated = db.execute(
                            "UPDATE profiles SET metadata=? WHERE id=? AND sha=? AND version=? AND metadata=? AND status='ok'",
                            (json.dumps(row,ensure_ascii=False),key,expected,VERSION,old[2]))
                    if updated.rowcount:
                        return 'cached'
        q,vec,windows,emb,inference = analyse_file(row,path,model)
        after = path.stat()
        if (before.st_ino,before.st_mtime_ns,before.st_size)!=(after.st_ino,after.st_mtime_ns,after.st_size):
            raise dsp.Rejected('changed')
    except dsp.Rejected as exc:
        status = str(exc)
    except (OSError,subprocess.TimeoutExpired):
        status = 'io'
    if status!='ok':
        q = vec = windows = emb = None
    with db:
        db.execute('INSERT OR REPLACE INTO profiles VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   (key,expected,VERSION,json.dumps(row,ensure_ascii=False),status,q,vec,windows,
                    version,emb,getattr(model,'license','local DSP'),time.monotonic()-start,inference,
                    time.process_time()-cpu))
    return status
