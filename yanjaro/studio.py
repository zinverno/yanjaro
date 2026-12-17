"""Qt boundary for opt-in local processing. No SDK or audio URLs on this worker."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from threading import Event

from PySide6.QtCore import QCoreApplication, QEvent, QObject, Property, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QImage

from . import acoustics, atmosphere, resonance
from .recommend import Profile
from .journey import Journey
from .storage import account_path, read_json, write_json


DISPLAY_KEYS = ("playerPinned", "adapt", "reduced")


def _valid_preferences(data):
    def number(x):
        return type(x) in (float, int) and 0 <= x < 1e12

    events, ratings = data.get('events'), data.get('ratings')
    return (data.get('version') == 1 and isinstance(events,list) and isinstance(ratings,dict)
            and all(isinstance(e,dict) and number(e.get('at')) and number(e.get('seconds'))
                    and all(isinstance(e.get(k),str) for k in ('id','play','cause')) for e in events)
            and all(isinstance(r,dict) and number(r.get('at')) and r.get('value') in (-2,-1,1)
                    for r in ratings.values()))


class Studio(QObject):
    changed = Signal()
    indexChanged = Signal()
    _done = Signal(str, object, object)

    def __init__(self, controller):
        super().__init__(controller)
        from .relief import Accompaniment
        self.c = controller
        self._motion = Accompaniment(self)
        self.pool = ThreadPoolExecutor(1, 'local-sound')
        self.jobs = {}
        self._journey = Journey(self)
        self._done.connect(self._receive, Qt.QueuedConnection)
        self.reset()

    @Property(QObject, constant=True)
    def journey(self):
        return self._journey

    @Property(QObject, constant=True)
    def motion(self):
        return self._motion

    def reset(self):
        self.motion.clear()
        self.journey.reset()
        if getattr(self, 'related_job', None):
            self._cancel_related()
        if getattr(self, 'detail_job', None):
            self.detail_job.cancel()
        for kind in list(self.jobs):
            self.cancel(kind)
        self.detail_job = None
        self.sounds, self.index = {}, {}
        self.found = None
        self.extra = []
        self.related_job = self.request = None
        self.metadata = False
        self.provider = False
        self.previous = []
        self.indexChanged.emit()
        self.palette_cache = OrderedDict()
        self.current, self.seed = {}, {}
        self.pin = None
        self.scene = atmosphere.environment()
        self.message = self.warning = ''
        self.seconds = 0.
        self.profile = Profile()
        self.display_path = None
        self.settings = dict(adapt=True, reduced=False, resonance=True, atlas=True, enabled=False, playerPinned=False)
        if self.c.store and self.c.account_id:
            path = account_path(self.c.account_id, 'resonance.json')
            data = read_json(path)
            if path.exists() and not _valid_preferences(data):
                self.warning = 'Повреждённый или неизвестный профиль. Изменения только на этот сеанс.'
            else:
                self.profile.path = path
                self.settings.update({k:data[k] for k in self.settings if type(data.get(k)) is bool})
                self.profile.data.update({k:data[k] for k in ('events','ratings') if k in data})
                self.profile.prune()
        self.profile.data.update(self.settings, version=1)
        self.journey.load_saved()
        self.changed.emit()

    @Property('QVariantMap', notify=changed)
    def state(self):
        key = self.current.get('id', '').split(':')[0]
        anchor = self.seed or self.current
        sound = self.sounds.get(key)
        artist = next((a['id'] for a in anchor.get('artists',[]) if a.get('id')), '')
        return self.settings | dict(scene=self.scene, pinned=bool(self.pin), measured=bool(sound),
            caution=bool(sound and sound.caution), colors=self.current.get('cover') in self.palette_cache,
            indexSize=len(self.sounds), indexing='index' in self.jobs, warning=self.warning,
            anchor=anchor.get('title', ''), anchored=bool(self.seed), seed=anchor,
            candidates=[n for _,n in self.found or []], scanning='discover' in self.jobs,
            canExpand=bool(artist or anchor.get('albumId')) and not self.extra,
            provider=self.provider, expanding=self.related_job is not None, canReturn=bool(self.previous),
            canCheck=not self.c._state.get('local') and any(r.get('unverified') for r in self.index.values()),
            checking=self.detail_job is not None, metadata=self.metadata, legacy=bool(self.c.profile.data['ratings']),
            acoustic=anchor.get('id', '').split(':')[0] in self.sounds, message=self.message,
            rating=self.profile.data['ratings'].get(key, {}).get('value', 0))

    @Property('QVariantList', notify=indexChanged)
    def entries(self):
        return [dict(id=key, label=row['title'] + ' · ' + row['artist']) for key,row in self.index.items()]

    @Slot(str)
    def from_index(self, key):
        if self.settings['resonance'] and key in self.index:
            self.explore(self.index[key])

    @Slot()
    def import_ratings(self):
        if self.learning:
            ratings = self.profile.data['ratings']
            for key, rating in self.c.profile.data['ratings'].items():
                if len(ratings) >= 2000:
                    break
                if _valid_preferences(dict(version=1,events=[],ratings={key:rating})):
                    ratings.setdefault(key, rating.copy())
            self._save()

    @Slot()
    def discover(self):
        if (self.found is None and 'discover' not in self.jobs and self.c.state['signedIn']
                and not self.c.state['local'] and not self.c.state['demo']):
            self._submit('discover',acoustics.discover)

    @Slot(int)
    def connect_found(self, pos):
        if self.found and 0 <= pos < len(self.found):
            self.connect_index(QUrl.fromLocalFile(str(self.found[pos][0])))

    def _save(self):
        self.profile.data.update(self.settings)
        try:
            self.profile.save()
        except OSError:
            self.warning = 'Не удалось сохранить изменения в локальном профиле.'
        self.changed.emit()

    def load_display(self, path):
        # Local sources have no account profile. Never persist learning or listening here.
        self.display_path = None
        if path.exists():
            data = read_json(path)
            if (data.get("version") != 1 or set(data) != {"version", *DISPLAY_KEYS}
                    or not all(type(data[k]) is bool for k in DISPLAY_KEYS)):
                self.warning = "Настройки вида не прочитаны. Изменения действуют до выхода."
                self.changed.emit()
                return
            self.settings.update({k:data[k] for k in DISPLAY_KEYS})
            self.refresh()
        self.display_path = path

    @Slot(str, bool)
    def option(self, key, value):
        if key not in self.settings:
            return
        self.c._tick()
        self.settings[key] = value
        if self.display_path and key in DISPLAY_KEYS:
            try:
                write_json(self.display_path, {"version":1, **{k:self.settings[k] for k in DISPLAY_KEYS}})
            except OSError:
                self.c.notice.emit("Настройка вида изменена только до выхода. Проверьте доступ к папке.")
        if key == 'adapt':
            self.pin = None
            self.refresh()
        if key == 'atlas' and not value:
            if self.c.state['view'] == 'atlas':
                self.c.show('files' if self.c.state['local'] else 'likes')
            self.journey.reset()
        if key in ('enabled', 'resonance'):
            self.seconds = 0
            self.journey.clear()
            self.journey.live.reset_preferences()
            self.clear_results()
            if key == 'resonance' and not value:
                self.seed = {}
                self.extra, self.previous = [], []
                if self.c.state['view'] == 'resonance':
                    self.c.show('files' if self.c.state['local'] else 'home')
        self._save()

    @Slot(bool)
    def clear(self, reset):
        self.c._tick()
        self.seconds = 0
        self.journey.clear()
        self.profile.data['events'] = []
        if reset:
            self.profile.data['ratings'] = {}
            self.seed = {}
            self.extra, self.previous = [], []
        self.journey.live.reset_preferences()
        self.clear_results()
        self._save()

    @property
    def learning(self):
        return self.settings['enabled'] and self.settings['resonance']

    def record(self, play_id, key, cause):
        if self.learning and self.seconds > 0:
            try:
                self.profile.record(play_id, key, 'local', self.seconds, cause)
            except OSError:
                self.warning = 'Не удалось сохранить историю Echo.'
                self.changed.emit()
        self.seconds = 0

    @Slot(int)
    def rate(self, value):
        if self.learning:
            try:
                self.profile.rate(self.c.state['currentId'], value)
            except OSError:
                self.warning = 'Не удалось сохранить локальную оценку.'
            self.changed.emit()

    def cancel(self, kind):
        if job := self.jobs.pop(kind, None):
            job[0].set()
            job[1].cancel()

    def _submit(self, kind, work):
        self.cancel(kind)
        token = Event()
        def run():
            try:
                result = work(token)
            except Exception:
                result = None  # Do not expose paths, metadata or SQLite errors.
            if not token.is_set():
                self._done.emit(kind, token, result)
        self.jobs[kind] = token, self.pool.submit(run)
        if kind not in ('map','trip','cover','orbit','fork'):
            self.changed.emit()

    @Slot(str, object, object)
    def _receive(self, kind, token, result):
        if token.is_set() or kind not in self.jobs:
            return
        del self.jobs[kind]
        if kind in ('orbit','fork'):
            self.journey.live.receive(kind,result)
            return
        if kind in ('map','trip'):
            self.journey.receive(kind,result)
            return
        elif kind == 'discover':
            self.found = result or []
        elif kind == 'cover':
            if result:
                self.palette_cache[self.current['cover']] = result
                if len(self.palette_cache) > 96:
                    self.palette_cache.popitem(last=False)
                self.refresh()
        elif kind == 'index':
            if result is None:
                self.warning = 'Индекс не открыт. Проверьте формат и права 0700 / 0600.'
            else:
                self.disconnect_index()
                self.sounds, self.index = result
                self.indexChanged.emit()
                self.warning = '' if self.index else 'В индексе нет подтверждённых записей потока.'
                self.refresh()
        elif kind == 'route':
            rows = result or []
            if not rows:
                self.message = (('Нет других доступных записей по звуку. Попробуйте подбор по исполнителю.'
                                 if not self.metadata else 'Нет других записей этого артиста или альбома среди загруженных песен.')
                                if result is not None else 'Не удалось рассчитать маршрут.')
            self.c.pages['resonance'].update(status='ready', rows=rows, total=len(rows), scroll=0.)
            self.c.contentChanged.emit()
            self.c.changed.emit()
        self.changed.emit()

    @Slot(QUrl)
    def connect_index(self, url):
        if self.c.state['signedIn'] and url.isLocalFile() and not url.host():
            self._submit('index', lambda cancel: acoustics.read_index(url.toLocalFile(), cancel))

    @Slot()
    def disconnect_index(self):
        self.journey.reset()
        if self.detail_job:
            self.detail_job.cancel()
            self.detail_job = None
        self.cancel('index')
        self.clear_results()
        self.index, self.sounds, self.seed = {}, {}, {}
        self.previous, self.extra = [], []
        self.indexChanged.emit()
        self.pin = None
        self.warning = ''
        self.refresh()

    @Slot()
    def check_details(self):
        if self.detail_job or not self.c.state['signedIn']:
            return
        ids = [k for k,r in self.index.items() if r.get('unverified')][:50]
        if ids:
            self.detail_job = self.c._work('atlas-info',(self.index,ids),lambda:self.c.api.track_rows(ids))
            self.changed.emit()

    def receive_details(self, context, rows, error):
        index, ids = context
        if self.index is not index:
            return
        self.detail_job = None
        self.warning = error
        if not error:
            by_id = {r['id'].split(':')[0]:r for r in rows}
            for k in ids:
                row = by_id.get(k)
                self.index[k] = row if row else dict(self.index[k],unverified=False,available=False)
            self.indexChanged.emit()
            if self.c.state['view']=='atlas':
                self.journey.refresh(self.journey.extra)
        self.changed.emit()

    def select(self, row, prepared=None):
        if row != self.current:
            self.cancel('cover')
            self.current = row
            self.refresh(prepared)

    def _inputs(self, row):
        return self.sounds.get(row.get('id','').split(':')[0]), self.palette_cache.get(row.get('cover'))

    def prepare_scene(self, row):
        # A Passage depends on its actual predecessor. Keep that calculation live.
        if self.pin or not self.settings['adapt'] or row.get('routeStep'):
            return None
        snapshot = row.copy()
        sound, cover = self._inputs(row)
        def compute():
            return snapshot, sound, cover, atmosphere.environment(snapshot, sound, cover)
        return self.pool.submit(compute)

    def _light(self, row, trail=None, prepared=None):
        sound, cover = self._inputs(row)
        if (prepared is not None and prepared.done() and not prepared.cancelled()
                and prepared.exception() is None and trail is None):
            snapshot, profile, palette, scene = prepared.result()
            if profile is sound and palette == cover and snapshot == row:
                return scene
        return atmosphere.environment(row, sound, cover, trail)

    def refresh(self, prepared=None):
        row = self.current
        if not self.settings['adapt']:
            self.cancel('cover')
            self.scene = atmosphere.environment()
        elif self.pin:
            self.scene = self.pin
        else:
            c = self.c
            if (row.get('routeStep') and c.queue_page_key in ('atlas','resonance')
                    and c._state['source'] in ('Journey','Дрейф','Passage') and not c.shuffle_enabled
                    and len(c.queue)>1 and 0 <= c.queue_index < len(c.queue)):
                # Read one actual predecessor. Cover callbacks must not feed the result into itself.
                prior = c.queue[c.queue_index-1] if c.queue_index else None
                self.scene = self._light(row, self._light(prior) if prior and prior['available'] else None)
                self.scene['progress'] = c.queue_index/(len(c.queue)-1)
                if c._state['source'] == 'Passage' and c.queue_index + 1 < len(c.queue):
                    following = c.queue[c.queue_index+1]
                    if following.get('available'):
                        self.scene['ahead'] = self._light(following)['flare']
            else:
                self.scene = self._light(row, prepared=prepared)
        self.changed.emit()

    @Slot(str, QImage)
    def sample(self, url, image):
        # A generated label already comes from the sound profile. Do not feed it back into Aura.
        if url.startswith('image://sound/') and url.rsplit('/',1)[1] not in getattr(self.c.api,'originals',()):
            return
        if (url and url == self.current.get('cover') and url not in self.palette_cache
                and self.settings['adapt'] and not image.isNull()):
            self._submit('cover', lambda _: atmosphere.palette(image))

    @Slot()
    def pin_scene(self):
        if self.settings['adapt']:
            self.pin = None if self.pin else self.scene
            self.refresh()

    def _cancel_related(self):
        if self.related_job:
            self.related_job.cancel()
            self.related_job = None
        self.request = None

    @Slot('QVariantMap')
    def explore(self, row):
        if not self.settings['resonance']:
            return
        if row and row.get('kind') == 'track' and row.get('available'):
            if self.seed and self.seed['id'] != row['id']:
                self.previous = (self.previous+[self.seed])[-12:]
            self.seed = row
        else:
            self.seed = self.current
            self.previous = []
        self.extra = []
        self.clear_results()

    @Slot()
    def return_seed(self):
        if self.previous:
            self.seed = self.previous.pop()
            self.extra = []
            self.clear_results()

    @Slot()
    def expand(self):
        anchor = self.seed or self.current
        if not self.settings['resonance'] or not self.c.state['signedIn'] or not anchor:
            return
        aid = next((a['id'] for a in anchor.get('artists',[]) if a.get('id')), '')
        kind, key = ('artist',aid) if aid else ('album',anchor.get('albumId'))
        if not key:
            return
        self._request_tracks(kind, key)

    @Slot()
    def ask_provider(self):
        c = self.c
        key = (self.seed or self.current).get('id','').split(':')[0]
        if (self.settings['resonance'] and key.isdigit() and c._state['signedIn']
                and c.capabilities.recommendation_source and not (c._state['local'] or c._state['demo'])):
            self._request_tracks('similar', key)

    def _request_tracks(self, kind, key):
        self.clear_results()
        self.provider = kind == 'similar'
        self.request = object()
        self.related_job = self.c._work('nearby', self.request, lambda:self.c.api.candidates(kind,key))
        self.changed.emit()

    def related_result(self, token, rows, error):
        if self.request is not token:
            return
        self.related_job = self.request = None
        if self.provider:
            ratings = self.profile.data['ratings'] if self.learning else {}
            source = self.c.capabilities.recommendation_source
            results = resonance.provider_results(self.seed or self.current, rows or [], ratings, source)
            self.message = error or (source+' · без локальной оценки звука' if results
                                     else 'Для этой песни нет доступных предложений.')
            self.c.pages['resonance'].update(status='ready', rows=results, total=len(results),
                                             meta={'title':source+' · похожие'})
            self.c.contentChanged.emit()
            self.c.changed.emit()
            self.changed.emit()
            return
        if error or not rows:
            self.message = error or 'У исполнителя пока нет доступных треков.'
            self.changed.emit()
            return
        self.extra = rows[:40]
        self.expanded.emit()

    expanded = Signal()

    @Slot()
    def clear_results(self):
        self.cancel('route')
        self.provider = False
        self._cancel_related()
        self.c.pages['resonance'].update(rows=[], status='idle', total=0, scroll=0., meta={})
        self.message = ''
        self.c.contentChanged.emit()
        self.c.changed.emit()
        self.changed.emit()

    @Slot(bool)
    def anchor(self, keep):
        self.seed = self.current if keep else {}
        self.clear_results()

    @Slot(str, float, float, float)
    @Slot(str, float, float, float, bool)
    @Slot(str, float, float, float, bool, int)
    def build(self, mode, similarity, energy, novelty, metadata=False, focus=0):
        if (not self.c.state['signedIn'] or not self.settings['resonance'] or mode not in resonance.MODES
                or not all(0 <= v <= 1 for v in (similarity, energy, novelty))):
            return
        self.clear_results()
        rows = list(self.index.values()) + self.extra
        if self.c.state['local']:
            rows.extend(self.c.pages['files']['rows'])
        for page in [self.c.pages['likes'], *self.c.search_pages.values(),
                     *(v for k,v in self.c.pages.items() if k.startswith(('album:', 'artist:')))]:
            rows.extend(page['rows'] if page is self.c.pages['likes'] else page['rows'][:200])
        anchor = self.seed or self.current
        if not anchor:
            self.message = 'Сначала включите трек, от которого построим маршрут.'
            self.changed.emit()
            return
        sounds = self.sounds
        acoustic = not metadata and anchor['id'].split(':')[0] in sounds
        self.metadata = not acoustic
        if not acoustic:
            rows = rows[len(self.index):]
            sounds = {}
        if mode == 'Journey' and not acoustic:
            self.message = 'Для дрейфа нужен акустический профиль исходного трека.'
            self.changed.emit()
            return
        self.message = (f'По звучанию · доступно записей: {len(sounds)}' if acoustic else
                        'По исполнителю и альбому · без анализа звука')
        self.c.pages['resonance'].update(status='loading', meta={'title':mode})
        self.c.changed.emit()
        self.profile.prune()
        data = self.profile.data
        prefs = dict(events=data['events'].copy(), ratings=data['ratings'].copy()) if self.learning else Profile().data
        likes = self.c.liked_ids.copy() if self.learning else set()
        options = {}
        if acoustic and hasattr(sounds[anchor['id'].split(':')[0]],'features'):
            from .openmusic.metric import DIRECTIONS
            if 0<=focus<len(DIRECTIONS):
                options['direction'] = DIRECTIONS[focus]
        self._submit('route', lambda cancel: resonance.build(
            anchor, rows, sounds, mode, similarity, energy, novelty, prefs, likes, cancel, **options))

    def close(self):
        self.motion.close()
        self._cancel_related()
        if self.detail_job:
            self.detail_job.cancel()
        for kind in list(self.jobs):
            self.cancel(kind)
        self.pool.shutdown(wait=True, cancel_futures=True)
        QCoreApplication.removePostedEvents(self, QEvent.Type.MetaCall)
