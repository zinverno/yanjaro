"""Display hierarchy for measured collections. No change to graph edges or distances."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math

import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform

from . import geography, metric, store
from .. import atlas
from ..storage import read_json, write_json

VERSION = 'world-3'
# Fixed display ranges. A missing measurement sets neither bit in the pair.
BANDS = (('db',-17,-12),('bpm',95,125),('onsets',3.4,4.1),
         ('centroid',1330,1820),('dynamics',10.5,16),('bass',.135,.22))
NAMES = (('Тише','Громче'),('Медленный пульс','Быстрый пульс'),('Редкие атаки','Частые атаки'),
         ('Мягкий верх','Яркий верх'),('Ровный уровень','Перепады'),('Мало баса','Глубокий бас'))
COLORS = (('#7772bf','#df7050'),('#318c99','#cf6834'),('#638bbd','#cd5873'),
          ('#317f86','#e5a436'),('#a95f89','#5a9e71'),('#c28951','#7067bd'))


def flags(q):
    bits = 0
    for i,(name,lo,hi) in enumerate(BANDS):
        v = q.get(name)
        if v is None or (name=='bpm' and (not v or q.get('beat',0)<.12)):
            continue
        if v<=lo or v>=hi:
            bits |= 1 << (i*2+int(v>=hi))
    if q.get('mode') in ('minor','major') and q.get('key_score',0)>=.32 and q.get('agreement',0)>=.55 and q.get('segments',0)>=2:
        bits |= 1 << (12+int(q['mode']=='major'))
    return bits


def territories(g,cancel):
    """Merge supported cores by average acoustic distance. Never infer links from proximity.

    Each residual track needs its own admissible match to an exemplar. Membership
    in a broad search area does not imply a reciprocal edge or a path.
    """
    if not g.regions or len(g.sounds)<24:
        return [],[]
    keys = list(g.sounds)
    ix = {k:i for i,k in enumerate(keys)}
    # Bound the anchor matrix even for a very large number of tiny cores.
    roots = sorted(g.regions,key=lambda k:(-len(g.regions[k]),k))[:192]
    columns = [ix[k] for k in roots]
    audio = list(g.sounds.values())
    d = metric.matrix(audio,queries=columns,cancel=cancel)
    condensed = squareform(d[:,columns],checks=False)
    classes = (fcluster(linkage(np.where(np.isfinite(condensed),condensed,1.),method='average'),
                        .49,criterion='distance') if len(roots)>1 else [1])
    owner = {k:i for i,root in enumerate(roots) for k in g.regions[root]}
    closest = d.argmin(axis=0)
    zones = defaultdict(list)
    for k,i in ix.items():
        anchor = owner.get(k,int(closest[i]))
        if d[anchor,i]<=atlas.MAX_STEP:
            zones[int(classes[anchor])].append(k)
    axes = [0,2,3,4,5]
    q = np.array([[p.quality[BANDS[i][0]] for i in axes] for p in audio])
    relative = (q-np.median(q,axis=0))/np.maximum(.001,q.std(axis=0))
    def describe(members):
        z = np.median(relative[[ix[k] for k in members]],axis=0)
        return [(axes[i],int(z[i]>0)) for i in np.argsort(-abs(z)) if abs(z[i])>.18]

    labels = set()
    areas = []
    assigned = {}
    for number,group in sorted(zones.items(),key=lambda item:-len(item[1])):
        members = [k for k in group if g.rows[k]['available']]
        if not members:
            continue
        members.sort(key=lambda k:(-len(g.links[k]),d[owner.get(k,closest[ix[k]]),ix[k]],k))
        traits = describe(members)
        lead = next((pair for pair in traits if pair not in labels),traits[0] if traits else None)
        if lead:
            labels.add(lead)
            title = NAMES[lead[0]][lead[1]]
            color = COLORS[lead[0]][lead[1]]
        else:
            title,color = 'Смешанное звучание','#718b94'
        description = [NAMES[a][b] for a,b in traits if (a,b)!=lead]
        centers = [k for k in roots if k in members]
        reps = (centers+members)[:1]
        for k in centers+members:
            if len(reps)>=4:
                break
            if k not in reps and all(g.rows[r].get('artist')!=g.rows[k].get('artist') for r in reps):
                reps.append(k)
        members = reps + [k for k in members if k not in reps]
        x,y = np.median([g.positions[k] for k in members],axis=0)
        # Use the actual nearest representative to the median as the display anchor.
        anchor = min(centers or members,key=lambda k:math.dist((x,y),g.positions[k]))
        x,y = g.positions[anchor]
        levels = np.median(q[[ix[k] for k in members]],axis=0)
        facts = f'{levels[0]:.1f} дБ  ·  {levels[1]:.1f} атак/с  ·  {levels[2]:.0f} Гц'.replace('.',',')
        item = dict(id=anchor,title=title,sub=' · '.join(description[:2]),facts=facts,
                    color=color,members=members,reps=reps,x=x,y=y)
        assigned.update(dict.fromkeys(members,item))
        areas.append(item)

    groups = []
    # Only direct graph edges between members of two real cores are shown.
    belongs = {k:root for root,group in g.regions.items() for k in group}
    for root,core in g.regions.items():
        region = assigned.get(root)
        members = [k for k in core if g.rows[k]['available']]
        if not members:
            continue
        neighbors = Counter(belongs[j] for k in members for j in g.links[k]
                            if j in belongs and belongs[j]!=root)
        x,y = g.positions[root]
        traits = describe(members)
        desc = [NAMES[a][b] for a,b in traits]
        members.sort(key=lambda k:(k!=root,-len(g.links[k]),k))
        groups.append(dict(id=root,title=g.names[root],sub=' · '.join(desc[:2]) or 'Смешанный профиль',
                           parent=region['id'] if region else '',x=x,y=y,
                           color=region['color'] if region else '#718b94',members=members,
                           reps=members[:4],
                           links=[k for k,_ in neighbors.most_common(3)]))
    return areas,groups


def fingerprint(profiles,layout):
    h = sha256(repr((VERSION,atlas.VERSION,geography.VERSION,store.VERSION,atlas.K,atlas.MAX_STEP)).encode())
    for k in sorted(profiles):
        p = profiles[k]
        h.update(repr((k,p.digest,p.group,p.model,p.quality,layout.get(k) if layout else None)).encode())
        for name,v in sorted(p.features.items()):
            h.update(name.encode())
            if v is not None:
                h.update(v.tobytes())
        if p.embedding is not None:
            h.update(p.embedding.tobytes())
    return h.hexdigest()


def build(rows,sounds,liked,previous,cancel,layout,path):
    """Only for the complete, verified local snapshot. No pickle, music or names."""
    pool = dict(sorted({r['id']:r for r in rows if r.get('kind')=='track'}.items()))
    cache = path and previous is None and pool.keys()==sounds.keys() and all(r['available'] for r in pool.values())
    if cache:
        key = fingerprint(sounds,layout)
        try:
            if not path.is_symlink() and path.stat().st_size<=32*1024**2:
                data = read_json(path)
                payload = data['payload']
                if sha256((key+payload).encode()).hexdigest()==data['check']:
                    d = json.loads(payload)
                    ordered = {k:sounds[k] for k in pool}
                    if d['links'].keys()==d['positions'].keys()==pool.keys() and all(
                            len(edges)<=atlas.K and all(j in pool and i!=j and 0<=v<=atlas.MAX_STEP
                                and i in d['links'][j] for j,v in edges.items()) for i,edges in d['links'].items()):
                        g = atlas.Graph(pool,ordered,set(liked),d['links'],{k:tuple(v) for k,v in d['positions'].items()},
                                        d['version'],{},d['regions'],d['names'],set(d['bridges']))
                        return g,d['scene']
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            pass
    g = atlas.build(rows,sounds,liked,previous,cancel,layout=layout)
    if not g or cancel.is_set():
        raise InterruptedError()
    areas,groups = territories(g,cancel)
    scene = dict(areas=areas,groups=groups)
    if g.positions:
        from .sleeves import terrain
        scene['field'] = terrain(g.positions,areas)
    if cache and not cancel.is_set():
        payload = json.dumps(dict(links=g.links,positions=g.positions,version=g.version,regions=g.regions,
                                  names=g.names,bridges=sorted(g.bridges),scene=scene),separators=(',',':'))
        try:
            write_json(path,dict(check=sha256((key+payload).encode()).hexdigest(),payload=payload))
        except OSError:
            pass  # A read-only directory should only cost a cache miss.
    return g,scene


# Each phrase describes one actual band. The denominator includes abstentions.
TRAITS = (
    ('Тихие записи','невысокая громкость'), ('Громкие записи','высокая громкость'),
    ('Медленный пульс','медленный пульс'), ('Быстрый пульс','быстрый пульс'),
    ('Разреженный ритм','реже вступают новые звуки'), ('Плотный ритм','часто вступают новые звуки'),
    ('Мягкие тембры','мало высоких частот'), ('Звонкое звучание','выделяются высокие частоты'),
    ('Ровная громкость','громкость меняется мало'), ('Контраст громкости','сильная разница между тихими и громкими частями'),
    ('Лёгкий бас','мало низких частот'), ('Выраженный бас','много низких частот'),
)


def listening_guide(g,scene,nodes,cancel):
    """Enrich cached membership in the map worker. Never change layout, distance or edges."""
    from .sleeves import mist
    scene['density'] = mist(g.positions,cancel)
    bits = {n['id']:n.get('bands',0) for n in nodes}
    def shares(keys):
        return [sum(bool(bits[k] & (1<<i)) for k in keys) for i in range(len(TRAITS))]
    base = shares(bits)
    used = set()
    for zone in scene.get('areas',[])+scene.get('groups',[]):
        if cancel.is_set():
            raise InterruptedError()
        members = zone['members']
        n = len(members)
        counts = shares(members)
        major = 'parent' not in zone
        axes = sorted(range(len(counts)), key=lambda i: (
            counts[i]/n-.8*base[i]/len(bits),counts[i]),reverse=True)
        traits = [i for i in axes if counts[i]>=.45*n and counts[i]/n>=base[i]/len(bits)+.06]
        lead = next((i for i in traits if not major or i not in used),None)
        if lead is not None:
            traits.remove(lead)
            traits.insert(0,lead)
            if major:
                used.add(lead)
        mixed = lead is None or counts[lead]<.60*n
        title = TRAITS[lead][0] if lead is not None else 'Разное звучание'
        if lead is not None and counts[lead]*2<n:
            title = ('Разная громкость','Разный темп','Разный ритм','Разные тембры',
                     'Разная динамика','Разный бас')[lead//2]
        if traits and len(traits)<2:
            # Show the counterexample count for mixed areas even if the second
            # trait is common elsewhere in this library.
            opposite = traits[0]^1
            if counts[opposite]>=n*.15:
                traits.append(opposite)
        zone.update(title=title,
                    sub='Звучание разнится' if mixed else 'Часто встречается',
                    facts='\n'.join(f'{counts[i]} из {n} · {TRAITS[i][1]}' for i in traits[:3]),
                    matching=counts[lead] if lead is not None else 0, trait=lead, mixed=mixed)
        # Compare up to 36 candidates with *all* members. Include different parts
        # of the set, not just its highest-degree vertices.
        audio = [g.sounds[k] for k in members]
        candidates = np.linspace(0,n-1,min(n,36),dtype=int)
        d = metric.matrix(audio,queries=candidates,cancel=cancel)
        means = np.where(np.isfinite(d),d,1.).mean(1)
        def score(j):
            i = candidates[j]
            k,p = members[i],audio[i]
            return (not g.links[k], p.caution, means[j]+.06*(1-p.quality.get('coverage',0))
                    +.04*(lead is not None and not bits[k] & (1<<lead)), k)
        ranked = [members[candidates[j]] for j in sorted(range(len(candidates)),key=score)]
        reps,artists,recordings = [],set(),set()
        for k in ranked:
            artist = g.rows[k].get('artist','').casefold()
            group = g.sounds[k].group
            if (artist and artist in artists) or group in recordings:
                continue
            reps.append(k)
            artists.add(artist)
            recordings.add(group)
            if len(reps)==4:
                break
        zone['reps'] = reps
        zone['members'] = reps+[k for k in members if k not in reps]

    from .area_names import label
    label(g,scene)


def rhythm_lookup(g):
    """Pack once off the UI thread. Query only the measured rhythm block."""
    keys = [k for k,p in g.sounds.items() if p.quality.get('beat',0)>=.12 and
            p.quality.get('bpm') and metric.valid(p,'rhythm') and g.rows[k]['available']]
    if not keys:
        return None
    vectors = np.stack([g.sounds[k].features['rhythm'] for k in keys])
    index = {k:i for i,k in enumerate(keys)}
    radius = metric.BLOCKS['rhythm'][1]*math.sqrt(store.SHAPES['rhythm'])*.5

    def nearby(k):
        if k not in index:
            return []
        distances = np.linalg.norm(vectors-vectors[index[k]],axis=1)
        ids = np.flatnonzero(distances<=radius)
        seed = g.sounds[k]
        return [keys[i] for i in ids[np.argsort(distances[ids],kind='stable')[:51]]
                if g.sounds[keys[i]].group!=seed.group and g.sounds[keys[i]].digest!=seed.digest][:48]
    return nearby
