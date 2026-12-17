"""One optical state between two solver clocks. All array work runs on the material worker."""

import math

import numpy as np
from scipy.optimize import linear_sum_assignment

from .matter import U, V, Z

REST = np.column_stack((U, V, Z)).astype("f")


def phase(t, duration):
    u = min(1.0, max(0.0, t / duration))
    return u**3 * (10 + u * (6 * u - 15)), 30 * u**2 * (1 - u) ** 2 / duration


def match(old, new):
    # Equal masses. Keep the target in its native order, including its impulse queue.
    def distance(x, y):
        return (x * x).sum(1)[:, None] + (y * y).sum(1) - 2 * x @ y.T

    axes = np.array([1, 1, 0.84], "f")
    cost = distance(new[:, :3] * axes, old[:, :3] * axes)
    cost += 0.009 * distance(new[:, 3:6], old[:, 3:6])
    cost += 0.046 * (new[:, 6, None] - old[:, 6]) ** 2
    cost += 0.04 * np.log(new[:, 8, None] / old[:, 8]) ** 2
    # The static material coordinates also drive refraction and queue placement.
    cost += 0.032 * distance(REST, old[:, 10:])
    return linear_sum_assignment(cost)[1]


def radius(p, v):
    d = p - p.mean(0)
    r = math.sqrt(float((d * d).sum()) / len(d) + 1e-10)
    return r, float((d * v).sum()) / (len(d) * r)


def coast(state, speed, age, tau):
    decay = math.exp(-age / tau)
    old = state.copy()
    old[:, :3] += speed * (tau * (1 - decay))
    old[:, 3:6] *= decay
    old[:, 7] *= math.exp(-age / 0.12)
    return old, speed * decay


def carry(cut, live, tangent, now, preview):
    """Use display tangents only for transport. The solver's velocity stays physical."""
    origin, speed = cut.visible
    age = max(0.0, now - cut.request)
    old, velocity = coast(origin, speed, age, 0.115 if cut.kind == "seek" else 0.18)
    if live is None:
        if preview is not None:
            # Measured low and high band energy before the full masked analysis arrives.
            bass, air = preview
            if cut.preview_at is None:
                cut.preview_at = now
            gain = phase(now - cut.preview_at, 0.105)[0]
            space = old[:, 10] if old.shape[1] > 10 else U
            old[:, 7] += gain * 0.27 * ((1 - space) * bass + (1 + space) * air)
            cut.preview = old[:, 7]
        return old, velocity, 0.0
    if old.shape[1] == 10:
        old = np.column_stack((old, REST))
    if cut.match is None:
        if cut.preview is not None:
            # Preserve the last preview light through the handover.
            cut.after = cut.preview
        idx = match(old, live)
        dist = float(np.linalg.norm(old[idx, :3] - live[:, :3])) / math.sqrt(len(old))
        scale = radius(live[:, :3], tangent)[0]
        low, extra = (0.51, 0.36) if cut.kind == "track" else (0.17, 0.23)
        length = low + extra * min(1.0, dist / max(0.1, scale))
        cut.match = now, length, idx
    begin, length, idx = cut.match
    dt = max(0.0, now - begin)
    if dt >= length:
        return live, tangent, 1.0
    old, velocity = old[idx], velocity[idx]
    w, dw = phase(dt, length)
    a, b = old[:, :3], live[:, :3]
    pose = old.copy()
    pose[:, :10] += w * (live - old[:, :10])
    pose[:, 10:] += w * (REST - old[:, 10:])
    pos = pose[:, :3]
    vel = (1 - w) * velocity + w * tangent + dw * (b - a)
    # Bound cancellation at crossings, including the derivative on interruption.
    r, dr = radius(pos, vel)
    ra, da = radius(a, velocity)
    rb, db = radius(b, tangent)
    target = ra + w * (rb - ra)
    rate = (1 - w) * da + w * db + dw * (rb - ra)
    amount = math.tanh((target / r - 1) / 0.22)
    delta = pos - pos.mean(0)
    pos += (0.22 * amount) * delta
    vel += (0.22 * amount) * (vel - vel.mean(0)) + ((1 - amount**2) * (rate - target * dr / r) / r) * delta
    # New impulses arrive independently of the slower body.
    fast = phase(dt, 0.074)[0]
    prior = old[:, 7] if cut.after is None else cut.after[idx] * math.exp(-dt / 0.12)
    pose[:, 7] = prior + fast * (live[:, 7] - prior)
    return pose, vel, w
