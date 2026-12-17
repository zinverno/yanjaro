"""Ephemeral Atlas views of one controller. Workers never own the playing queue."""
import json
from copy import copy

from PySide6.QtCore import QObject, Property, Signal, Slot

from . import atlas, resonance


def key(row):
    return row['id'].split(':')[0]


def display(row):
    return dict(id=key(row), title=row['title'], artist=row.get('artist',''),
                duration=row.get('duration',0), cover=row.get('cover',''),
                available=row['available'], entryId=getattr(row,'token',''),
                stop=bool(row.get('routeStop')))


class Living(QObject):
    changed = Signal()
    ordered = Signal()
    results = Signal()
    applied = Signal()

    def __init__(self, journey):
        super().__init__(journey)
        self.j = journey
        self.c = journey.c
        self.studio = journey.studio
        self.center = self.target = self.note = ''
        self.orbit_query = None
        self.near = []
        self.proposal = []
        self.backup = self.guard = None
        self.c.queueChanged.connect(self._sync)

    @Property('QVariantList',notify=results)
    def neighbors(self):
        return self.near

    @Property('QVariantList',notify=ordered)
    def line(self):
        return [] if self.c.wave_station else [display(row) for row in self.c.queue]

    @Slot(result=str)
    def lineJson(self):
        # Transfer one display snapshot per revision, avoiding QVariant conversion per entry.
        return json.dumps(self.line, ensure_ascii=False, separators=(',',':'))

    def _order(self):
        c = self.c
        return (c.account_generation, c.generation, c.queue_page_key, c._on_journey(),
                c.shuffle_enabled, tuple(getattr(r,'token',None) for r in c.queue))

    def _stamp(self):
        return self._order(), self.c.queue_index, self.c.play_revision

    def _sync(self):
        self.ordered.emit()
        if self.backup and (self.backup[0] != self._order() or self.c.queue_index >= self.backup[1][0]):
            self.backup = None
        if self.guard and self.guard != self._stamp():
            target = self.target if self.guard[0] == self._order() else ''
            self.cancel()
            if target:
                self.preview(target)
        if 'orbit' in self.studio.jobs and self.orbit_stamp != self._stamp():
            self.around(self.center)
        self.changed.emit()

    @Slot()
    def dismiss(self):
        self.studio.cancel('orbit')
        self.center = ''
        self.orbit_query = None
        self.near = []
        self.backup = None
        self.cancel()
        self.results.emit()

    @Slot(str)
    def around(self, center):
        g = self.j.graph
        supported = not self.c.suspended and g and center in g.sounds and self.studio.settings['resonance']
        if supported:
            prefs = self._preferences()
            query = (id(g),center,self._stamp(),prefs)
            if self.orbit_query == query and (self.near or 'orbit' in self.studio.jobs):
                return
        self.studio.cancel('orbit')
        self.center = center
        self.near = []
        self.orbit_query = query if supported else None
        if supported:
            self.orbit_stamp = query[2]

            def rank(cancel):
                rows = resonance.build(g.rows[center], g.rows.values(), g.sounds,
                                       'Resonance', 1., 0., 0., prefs, set(), cancel, limit=6)
                return [dict(display(r), mutual=key(r) in g.links[center],
                             reason=r['reason']) for r in rows]

            self.studio._submit('orbit',rank)
        self.results.emit()
        self.changed.emit()

    def _preferences(self):
        data = self.studio.profile.data
        return (dict(learning=True, ratings=data['ratings'].copy(), events=data['events'][:],
                     favorites=set(self.c.liked_ids)) if self.studio.learning
                else dict(ratings={},events=[]))

    def reset_preferences(self):
        self.cancel()
        self.orbit_query = None
        if self.center:
            self.around(self.center)

    @Property('QVariantMap',notify=changed)
    def edit(self):
        return dict(loading='fork' in self.studio.jobs, searching='orbit' in self.studio.jobs,
                    target=self.target, note=self.note, undo=bool(self.backup),
                    rows=[display(r) for r in self.proposal])

    @Slot()
    def cancel(self):
        self.studio.cancel('fork')
        self.target = self.note = ''
        self.guard = None
        self.proposal = []
        self.changed.emit()

    def _ready(self):
        c = self.c
        return (not c.suspended and not c.wave_station and c.queue_index>=0
                and c.history_target is None and not c.route_finished
                and c.playback_status() in ('playing','paused','loading','buffering')
                and not self.j.state['busy'])

    @Slot(str)
    def preview(self, target):
        if self.target == target and self.guard == self._stamp():
            return
        self.cancel()
        c,g = self.c,self.j.graph
        root = getattr(c.api,'profile_root',None) if c._state['local'] else None
        self.target = target
        if not (root and self._ready() and g and target in g.sounds and not c.shuffle_enabled):
            self.note = 'Для пути нужна песня с анализом и очередь без перемешивания.'
            self.changed.emit()
            return
        self.guard = self._stamp()
        # The current item and the queued successor are immutable, even for an
        # ordinary queue whose first transition may not be a Passage edge.
        i = c.queue_index
        base = min(i+1,len(c.queue)-1)
        tail = c.queue[base+1:]
        stops = [key(r) for r in tail if r.get('routeStop')]
        points = [key(c.queue[base]),*stops,target]
        elapsed = c.position if base == i else 0
        seconds = sum(r.get('duration',0) or 0 for r in c.queue[base:])-elapsed
        seconds = min(21600,max(1,seconds)) if c._on_journey() else 1800
        prefs = self._preferences()
        blocked = {key(r) for r in c.queue[:base]} | set(c.queue_history)
        planner = self.j.planner

        def work(cancel):
            current = planner or self.j._planner(root,g,cancel)
            try:
                plan = current.plan(points,seconds,prefs,cancel,blocked=blocked,elapsed=elapsed)
                return current.preview(plan.keys,points)[1:], plan.note, current
            except atlas.Unreachable as error:
                return [], str(error), current

        self.studio._submit('fork',work)
        self.changed.emit()

    def receive(self,kind,result):
        if self.c.suspended:
            self.dismiss()
            return
        if kind == 'orbit':
            if self.orbit_stamp != self._stamp():
                self.around(self.center)
                return
            self.near = result or []
            self.results.emit()
        elif self.guard != self._stamp():
            self._sync()
            return
        else:
            if result:
                self.proposal,self.note,self.j.planner = result
            if not self.proposal and not self.note:
                self.note = 'Не удалось рассчитать путь. Выберите другую песню.'
        self.changed.emit()

    @Slot()
    def accept(self):
        if not self._ready() or not self.proposal or self.guard != self._stamp():
            self.c.notice.emit('Путь изменился. Проверьте продолжение.')
            return
        c = self.c
        ids = [key(r) for r in self.proposal]
        if len(self.j._available(self.j.graph,ids,self._preferences()['ratings'])) != len(ids):
            self.cancel()
            c.notice.emit('Доступные песни изменились. Повторите подбор.')
            return
        start = min(c.queue_index+2,len(c.queue))
        self._replace(start,self.proposal,'Passage')

    @Slot(str,str)
    def next(self, track, entry):
        c = self.c
        if not self._ready():
            c.notice.emit('Дождитесь загрузки или включите обычную очередь.')
            return
        index = next((i for i,r in enumerate(c.queue)
                      if r.token == entry and key(r)==track),None) if entry else next(
            (i for i in range(c.queue_index+1,len(c.queue)) if key(c.queue[i])==track),None)
        if entry and index is None:
            c.notice.emit('Очередь уже изменилась.')
            return
        start = c.queue_index+1
        tail = c.queue[start:]
        if index is not None and index >= start:
            if index == start:
                return
            first = tail.pop(index-start)
        else:
            row = c.queue[index] if index is not None else self.j.song(track)
            if not row.get('available') or track==c.state['currentId']:
                return
            first = row.copy()
            for field in ('routeStop','character','transition','bridge','connection'):
                first.pop(field,None)
        self._replace(start,[first,*tail],c._state['source'],manual=True)

    def snapshot_tail(self, start):
        c = self.c
        return (start, c.queue[start:], c.queue_page_key, c._state['source'], c.base_order.copy(),
                c.queue_history[:], c.history_entries[:], c.history_cursor, c._on_journey())

    def remember_tail(self, old):
        self.backup = (self._order(), old)
        self.changed.emit()

    def _replace(self,start,rows,title,manual=False):
        c = self.c
        active = c._on_journey()
        old = self.snapshot_tail(start)
        self.cancel()
        self.backup = None
        c.cancel_pending()
        c.cut_history()
        if active and manual:
            # Explicit jumps are allowed. Never retain a score for a different edge.
            original = {id(r):k for k,r in enumerate(c.queue)}
            for i,r in enumerate(rows,start):
                old_index = original.get(id(r))
                previous = rows[i-start-1] if i>start else c.queue[start-1]
                if old_index is None or getattr(previous,'token',None) != c.queue[old_index-1].token:
                    r = rows[i-start] = copy(r)
                    for name in ('transition','bridge','connection','character'):
                        r.pop(name,None)
                    r['manualStep'] = True
        c.queue[start:] = rows
        if not manual:
            c.queue_page_key = 'atlas'
            if not active and start>1:
                # The fixed prefix was chosen by the listener, not by the planner.
                c.queue[1]['manualStep'] = True
        self._publish(title,active or not manual)
        self.remember_tail(old)

    @Slot()
    def undo(self):
        if not self.backup or self.backup[0]!=self._order() or not self._ready():
            return
        start,old,page,title,order,history,entries,cursor,active = self.backup[1]
        c = self.c
        if c.queue_index >= start:
            c.notice.emit('Эта часть уже звучит. История сохранена.')
            return
        self.backup = None
        self.cancel()
        c.queue[start:] = old
        c.queue_page_key = page
        if c.history_cursor == cursor:
            c.queue_history,c.history_entries = history,entries
        if not active:
            for r in c.queue:
                r.pop('routeStep',None)
                r.pop('routeLength',None)
                r.pop('manualStep',None)
        self._publish(title,active,order)

    @Slot()
    def forgetUndo(self):
        self.backup = None
        self.changed.emit()

    def _publish(self,title,active,order=None):
        c,j = self.c,self.j
        j.clear()
        if active:
            for i,r in enumerate(c.queue):
                r.update(routeStep=i+1,routeLength=len(c.queue))
            c.pages['atlas'].update(rows=c.queue[:],meta={'title':title},total=len(c.queue))
        c._state['source'] = title
        c.base_order = order or {key(r):i for i,r in enumerate(c.queue)}
        c.selected_row = c.queue[c.queue_index].copy()
        c.queueChanged.emit()
        c.changed.emit()
        if active:
            j.inspect_active()
        self.applied.emit()
