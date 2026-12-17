"""Optional local DEAM estimates of expressed character, independent of B4 and listener data."""
from dataclasses import dataclass
from hashlib import sha256
import json

import numpy as np

from . import store

ROOT = store.DIRECTORY.with_name('sareo-character-v1')
VERSION = 'deam-ridge-1'
WEIGHTS = 'c9e0b2c25f9cf14aacdf1f2650643f339b5d52b1d4f23209c7a2388f147f00c9'
FLAGS = '6596a993090ae4379d5d523cc424ac68f7c7a889723829e8098eacfa0fcb8d8f'


@dataclass(frozen=True)
class Estimate:
    value: float
    radius: float  # 80% absolute residual quantile on DEAM calibration, no transfer guarantee
    pole: str = ''


@dataclass(frozen=True)
class Character:
    valence: Estimate | None
    activation: Estimate | None
    source: str
    dsp_coverage: float
    neural_coverage: float
    caution: bool
    instrumental: str = 'unknown'
    version: str = VERSION


def artifact(path,digest):
    try:
        if path.is_file() and not path.is_symlink():
            with path.open('rb') as f:
                data = f.read(1024*1024+1)
            if len(data)<=1024*1024 and sha256(data).hexdigest()==digest:
                return json.loads(data)
    except OSError:
        pass
    return None


def predict(sounds):
    if not sounds:
        return {}
    package = artifact(ROOT/'heads.json',WEIGHTS)
    if not package or package['core']!=store.VERSION or package['version']!=VERSION:
        return {}
    positive = set(artifact(ROOT/'instrumental.json',FLAGS) or ())
    result = {}
    for name,model in package['models'].items():
        keys = [k for k,p in sounds.items() if name==('joint' if p.model==package['embedding']
                and np.shape(p.embedding)==(1280,) else 'dsp')]
        # Bound temporary feature and residual matrices even for large libraries.
        for start in range(0,len(keys),128):
            batch = keys[start:start+128]
            x = np.stack([np.concatenate([sounds[k].features[n] for n in store.SHAPES]) for k in batch]).astype(float)
            if name=='joint':
                x = np.c_[x,np.stack([sounds[k].embedding for k in batch])]
            squared = ((x-model['mean'])/model['scale'])**2
            rms2 = squared[:,:82].mean(1)
            if name=='joint':
                rms2 = (rms2+squared[:,82:].mean(1))/2
            axes = []
            for h in model['heads']:
                values = np.clip((x@h['w']+h['b']-5)/4,-1.,1.)
                axis = []
                for i,k in enumerate(batch):
                    if not h['passed'] or not rms2[i]<=2.5**2:
                        axis.append(None)
                        continue
                    v = float(values[i])
                    pole = 'high' if v>=.15 else 'low' if v<=-.15 else ''
                    if sounds[k].caution or (pole and not h[pole]):
                        pole = ''
                    axis.append(Estimate(v,h['radius']/4,pole))
                axes.append(axis)
            for k,v,a in zip(batch,*axes):
                p = sounds[k]
                q = p.quality
                neural = min(1.,min(3,q['segments'])*2.064/q['duration']) if name=='joint' else 0.
                result[k] = Character(v,a,'DEAM/'+name,q['coverage'],neural,p.caution,
                                      'FMA:track_instrumental' if p.digest in positive else 'unknown')
    return result
