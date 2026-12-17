"""Continuous colour and movement parameters, never labels for a listener's mood."""
from colorsys import hls_to_rgb
from hashlib import blake2s
from math import atan2, cos, sin, tau

from PySide6.QtCore import Qt
from .acoustics import unit


def palette(image):
    small = image.scaled(16, 16, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    x = y = saturation = light = pixels = 0.
    hues = [0.]*24
    for j in range(16):
        for i in range(16):
            hue, s, l, alpha = small.pixelColor(i, j).getHslF()
            weight = alpha * s * (1 - abs(2*l - 1))
            hues[round(hue*24)%24] += weight
            saturation += weight
            x += cos(tau*hue) * weight
            y += sin(tau*hue) * weight
            light += l*alpha
            pixels += alpha
    if not pixels:
        return None
    primary = atan2(y, x)/tau
    # Opposing colours cancel in the circular mean. Preserve the stronger family.
    if x*x+y*y < (.58*saturation)**2:
        primary = max(range(24),key=hues.__getitem__)/24
    secondary = max(range(24),key=lambda i:hues[i]*(1-cos(tau*(i/24-primary))))
    contrast = (secondary/24-primary+.5)%1-.5
    if abs(contrast)<.085 or hues[secondary]<saturation*.045:
        contrast = 0.
    return primary, saturation/pixels, light/pixels, contrast


def color(h, l, s):
    return '#' + bytes(round(v*255) for v in hls_to_rgb(h % 1, unit(l), unit(s))).hex()


def fifths(tonic, mode):
    """Optional explicit pitch class, C=0. PI v1 supplies neither key nor mode."""
    if type(tonic) is not int or not 0 <= tonic < 12 or mode not in ('major', 'minor'):
        return None
    relative_major = tonic + (3 if mode == 'minor' else 0)
    return (relative_major * 7 % 12) / 12


def environment(row=None, sound=None, cover=None, trail=None):
    row = row or {}
    # Use one fallback per record/artist. Titles and IDs must not invent a rhythm.
    identity = row.get('albumTitle') or row.get('artist') or row.get('title') or ''
    seed = blake2s(identity.encode(), digest_size=2).digest()
    h, s, light = (seed[0]/255 if identity else .47), .24, .52
    if cover:
        hue, s, light = cover[:3]
        if s > .025:
            h = hue
    q = getattr(sound,'quality',None)
    b = getattr(sound,'blocks',{})
    harmony = q or row
    key = fifths(harmony.get('tonic'), harmony.get('mode'))
    measured = any(b.get(k) for k in ('energy','density','timbre','tempo'))
    # Recover the fixed scales of pi610. A missing descriptor stays neutral.
    energy = sound.energy if b.get('energy') else .5
    dynamic = unit(3*b['energy'][2]) if b.get('energy') else .38
    density = sum(b['density'])/2 if b.get('density') else .42
    bright = unit(b['timbre'][76]*6) if b.get('timbre') else .35
    bass = unit(b['timbre'][78]*3) if b.get('timbre') else .35
    # The normalized histogram stores square roots, not probabilities or one BPM.
    tempo = sum(i*v*v for i,v in enumerate(b['tempo']))/63 if b.get('tempo') else .45
    if q:
        measured = True
        energy = sound.energy
        dynamic = unit(q['dynamics']/24)
        density = unit(q['onsets']/6)
        bright = unit(q['centroid']/3200)
        bass = unit(3*q['bass'])
        # Uncertain or unstable pulses approach the neutral inclination.
        certainty = unit(2*q['beat'])/(1+(q['tempo_spread'] or 0)/24)
        tempo = .45+certainty*(unit(((q['bpm'] or 114)-60)/120)-.45)
    drive = unit(.5 + 2.45*(energy-.55))
    motion = .42*drive + .26*density + .20*tempo + .12*dynamic
    warmth = unit(.455 + 1.45*(drive-.5) + .62*(tempo-.45) + .12*(bass-bright))
    weight = (.58 if sound and sound.caution else 1.) if measured else 0.
    # An art direction choice, not a classifier. Without a key, travel along a
    # blue-to-amber arc. A cover nudges the hue continuously across the red seam.
    if key is not None:
        hue = key
    elif measured:
        musical = .72 - .80*warmth
        hue = musical + ((.05+.05*(1-weight))*sin(tau*(h-musical)) if cover and s>.025 else 0)
    else:
        hue = h
    art_light = light + (.065*cos(tau*(h-.12)) if cover and s>.025 else 0)
    exposure = art_light + .64*weight*(.22+.48*drive+.15*bright-art_light)
    if key is not None:
        exposure += .045 if harmony['mode']=='major' else -.045
    exposure = unit(exposure)
    carry = measured and trail and trail['musical']
    if carry:
        # A borderline track should not turn a dark passage into a single flash of daylight.
        exposure = .75*exposure + .25*trail['light']
        if key is None:
            hue += .20*((trail['hue']-hue+.5)%1-.5)
    day = exposure >= .485
    tint = .30 + .29*drive + .26*s
    split = cover[3] if cover and len(cover)>3 and s>.025 else 0
    alt = h+.72*split if cover and s>.025 and (measured or key is not None or split) else hue+.07+.16*dynamic
    paper = .829 + .143*exposure if day else .055 + .163*exposure
    accent = color(hue, .18 + .035*energy if day else .79+.065*light, tint+.04)
    # Explain only the inputs that actually shaped this scene.
    details = []
    if key is not None:
        details.append('Тональность задаёт оттенок, лад — светлоту.')
    if q:
        details.append('Яркость неба зависит от энергии и тембра записи.')
        details.append('Чем плотнее ритм, тем шире расходятся нити на главной.')
        if q['bpm']:
            details.append('Устойчивый пульс влияет на скорость смены света.')
    if b.get('energy') and key is None:
        temperature = cos(tau*(hue-.095))
        tone = 'тёплый' if temperature>.5 else 'прохладный' if temperature<-.25 else 'нейтральный'
        source = 'Энергия и тембр задают' if b.get('timbre') else 'Энергия задаёт'
        details.append(f'{source} {tone} свет.')
    elif b.get('timbre') and key is None:
        details.append('Тембр меняет теплоту.')
    if b.get('energy'):
        details.append('Перепады громкости влияют на скорость смены света.')
    if b.get('density'):
        details.append('Плотность ритма влияет на расстояние между нитями.')
    if b.get('tempo'):
        details.append('Темп влияет на скорость смены света.')
    if carry:
        details.append('Сохраняется часть света предыдущей точки.')
    if not details:
        details.append('Свет и оттенки взяты с обложки.' if cover else 'Цвет выбран по метаданным записи.')
    spread = .24+.49*density+.19*bright
    phase = .18+.49*motion+.23*bright
    tilt = .12+.48*tempo+.31*drive
    if cover and not measured:
        # Cover-only geometry has no beat or key interpretation.
        spread, phase, tilt = .32+.54*s, .26+.46*light, .5+.72*split+.18*cos(tau*h)
    return dict(day=day, base=color(hue,paper,tint*.72), panel=color(hue,paper+(.042 if day else .049),tint*.48),
                mist=color(hue, .868 if day else .144, tint*.73),
                glow=color(alt,.866 if day else .151,tint*.69),
                text=color(hue,.085 if day else .973,.28),
                secondary=color(hue,.246 if day else .867,.14),
                accentText='#fffefa' if day else '#11181b', accent=accent,
                silk=color(hue,.64 if day else .54,tint+.07),
                flare=color(alt,.71 if day else .57,tint+.17),
                shade=color(hue-.09,.52 if day else .33,tint+.04),
                pace=round(3000-1250*motion), amplitude=.52+.7*dynamic+.20*drive,
                spread=spread, phase=phase, tilt=tilt, grain=.12+.48*density+.28*energy, light=exposure,
                hue=hue%1, musical=measured, reading=' '.join(details))
