"""Local-only Qt adapter. A library never receives an account, URL or provider stream."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from hashlib import sha256
import json
import os
import subprocess
from pathlib import Path
from ..native import CHILD, which
from threading import Event, Lock

from PySide6.QtCore import QCoreApplication, QEvent, QObject, Property, Qt, QUrl, Signal, Slot

from ..providers import Track, ApiError, Capabilities
from ..local import LocalCollection, session, stamp
from ..storage import data_path, read_json, write_json
from .dsp import FORMATS
from .store import DIRECTORY, database, file_hash, licensed, load, process, VERSION

REASONS = {'decode':'ошибка декодирования','duration':'длительность вне 12–600 с',
           'silence':'тишина','saturation':'перегрузка','insufficient coverage':'мало сигнала',
           'duplicate':'повтор','file':'нет файла','checksum':'файл изменился','stale':'нужен пересчёт',
           'duration mismatch':'расходится длительность',
           'untrusted':'не прошла проверка','io':'ошибка чтения'}


def numeric(value):
    return str(int(sha256(value.encode()).hexdigest()[:16],16))


def _labels(*groups):
    accepted = {}
    for group in groups:
        if isinstance(group, dict):
            for name in group:
                field = name.lower()
                if field in accepted or field not in {"album", "artist", "title"}:
                    continue
                text = group[name]
                if isinstance(text, str):
                    text = " ".join(text.split())
                    if 0 < len(text) <= 512 and "<" not in text and text.isprintable():
                        accepted[field] = text
    return accepted


def _local_tags(path, digest, db):
    """Only explicit personal imports. None means retry on the next import."""
    fmt = FORMATS.get(path.suffix.lower())
    if not fmt:
        return None
    if db is not None:
        cached = db.execute("SELECT metadata FROM profiles WHERE id=? AND sha=? AND version=? AND status='ok'",
                            ('u'+digest, digest, VERSION)).fetchone()
        if cached:
            try:
                row = json.loads(cached[0])
                fields = row['tag_fields_v1']
                if (row['source']=='owner' and row['sha256']==digest and licensed(row)
                        and FORMATS.get(Path(row['file']).suffix.lower())==fmt and isinstance(fields,list)):
                    tags = _labels({k:row[k] for k in fields})
                    if sorted(tags)==fields:
                        return tags
            except (ValueError, KeyError, TypeError, RecursionError):
                pass
    probe = which("ffprobe")
    if probe is None:
        return None
    fields = "artist,title,album"
    arguments = [probe, "-v", "error", "-f", fmt, "-protocol_whitelist", "file",
                 "-max_alloc", "16777216", "-select_streams", "a:0", "-show_entries",
                 f"stream_tags={fields}:format_tags={fields}", "-of", "json", "-i", str(path.absolute())]
    try:
        raw = subprocess.run(arguments, check=True, timeout=4, stdin=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, stdout=subprocess.PIPE, **CHILD).stdout
        if len(raw) > 64 * 1024:
            return None
        metadata = json.loads(raw)
    except (ValueError, RecursionError, OSError, subprocess.SubprocessError):
        return None
    if not isinstance(metadata, dict):
        return None
    audio = metadata.get("streams")
    blocks = [metadata.get("format")]
    if isinstance(audio, list):
        blocks.extend(audio[:1])
    return _labels(*(part.get("tags") for part in blocks if isinstance(part, dict)))


def import_paths(files, stop):
    """Freeze the consented selection before indexing, including on resume."""
    def linked(path):
        return path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction())

    for name in files:
        path = Path(name)
        if not path.is_absolute() or path.drive.startswith('\\\\') or linked(path):
            continue
        if not path.is_dir():
            yield name
            continue
        for root, dirs, names in os.walk(path):
            if stop.is_set():
                return
            base = Path(root)
            dirs[:] = sorted(d for d in dirs if not linked(base / d))
            for item in sorted(names):
                if stop.is_set():
                    return
                child = base / item
                if child.suffix.lower() in FORMATS and not linked(child):
                    yield str(child)


def owner_record(path, db=None):
    if path.is_symlink() or not path.is_file() or path.stat().st_size>384*1024**2:
        raise ValueError('file')
    before = stamp(path)
    digest = file_hash(path)
    artist,_,title = path.stem.rpartition(' - ')
    tags = _local_tags(path,digest,db)
    if path.is_symlink() or stamp(path)!=before:
        raise ValueError('changed')
    row = dict(id='u'+digest,sha256=digest,source='owner',file=str(path),source_id=digest,
               title=title or path.stem,artist=artist,album='',research=True,redistribute=False,
               license='Owner confirmed local analysis',license_url='local:permission-v1',bytes=path.stat().st_size)
    if tags is not None:
        # A filename fallback belongs to the path, not to the content digest.
        row.update(tags, tag_fields_v1=sorted(tags))
    return row


def permitted(row):
    return (row.get('source')=='fma_full' and row.get('full') is True and row.get('research') is True
            and row.get('redistribute') is False and row.get('id')=='f'+str(row.get('source_id'))
            and row['id'][1:].isdigit() and row.get('file')==row['id']+'.mp3'
            and licensed(row))


LISTENING = DIRECTORY.with_name('sareo-listening-v1')


class Collection(LocalCollection):
    def __init__(self,personal=False):
        super().__init__()
        self.originals = set()
        self.capabilities = Capabilities(covers='embedded',profiles='catalog',
                                         analysis='consent' if personal else 'licensed-offline')
        self.layout = None
        self.info = {}
        self.sounds = {}
        self.characters = {}
        self.favorites = None

    def _read_likes(self):
        value = read_json(self.favorites) if self.favorites.exists() else {'version':1, 'ids':[]}
        ids = value.get('ids')
        if (value.get('version') != 1 or not isinstance(ids,list) or
                not all(isinstance(k,str) and k.isdecimal() for k in ids)):
            raise ApiError('Не удалось прочитать избранное. Файл оставлен без изменений.')
        return list(dict.fromkeys(ids))

    def likes(self,page=0):
        if not self.favorites:
            return super().likes(page)
        with self.like_lock:
            self.ids = [k for k in self._read_likes() if k in self.tracks]
            return super().likes(page)

    def set_track_liked(self,key,liked,album):
        if not self.favorites:
            return super().set_track_liked(key,liked,album)
        key = key.split(':')[0]
        with self.like_lock:
            # A rescan may temporarily omit a file. Keep its saved id.
            ids = [k for k in self._read_likes() if k!=key]
            if liked:
                ids.insert(0,key)
            try:
                write_json(self.favorites,{'version':1,'ids':ids})
            except OSError as error:
                raise ApiError('Не удалось сохранить избранное на устройстве.') from error
            self.ids = [k for k in ids if k in self.tracks]
            return tuple(self.ids)

    def add(self,r,path,sound):
        key = str(r['source_id']) if r['source']=='fma_full' else numeric(r['sha256'])
        name = r.get('artist') or ''
        album = r.get('album') or ''
        artist = numeric(r.get('artist_id') or name.casefold()) if name else ''
        rid = numeric(artist+'/'+album) if artist and album else ''
        people = ({'id':artist,'title':name},) if artist else ()
        url = 'image://sound/'+key
        self.files[key],self.stamps[key] = path,stamp(path)
        self.info[key],self.sounds[key] = r,sound
        self.tracks[key] = Track(key,r['title'],name or 'Без имени',sound.quality['duration'],
                                 True,rid,url,people,album)
        for kind,identity,label in [('artist',artist,name),('album',rid,album)]:
            if identity:
                self.entities[kind,identity] = dict(id=identity,kind=kind,title=label,cover=url,artist=name,
                    available=True,detail=name if kind=='album' else 'Исполнитель',year=0)

    def visual_source(self, key):
        """Only files admitted through snapshot, with the original grant and fingerprint."""
        r = self.info.get(key)
        if not r or not (permitted(r) or
                         (self.capabilities.analysis == 'consent' and r.get('source') == 'owner'
                          and r.get('license_url') == 'local:permission-v1' and r['id'] == 'u'+r['sha256'])):
            return None
        if self.sounds[key].digest == r['sha256']:
            return Path(self.files[key]), self.stamps[key], r['sha256']

    def stream(self,key,cancel=None):
        if key not in self.tracks:
            raise ApiError('Файл недоступен. Обновите коллекцию.')
        path = Path(self.files[key])
        try:
            if path.is_symlink() or not path.is_file():
                raise ApiError('Нет доступа к файлу. Верните его на место и нажмите «Повторить» или выберите другую песню.')
            if file_hash(path)!=self.sounds[key].digest:
                raise ApiError('Запись изменилась. Добавьте её повторно.')
            return super().stream(key,cancel)
        except OSError as exc:
            raise ApiError('Не удалось прочитать файл. Проверьте доступ и нажмите «Повторить».') from exc


def snapshot(root,personal):
    provider = Collection(personal)
    provider.profile_root = root
    rejected = Counter()
    if personal:
        whitelist = None
    else:
        source = root/'fma_full.json'
        whitelist = {r['id']:r for r in json.loads(source.read_text(encoding='utf-8')) if permitted(r)} if source.exists() else {}
    manifest = read_json(root/'manifest-open-1.json').get('tracks',{}) if not personal else {}
    selection = read_json(root/'selection.json')
    neural = not personal and selection.get('selected')=='B4' and selection.get('extractor')==VERSION
    with closing(database(root)) as db:
        status = {k:(st if v==VERSION else 'stale') for k,st,v in db.execute(
            "SELECT id,status,version FROM profiles WHERE id LIKE ?",('u%' if personal else 'f%',))}
        rows,sounds = load(db,neural,set(status) if personal else set(whitelist))
    seen = set()
    for k in (status if personal else whitelist):
        st = status.get(k,'stale')
        if manifest and st=='ok':
            entry = manifest.get(k,{})
            st = entry.get('status') if entry.get('sha256')==whitelist[k]['sha256'] else 'untrusted'
        if st!='ok':
            rejected[st]+=1
            continue
        r = rows.get(k)
        if not r or (personal and (r.get('source')!='owner' or r.get('license_url')!='local:permission-v1'
                                  or k!='u'+r['sha256'])) or (not personal and r!=whitelist[k]):
            rejected['untrusted']+=1
            continue
        if neural and sounds[k].model!=selection.get('model'):
            rejected['stale']+=1
            continue
        identities = {r['sha256']}
        if not personal and r.get('artist'):
            identities.add((r['artist'].casefold(), r['title'].casefold()))
        if seen.intersection(identities):
            rejected['duplicate']+=1
            continue
        path = Path(r['file']) if personal else root/'records'/r['file']
        try:
            if not path.is_absolute() or path.is_symlink() or path.stat().st_size!=r['bytes']:
                raise ValueError('file')
            provider.add(r,path,sounds[k])
        except (OSError,ValueError):
            rejected['file']+=1
            continue
        seen.update(identities)
    if not personal and manifest and selection.get('extractor')==VERSION:
        from .geography import cached_layout
        provider.layout = cached_layout(read_json(root/'layout.json'),selection,provider.sounds.keys())
    # The rail is an excerpt. Keep the queue of the main collection independent.
    provider.shelves = {}
    if len(provider.sounds) >= 3:
        for name,field in (('Больше баса','bass'),('Частые атаки','onsets'),('Перепады','dynamics')):
            keys = sorted(provider.sounds,key=lambda k:-provider.sounds[k].quality[field])
            provider.shelves[name] = provider.track_rows(keys[:min(50,max(3,len(keys)//3))])
    from .character import predict
    provider.characters = predict(provider.sounds)
    # Keep older clients' navigation data intact, including on read-only sources.
    identity = sha256(str(root/'atlas-navigation-v1.json').encode()).hexdigest()[:16]
    provider.map_cache = data_path("cache",f"veil1-{identity}.json")
    return provider,rejected,neural


class Library(QObject):
    changed = Signal()
    _ready = Signal(object)
    _progress = Signal(str)

    def __init__(self,personal=False,root=None):
        super().__init__()
        self.personal = personal
        self.root = root or (DIRECTORY/'personal' if personal else DIRECTORY)
        self.pending = self.root/'pending.json'
        self.pool = ThreadPoolExecutor(1,'local-import')
        self.run = Event()
        self.stop = Event()
        self.busy = self.paused = self.canResume = self.processing = False
        self.failed = False
        self.note = self.details = ''
        self._ready.connect(self.receive,Qt.QueuedConnection)
        self._progress.connect(self.report,Qt.QueuedConnection)

    @Property(str,constant=True)
    def title(self):
        if self.root==LISTENING:
            return 'Listening Collection'
        return 'Моя коллекция' if self.personal else 'Открытая музыка'

    @Property(str,constant=True)
    def mode(self):
        if self.root==LISTENING:
            return 'LISTENING COLLECTION'
        return 'СВОИ ФАЙЛЫ' if self.personal else 'FMA   /   ИССЛЕДОВАНИЕ'

    @Property('QVariantMap',notify=changed)
    def state(self):
        return dict(personal=self.personal,busy=self.busy,paused=self.paused,resume=self.canResume,
                    processing=self.processing,note=self.note,excluded=bool(self.details),failed=self.failed)

    def attach(self,controller,engine):
        from .sleeves import Sleeves
        self.c = controller
        scope = sha256(str(self.root.resolve()).encode()).hexdigest()[:32]
        self.storage = data_path('state','collections') / scope
        self.like_lock = Lock()
        controller.studio.load_display(self.storage / "display.json")
        controller.studio.journey.load_saved(self.storage / 'journeys.json')
        self.art = Sleeves()
        engine.addImageProvider('sound',self.art)
        self.start()

    @Slot(str)
    def report(self,text):
        self.note = text
        self.changed.emit()

    @Slot('QVariantList',bool)
    def add(self,urls,consent):
        if self.personal and self.c.api.capabilities.can_import and consent and urls and not self.busy and not self.canResume:
            files = [QUrl(u).toLocalFile() for u in urls if QUrl(u).isLocalFile() and not QUrl(u).host()]
            if files:
                self.start(files)

    @Slot()
    def retry(self):
        if not self.busy:
            self.start(resume=self.canResume)

    def start(self,files=None,resume=False):
        if (files or resume) and not which('ffmpeg'):
            self.report('Установите FFmpeg и нажмите «Продолжить».' if resume else
                        'Установите FFmpeg и выберите файлы снова.')
            return
        self.busy = True
        self.processing = bool(files or resume)
        self.paused = False
        self.stop.clear()
        self.run.set()
        self.report('Анализ на устройстве…' if self.processing else 'Открываем коллекцию…')

        def work():
            failed = 0
            try:
                if self.processing and self.personal:
                    if files:
                        write_json(self.pending,dict(consent=1,selection=files))
                    job = read_json(self.pending)
                    if job.get('consent')!=1:
                        raise ValueError('invalid pending job')
                    if isinstance(job.get('selection'), list):
                        paths = list(dict.fromkeys(import_paths(job['selection'], self.stop)))
                        job = dict(consent=1, paths=paths)
                        if not self.stop.is_set():
                            write_json(self.pending, job)
                    if not isinstance(job.get('paths'),list):
                        raise ValueError('invalid pending job')
                    with closing(database(self.root)) as db:
                        for i,name in enumerate(job['paths'],1):
                            self.run.wait()
                            if self.stop.is_set():
                                break
                            self._progress.emit(f"Анализ  ·  {i} из {len(job['paths'])}")
                            try:
                                path = Path(name)
                                if not path.is_absolute():
                                    raise ValueError('not local')
                                process(db,owner_record(path,db),path)
                            except (OSError,ValueError):
                                failed+=1
                        else:
                            if not self.stop.is_set():
                                self.pending.unlink(missing_ok=True)
                result = snapshot(self.root,self.personal)
                self._ready.emit((*result,failed,self.personal and self.pending.exists()))
            except Exception:
                self._ready.emit(None)
        self.pool.submit(work)

    @Slot()
    def pause(self):
        if self.processing and not self.stop.is_set():
            self.paused = not self.paused
            (self.run.clear if self.paused else self.run.set)()
            self.changed.emit()

    @Slot()
    def cancel(self):
        self.stop.set()
        self.run.set()
        self.report('Заканчиваем текущую запись…')

    @Slot()
    def discard(self):
        if self.personal and not self.busy and self.canResume:
            try:
                self.pending.unlink(missing_ok=True)
                self.canResume = False
                self.report('Оставшиеся файлы исключены из задания.')
            except OSError:
                self.report('Не удалось снять задание.')

    @Slot(object)
    def receive(self,result):
        self.busy = self.paused = self.processing = False
        self.failed = not result
        if not result:
            self.canResume = self.personal and self.pending.exists()
            self.report('Не удалось открыть коллекцию. Проверьте версию и доступ к файлам.')
            return
        provider,errors,hybrid,failed,self.canResume = result
        c = self.c
        provider.favorites = self.storage / 'favorites.json'
        provider.like_lock = self.like_lock
        c.studio.motion.clear()
        c._forget_next()
        c.api = provider
        c.studio.journey.has_valence = any(r.valence is not None for r in provider.characters.values())
        c._load_page('likes',0)
        self.art.provider = provider
        c.studio.sounds = provider.sounds
        rows = provider.track_rows(provider.tracks)
        c.pages['files'].update(rows=rows,total=len(rows),status='ready')
        c.pages['home'].update(rows=[],meta={})
        c.studio.index = {r['id']:r for r in rows}
        c.studio.indexChanged.emit()
        c.studio.refresh()
        c.contentChanged.emit()
        c.changed.emit()
        if rows or c.state['view']=='atlas':
            c.studio.journey.refresh(False)
        if c.state['view']=='search' and c.query:
            c.search(c.query)
        if failed:
            errors['io']+=failed
        self.details = '\n'.join(f'{REASONS.get(e,e)}  ·  {count}' for e,count in errors.most_common())
        info = f'В медиатеке   ·   {len(rows)} записей'
        if errors:
            info+=f'   /   пропущено {sum(errors.values())}'
        if not rows:
            info = 'Выберите музыку на этом устройстве.' if self.personal else 'Нужны проверенные полные записи FMA. См. инструкцию Open Music.'
            if self.personal and errors:
                info = 'Не удалось добавить музыку. Откройте «Пропущенные файлы».'
            elif self.personal and not which('ffmpeg'):
                info = 'Для добавления музыки установите FFmpeg.'
        if self.canResume:
            info+='   ·   Анализ прерван'
        self.report(info)

    @Slot(str,result='QVariantMap')
    def info(self,key):
        provider = self.c.api
        current = self.c.state['currentId']
        key = (key or current or next(iter(provider.sounds),'')).split(':')[0]
        if key not in provider.sounds:
            return dict(title='Нет данных о записи',summary=self.note,diagnostic=self.details)
        p = provider.sounds[key]
        r,q = provider.info[key],p.quality
        traits = []
        if q['bpm'] and q['beat']>.22:
            if q['bpm']<=95:
                traits.append('медленный ритм')
            elif q['bpm']>=125:
                traits.append('быстрый ритм')
        if q['bass']>=.22:
            traits.append('выраженный бас')
        if q['centroid']<=1330:
            traits.append('мало высоких частот')
        elif q['centroid']>=1820:
            traits.append('выделяются высокие частоты')
        if q['dynamics']<=10.5:
            traits.append('ровная громкость')
        elif q['dynamics']>=16:
            traits.append('заметные перепады громкости')
        summary = ', '.join(traits[:3]).capitalize()+'.' if traits else 'Нет уверенной оценки характера звучания.'
        if p.caution:
            summary += ' Оценка по части записи.'
        studio = self.c.studio
        light = ''
        if key==current:
            light = ('Свет закреплён.' if studio.pin else studio.scene['reading']
                     if studio.settings['adapt'] else 'Смена света выключена.')
        from . import metric
        report = [f"Покрытие {q['coverage']:.0%}  ·  окон {q['segments']} из {q['windows']}",
                  f"Средний уровень {q['db']:.1f} дБ  ·  перепад {q['dynamics']:.1f} дБ",
                  f"Центр спектра {q['centroid']:.0f} Гц  ·  атак в секунду {q['onsets']:.1f}",
                  f"Устойчивость пульса {q['beat']:.2f}"]
        if q['bpm'] and q['beat']>.22:
            report.append(f"Темп {q['bpm']:.0f} BPM")
        if q['tonic'] is not None:
            note = 'C C♯ D D♯ E F F♯ G G♯ A A♯ B'.split()[q['tonic']]
            report.append(f"Оценка тональности  ·  {note} {q['mode']}  ·  совпадение окон {q['agreement']:.0%}")
        else:
            report.append('Тональность не определена уверенно')
        report.extend([light, f'Профиль {VERSION}  ·  метрика {metric.VERSION}'])
        if p.embedding is not None:
            report.append(f'{p.model}  ·  {len(p.embedding)} признаков')
        character = provider.characters.get(key)
        if character:
            report.append(f'\n{character.version}  ·  {character.source}')
            for name,value in [('Валентность',character.valence),('Активация',character.activation)]:
                if value:
                    report.append(f'{name} {value.value:.2f}  ·  ориентир ошибки DEAM ±{value.radius:.2f} (80%)')
        report.extend(['\nИзмерения',json.dumps(q,ensure_ascii=False,indent=2,default=str),'\nБлоки DSP'])
        for name,values in p.features.items():
            report.append(name+'  '+', '.join(f'{v:.4g}' for v in values))
        if self.details:
            report.extend(['','Исключено из коллекции',self.details])
        # Only the FMA manifest validated by permitted()/licensed() provides links.
        return dict(original=key in provider.originals, title=r['title'],artist=r.get('artist') or 'Исполнитель неизвестен',album=r.get('album') or '',
                    summary=summary,light=light.partition('. ')[0] if light else '',
                    license='Свой файл · подтверждено право на локальный анализ' if self.personal else r['license'],
                    source='' if self.personal else r['source_url'],terms='' if self.personal else r['license_url'],
                    diagnostic='\n'.join(report))

    def close(self):
        self.stop.set()
        self.run.set()
        self.pool.shutdown(wait=True,cancel_futures=True)
        # A final snapshot queued by the worker must not restart jobs on a closed controller.
        QCoreApplication.removePostedEvents(self, QEvent.Type.MetaCall)


def create(personal=False,audio_output=None,root=None,sources=None):
    library = Library(personal,root)
    try:
        engine,c = session(Collection(personal),{},audio_output=audio_output,library=library,sources=sources)
    except Exception:
        library.close()
        raise
    return engine,c,library
