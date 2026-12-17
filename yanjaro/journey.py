"""Atlas UI session. Map and queue previews are isolated from the playing snapshot."""
import json

from PySide6.QtCore import QCoreApplication, QObject, QPoint, Property, Qt, Signal, Slot
from PySide6.QtGui import QWheelEvent

from . import atlas
from .living import Living
from .storage import read_json, write_json, account_path


class Journey(QObject):
    changed = Signal()
    mapped = Signal()
    startedIntent = Signal()

    def __init__(self, studio):
        super().__init__(studio)
        self.studio = studio
        self.c = studio.c
        self._live = Living(self)
        self.has_valence = False
        self.saved = []
        self.saved_path = self.viewport = None
        self.reset()

    @Slot(QObject,QObject,bool)
    def watch_zoom(self,window,map_item,active):
        if active:
            self.viewport = map_item
            window.installEventFilter(self)
        else:
            window.removeEventFilter(self)
            self.viewport = None

    def eventFilter(self,window,event):
        # Qt Quick drops zero-angle ScrollUpdate as a legacy duplicate after
        # an accepted wheel. Real compatibility events have *both* deltas zero.
        if (self.viewport is not None and isinstance(event,QWheelEvent) and event.phase()==Qt.ScrollUpdate
                and event.angleDelta().isNull() and event.pixelDelta().y()
                and self.viewport.contains(self.viewport.mapFromScene(event.position()))):
            copy = QWheelEvent(event.position(),event.globalPosition(),event.pixelDelta(),
                               QPoint(0,1 if event.pixelDelta().y()>0 else -1),event.buttons(),
                               event.modifiers(),event.phase(),event.inverted(),event.source(),event.device())
            copy.setTimestamp(event.timestamp())
            QCoreApplication.sendEvent(window,copy)
            event.setAccepted(copy.isAccepted())
            return True
        return False

    @Property(QObject, constant=True)
    def live(self):
        return self._live

    def reset(self):
        self.live.dismiss()
        for kind in ('map','trip'):
            self.studio.cancel(kind)
        self.graph = self.signature = self.prefix = self.rhythm = self.planner = None
        self.intent_guard = None
        self.keep_current = False
        self.directed = False
        self.elapsed = 0.
        self.node_pages = []
        self.scene_json = '{}'
        self.route = []
        self.note = ''
        self.extra = False
        self.mapped.emit()
        self.changed.emit()

    def load_saved(self, path=None):
        self.saved = []
        self.saved_path = None
        if path is None and self.c.store and self.c.account_id:
            path = account_path(self.c.account_id, 'journeys.json')
        if path is not None:
            value = read_json(path) if path.exists() else {'version':1, 'routes':[]}
            routes = value.get('routes')
            if (value.get('version') != 1 or not isinstance(routes,list) or len(routes)>24 or
                    not all(isinstance(item,dict) and item.get('mode') in ('Journey','Drift','Stay','Selection')
                        and isinstance(item.get('ids'),list) and 1<=len(item['ids'])<=1500
                        and isinstance(item.get('stops',[]),list)
                        and all(type(i) is int and 0<i<len(item['ids'])-1 for i in item.get('stops',[]))
                        and all(isinstance(k,str) and k for k in item['ids']) for item in routes)):
                self.c.notice.emit('Не удалось прочитать маршруты. Сохранение только на этот сеанс.')
            else:
                self.saved_path,self.saved = path,routes
        self.changed.emit()

    def _store(self,items):
        if self.saved_path:
            try:
                write_json(self.saved_path,{'version':1,'routes':items})
            except OSError:
                self.note = 'Не удалось сохранить маршруты на устройстве.'
                self.changed.emit()
                return
        self.saved = items
        self.note = 'Маршруты обновлены.' if self.saved_path else 'Сохранено только на этот сеанс.'
        self.changed.emit()

    @Slot()
    def save_route(self):
        if not self.route or self.prefix or len(self.route)>1500:
            return
        item = dict(mode=self.mode,ids=[r['id'].split(':')[0] for r in self.route])
        if any(r.get('manualStep') for r in self.route):
            item['mode'] = 'Selection'
        elif self.directed:
            item['passage'] = True
            stops = [i for i,r in enumerate(self.route) if r.get('routeStop')]
            if stops:
                item['stops'] = stops
        others = [r for r in self.saved if r!=item]
        if len(others)>=24:
            self.note = 'Уже сохранено 24 маршрута. Удалите один, чтобы добавить новый.'
            self.changed.emit()
            return
        self._store([item]+others)

    @Slot(int)
    def forget(self,index):
        if 0<=index<len(self.saved):
            self._store(self.saved[:index]+self.saved[index+1:])

    @Slot(int,result='QVariantList')
    def recall(self,index):
        if not self.graph or not 0<=index<len(self.saved) or 'map' in self.studio.jobs:
            return []
        self.clear()
        g = self.graph
        item = self.saved[index]
        keys = item['ids']
        excluded = self.studio.profile.data['ratings'] if self.studio.learning else {}
        if any(not g.rows.get(k,{}).get('available') or excluded.get(k,{}).get('value')==-2 for k in keys):
            self.note = 'Не все песни доступны на карте. Проверьте избранное и включите «Вне избранного».'
        elif item.get('passage'):
            self.mode = item['mode']
            root = getattr(self.c.api,'profile_root',None) if self.c._state['local'] else None
            if (not self.planner and not root) or len(self._available(g,keys,excluded))!=len(keys):
                self.note = 'Коллекция изменилась. Перестройте путь.'
            else:
                points = [keys[0],*(keys[i] for i in sorted(set(item.get('stops',[])))),keys[-1]]
                self.directed = True
                planner = self.planner
                def restore(cancel):
                    current = planner or Journey._planner(root,g,cancel)
                    try:
                        return current.preview(keys,points),'Сохранённый маршрут',current
                    except atlas.Unreachable as error:
                        return [],str(error),current
                self.note = 'Проверяем сохранённый маршрут…'
                self.studio._submit('trip',restore)
                self.changed.emit()
                return keys
        elif item['mode'] in ('Journey','Drift') and any(
                a not in g.sounds or b not in g.links[a] for a,b in zip(keys,keys[1:])):
            self.note = 'Не удалось подтвердить переходы. Проверьте данные о звуке.'
        else:
            self.mode = item['mode']
            self.route = atlas.preview(g,keys)
        self.changed.emit()
        return keys if self.route else []

    @staticmethod
    def _planner(root,graph,cancel):
        from .openmusic import passage, transitions
        times = transitions.timelines(root,graph.sounds,cancel)
        return passage.Planner(graph,transitions.build(graph,times,cancel))

    @staticmethod
    def _available(graph, ids, ratings):
        keys, seen = [], set()
        for key in ids:
            row = graph.rows[key]
            if not row['available'] or ratings.get(key,{}).get('value') == -2:
                continue
            tags = {atlas.recording(row)}
            sound = graph.sounds.get(key)
            if sound:
                tags.update((sound.digest,sound.group))
            if not seen & tags:
                keys.append(key)
                seen.update(tags)
        return keys

    @Slot(str,result='QVariantList')
    def similar_rhythm(self,key):
        ratings = self.studio.profile.data['ratings'] if self.studio.learning else {}
        return self._available(self.graph,self.rhythm(key),ratings) if self.rhythm else []

    @Slot(str,result='QVariantList')
    def area(self,key):
        # Show exactly the same bounded neighborhood used by Stay, including exclusions.
        ratings = self.studio.profile.data['ratings'] if self.studio.learning else {}
        return self._available(self.graph,self.graph.area(key),ratings) if self.graph else []

    @Slot(str,result='QVariantList')
    @Slot(str,int,result='QVariantList')
    def neighbors(self,key,limit=6):
        return list(self.graph.links.get(key,{}))[:limit] if self.graph else []

    @Property(str,notify=mapped)
    def mapJson(self):
        return '['+','.join(page[1:-1] for page in self.node_pages)+']'

    @Property(int,notify=mapped)
    def mapPageCount(self):
        return len(self.node_pages)

    @Slot(int,result=str)
    def mapPage(self,index):
        return self.node_pages[index] if 0<=index<len(self.node_pages) else ''

    @Property(str,notify=mapped)
    def worldJson(self):
        return self.scene_json

    @Slot('QVariantList',str)
    def listen(self,keys,title):
        if not self.graph or self.c.suspended or 'map' in self.studio.jobs:
            return
        ratings = self.studio.profile.data['ratings'] if self.studio.learning else {}
        members = self._available(self.graph,[k for k in keys if k in self.graph.rows],ratings)
        if not members:
            self.c.notice.emit('Нет доступных песен. Измените условия отбора.')
            return
        self.clear()
        # A collection or filter is a set. No transition or Journey is implied.
        self.start([self.graph.rows[k] for k in members],title)

    @Property('QVariantMap',notify=changed)
    def state(self):
        def title(k):
            return self.graph.rows.get(k,{}).get('title','…') if self.graph else '…'
        return dict(rows=self.route, mode=getattr(self,'mode','Stay'), note=self.note,
                    saved=[f"{title(item['ids'][0])} → {title(item['ids'][-1])} · {len(item['ids'])}" for item in self.saved], busy='map' in self.studio.jobs or 'trip' in self.studio.jobs,
                    measured=len(self.graph.sounds) if self.graph else 0,extra=self.extra,
                    intents=bool(self.c._state.get("local") and getattr(self.c.api,"characters",None)),
                    starting=self.intent_guard is not None,valence=self.has_valence,
                    boundaries=bool(self.c._state.get("local") and getattr(self.c.api,"profile_root",None)),
                    updating=self.prefix is not None,passage=self.directed,planning='trip' in self.studio.jobs,
                    seconds=max(0,sum(r['duration'] for r in self.route)-self.elapsed))

    @Slot(bool)
    def refresh(self, extra):
        c = self.c
        if not c._state['signedIn'] or not self.studio.settings['atlas']:
            return
        likes = c.pages['likes']
        sounds = self.studio.sounds
        # Page loads and provider verification replace rows. Keep strong references
        # in the snapshot so repeated opens can reuse the existing graph.
        rows = list(self.studio.index.values()) if extra or c._state['local'] else []
        if extra:
            for page in c.search_pages.values():
                rows.extend(r for r in page['rows'] if r['kind']=='track')
        if not c._state['local']:
            rows.extend(likes['rows'])
        liked = set(c.liked_ids)
        if c._state['local']:
            liked.update(self.studio.index)
        sig = (atlas.VERSION,id(sounds),extra,rows,liked)
        if self.signature == sig:
            return
        self.live.dismiss()
        self.studio.cancel('trip')
        self.intent_guard = None
        self.extra, self.signature = extra,sig
        if not self.route:
            self.prefix = None
        self.note = 'Строим карту…'
        previous = self.graph
        layout = getattr(c.api,"layout",None) if c._state["local"] else None
        local = c._state["local"] and sounds and hasattr(next(iter(sounds.values())),'features')
        cache = getattr(c.api,'map_cache',None) if local else None
        def work(cancel):
            batch = rows
            if previous:
                batch = [r for k,r in previous.rows.items() if k in liked and k in previous.liked]+rows
            scene = {}
            if local:
                from .openmusic import navigation
                g,scene = navigation.build(batch,sounds,liked,previous,cancel,layout,cache)
            else:
                g = atlas.build(batch,sounds,liked,previous,cancel)
            if not g or cancel.is_set():
                return None
            nodes = g.view()
            if local:
                for n in nodes:
                    if n['measured']:
                        n['bands'] = navigation.flags(g.sounds[n['id']].quality)
                navigation.listening_guide(g,scene,nodes,cancel)
            rhythm = navigation.rhythm_lookup(g) if local else None
            # Avoid building tens of thousands of nested QVariants on the GUI thread.
            pages = [json.dumps(nodes[i:i+800],ensure_ascii=False,separators=(',',':'))
                     for i in range(0,len(nodes),800)]
            return g,pages,json.dumps(scene,ensure_ascii=False,separators=(',',':')),rhythm
        self.studio._submit('map',work)
        self.changed.emit()

    def receive(self, kind, result):
        if kind == 'map':
            self.planner = None
            self.graph,self.node_pages,self.scene_json,self.rhythm = result or (None,[],'{}',None)
            if self.graph is None:
                self.signature = None
            self.note = '' if self.graph and self.graph.rows else ('Пока нет музыки. Добавьте любимые песни.' if result else 'Карта недоступна. Повторите попытку.')
            if self.route:
                keys = [r['id'].split(':')[0] for r in self.route]
                if (self.directed or not self.graph or any(not self.graph.rows.get(k,{}).get('available') for k in keys) or
                        self.mode in ('Journey','Drift') and any(b not in self.graph.links[a] for a,b in zip(keys,keys[1:]))):
                    self.route,self.prefix = [],None
                    self.note = 'Коллекция изменилась. Постройте путь ещё раз.'
            self.mapped.emit()
        else:
            guard,self.intent_guard = self.intent_guard,None
            if result:
                self.route,self.note,self.planner = result
            else:
                self.note = 'Не удалось рассчитать путь. Смените точки и повторите.'
            if guard and self.route:
                c = self.c
                if (c.suspended or guard!=(self._playing(),c.desired_paused)
                        or c.history_target is not None):
                    self.route,self.prefix = [],None
                    self.note = 'Очередь или воспроизведение изменились. Выберите направление ещё раз.'
                elif abs(self.state['seconds']-self.intent_seconds)<=max(60,.1*self.intent_seconds):
                    replacing = self.prefix is not None
                    self.play()
                    if not self.prefix and c.state['onJourney'] and c.queue==self.route:
                        if not replacing:
                            self.changed.emit()
                        if c.desired_paused:
                            c.play_resume()
                        self.startedIntent.emit()
                        return
                elif not self.note:
                    self.note = 'Подходит только другая длительность. Проверьте путь на карте.'
            if guard:
                self.c.notice.emit((self.note or 'Маршрут не найден.') + ' Очередь не менялась.')
        self.changed.emit()

    @Slot()
    def clear(self):
        if not (self.route or self.note or self.directed or self.prefix or self.elapsed
                or self.intent_guard or self.keep_current or 'trip' in self.studio.jobs):
            return
        self.studio.cancel('trip')
        self.route,self.prefix,self.note = [],None,''
        self.intent_guard = None
        self.keep_current = False
        self.directed = False
        self.elapsed = 0.
        self.changed.emit()

    def cancel_intent(self):
        # A newer transport command wins even if pause + resume restores the same final state.
        if self.intent_guard:
            self.clear()

    @Slot(str,int,str,'QVariantList',bool,int)
    def listen_for(self,key,minutes,source,area,direct,background):
        c = self.c
        if (not getattr(c.api,'characters',None) or not getattr(c.api,'profile_root',None) or not self.graph or
                'map' in self.studio.jobs or c.suspended or
                source not in ('auto','area','current')):
            return
        current = source=='current'
        update = current and c.state['onJourney'] and not c.route_finished
        if current and c.state['currentId'] not in self.graph.sounds:
            self.clear()
            self.note = 'Для этой песни нет профиля. Выберите старт по звучанию.'
            self.c.notice.emit(self.note)
            self.changed.emit()
            return
        request = (c.api.characters,key,area if source=='area' else None,direct,background)
        self.prepare('Journey',[c.state['currentId']] if current else [],minutes,.65,0,update,
                     directed=True,request=request)

    @Slot(str,'QVariantList',int,float,int,bool)
    @Slot(str,'QVariantList',int,float,int,bool,bool,bool,bool)
    @Slot(str,'QVariantList',int,float,int,bool,bool,bool,bool,bool)
    def prepare(self, mode, points, minutes, smooth, outside, update,
                directed=False, linger=False, keep_next=True, alternative=False,request=None):
        previous = self.route if alternative and self.directed and not update and not self.prefix else []
        self.clear()
        graph = self.graph
        if not graph or 'map' in self.studio.jobs or (not points and not request) or any(k not in graph.rows for k in points):
            return
        if mode not in ('Stay','Drift','Journey','Selection'):
            return
        root = getattr(self.c.api,'profile_root',None) if self.c._state['local'] else None
        directed = bool(directed and root and mode in ('Journey','Drift'))
        planner = self.planner
        blocked = [r['id'].split(':')[0] for r in previous if r['id'].split(':')[0] not in points]
        locked = False
        elapsed = 0.
        if update:
            if not self.c.state['onJourney'] or self.c.queue_index<0 or mode not in ('Journey','Drift'):
                return
            self.prefix = self._playing()
            blocked = list(self.prefix[1])+list(self.c.queue_history)
            current = self.c.state['currentId']
            if current not in graph.rows:
                self.note = 'Текущей песни нет на карте. Верните её в выборку.'
                self.changed.emit()
                return
            stops = [k for k in points[1:-1] if k not in blocked]
            points = [current]+stops+points[-1:] if mode=='Journey' and not request else [current]
            if directed:
                elapsed = self.c.position
                upcoming = self.c.queue[self.c.queue_index+1:]
                if keep_next and upcoming:
                    key = upcoming[0]['id'].split(':')[0]
                    if not upcoming[0]['available'] or key in blocked:
                        self.note = 'Следующая песня недоступна или уже звучала. Разрешите сменить её.'
                        self.changed.emit()
                        return
                    if key not in points[1:]:
                        points.insert(1,key)
                    elif points[1]!=key:
                        self.note = 'Следующая песня нужна позже. Разрешите сменить её или уберите остановку.'
                        self.changed.emit()
                        return
                    locked = True
        if request:
            if not directed:
                return
            self.intent_guard = (self._playing(),self.c.desired_paused)
            self.intent_seconds = minutes*60
            if points and not update and self.c.playback_status() in ('playing','paused','buffering'):
                self.keep_current = True
                elapsed = self.c.position
        data = self.studio.profile.data
        prefs = dict(learning=True,events=data['events'][:],ratings=data['ratings'].copy()) if self.studio.learning else dict(events=[],ratings={})
        if self.studio.learning and directed:
            prefs['favorites'] = set(self.c.liked_ids)
        self.directed,self.elapsed = directed,elapsed
        self.note = 'Подбираем песни…' if directed and not planner else 'Ищем переходы…'
        def work(cancel):
            nonlocal planner
            try:
                note = ''
                if directed:
                    if planner is None:
                        planner = Journey._planner(root,graph,cancel)
                    curve,waypoints = None,points
                    if request:
                        from .openmusic.intents import Curve
                        profiles,key,area,direct,bg = request
                        curve = Curve(profiles,key,minutes*60,direct=direct,background=bg,weight=.5)
                        waypoints = curve.endpoints(planner,cancel,prefs,area=area,fixed=points,
                                                    blocked=blocked,elapsed=elapsed,smooth=smooth)
                    plan = planner.plan(waypoints,minutes*60,prefs,cancel,smooth=smooth,blocked=blocked,
                                        drift=mode=='Drift',linger=linger,keep_next=locked,elapsed=elapsed,curve=curve)
                    if previous and not plan.fits:
                        return previous,'Второй путь не уложился во время. Оставили предыдущий.',planner
                    note = ('Другие песни между вашими точками. ' if previous else '')+plan.note
                    if locked:
                        note = ('Следующая песня сохранена. '+note).strip()
                    if any(planner.roads.times[k].penalty>=.02 for k in plan.keys):
                        note = (note+' Часть песен оценена по фрагментам.').strip()
                    rows = planner.preview(plan.keys,waypoints)
                    if curve:
                        curve.annotate(rows,plan.keys,elapsed)
                        if locked:
                            rows[1]['routeStop'] = False
                    return rows,note,planner
                if mode in ('Stay','Selection'):
                    ids = graph.area(points[0]) if mode=='Stay' else points
                    keys = self._available(graph,ids,prefs['ratings'])
                    if not keys:
                        note = 'Нет доступных песен. Проверьте выбор и исключённые записи.'
                    elif mode=='Stay' and len(keys)<2:
                        note = 'Других доступных соседей нет. Смените точку или слушайте выбранный трек.'
                else:
                    keys = atlas.plan(graph,points,minutes*60,smooth,outside,prefs,cancel,blocked,mode=='Drift')
                    delta = sum(graph.rows[k]['duration'] for k in keys)-minutes*60
                    if abs(delta)>max(25,minutes*9):
                        note = 'Ближайшая найденная длина отличается от цели. Можно изменить время или плавность.'
                if any(graph.rows[k].get('unverified') for k in keys):
                    note = (note+' Доступ к части треков проверим при запуске.').strip()
                if any(graph.sounds[k].caution for k in keys if k in graph.sounds):
                    note = (note+' У части записей ограниченные данные о звуке.').strip()
                return atlas.preview(graph,keys),note,planner
            except atlas.Unreachable as error:
                if previous:
                    return previous,'Не нашли другой путь без повторов. Оставили предыдущий.',planner
                return [],str(error),planner
        self.mode = mode
        self.studio._submit('trip',work)
        self.changed.emit()

    def _playing(self):
        c = self.c
        return (c.generation,tuple(r['id'].split(':')[0] for r in c.queue[:c.queue_index+1]),
                tuple(r['id'] for r in c.queue[c.queue_index+1:]), c.play_revision,
                c.account_generation, c.queue_page_key, tuple(getattr(r,'token',None) for r in c.queue))

    @Slot(str,result=str)
    def center(self, key):
        return (self.graph.center(key) or '') if self.graph else ''

    @Slot(str,result="QVariantMap")
    def song(self,key):
        return self.graph.rows.get(key,{}) if self.graph else {}

    @Slot(str)
    def play_one(self, key):
        if self.c.state['view']!='atlas' or not self.graph or not self.graph.rows.get(key,{}).get('available'):
            return
        if self.c.state['onJourney'] and key in self.c.base_order:
            self.c.jump_queue(self.c.base_order[key])
        elif key == self.c.state['currentId']:
            self.c.play_resume()
        else:
            self.start(atlas.preview(self.graph,[key]),'Atlas')

    def start(self, rows, mode):
        if self.c.suspended or not rows:
            return
        title = {'Selection':'Выбранные песни','Stay':'Рядом','Drift':'Дрейф'}.get(mode,mode)
        if (self.c.queue_page_key == 'atlas' and self.c._state['source'] == title and
                self.c.queue_index == 0 and self.c.queue == rows and not self.c.wave_station):
            self.c.play_resume()
            return
        self.c.pages['atlas'].update(rows=rows,meta={'title':title},status='ready',total=len(rows))
        self.c._build_queue(rows[0]['id'], False, origin='atlas')

    @Slot()
    def inspect_active(self):
        c = self.c
        if not c._on_journey() or self.intent_guard or self.route == c.queue:
            return
        self.clear()
        self.route = [r.copy() for r in c.queue]
        self.directed = c._state['source'] == 'Passage'
        self.mode = 'Drift' if c._state['source'] == 'Дрейф' else 'Journey'
        self.changed.emit()

    @Slot()
    def leave(self):
        c = self.c
        if not c.state['onJourney']:
            return
        self.clear()
        # Return the same playback session to ordinary queue controls.
        fields = {'manualStep','routeStep','routeLength','transition','level','connection','bridge','routeStop','character'}
        def ordinary(row):
            return {k:v for k,v in row.items() if k not in fields}
        for row in c.queue:
            for key in fields:
                row.pop(key,None)
        c.selected_row = ordinary(c.selected_row)
        c.route_finished = False
        c._state['source'] = 'Очередь'
        c.pages['atlas'].update(rows=c.queue[:],meta={'title':'Очередь'},total=len(c.queue))
        c.studio.select(c.selected_row)
        c.queueChanged.emit()
        c.changed.emit()

    @Slot()
    def play(self):
        c = self.c
        if not self.route or c.suspended:
            return
        if self.directed:
            ids = [row['id'].split(':')[0] for row in self.route[int(self.prefix is not None):]]
            ratings = self.studio.profile.data['ratings'] if self.studio.learning else {}
            if not self.graph or len(self._available(self.graph,ids,ratings))!=len(ids):
                self.note = 'Выбор изменился. Постройте путь ещё раз.'
                self.changed.emit()
                return
        if self.prefix is None and not self.keep_current:
            self.start(self.route,'Passage' if self.directed else self.mode)
            return
        if self.keep_current:
            stale = (c.state['onJourney'] or self.route[0]['id']!=c.state['currentId']
                     or c.playback_status() not in ('paused','playing','buffering'))
        else:
            stale = not c.state['onJourney'] or c.route_finished or self._playing()!=self.prefix
        if stale or c.history_target is not None:
            self.note = 'Трек уже сменился. Пересчитайте оставшийся путь.'
        else:
            # Attach in place only after all guards, without restarting the current stream.
            if self.keep_current:
                c.queue = [self.route[0].copy()]
                c.queue_index,c.queue_page_key,c.queue_context = 0,'atlas',''
                c.queue_history,c.history_cursor = [c.state['currentId']],0
                c.history_entries = [None]
                c.selected_row = c.queue[0].copy()
                self.keep_current = False
            c.queue[c.queue_index+1:] = [r.copy() for r in self.route[1:]]
            for i,row in enumerate(c.queue[c.queue_index+1:],c.queue_index+1):
                row.update(routeStep=i+1, routeLength=len(c.queue))
            c.cut_history()
            c.base_order = {r['id'].split(':')[0]:i for i,r in enumerate(c.queue)}
            c.shuffle_enabled = False
            c.route_finished = False
            c.selected_row = dict(c.selected_row, routeLength=len(c.queue))
            c._state['source'] = 'Passage' if self.directed else ('Дрейф' if self.mode=='Drift' else self.mode)
            c.pages['atlas'].update(rows=c.queue[:],meta={'title':c._state['source']},total=len(c.queue))
            c.studio.select(c.selected_row)
            c.queueChanged.emit()
            c.changed.emit()
            self.route = [r.copy() for r in c.queue]
            self.elapsed = 0.
            self.note = 'Продолжение изменено. Текущая песня сохранена.'
            self.prefix = None
        self.changed.emit()
