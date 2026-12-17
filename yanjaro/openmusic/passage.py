"""Bounded sequencing over directed audio transitions, independent of the map projection."""
from dataclasses import dataclass
import heapq
import math
from time import sleep

from . import metric
from ..atlas import Unreachable
from ..resonance import affinities, artists, recording


def cutoff(smooth):
    return .57-.145*min(1.,max(0.,smooth))


@dataclass
class Plan:
    keys: list
    seconds: float
    target: float

    @property
    def fits(self):
        return abs(self.seconds-self.target)<=max(60,self.target*.1)

    @property
    def note(self):
        if self.fits:
            return ''
        return (f'В заданное время путь не найден. Вариант на {round(self.seconds/60)} мин '
                f'вместо {round(self.target/60)}. Измените время или точки.')


class Planner:
    def __init__(self,graph,roads):
        self.graph,self.roads = graph,roads
        self.titles = {k:recording(graph.rows[k]) for k in graph.sounds}
        self.artists = {k:artists(graph.rows[k]) for k in graph.sounds}
        self.tags = {k:frozenset(enumerate((self.titles[k],p.digest,p.group))) for k,p in graph.sounds.items()}
        self.keys = sorted(graph.sounds)
        self.index = {k:i for i,k in enumerate(self.keys)}
        self.sounds = [graph.sounds[k] for k in self.keys]
        self.packed = metric.prepare(self.sounds) if self.sounds else None
        self.times = {k:graph.rows[k]['duration'] for k in graph.sounds}
        self.hubs = {k:.012*math.log1p(roads.popularity[k]/30) for k in graph.sounds}

    def distances(self,key,cancel):
        row = metric.matrix(self.sounds,queries=[self.index[key]],prepared=self.packed,cancel=cancel)[0]
        return dict(zip(self.keys,row.tolist()))

    def tree(self,goal,allowed,limit,cancel,method):
        """One reverse tree. An A→B edge is traversed from B, never presumed reversible."""
        best,successor = {goal:0.},{}
        queue = [(0.,goal)]
        visits = 0
        while queue:
            visits += 1
            if visits%128==0:
                sleep(0)  # Let Python slots on the GUI thread run during the search.
            if cancel.is_set():
                raise InterruptedError()
            value,b = heapq.heappop(queue)
            if value!=best[b]:
                continue
            for a,d in self.roads.incoming[b].items():
                if d>limit or a not in allowed:
                    continue
                if method=='minimax':
                    score = max(value,d)
                elif method=='shortest':
                    score = value+d
                else:
                    score = value+self.times[b]*(1+d*.18)
                if score<best.get(a,math.inf):
                    best[a],successor[a] = score,b
                    heapq.heappush(queue,(score,a))
        return successor

    def plan(self,points,seconds,prefs,cancel,*,smooth=.65,blocked=(),drift=False,
             linger=False,keep_next=False,method='beam',elapsed=0,curve=None):
        if cancel.is_set():
            raise InterruptedError()
        if (not 0<seconds<=21600 or len(points)<(1 if drift else 2) or len(points)>9 or
                len(set(points))!=len(points)):
            raise Unreachable('Выберите разные точки и время до шести часов.')
        if any(k not in self.roads.times for k in points):
            raise Unreachable('Не удалось проверить начало или конец записи. Смените точку или слушайте рядом.')
        banned = set(blocked)-{points[0]}
        avoid = set().union(*(self.tags[k] for k in banned if k in self.tags))
        ratings = prefs.get('ratings',{}) if prefs.get('learning') else {}
        allowed = {k for k in self.roads.times if self.graph.rows[k]['available'] and self.times[k]>0
                   and (curve is None or k in curve.values)
                   and not self.tags[k]&avoid and (ratings.get(k,{}).get('value')!=-2 or k==points[0] and elapsed>0)}
        if not allowed.issuperset(points):
            raise Unreachable('Точка скрыта, недоступна или уже прозвучала. Выберите другую.')
        locked = set()
        for k in points:
            if self.tags[k]&locked:
                raise Unreachable('Выбраны версии одной записи. Замените одну из точек.')
            locked.update(self.tags[k])
        bias = {}
        if prefs.get('learning'):
            bias,_ = affinities(prefs['events'],ratings,set(prefs.get('favorites',())),self.graph.rows)
        route = points[:1]
        total = max(0.,self.times[route[0]]-elapsed)
        limit = cutoff(smooth)
        # When editing, reserve the immediate successor exactly, including its duration.
        if keep_next:
            if len(points)<2 or self.roads.links[route[0]].get(points[1],math.inf)>limit:
                raise Unreachable('Следующая песня не подходит при этой плавности. Ослабьте ограничение или смените её явно.')
            route.append(points[1])
            total += self.times[points[1]]
        used = set().union(*(self.tags[k] for k in route))
        goals = [None] if drift else points[len(route):]
        for i,goal in enumerate(goals):
            start = route[-1]
            pool = {k for k in allowed if not self.tags[k]&locked and not self.tags[k]&used}
            pool.add(start)
            if goal:
                pool.add(goal)
            budget = (seconds-total)/(len(goals)-i)
            segment = self.leg(start,goal,pool,budget,limit,bias,cancel,method,linger,
                               set().union(*(self.artists[k] for k in route[-2:])),curve,total)
            for k in segment:
                used.update(self.tags[k])
                total += self.times[k]
                route.append(k)
        if len(route)<2:
            raise Unreachable('Рядом нет доступных переходов. Выберите другую стартовую песню.')
        return Plan(route,total,seconds)

    def leg(self,start,goal,pool,budget,limit,bias,cancel,method,linger,recent,curve=None,offset=0):
        links,times,tags,people = self.roads.links,self.times,self.tags,self.artists
        if goal:
            tree = self.tree(goal,pool,limit,cancel,method)
            if start not in tree:
                raise Unreachable('Нет подходящего пути к следующей точке. Смените её или снизьте плавность.')
        else:
            tree = {}
        # A low-time continuation guarantees a complete fallback, even for a very short request.
        def finish(a,seen):
            tail = []
            while a!=goal:
                a = tree.get(a)
                if a is None or tags[a]&seen:
                    return None
                tail.append(a)
                seen = seen|tags[a]
            return tuple(tail)

        direct = finish(start,tags[start]) if goal else None
        if method in ('minimax','shortest'):
            if not direct:
                raise Unreachable('Путь требует повтора записи.')
            return direct
        scale = max(60.,budget)
        target = self.distances(goal or start,cancel)
        origin = target[start]
        stay = self.distances(start,cancel) if linger and goal else target
        best = None
        # Score only completed chains. A low cost for a prefix cannot substitute for arrival.
        def submit(path,dt):
            nonlocal best
            timing = abs(dt-budget)/scale
            if best and timing*2>best[0]+.25:
                return
            steps = [links[a][b] for a,b in zip((start,)+path,path)]
            repeats = 0
            elapsed = loss = 0.
            prev = start
            for k in path:
                elapsed += times[k]
                repeats += bool(people[k]&people[prev])
                loss += penalty(prev,k,elapsed)
                prev = k
            objective = 2*timing+(sum(steps)+loss+.16*repeats)/len(steps)+.65*max(steps)
            if best is None or (objective,path)<best:
                best = (objective,path)

        def penalty(a,b,dt):
            t = min(1.,dt/scale)
            cost = self.hubs[b]-bias.get(b,0.)
            if curve is not None:
                cost += curve.cost(b,offset+dt-times[b]/2)
            if linger:
                cost += .53*stay[b]*(max(0.,1-t*2) if goal else 1.)
                t = max(0.,(t-.38)/.62)
            if goal:
                cost += .40*abs(target[b]-origin*(1-.46*t))+.55*max(0.,target[b]-target[a])
            elif not linger:
                cost += .38*abs(target[b]-.53*t)
            return cost

        if direct:
            submit(direct,sum(times[k] for k in direct))
        # Estimate time to go along the reverse tree. Read-only and shared by all beam states.
        remaining = {goal:0.}
        def suffix(a):
            if a not in remaining:
                path = []
                while a not in remaining:
                    path.append(a)
                    a = tree[a]
                for b in reversed(path):
                    remaining[b] = remaining[a]+times[a]
                    a = b
            return remaining[a]

        width = 1 if method=='greedy' else 10
        beam = [(0.,(),0.,tags[start],recent)]
        for depth in range(min(420,len(pool)-1)):
            if depth%2:
                sleep(0)
            if cancel.is_set():
                raise InterruptedError()
            options = []
            for cost,path,t,seen,last in beam:
                a = path[-1] if path else start
                for b,d in links[a].items():
                    if d>limit:
                        break
                    if b not in pool or tags[b]&seen or (goal and b!=goal and b not in tree):
                        continue
                    dt = t+times[b]
                    if b==goal:
                        submit(path+(b,),dt)
                    elif not goal and dt>=budget and (best is None or dt-budget<max(60,scale*.025)):
                        submit(path+(b,),dt)
                    if b==goal or dt>=budget:
                        continue
                    over = max(0.,dt+(suffix(b) if goal else 0)-budget)/scale
                    val = cost+d+.9*d*d+penalty(a,b,dt)+.18*bool(people[b]&last)
                    options.append((val+over*(len(path)+1)*1.8,b,val,path,dt,seen))
            beam = []
            ends = set()
            for _,b,val,path,dt,seen in sorted(options,key=lambda o:o[:4]):
                if b in ends:
                    continue
                ends.add(b)
                path = path+(b,)
                used = seen|tags[b]
                if goal and dt+suffix(b)>=budget*.82:
                    tail = finish(b,used)
                    if tail:
                        submit(path+tail,dt+suffix(b))
                if not goal and (not best or dt>=budget*.85):
                    submit(path,dt)
                beam.append((val,path,dt,used,people[b]|people[path[-2] if len(path)>1 else start]))
                if len(beam)==width:
                    break
            if not beam:
                break
        if not best:
            raise Unreachable('Путь требует повтора или не хватает переходов. Смените точки или слушайте рядом.')
        return best[1]


    def preview(self,keys,points):
        from ..atlas import preview
        rows = preview(self.graph,keys)
        for i,(a,b) in enumerate(zip(keys,keys[1:]),1):
            if b not in self.roads.links.get(a,{}):
                raise Unreachable('Переход больше не подтверждается. Перестройте путь.')
            rows[i]['transition'] = self.roads.links[a][b]
            rows[i]['connection'] = self.roads.describe(a,b)
        for row, key in zip(rows,keys):
            row['routeStop'] = key in points[1:-1]
        # One balanced bridge per leg, on this route only. Never use global centrality.
        for start,end in zip(points,points[1:]):
            lo,hi = keys.index(start),keys.index(end)
            if hi-lo<2:
                continue
            def span(i):
                p = self.graph.sounds[keys[i]]
                return max((metric.compare(self.graph.sounds[k],p) or (None,1.))[1] for k in (start,end))
            mid = min(range(lo+1,hi),key=lambda i:span(i)+.5*max(
                rows[i]['transition'],rows[i+1]['transition']))
            rows[mid]['bridge'] = True
            rows[mid]['connection'] = ('Мост между «'+rows[lo]['title']+'» и «'+rows[hi]['title']+
                                       '». Вход. '+rows[mid]['connection']+' Выход. '+rows[mid+1]['connection'])
        return rows
