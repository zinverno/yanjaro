"""Original-space neighbour graph, local cores and a replaceable display projection."""
import math
import numpy as np

from . import metric

VERSION = metric.VERSION+'/mutual10/core-1/projection-1'


def nearest(distances,k,cut,offset=0,profiles=None):
    result = []
    for i,row in enumerate(distances,offset):
        neighbors = {}
        # Include every tie at the boundary, then keep the original stable ordering.
        # If duplicate families exhaust the shortlist, extend it before returning.
        count = min(len(row),k+2)
        while True:
            candidates = np.flatnonzero(row <= np.partition(row,count-1)[count-1])
            if not profiles or count==len(row) or sum(
                    profiles[j].digest!=profiles[i].digest and profiles[j].group!=profiles[i].group
                    for j in candidates) >= k:
                break
            count = min(len(row),count*2)
        for j in candidates[np.argsort(row[candidates],kind='stable')]:
            if not row[j]<=cut or len(neighbors)==k:
                break
            if j==i or (profiles and (profiles[j].digest==profiles[i].digest or profiles[j].group==profiles[i].group)):
                continue
            neighbors[int(j)] = float(row[j])
        result.append(neighbors)
    return result


def reciprocal(links):
    return [{j:d for j,d in row.items() if i in links[j]} for i,row in enumerate(links)]


def pca(profiles):
    from scipy.sparse.linalg import svds
    n = len(profiles)
    if n<3:
        return np.array([[i*.45,0] for i in range(n)])
    parts = []
    for name,w,scale,_ in metric.weights():
        v = np.stack([p.features[name] for p in profiles])
        parts.append((v-v.mean(0))*(math.sqrt(w)/scale))
    if all(p.model and p.embedding is not None for p in profiles):
        e = np.stack([p.embedding for p in profiles])
        parts.append((e-e.mean(0))*math.sqrt(.45/.55))
    features = np.column_stack(parts)
    if not np.any(features):
        return np.zeros((n,2))
    u,s,_ = svds(features,k=2,random_state=46017)
    coords = (u*s)[:,::-1]
    for v in coords.T:
        if v[np.argmax(abs(v))]<0:
            v *= -1
    return coords


def diffuse(base,edges):
    from scipy.sparse import csr_matrix
    # Anchor to the initial projection to avoid collapsing disconnected islands.
    values,columns,offsets = [],[],[0]
    for i,row in enumerate(edges):
        for j,d in (row or {i:0}).items():
            values.append(math.exp(-6*d))
            columns.append(j)
        offsets.append(len(values))
    transition = csr_matrix((values,columns,offsets),shape=(len(edges),)*2)
    transition = transition.multiply(1/transition.sum(axis=1)).tocsr()
    xy = base
    for _ in range(10):
        xy = .12*base + .88*(transition@xy)
    return xy


def regions(keys,profiles,links):
    # Grow a core from triangle-supported edges. Leave isolated/border songs unlabelled.
    cores = [{j for j in row if len(row.keys() & links[j].keys())>=2} for row in links]
    groups = {}
    members = {}
    for i in sorted(range(len(keys)),key=lambda i:(-len(cores[i]),sum(links[i].values()),keys[i])):
        if i in members:
            continue
        take = cores[i]-members.keys()
        if len(take)<2:
            continue
        core = {i}|take
        fringe = set().union(*(cores[j] for j in core))-members.keys()-core
        group = core | {j for j in fringe if len(cores[j]&core)>=2}
        members.update(dict.fromkeys(group,i))
        groups[i] = sorted(group)
    values = np.array([[p.quality[k] for k in ('db','centroid','onsets','dynamics')] for p in profiles])
    centered = (values-np.median(values,axis=0))/np.maximum(.001,values.std(axis=0))
    labels = [('Тише','Громче'),('Темнее','Светлее'),('Редкие атаки','Частые атаки'),
              ('Ровнее','Перепады')]
    names = {}
    for i,group in groups.items():
        relative = np.median(centered[group],axis=0)
        axis = int(np.argmax(abs(relative)))
        if abs(relative[axis])>=.45:
            names[keys[i]] = labels[axis][int(relative[axis]>0)]
        else:
            names[keys[i]] = 'Смешанная'
    bridges = {keys[i] for i,row in enumerate(links) if
               len({members[j] for j in row if j in members})>=2 and len(row)>=3}
    return {keys[i]:[keys[j] for j in group] for i,group in groups.items()},names,bridges


def cached_layout(data,selection,keys):
    positions = data.get('positions')
    if (data.get('version')!=VERSION or not selection.get('cohort') or data.get('cohort')!=selection['cohort']
            or data.get('model')!=selection.get('selected') or not isinstance(positions,dict)
            or positions.keys()!=keys):
        return None
    if not all(isinstance(point,list) and len(point)==2 and
               all(type(v) in (float,int) and -.72<=v<=.72 for v in point) for point in positions.values()):
        return None
    return positions


def build(sounds,k,cut,cancel,layout=None):
    keys = list(sounds)
    profiles = list(sounds.values())
    links = []
    packed = metric.prepare(profiles)
    for start in range(0,len(keys),384):
        # Bound peak distance memory even for a large personal collection.
        ids = range(start,min(start+384,len(keys)))
        block = metric.matrix(profiles,cancel=cancel,queries=ids,prepared=packed)
        links.extend(nearest(block,k,cut,start,profiles))
    edges = reciprocal(links)
    if cancel.is_set():
        raise InterruptedError()
    groups,names,bridges = regions(keys,profiles,edges)
    if layout is None:
        coords = diffuse(pca(profiles),edges)
        coords = .71*np.tanh((coords-coords.mean(0))/np.maximum(.00001,coords.std(0))/2)
        layout = dict(zip(keys,coords.tolist()))
    return ({keys[i]:{keys[j]:d for j,d in row.items()} for i,row in enumerate(edges)},
            layout,groups,names,bridges)
