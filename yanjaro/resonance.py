"""Finite queues from a snapshot. No SDK, audio, random sampling or UI calls."""
from collections import Counter
import math
import re

from .acoustics import BLOCKS, HISTOGRAMS, unit

MAX_STEP = .57
MODES = ('Resonance', 'Journey', 'Discovery')
# Rhythm as a group, tempo hypotheses, timbre, energy. Same atomic distances as v1.
WEIGHTS = (1, 1, 1, 1, 4, 4, 12, 12, 12)
ASPECT = ('ритм',)*6 + ('темп', 'тембр', 'энергия')


def compare(a, b):
    parts = {}
    mask = []
    for name, aspect, weight in zip(BLOCKS, ASPECT, WEIGHTS):
        x, y = a.blocks[name], b.blocks[name]
        mask.append(x is None or y is None)
        if mask[-1]:
            continue
        if name in HISTOGRAMS:
            distance = math.dist(x, y) / math.sqrt(2)
        elif name == 'density':
            distance = sum(abs(i-j) for i, j in zip(x,y)) / len(x)
        else:
            distance = math.dist(x, y) / (2 * math.sqrt(len(x)))
        total, units = parts.get(aspect, (0, 0))
        parts[aspect] = total + weight*distance, units + weight
    units = sum(w for _, w in parts.values())
    if not units:
        return None
    return (-units, tuple(mask)), sum(v for v, _ in parts.values())/units, {k:v/w for k,(v,w) in parts.items()}


def route_distance(parts):
    # Scales are hypotheses, not fitted parameters. Tempo is at most 1/8.
    mass = {'ритм': .29, 'тембр': .30, 'энергия': .285}
    present = sum(w for k,w in mass.items() if k in parts)
    other = sum(w*parts[k] for k,w in mass.items() if k in parts)/present
    return .875*other + .125*parts['темп'] if 'темп' in parts else other


def artists(row):
    names = {a['title'].strip().casefold() for a in row.get('artists', [])}
    return (names or set(row.get('artist', '').casefold().split(', '))) - {''}


def identities(row):
    ids = {str(a['id']) for a in row.get('artists', []) if a.get('id')}
    return ids


def provider_results(seed, rows, ratings, source):
    seen = {recording(seed)}
    ids = {seed['id'].split(':')[0]}
    result = []
    for row in rows:
        key = row['id'].split(':')[0]
        if (not row.get('available') or row.get('kind') != 'track' or key in ids or recording(row) in seen
                or ratings.get(key, {}).get('value') == -2):
            continue
        seen.add(recording(row))
        ids.add(key)
        result.append(dict(row, reason='Предлагает '+source,
                           explanation='Источник подбора — '+source+'. Порядок сохранён. Локальное сходство по звуку не проверялось.',
                           level=None))
    return result


def recording(row):
    title = re.sub(r'[\s(\[–—-]*(?:\d{4}\s+)?(?:remaster(?:ed)?|ремастер)(?:\s+\d{4})?[)\]]?\s*$',
                   '', row['title'].strip().casefold()).strip()
    return title, frozenset(artists(row))


def affinities(events, ratings, liked, pool):
    """Weak evidence only after repeated observations. A seek or a single skip is neutral."""
    plays, skips, known = Counter(), Counter(), set(liked)
    for e in events:
        key, seconds = e['id'], e['seconds']
        if key not in pool:
            continue
        duration = pool[key].get('duration', 0)
        if duration and seconds >= duration*.75:
            plays[key] += 1
            known.add(key)
        elif e['cause'] == 'manual-skip' and 2 <= seconds < min(25, duration*.25):
            skips[key] += 1
    bias = {}
    for key in pool:
        vote = ratings.get(key, {}).get('value', 0)
        bias[key] = (.085*vote + .016*(key in liked) + .012*min(3, plays[key])
                     - .014*min(2, max(0, skips[key]-1)))
    positive, negative = Counter(), Counter()
    for key in pool:
        if bias[key] >= .024:
            positive.update(artists(pool[key]))
        elif bias[key] < 0:
            negative.update(artists(pool[key]))
    for key,row in pool.items():
        tendencies = [positive[a]-negative[a] for a in artists(row)]
        if tendencies:
            bias[key] += .009 * max(-2, min(2, sum(tendencies)/len(tendencies)))
    return bias, known


def build(seed, rows, sounds, mode, similarity, energy, novelty, preferences, liked, cancel, limit=20, direction=''):
    pool = {r['id'].split(':')[0]:r for r in rows if r.get('kind') == 'track'}
    start = seed['id'].split(':')[0]
    anchor = sounds.get(start)
    local = hasattr(anchor,'features')
    if local:
        from .openmusic.metric import compare as pair
    else:
        pair = compare

    def observe(a,b):
        result = pair(a,b,direction) if local else pair(a,b)
        if not result or len(result[2])<2:
            return None
        tier,d,parts = result
        return tier,d if local else route_distance(parts),parts

    bias, known = affinities(preferences['events'], preferences['ratings'], liked, pool)
    familiar = artists(seed).union(*(artists(pool[i]) for i in known if i in pool))
    seed_album = seed.get('albumId')
    seed_ids = identities(seed)
    seed_signature = recording(seed)
    candidates = {}
    for key, row in pool.items():
        if cancel.is_set():
            return []
        if (key == start or not row['available'] or recording(row) == seed_signature
                or preferences['ratings'].get(key, {}).get('value') == -2):
            continue
        sound = sounds.get(key)
        people = artists(row)
        fresh = bool(people and not people & familiar)
        if anchor:
            if not sound or sound.digest == anchor.digest or sound.group == anchor.group:
                continue
            result = observe(anchor,sound)
            if not result:
                continue
            tier,distance,parts = result
            if distance > MAX_STEP:
                continue
            reason = 'Ближе по звуку · ' + ', '.join(sorted(parts, key=parts.get)[:2])
            if anchor.caution or sound.caution or -tier[0] < 48:
                reason += ' · ограниченные данные'
        else:
            same_album = seed_album and seed_album == row.get('albumId')
            ids = identities(row)
            same_artist = ids & seed_ids if ids and seed_ids else people & artists(seed)
            if not (same_album or same_artist):
                continue
            tier = ()
            distance = .08 if same_album else .13
            reason = 'Тот же альбом' if same_album else 'Общий исполнитель'
        if fresh and (novelty or mode == 'Discovery'):
            reason += ' · другой исполнитель'
        if row.get('unverified'):
            reason += ' · доступ при запуске'
        bonus = bias[key] + fresh*(.055*novelty + (.075 if mode == 'Discovery' else 0))
        candidates[key] = (tier, distance, bonus, people, recording(row), reason)
    if local and mode=='Journey' and len(candidates)>160:
        # Keep a bounded seed neighbourhood for the per-step drift reranking.
        keys = sorted(candidates,key=lambda k:(candidates[k][1]-candidates[k][2],k))
        candidates = {k:candidates[k] for k in keys[:160]}
    selected, counts, used, seen = [], Counter(), set(), set()
    last, previous = set(), anchor
    origin = anchor.energy if anchor else None
    length = min(limit, len(candidates))
    for step in range(length):
        best = None
        for key, (tier, distance, bonus, people, signature, reason) in candidates.items():
            if cancel.is_set():
                return []
            sound = sounds.get(key)
            if (people & last or any(counts[a] >= (1 if mode == 'Discovery' else 3) for a in people)
                    or signature in used or sound and (sound.digest in seen or sound.group in seen)):
                continue
            cost = distance
            if anchor and mode == 'Journey' and step:
                link = observe(previous,sound)
                if not link or (local and link[1]>MAX_STEP):
                    continue
                cost = .36*distance + .64*link[1]
            if origin is not None and sound.energy is not None:
                t = min(1., (step+1)/length) if mode == 'Journey' else 1
                target = origin + (unit(origin + (energy-.5)*1.25)-origin)*t
                cost += (.32 if mode == 'Journey' else .27*abs(2*energy-1))*abs(sound.energy-target)
            score = (tier, cost*(.65+.95*similarity)-bonus, key)
            if best is None or score < best:
                best = score
        if not best:
            break
        key = best[-1]
        _, _, _, last, signature, reason = candidates.pop(key)
        detail = [reason]
        if anchor:
            def distances(source):
                values = observe(source,sounds[key])[2]
                return '   ·   '.join(f'{name} {value:.3f}' for name,value in values.items())
            if local and direction:
                from .openmusic.metric import BLOCKS
                detail.append('Усилен признак «'+BLOCKS[direction][2]+'».')
            detail.append('От исходного трека\n' + distances(anchor))
            if mode == 'Journey' and step:
                detail.append('От предыдущего трека\n' + distances(previous))
            detail.append('Расстояния от 0 до 1. Меньше означает ближе по этому признаку. Нет данных — признак пропущен.')
        if bias[key]:
            detail.append('Локальные предпочтения повысили приоритет.' if bias[key]>0 else 'Локальные предпочтения понизили приоритет.')
        previous = sounds.get(key)
        if previous:
            seen.update((previous.digest, previous.group))
        used.add(signature)
        counts.update(last)
        selected.append(dict(pool[key], reason=reason, level=previous.energy if anchor else None,
                             routeStep=len(selected)+1, explanation='\n\n'.join(detail)))
    return selected
