"""Causal audio profile and internal tractions, adapted from the owner's Sareo Phrasing."""

import numpy as np
from scipy.signal import lfilter


def profile(bands, energy, ringing, dt):
    """Separate articulation from the energy that will carry it. One row per audio hop."""

    def follow(x, tau):
        a = -np.expm1(-dt / tau)
        return lfilter([a], [1, a - 1], x - x[0], axis=0) + x[0]

    def unit(x):
        return x / np.maximum(1e-10, np.linalg.norm(x, axis=1, keepdims=True))

    b = unit(bands)
    memory = unit(follow(b * energy[:, None], 1.65))
    distance = np.maximum(0, 1 - (memory * b).sum(1))
    breaks = follow(-np.expm1(-9 * distance), 0.32)
    short = follow(energy, 0.57)
    gaps = follow(np.maximum(short - energy, 0), 0.68)
    held = (1 - breaks) * np.exp(-8 * gaps)
    sub, bass, low, middle, *upper = (b * b).T
    body = sub + bass
    balance = np.tanh(2.2 * (body - sum(upper) - 0.19))
    slip = (0.32 + 0.68 * held) * (0.50 + 0.70 * ringing - 0.36 * balance)
    twist = (0.24 + 0.76 * (1 - held)) * (0.35 + 0.83 * balance)
    lift = np.tanh(3.2 * (short - follow(energy, 2.45)) + 1.15 * (balance - follow(balance, 2.45)))
    register = np.tanh(2.4 * (sub - bass) + 1.25 * (middle - low))
    drift = register * (0.25 + 0.54 * body + 0.25 * held)
    level = energy * (b.sum(1) > 0)
    # Keep the carrier separate so a counterfactual phrase cannot exchange dynamics or hits.
    rows = follow(np.c_[slip, twist, lift, drift] * level[:, None], 0.36)
    carrier = follow(level, 0.36)
    # A quiet gap brakes the flow. A sustained spectrum can coast through an attack.
    release = follow(np.clip((short - energy) / (short + 0.06), 0, 1), 0.145)
    drag = 3.8 * release * (1 - 0.5 * held) - 1.15 * follow(held * ringing, 0.36)
    return np.c_[rows / np.maximum(carrier[:, None], 1.0e-7), carrier, drag].astype("f")


def traction(rest, axis, rows):
    """Advect a slow load in the solver's material frame, away from the render loop."""
    c, s = np.cos(axis[:, None]), np.sin(axis[:, None])
    x, y, z = (rest - rest.mean(1, keepdims=True)).transpose(2, 0, 1)
    u, y = x * c + y * s, y * c - x * s
    slip, twist, lift, drift = rows[:, :4].T[:, :, None]
    front = np.tanh(1.7 * z + 0.41 * y)
    side = np.tanh(1.7 * u)
    bend = np.tanh(2.1 * (u * u - 0.30))
    edge = np.tanh(1.65 * y)
    fx = slip * front - twist * y * side + lift * np.tanh(u + z) + drift * edge
    fy = (
        slip * bend + twist * side * front - lift * np.tanh(y - 0.5 * z) + drift * (0.78 * side + 0.52 * bend)
    )
    fz = -0.75 * slip * side + twist * bend + lift * side * np.tanh(y) - drift * edge * side
    force = np.stack((fx * c - fy * s, fy * c + fx * s, fz), axis=2)
    force -= force.mean(1, keepdims=True)
    return force * rows[:, 4, None, None]


def internal(p, force, order):
    """Remove rigid motion and dilation at the actual pose, before inverse mass.

    force is a centred force, not an acceleration. Its net force and torque
    equal the mass-weighted sums of the resulting acceleration. Consequently
    the origin may be shifted to the centroid even with unequal inertia.
    """
    q = p - p.mean(0)
    gram = q.T @ q
    moment = q.T @ force
    norm = gram.trace() + 1e-10
    skew = moment - moment.T
    x, y, z = np.linalg.solve(norm * IDENTITY - gram, (skew[1, 2], skew[2, 0], skew[0, 1]))
    k = moment.trace() / norm
    # Subtract k*q and omega cross q in a single product.
    relative = force - q @ np.array(((k, z, -y), (-z, k, x), (y, -x, k)))
    peak2 = np.max(np.sum(relative * relative, axis=1))
    return relative * ((1 - 0.72 * order) * 4.3 / np.sqrt(1 + peak2 / 1.1))


IDENTITY = np.eye(3)
