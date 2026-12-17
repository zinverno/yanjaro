"""One distance for ranking and routing. No catalogue fields or 2D coordinates."""
import math

import numpy as np
from scipy.spatial.distance import cdist

from .store import SHAPES

VERSION = 'block-1'
# Mass, half-distance in block RMS units, user-facing explanation.
BLOCKS = {
    'timbre': (.32, .26, 'тембр'),
    'rhythm': (.22, .21, 'ритм'),
    'energy': (.18, .28, 'динамика'),
    'harmony': (.12, .23, 'интервалы'),
    'structure': (.16, .28, 'развитие'),
}
DIRECTIONS = ('', 'timbre', 'rhythm', 'energy', 'harmony', 'structure')


def weights(direction='', omit=None):
    for name,(weight,scale,title) in BLOCKS.items():
        if name != omit:
            yield name, weight*(3 if direction==name else 1), scale*math.sqrt(SHAPES[name]), title


def valid(p, name):
    return p.features.get(name) is not None and not (name=='structure' and p.quality['segments']<2)


def compare(a,b,direction=''):
    total = mass = 0.
    parts = {}
    for name,w,scale,title in weights(direction):
        if valid(a,name) and valid(b,name):
            d = math.dist(a.features[name],b.features[name])
            parts[title] = d/(d+scale)
            total += w*parts[title]
            mass += w
    if len(parts)<2:
        return None
    d = total/mass
    if a.model and a.model==b.model and a.embedding is not None and b.embedding is not None:
        parts['модель'] = min(1.,max(0.,1-float(a.embedding@b.embedding)))
        d = .55*d+.45*parts['модель']
    return (-48,()),d,parts


def prepare(profiles, mode='B4', omit=None, direction=''):
    """Pack feature arrays once per graph, independent of the query block."""
    blocks = []
    m = e = None
    for name,w,scale,_ in weights(direction,omit):
        mask = np.array([valid(p,name) for p in profiles])
        values = np.stack([p.features[name] if ok else np.zeros(SHAPES[name]) for p,ok in zip(profiles,mask)])
        blocks.append((values,mask,w,scale))
    use = mode in ('B3','B4') and any(p.model for p in profiles)
    if use:
        e = np.stack([p.embedding if p.embedding is not None else np.zeros(1280,'f') for p in profiles])
        # Compare small integers instead of full model names for every pair.
        codes = {'':0}
        m = np.array([codes.setdefault(p.model,len(codes)) if p.embedding is not None and p.model else 0
                      for p in profiles])
    return blocks,m,e


def matrix(profiles, mode='B4', omit=None, direction='', cancel=None, queries=None, prepared=None):
    """Chunked exact search. NaN/missing blocks get no weight. inf means abstain."""
    n = len(profiles)
    ids = np.arange(n) if queries is None else np.asarray(queries,int)
    out = np.full((len(ids),n), np.inf, np.float32)
    if not n:
        return out
    blocks,m,e = prepared or prepare(profiles,mode,omit,direction)
    for start in range(0,len(ids),128):
        if cancel and cancel.is_set():
            raise InterruptedError()
        q = ids[start:start+128]
        total = np.zeros((len(q),n))
        mass = np.zeros_like(total)
        count = np.zeros_like(total,dtype='u1')
        if mode!='B3':
            for values,mask,w,scale in blocks:
                d = cdist(values[q],values)
                ok = mask[q,None]&mask if not mask.all() else True
                weight = w*ok
                total += weight*d/(d+scale)
                mass += weight
                count += ok
        d = np.where(count>=2,total/np.maximum(1e-8,mass),np.inf)
        if e is not None:
            both = (m[q,None]==m)&(m!=0)
            cosine = np.clip(1-e[q]@e.T,0,1)
            d = np.where(both,cosine if mode=='B3' else .55*d+.45*cosine,d)
        out[start:start+len(q)] = d
    return out
