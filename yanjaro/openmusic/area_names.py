"""Conservative, library-relative names. Never compare within-song envelopes."""

from statistics import median

import numpy as np
from scipy.stats import rankdata

# Direction of *two* features on the same recordings. No inference of mood.
RULES = (
    ("Штиль", "Без спешки", "-pace", "-onsets"),
    ("Дымка", "Мягко и просторно", "-centroid", "-onsets"),
    ("Течение", "Ровный ритм", "+beat", "-spread"),
    ("Сияние", "Звонкие детали", "+centroid", "+treble"),
    ("Прибой", "Сильный ритм", "+beat", "+db"),
    ("Волны", "То тише, то громче", "+dynamics", "+level"),
    ("Разгон", "Быстро и плотно", "+pace", "+onsets"),
)


def ranks(sounds):
    keys = list(sounds)
    result = {k: {} for k in keys}
    for key in keys:
        p = sounds[key]
        q = p.quality
        if p.caution:
            continue
        row = result[key]
        for field in ("onsets", "centroid", "db", "dynamics", "beat"):
            row[field] = q.get(field)
        # Independent check on the upper edge of the spectrum (85% roll-off).
        row["treble"] = p.features["timbre"][26]
        if q.get("bpm") and q.get("beat", 0) >= 0.12:
            if q.get("segments", 0) < 2:
                continue
            row["pace"] = q["bpm"]
            if q["beat"] >= 0.2:
                row["spread"] = q.get("tempo_spread")
        if q.get("segments", 0) > 1:
            row["level"] = p.features["energy"][2]
    for field in {cue[1:] for rule in RULES for cue in rule[2:]}:
        pairs = [
            (k, r[field]) for k, r in result.items() if r.get(field) is not None and np.isfinite(r[field])
        ]
        for row in result.values():
            row.pop(field, None)
        if len(pairs) < 5:
            continue
        values = rankdata([v for _, v in pairs], method="average")
        for (k, _), rank in zip(pairs, (values - 1) / (len(pairs) - 1)):
            result[k][field] = float(rank)
    return result


def describe(rows, taken, example):
    n = len(rows)
    best = None
    if n >= 5:
        for title, sub, a, b in RULES:
            if title in taken:
                continue

            def margin(r, cue):
                return (r[cue[1:]] - 0.5) * (1 if cue[0] == "+" else -1)

            support = [min(margin(r, a), margin(r, b)) for r in rows if a[1:] in r and b[1:] in r]
            match = sum(x >= 0.1 - 1e-8 for x in support)
            if len(support) < 0.8 * n or match < 0.65 * n or median(support) < 0.14:
                continue
            score = median(support) + 0.3 * match / n
            if best is None or score > best[0]:
                best = score, {"title": title, "sub": sub, "agreement": match, "evidence": [a, b]}
    if best:
        taken.add(best[1]["title"])
        return best[1]
    return {"title": "Вокруг «" + example + "»", "sub": "Послушать пример", "agreement": 0, "evidence": []}


def label(g, scene):
    ranked = ranks(g.sounds)
    for zones in ("areas", "groups"):
        taken = {}
        for zone in scene.get(zones, []):
            keys = zone["members"]
            example = zone["reps"][0]
            text = describe(
                [ranked[k] for k in keys],
                taken.setdefault(zone.get("parent"), set()),
                g.rows[example]["title"],
            )
            zone.update(technical=zone["title"], example=example, **text)
