"""Session graph. Only observed features create sound edges. The layout never enters ranking."""
from collections import defaultdict, deque
from dataclasses import dataclass
from math import cos, sin, sqrt, floor

from .acoustics import SCHEMA
from .resonance import MAX_STEP, affinities, artists, identities, compare, recording, route_distance

VERSION = SCHEMA + '/neighbors-10.layout-2'
K = 10


def distance(a, b):
    if hasattr(a,'features'):
        from .openmusic.metric import compare as measured
        result = measured(a,b)
        return result[1] if result else None
    result = compare(a,b)
    if not result or len(result[2]) < 2:
        return None
    return route_distance(result[2])


@dataclass
class Graph:
    rows: dict
    sounds: dict
    liked: set
    links: dict
    positions: dict
    version: str = VERSION
    labels: dict = None
    regions: dict = None
    names: dict = None
    bridges: set = None

    def neighborhood(self, start, size=12):
        # Best-first expansion. No links between unrelated metadata-only tracks.
        if start not in self.rows:
            return []
        best = {start:0.}
        result = []
        while best and len(result) < size:
            key = min(best, key=lambda x:(best[x],x))
            cost = best.pop(key)
            result.append(key)
            for other,d in self.links[key].items():
                if other not in result:
                    best[other] = min(best.get(other, float('inf')), cost+d)
        return result

    def area(self,key):
        if self.regions and key in self.regions:
            members = self.regions[key]
            return sorted(members,key=lambda k:(k!=key,distance(self.sounds[key],self.sounds[k]),k))
        return self.neighborhood(key,20)

    def center(self,key):
        # The local medoid minimizes measured distance to the chosen neighborhood.
        area = self.neighborhood(key,8)
        choices = [k for k in area if k in self.sounds and self.rows[k]['available']]
        def cost(k):
            distances = [distance(self.sounds[k],self.sounds[other]) for other in choices]
            return sum(d if d is not None else 1 for d in distances),k
        return min(choices,key=cost) if choices else None

    def view(self):
        sizes = dict(self.labels or {})
        # Labels depend only on observed neighbours, never on screen distance.
        if self.regions is not None:
            sizes.update({k:len(members) for k,members in self.regions.items()})
            assigned = {k for members in self.regions.values() for k in members}
            sizes.update({k:1 for k in self.sounds if k not in assigned})
        remaining = set(self.sounds) if self.regions is None else set()
        for key in sorted(remaining, key=lambda k: (-len(self.links[k]), k)):
            if key not in remaining:
                continue
            group = {key} | (remaining & self.links[key].keys())
            sizes[key] = len(group)
            remaining.difference_update(group)

        def group_title(row):
            people = row.get('artists') or []
            return (people[0].get('title') if people else '') or (row.get('artist') or '').split(', ')[0] or row.get('albumTitle') or ''
        def tint(k):
            if self.regions is None or k not in self.sounds:
                return ''
            from colorsys import hls_to_rgb
            hue = self.sounds[k].print_hue
            return '#' + bytes(int(v*255) for v in hls_to_rgb(hue,.45,.52)).hex()

        return [dict(tint=tint(k),id=k,title=r['title'],artist=r.get('artist',''),cover=r.get('cover',''),
                     x=self.positions[k][0],y=self.positions[k][1], measured=k in self.sounds,
                     available=r['available'], verified=not r.get('unverified'), liked=k in self.liked, duration=r['duration'],
                     groupSize=sizes.get(k,0),bridge=bool(self.bridges and k in self.bridges),
                     groupTitle=((self.names or {}).get(k,r['title']) if k in self.sounds else group_title(r)) if sizes.get(k,0)>1 else '')
                for k,r in self.rows.items()]


def _projection(sounds):
    """Two FastMap axes using measured distances, then collision relief in _place."""
    coordinates = {k:[0.,0.] for k in sounds}
    if not sounds:
        return coordinates
    for axis in (0,1):
        def distances(anchor):
            result = {}
            for k,v in sounds.items():
                d = distance(sounds[anchor],v)
                if d is not None:
                    dx = coordinates[k][0]-coordinates[anchor][0] if axis else 0
                    result[k] = sqrt(max(0,d*d-dx*dx))
            return result
        a = next(iter(sounds))
        d0 = distances(a)
        if not d0:
            continue
        left = distances(max(d0,key=d0.get))
        b = max(left,key=left.get)
        right = distances(b)
        span = left[b]
        if span > 1e-8:
            for k in left.keys() & right.keys():
                coordinates[k][axis] = (left[k]**2-right[k]**2)/(2*span**2)
    return coordinates


def _place(rows, sounds, links, previous, cancel, projected=None):
    positions, cells = {}, {}
    def place(k,x,y):
        positions[k] = (x,y)
        cells[floor(x),floor(y)] = (x,y)

    def vacant(x,y):
        for a in range(floor(x)-1,floor(x)+2):
            for b in range(floor(y)-1,floor(y)+2):
                v = cells.get((a,b))
                if v and (x-v[0])**2+(y-v[1])**2 < 1:
                    return False
        return (floor(x),floor(y)) not in cells

    if previous:
        for k in rows.keys() & previous.positions.keys():
            if sounds.get(k) == previous.sounds.get(k):
                place(k,*previous.positions[k])

    # The audio projection is continuous. Catalogue groups have no meaningful
    # distance between them and occupy their own part of the map.
    scale = max(4.5,sqrt(len(sounds))*1.65)
    if projected is None:
        projected = _projection(sounds) if sounds.keys()-positions.keys() else {}
    groups = defaultdict(list)
    for k,row in rows.items():
        if k not in sounds:
            people = row.get('artists') or []
            owner = people[0].get('id') if people else None
            name = (row.get('artist') or '').split(', ')[0].strip().casefold()
            group = ('id',owner) if owner else ('name',name) if name else ('album',row.get('albumId') or k)
            groups[group].append(k)
    total = len(rows)-len(sounds)
    offset = scale+sqrt(total)*1.92+3 if sounds else 0
    anchors, labels = {}, {}
    # Golden-angle packing only separates catalogue groups. Preserve the
    # centroid of a group across page arrivals and use its actual members.
    area = 0
    for i,keys in enumerate(sorted(groups.values(),key=lambda g:(-len(g),g[0]))):
        saved = [positions[k] for k in keys if k in positions]
        if saved:
            x,y = (sum(pair[a] for pair in saved)/len(saved) for a in (0,1))
        else:
            angle = i*2.4
            radius = sqrt(area)*(1.26+.2*cos(angle*3)+.1*sin(angle*5))
            x,y = offset+1.27*radius*cos(angle),.84*radius*sin(angle)
        area += len(keys)
        labels[keys[0]] = len(keys)
        for j,k in enumerate(keys):
            r = .69*sqrt(j)
            anchors[k] = (x+r*cos(j*2.4+i),y+r*sin(j*2.4+i))

    cursors = defaultdict(int)
    for k in rows:
        if cancel.is_set():
            return {},{}
        if k in positions:
            continue
        if k in sounds:
            px,py = projected[k]
            x,y = px*scale*1.52,py*scale
            if previous:
                near = [i for i in links[k] if i in previous.positions and i in positions][:3]
                if near:
                    x,y = (sum(positions[i][axis] for i in near)/len(near) for axis in (0,1))
        else:
            x,y = anchors[k]
        i = cursors[x,y]
        while True:
            r = .68*sqrt(i)
            a,b = x+r*cos(i*2.4),y+r*sin(i*2.4)
            i += 1
            if vacant(a,b):
                cursors[x,y] = i
                place(k,a,b)
                break
    return positions,labels


def build(rows, profiles, liked, previous, cancel, layout=None):
    pool = {r['id'].split(':')[0]:r for r in rows if r.get('kind')=='track'}
    pool = dict(sorted(pool.items()))
    sounds = {k:profiles[k] for k in pool if k in profiles}
    version = VERSION
    local = sounds and hasattr(next(iter(sounds.values())),'features')
    if local:
        from .openmusic import geography
        version = geography.VERSION + ("/cached" if layout else "")
    if previous and previous.version!=version:
        previous = None
    projected = regions = names = bridges = None
    links = {k:{} for k in pool}
    def edge(a,b,d):
        links[a][b] = links[b][a] = d
    # Cache the full acoustic neighborhood when only metadata pages changed.
    same = previous and sounds==previous.sounds
    if same:
        regions,names,bridges = previous.regions,previous.names,previous.bridges
        projected = {}
        for k in sounds:
            links[k] = previous.links[k].copy()
    elif local:
        try:
            edges,projected,regions,names,bridges = geography.build(sounds,K,MAX_STEP,cancel,layout)
        except InterruptedError:
            return
        links.update(edges)
    # Sparse proposals for larger sets. Always verify an edge with the complete metric.
    proposals = defaultdict(set)
    if not same and not local and len(sounds)>180:
        for block,offset in (('energy',0),('timbre',0),('timbre',76),('density',0),('timbre',12)):
            ordered = sorted((k for k,s in sounds.items() if s.blocks[block]),key=lambda k:sounds[k].blocks[block][offset])
            for i,k in enumerate(ordered):
                proposals[k].update(ordered[max(0,i-7):i+8])
    for key,a in (() if same or local else sounds.items()):
        if cancel.is_set():
            return
        for other in proposals.get(key,sounds):
            if other <= key:
                continue
            b = sounds[other]
            if a.digest == b.digest or a.group == b.group:
                continue
            d = distance(a,b)
            if d is not None and d <= MAX_STEP:
                edge(key,other,d)
    groups = defaultdict(list)
    for k,row in pool.items():
        if k in sounds:
            continue
        if row.get('albumId'):
            groups['album',row['albumId']].append(k)
        ids = identities(row)
        for name in ids or artists(row):
            groups['artist-id' if ids else 'artist',name].append(k)
    for (kind,_),keys in groups.items():
        for i,k in enumerate(keys):
            for other in keys[i+1:i+4]:
                edge(k,other,min(links[k].get(other,1.),.08 if kind=='album' else .13))
    for key,edges in links.items():
        links[key] = dict(sorted(edges.items(),key=lambda x:(x[1],x[0]))[:K])
    positions,labels = _place(pool,sounds,links,previous,cancel,projected)
    if not cancel.is_set():
        return Graph(pool,sounds,set(liked),links,positions,version,labels,regions,names,bridges)


class Unreachable(ValueError):
    pass


def plan(graph, points, seconds, smooth, outside, prefs, cancel, blocked=(), drift=False):
    """Bounded beam over verified edges. Duration is a soft target, stops and bans are hard."""
    rows, sounds = graph.rows, graph.sounds
    if not points or len(set(points))!=len(points) or len(points)>8 or any(k not in sounds for k in points):
        raise Unreachable('Для пути нужны разные точки с данными о звуке. Выберите область или слушайте рядом.')
    bias,_ = affinities(prefs['events'],prefs['ratings'],graph.liked if prefs.get('learning') else set(),rows)
    def tags(k):
        a = sounds[k]
        return {('recording',recording(rows[k])),('audio',a.digest),('group',a.group)}
    banned = set(blocked) - {points[0]}
    avoid = set().union(*(tags(k) for k in banned if k in sounds))
    allowed = {k for k in sounds if rows[k]['available'] and rows[k]['duration']>0 and
               prefs['ratings'].get(k,{}).get('value')!=-2 and k not in banned and not tags(k)&avoid}
    if not allowed.issuperset(points):
        raise Unreachable('Точка недоступна, скрыта или уже прозвучала. Выберите другую.')
    seconds = min(21600,max(1,seconds))
    smooth = max(0.,min(1.,smooth))
    threshold = MAX_STEP-.21*smooth
    people = {k:artists(rows[k]) for k in allowed}
    duration = {k:rows[k]['duration'] for k in allowed}
    alltags = {k:tags(k) for k in allowed}
    stops = set(points)
    locked = set()
    for k in points:
        if alltags[k] & locked:
            raise Unreachable('Точки содержат повтор записи. Выберите другую версию маршрута.')
        locked.update(alltags[k])
    route = [points[0]]
    used = alltags[points[0]].copy()
    elapsed = duration[points[0]]
    remaining = outside
    for leg,goal in enumerate([None] if drift else points[1:]):
        if cancel.is_set():
            return []
        start = route[-1]
        budget = (seconds-elapsed)/max(1,len(points)-1-leg)
        span = max(1,budget, duration[goal] if goal else 1)
        target = {k:distance(sounds[k],sounds[goal]) for k in allowed} if goal else {}
        hops = {}
        if goal and graph.regions is not None:
            # Open edges are reciprocal. Prune unreachable continuations before beam search.
            hops[goal] = 0
            todo = deque([goal])
            while todo:
                node = todo.popleft()
                for other,d in graph.links[node].items():
                    if (d<=threshold and other in allowed and other not in hops
                            and (other==start or other not in stops and not alltags[other]&used)):
                        hops[other] = hops[node]+1
                        todo.append(other)
            if start not in hops:
                raise Unreachable('Нет связного пути при этой плавности. Выберите другую область или уменьшите плавность.')
        origin = target.get(start) or 0
        beam = [(0.,[start],0.,remaining,used)]
        best = None
        for depth in range(min(160, len(allowed)-len(route)+1)):
            if cancel.is_set():
                return []
            options = []
            for cost,path,t,left,seen in beam:
                current = path[-1]
                for k,d in graph.links[current].items():
                    if k not in allowed or d>threshold or alltags[k] & seen:
                        continue
                    if k!=goal and (k in stops or alltags[k]&locked):
                        continue
                    if hops and k not in hops:
                        continue
                    rest = left-int(k not in graph.liked and k not in stops)
                    if rest<0:
                        continue
                    dt = t+duration[k]
                    if k!=goal and t>span*1.35:
                        continue
                    before,after = target.get(current),target.get(k)
                    regress = max(0.,after-before) if after is not None and before is not None else 0.
                    progress = abs(after-origin*max(0.,1-dt/span)) if after is not None else 0.
                    repeat = sum(bool(people[k]&people[i]) for i in path[-3:])
                    score = (cost + (.35+.75*smooth)*d + 2*smooth*d*d + .42*progress +
                             .65*regress + .075*repeat + .15*bool(people[k]&people[current])-bias[k])
                    if hops:
                        # Keep a finish within reach while allowing detours to fill the listening time.
                        expected = sounds[start].energy+(sounds[goal].energy-sounds[start].energy)*min(1,dt/span)
                        score += .28*smooth*abs(sounds[k].energy-expected)
                        score += .24*(hops[k]-hops[current])*min(1,dt/span+.25)
                    candidate = path+[k]
                    average = score/(len(candidate)-1)
                    if k == goal or drift:
                        objective = average + 1.65*abs(dt-budget)/max(span,seconds*.1)
                        if best is None or (objective,candidate)<best[:2]:
                            best = objective,candidate,dt,rest
                    if k != goal:
                        options.append((score,candidate,dt,rest,seen|alltags[k]))
            if not options:
                break
            # Keep competing continuations with distinct endpoints.
            beam, counts = [], defaultdict(int)
            for step in sorted(options,key=lambda o:(o[0],o[1])):
                k = step[1][-1]
                if counts[k]<2:
                    counts[k]+=1
                    beam.append(step)
                if len(beam)==16:
                    break
        if not best:
            raise Unreachable('Не хватает близких переходов. Снизьте плавность, смените точку или слушайте рядом.')
        _,segment,dt,remaining = best
        route.extend(segment[1:])
        elapsed += dt
        for k in segment:
            used.update(alltags[k])
    if len(route)<2:
        raise Unreachable('Выберите финиш на карте.')
    return route


def preview(graph, keys):
    result = []
    for i,k in enumerate(keys):
        s = graph.sounds.get(k)
        result.append(dict(graph.rows[k],routeStep=i+1,routeLength=len(keys),level=s.energy if s else None,
                           transition=graph.links[keys[i-1]].get(k) if i and s else None))
    return result
