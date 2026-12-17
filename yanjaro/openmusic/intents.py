"""Piecewise listening requests. Values express sound, never an inferred listener state."""
import heapq
import math
from time import sleep

from .passage import cutoff
from ..atlas import Unreachable


def shape(key,background):
    # Time fraction, target, phase starting here. These are product hypotheses.
    choices = {
        'calm': ('Спокойное', [(0,-.28,'Меньше активности')]),
        'active': ('Энергичное', [(0,.32,'Больше активности')]),
        'work': ('Для работы', [(0,-.26,'Вход'),(.24,background,'Ровный фон')]),
        'read': ('Чтение', [(0,-.22,'Ровный фон')]),
        'start': ('Собраться', [(0,.31,'Старт'),(.14,.31,'Переход'),(.32,background,'Ровный фон')]),
        'finish': ('До финиша', [(0,background,'Держим ритм'),(.85,background,'Финиш')]),
        'move': ('Тренировка', [(0,-.08,'Разминка'),(.23,.35,'В движении'),(.78,.35,'Завершение'),(1,-.23,'')]),
        'rest': ('Отдых', [(0,-.08,'Вход'),(.45,-.29,'Меньше активности')]),
        'exhale': ('Выдохнуть', [(0,.18,'Начало'),(.8,-.34,'Спад')]),
        'charge': ('Зарядиться', [(0,-.01,'Набор энергии'),(.74,.37,'Подъём')]),
        'light': ('Светлее', [(0,-.06,'Начало'),(.85,.28,'Светлее')]),
    }
    if key not in choices:
        raise Unreachable('Выберите другое направление.')
    return choices[key]


class Curve:
    def __init__(self,profiles,key,seconds,*,direct=False,background=0,weight=1.):
        if not 60<=seconds<=21600 or background not in (-1,0,1):
            raise Unreachable('Выберите от одной минуты до шести часов.')
        self.key,self.seconds,self.weight = key,seconds,weight
        self.title,self.knots = shape(key,-.08+.14*background)
        self.body = self.knots[1][1] if key=='move' else self.knots[-1][1]
        self.direct = direct
        if direct:
            self.knots = [(0,self.body,'Сразу')]
        self.axis = 'valence' if key=='light' else 'activation'
        self.values,self.extra = {},{}
        self.profiles = profiles
        for k,r in profiles.items():
            estimate = getattr(r,self.axis)
            if estimate is None:
                continue
            self.values[k] = estimate.value
            self.extra[k] = (.1*estimate.radius+.06*r.caution+.07*(1-r.dsp_coverage)
                             -.11*(key=='read' and r.instrumental=='FMA:track_instrumental'))
        if not self.values:
            raise Unreachable('Нет оценки характера. Откройте точные фильтры или выберите другую медиатеку.')

    def anchor(self,k):
        if self.direct or self.key not in ('charge','light','exhale','finish'):
            return
        v = self.values[k]
        goal = self.knots[-1][1]
        if self.key=='finish':
            goal = v
        elif self.key=='exhale':
            goal = max(-1.,min(goal,v-.12))
        else:
            goal = min(1.,max(goal,v+.12))
        self.knots[0] = (0,v,self.knots[0][2])
        self.knots[-1] = (self.knots[-1][0],goal,self.knots[-1][2])
        self.body = goal

    def at(self,seconds):
        t = max(0.,seconds/self.seconds)
        a,v,_ = self.knots[0]
        for b,w,_ in self.knots[1:]:
            if t<=b:
                return v+(t-a)*(w-v)/(b-a)
            a,v = b,w
        return v

    def cost(self,k,t):
        return self.weight*(1.55*abs(self.values[k]-self.at(t))+self.extra[k])

    def endpoints(self,p,cancel,prefs,*,area=None,fixed=(),blocked=(),elapsed=0,smooth=.65):
        """Choose endpoints before the beam search, constrained by feasible directed travel time."""
        limit = cutoff(smooth)
        avoid = set().union(*(p.tags[k] for k in set(blocked)-set(fixed[:1]) if k in p.tags))
        ratings = prefs.get('ratings',{}) if prefs.get('learning') else {}
        pool = {k for k in p.roads.times if k in self.values and p.graph.rows[k]['available']
                and p.times[k]>0 and not p.tags[k]&avoid and
                (ratings.get(k,{}).get('value')!=-2 or fixed and k==fixed[0] and elapsed>0)}
        if not pool.issuperset(fixed):
            raise Unreachable('Начало недоступно или без профиля. Выберите старт по звучанию.')
        if not fixed:
            starts = pool if area is None else pool.intersection(area)
            choices = [k for k in starts if any(b in pool and d<=limit for b,d in p.roads.links[k].items())]
            if not choices:
                raise Unreachable('В этой части карты нет подходящего старта. Начните со всей медиатеки.')
            fixed = [min(choices,key=lambda k:(self.cost(k,0),k))]
        self.anchor(fixed[0])
        if len(fixed)>1 and (fixed[0]==fixed[1] or p.roads.links[fixed[0]].get(fixed[1],math.inf)>limit):
            raise Unreachable('Не получается сохранить следующую песню. Выберите новый старт.')
        budget = self.seconds+max(60,.1*self.seconds)
        used = set().union(*(p.tags[k] for k in fixed))
        start = fixed[-1]
        arrival = {start:sum(p.times[k] for k in fixed)-elapsed}
        heap = [(arrival[start],start)]
        visits = 0
        while heap:
            visits += 1
            if visits%128==0:
                sleep(0)  # Yield between batches of pure Python edge scans.
            if cancel.is_set():
                raise InterruptedError()
            dt,a = heapq.heappop(heap)
            if dt!=arrival[a]:
                continue
            for b,d in p.roads.links[a].items():
                if d>limit:
                    break
                if b not in pool or p.tags[b]&used:
                    continue
                new = dt+p.times[b]
                if new<=budget and new<arrival.get(b,math.inf):
                    arrival[b] = new
                    heapq.heappush(heap,(new,b))
        target = self.at(self.seconds)
        ends = [k for k in arrival if k!=start and abs(self.values[k]-target)<=.2]
        if not ends:
            raise Unreachable('За это время до цели не добраться. Увеличьте время или начните сразу с нужного звучания.')
        return list(fixed)+[min(ends,key=lambda k:(self.cost(k,self.seconds),k))]

    def annotate(self,rows,keys,elapsed):
        t = -elapsed
        for row,k in zip(rows,keys):
            end = t+row['duration']
            phase = next(s for u,_,s in reversed(self.knots) if s and u*self.seconds<=max(0.,t))
            # Include intra-track turning points. No interpolation across missing data or replans.
            line = [[max(0.,-t),self.at(t)]]
            line.extend([u*self.seconds-t,v] for u,v,_ in self.knots if max(0.,t)<u*self.seconds<end)
            line.append([row['duration'],self.at(end)])
            profile = self.profiles[k]
            row['character'] = dict(intent=self.title,axis=self.axis,phase=phase,line=line,value=self.values[k],
                                    caution=profile.caution,source=profile.source,
                                    radius=getattr(profile,self.axis).radius,
                                    instrumental=profile.instrumental!='unknown')
            t = end
