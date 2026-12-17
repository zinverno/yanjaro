"""Whole-recording observations. CPU only, no Qt, SDK or learned model."""
from pathlib import Path
import subprocess

import numpy as np
from scipy.fft import dct, rfft
from ..native import CHILD, which

RATE = 16000
FORMATS = {'.mp3':'mp3','.flac':'flac','.wav':'wav','.ogg':'ogg','.opus':'ogg',
           '.m4a':'mov','.aac':'aac','.aiff':'aiff','.aif':'aiff'}
EXTRACTOR = 'open-dsp-1'
NORMALIZATION = 'physical-1'


class Rejected(ValueError):
    pass


def decode(path):
    path = Path(path)
    fmt = FORMATS.get(path.suffix.lower())
    if not fmt or path.is_symlink() or not path.is_file() or path.stat().st_size>384*1024**2:
        raise Rejected('file')
    # Explicit demuxer and a local-only protocol list exclude playlists and streams.
    ffmpeg = which('ffmpeg')
    if not ffmpeg:
        raise Rejected('decode')
    cmd = [ffmpeg,'-nostdin','-v','error','-xerror','-threads','1','-protocol_whitelist','file',
           '-f',fmt,'-i',str(path.absolute()),'-map','0:a:0','-vn','-t','601','-ac','1',
           '-ar',str(RATE),'-threads','1','-f','f32le','pipe:1']
    p = subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                       stderr=subprocess.DEVNULL,timeout=60,**CHILD)
    if p.returncode:
        raise Rejected('decode')
    y = np.frombuffer(p.stdout,dtype='<f4')
    if not RATE*12<=len(y)<=RATE*600:
        raise Rejected('duration')
    if not np.isfinite(y).all():
        raise Rejected('nonfinite')
    return y


def mel_bank(size, bands):
    # Slaney piecewise scale and unit-area triangular filters.
    high = 15+np.log(8)*27/np.log(6.4)
    m = np.linspace(0,high,bands+2)
    hz = np.where(m<15,m*1000/15,1000*np.exp((m-15)*np.log(6.4)/27))[:,None]
    bins = np.fft.rfftfreq(size,1/RATE)
    left = (bins-hz[:-2])/(hz[1:-1]-hz[:-2])
    right = (hz[2:]-bins)/(hz[2:]-hz[1:-1])
    return np.maximum(0,np.minimum(left,right)*2/(hz[2:]-hz[:-2])).astype('f')


def spectrum(y, size, hop):
    frames = np.lib.stride_tricks.sliding_window_view(y,size)[::hop]
    return np.abs(rfft(frames*np.hanning(size).astype('f'),axis=1))


MEL = mel_bank(1024,36)
HZ = np.fft.rfftfreq(1024,1/RATE).astype('f')
KERNELS = np.array([[6.35,2.23,3.48,2.33,4.38,4.09,2.52,5.19,2.39,3.66,2.29,2.88],
                    [6.33,2.68,3.52,5.38,2.60,3.53,2.54,4.75,3.98,2.69,3.34,3.17]])
KERNELS = np.stack([np.roll(a,k) for a in KERNELS for k in range(12)])
KERNELS -= KERNELS.mean(axis=1,keepdims=True)
KERNELS /= np.linalg.norm(KERNELS,axis=1,keepdims=True)


def harmony(y):
    f = np.fft.rfftfreq(4096,1/RATE)
    mask = (f>=55)&(f<=2100)
    notes = 69+12*np.log2(f[mask]/440)
    mag = spectrum(y,4096,2048)[:,mask]
    # Only local peaks contribute. Weight by distance from the closest semitone.
    peaks = (mag[:,1:-1]>mag[:,:-2]) & (mag[:,1:-1]>=mag[:,2:])
    power = (mag[:,1:-1]*peaks).sum(0)
    notes = notes[1:-1]
    chroma = np.bincount(np.rint(notes).astype(int)%12,
                          weights=power*(1-abs(notes-np.rint(notes))),minlength=12)
    return chroma/max(1e-8,chroma.sum())


def key_score(chroma):
    centered = chroma-chroma.mean()
    score = KERNELS@centered/max(np.linalg.norm(centered),1e-6)
    i,j = np.argsort(score)[-2:]
    return int(j),float(np.clip(score[j],0,1)*min(1,(score[j]-score[i])*5))


def rhythm(mel):
    delta = np.diff(np.log1p(100*mel),axis=0)
    flux = np.maximum(0,delta).mean(1)
    events = (flux[1:-1]>flux[:-2]) & (flux[1:-1]>=flux[2:]) & (flux[1:-1]>flux.mean()+.65*flux.std())
    x = flux-flux.mean()
    ac = np.correlate(x,x,'full')[len(x)-1:]
    ac /= max(float(ac[0]),1e-7)
    lags = np.arange(10,55)
    peaks = lags[(ac[lags]>ac[lags-1]) & (ac[lags]>=ac[lags+1])]
    lag = int(peaks[np.argmax(ac[peaks])]) if len(peaks) else 0
    confidence = float(np.clip(ac[lag],0,1)) if lag else 0.
    bpm = 60*RATE/(512*lag) if confidence>=.12 else 0.
    hist = np.zeros(18)
    for k in peaks:
        if ac[k]<.12:
            continue
        u = np.log2(60*RATE/(512*k)/60)%1*18
        a = int(u)
        hist[a%18] += ac[k]*(1+a-u)
        hist[(a+1)%18] += ac[k]*(u-a)
    hist /= max(hist.sum(),1.e-6)
    return float(events.mean()*RATE/512),bpm,confidence,hist


def segment(y, start):
    mag = spectrum(y,1024,512)
    weight = mag/(mag.sum(1,keepdims=True)+1e-7)
    center = weight@HZ
    width = np.sqrt(np.maximum(0,weight@(HZ*HZ)-center**2))
    roll = np.argmax(weight.cumsum(1)>=.85,axis=1)*RATE/1024
    flat = np.exp(np.log(mag+1e-7).mean(1))/(mag.mean(1)+1e-7)
    contrast = np.log1p(mag[:,1:].reshape(len(mag),8,64)).std(2).mean()
    mel = mag**2@MEL.T
    mfcc = dct(10*np.log10(1.e-8+mel),norm='ortho',axis=1)[:,1:13]
    onset,bpm,conf,hist = rhythm(mel)
    chroma = harmony(y)
    key,certainty = key_score(chroma)
    frames = y[:len(y)//1024*1024].reshape(-1,1024)
    db = 10*np.log10(1.e-10+(frames**2).mean(1))
    level = float(10*np.log10(1.e-10+np.mean(y*y)))
    dynamics = float(np.ptp(np.percentile(db,[10,90])))
    # Fixed physical units. MFCC0 omitted so gain is not counted twice.
    timbre = np.r_[mfcc.mean(0)/42,mfcc.std(0)/18,center.mean()/1800,width.mean()/1700,
                   roll.mean()/3200,flat.mean()*3,contrast,weight[:,1:13].sum(1).mean()*3]
    return dict(start=start,seconds=len(y)/RATE,db=level,dynamics=dynamics,bpm=bpm,
                confidence=conf,onsets=onset,centroid=float(center.mean()),key=key,
                certainty=certainty,chroma=chroma,hist=hist,timbre=timbre,
                quality=1-float((db < -58).mean()))


def aggregate(sections):
    c = np.stack([s['chroma'] for s in sections])
    t = np.stack([s['timbre'] for s in sections])
    h = np.stack([s['hist'] for s in sections])
    db,dyn,beat,rate = (np.array([s[k] for s in sections]) for k in ('db','dynamics','confidence','onsets'))
    # Key-invariant interval vector. Absolute tonic is reserved for the visual layer.
    pc = c.mean(0)
    intervals = np.array([pc@np.roll(pc,k) for k in range(7)])
    shape = np.stack([db/18,rate/5,t[:,24],t[:,29]],axis=1)
    return dict(timbre=np.r_[t.mean(0),t.std(0)[:6]],
                rhythm=np.r_[np.sqrt(h.mean(0)),rate.mean()/4,beat.mean(),rate.std()/3],
                energy=np.array([(db.mean()+45)/30,dyn.mean()/28,db.std()/16]),
                harmony=np.r_[intervals*6,pc.std()*5],
                structure=np.r_[shape.std(0),shape[-1]-shape[0],np.abs(t[-1,:6]-t[0,:6])])


def select(sections, method):
    m = len(sections)
    if method=='middle':
        return sections[m//2:m//2+1]
    if method=='even':
        return [sections[i] for i in np.linspace(0,m-1,min(3,m)).round().astype(int)]
    if method=='salient':
        best = sorted(sections,key=lambda s:s['quality']+.25*s['confidence']+.1*min(1,s['onsets']/5),reverse=True)[:3]
        return sorted(best,key=lambda s:s['start'])
    return sections


def analyse(y):
    if not RATE*12<=len(y)<=RATE*600:
        raise Rejected('duration')
    clipped = float((np.abs(y)>=.999).mean())
    if clipped>.10:
        raise Rejected('saturation')
    sections = []
    total = len(y)/RATE
    for part in np.array_split(y,max(1,round(total/12))):
        start = sum(s['seconds'] for s in sections)
        sections.append(segment(part,start))
    valid = [s for s in sections if s['quality']>.35 and s['db']>-55]
    if not valid:
        raise Rejected('silence')
    pct = sum(s['seconds']*s['quality'] for s in valid)/total
    if pct<.25:
        raise Rejected('insufficient coverage')
    base = aggregate(valid)
    key,conf = key_score(np.mean([s['chroma'] for s in valid],0))
    agreement = sum(s['key']==key for s in valid)/len(valid)
    known = conf>=.32 and agreement>=.55 and len(valid)>1
    tempo = [s['bpm'] for s in valid if s['bpm']]
    bpm = float(np.median(tempo)) if tempo else None
    certainty = float(np.mean([s['confidence'] for s in valid]))*len(tempo)/len(valid)
    mean = lambda k:float(np.mean([s[k] for s in valid]))
    quality = dict(duration=total,coverage=pct,clipped=clipped,segments=len(valid),windows=len(sections),
                   db=mean('db'),dynamics=mean('dynamics'),onsets=mean('onsets'),centroid=mean('centroid'),
                   bass=float(base['timbre'][29]/3),bpm=bpm,beat=certainty,
                   tempo_spread=float(np.std(tempo)) if tempo else None,
                   tonic=key%12 if known else None,mode=('minor' if key>=12 else 'major') if known else None,
                   key_score=conf,agreement=agreement, caution=pct<.75 or clipped>.005)
    return quality,base,valid
