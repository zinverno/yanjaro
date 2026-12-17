"""Directional transitions for local Passage. The Atlas graph is read-only."""
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
import json
import math
import sqlite3
import zlib

import numpy as np
from scipy.spatial.distance import cdist

from . import metric, store
from ..resonance import recording

VERSION = store.VERSION+'/'+metric.VERSION+'/passage-1'


@dataclass(frozen=True, slots=True)
class Timeline:
    intro: np.ndarray
    body: np.ndarray
    outro: np.ndarray
    variation: float
    penalty: float


def timeline(sections, profile):
    """First and last usable DSP sections. Reject a missing or distant boundary."""
    q = profile.quality
    if (not isinstance(sections,list) or not sections or len(sections)!=q['segments']
            or len(sections)>51 or not .25<=q['coverage']<=1.00001
            or not isinstance(q['caution'],bool)):
        return None
    vectors = []
    end = 0.
    for s in sections:
        if (s['start']<end-.001 or s['seconds']<=0 or not .35<s['quality']<=1 or
                s['db']<=-55 or len(s['timbre'])!=30 or len(s['hist'])!=18 or len(s['chroma'])!=12):
            return None
        end = s['start']+s['seconds']
        if not math.isfinite(end) or end>q['duration']+.01:
            return None
        # 0..29 colour, 30..47 pulse histogram, 48..59 pitch class histogram.
        vectors.append(list(s['timbre'])+list(s['hist'])+list(s['chroma'])+
                       [s['db'],s['db']-q['db'],s['dynamics'],s['onsets'],s['confidence'],s['bpm'],s['certainty']])
    gap = max(sections[0]['start'],q['duration']-end)
    if gap>18:
        return None
    x = np.asarray(vectors,float)
    if (x.shape!=(len(sections),67) or not np.isfinite(x).all() or np.any(x[:,30:60]<0)
            or np.any(np.abs(x)>10000)):
        return None
    np.sqrt(x[:,30:60],out=x[:,30:60])
    body = np.median(x[1:-1] if len(x)>2 else x,axis=0)
    variation = np.mean(np.linalg.norm(x[:,:30]-body[:30],axis=1))/math.sqrt(30)
    penalty = .02*q['caution']+.025*(len(x)==1)+.02*(gap>3)+.025*(1-q['coverage'])
    return Timeline(x[0],body,x[-1],float(variation),penalty)


def timelines(root,sounds,cancel):
    """No decoding, remote input or changes to the observations database."""
    by_digest = {p.digest:k for k,p in sounds.items()}
    result = {}
    path = root/store.DB
    if path.is_symlink() or not path.is_file():
        return result
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('BEGIN')  # Read all boundaries from a single snapshot, even during local imports.
        for digest,key in by_digest.items():
            if cancel.is_set():
                raise InterruptedError()
            row = db.execute("SELECT sections FROM profiles WHERE sha=? AND version=? AND status='ok' "
                             "AND id IN (?,?) AND length(sections)<=262144",
                             (digest,store.VERSION,'f'+key,'u'+digest)).fetchone()
            if row:
                try:
                    unpack = zlib.decompressobj()
                    data = unpack.decompress(row[0],512*1024)
                    t = timeline(json.loads(data),sounds[key]) if unpack.eof and not unpack.unused_data else None
                except (ValueError,TypeError,KeyError,IndexError,OverflowError,RecursionError,zlib.error):
                    continue
                if t is not None:
                    result[key] = t
    return result


def boundary(a,b,explain=False):
    """Pairwise end-to-start distances. Absent tempo/key carry no mass."""
    def unit(d):
        return d/(1+d)
    parts = {
        'тембр': (.39,unit(cdist(a[:,:30],b[:,:30])/(.26*math.sqrt(30)))),
        'ритмическая плотность': (.13,unit(abs(a[:,63,None]-b[:,63])/1.5)),
        'уровень': (.14,unit(abs(a[:,60,None]-b[:,60])/9)),
        'изменение уровня': (.09,unit(abs(a[:,61,None]-b[:,61])/7)),
        'динамика': (.10,unit(abs(a[:,62,None]-b[:,62])/10)),
    }
    beat = ((a[:,64]>=.12)&(a[:,65]>0))[:,None]&((b[:,64]>=.12)&(b[:,65]>0))
    key = (a[:,66,None]>=.32)&(b[:,66]>=.32)
    parts['пульс'] = (.10*beat,unit(cdist(a[:,30:48],b[:,30:48])/.9))
    octaves = np.log2(np.maximum(1,a[:,65,None])/np.maximum(1,b[:,65]))
    parts['темп'] = (.05*beat,unit(abs(octaves-np.rint(octaves))/.18))
    parts['звуковысотный состав'] = (.06*key,unit(cdist(a[:,48:60],b[:,48:60])/.26))
    value = sum(w*d for w,d in parts.values())/sum(w for w,_ in parts.values())
    if not explain:
        return value
    return {name:float(d[0,0]) for name,(w,d) in parts.items() if np.any(w)}


def pair(a,b,times,sounds):
    p,q = times[a],times[b]
    match = metric.compare(sounds[a],sounds[b])
    if not match:
        return math.inf
    delta = boundary(p.outro[None],q.intro[None])[0,0]
    return float(.52*match[1]+.48*delta+p.penalty+q.penalty)


@dataclass
class Roads:
    times: dict
    links: dict
    popularity: Counter
    incoming: dict

    def describe(self,a,b):
        values = boundary(self.times[a].outro[None],self.times[b].intro[None],True)
        best,worst = min(values,key=values.get),max(values,key=values.get)
        return 'Ближе всего — '+best+'. Сильнее меняется '+worst+'.'


def build(graph,times,cancel):
    """Bounded proposals by B4 and by boundary under a common local B4 guard."""
    keys = sorted(times)
    links = {k:{} for k in graph.sounds}
    incoming = {k:{} for k in links}
    if len(keys)<2:
        return Roads(times,links,Counter(),incoming)
    profiles = [graph.sounds[k] for k in keys]
    prepared = metric.prepare(profiles)
    intro = np.stack([times[k].intro for k in keys])
    outro = np.stack([times[k].outro for k in keys])
    penalties = np.array([times[k].penalty for k in keys])
    tags = [recording(graph.rows[k]) for k in keys]
    for start in range(0,len(keys),64):
        if cancel.is_set():
            raise InterruptedError()
        ids = np.arange(start,min(start+64,len(keys)))
        whole = metric.matrix(profiles,queries=ids,prepared=prepared,cancel=cancel)
        for i,j in enumerate(ids):
            p = profiles[j]
            allowed = np.flatnonzero(whole[i]<=.52)
            order = allowed[np.argsort(whole[i,allowed],kind='stable')]
            pool = []
            limit = .52
            for n in order:
                if len(pool)>=10 and whole[i,n]>limit:
                    break
                if tags[j]==tags[n] or p.digest==profiles[n].digest or p.group==profiles[n].group:
                    continue
                pool.append(int(n))
                if len(pool)<=10:
                    limit = min(.52,whole[i,n]+.055)
            if not pool:
                continue
            width = 24+int(min(16,60*times[keys[j]].variation))
            # Only eligible pairs need a seam. Preserve the B4 order for tied seams.
            delta = boundary(outro[j:j+1],intro[pool])[0]
            nearby = np.argsort(delta,kind='stable')[:12]
            proposed = dict.fromkeys([*range(min(width,len(pool))),*nearby])
            for pos in proposed:
                n = pool[pos]
                if delta[pos]<=.64:
                    links[keys[j]][keys[n]] = float(.52*whole[i,n]+.48*delta[pos]+penalties[j]+penalties[n])
            # Reverse nominations help unusual destinations. Check their actual
            # direction independently, with tighter guards than forward proposals.
            reverse = [n for n in pool[:8] if whole[i,n]<=.46]
            if reverse:
                back = boundary(outro[reverse],intro[j:j+1])[:,0]
                for n,d in zip(reverse,back):
                    if d<=.54:
                        links[keys[n]][keys[j]] = float(.52*whole[i,n]+.48*d+penalties[j]+penalties[n])
    for a,row in links.items():
        links[a] = dict(sorted(row.items(),key=lambda item:(item[1],item[0])))
        for b,w in links[a].items():
            incoming[b][a] = w
    return Roads(times,links,Counter({k:len(v) for k,v in incoming.items()}),incoming)
