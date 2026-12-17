"""Slow material controls. Prepared once in the score worker, never on a frame tick."""

import json
import os
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d


def slow(a, seconds):
    return gaussian_filter1d(a, 4 * seconds, axis=0, truncate=3)


def ramp(x, low, high):
    q = np.clip((x - low) / (high - low), 0, 1)
    return q * q * (3 - 2 * q)


def temporal(digest, gate):
    """Opt-in, local, precomputed musicnn + VGGish research data. No model dependency."""
    out = np.zeros((len(gate), 4), "f")
    root = os.environ.get("SAREO_VOLUME_PROFILES")
    if not root or not digest or len(digest) != 64 or any(x not in "0123456789abcdef" for x in digest):
        return out
    file = Path(root) / (digest + ".json")
    try:
        if file.is_symlink() or not file.is_file():
            return out
        with file.open("rb") as f:
            data = f.read(256 * 1024 + 1)
        if len(data) > 256 * 1024:
            return out
        obj = json.loads(data)
        if obj["version"] != "mtg-va1" or obj["audio"] != digest:
            return out
        first, last, seconds = (float(obj[k]) for k in ("first", "last", "seconds"))
        va = np.asarray(obj["va"], dtype=float)
        if not (
            0 < first < last < seconds
            and abs(seconds - len(gate) / 4) < 1
            and va.ndim == 2
            and va.shape[1] == 4
            and abs(len(va) - len(gate)) <= 4
            and np.isfinite(va).all()
            and np.max(abs(va)) < 16
        ):
            return out
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        return out
    # Keep both the absolute level and the direction, downweight disagreement.
    a, b = va[:, :2], va[:, 2:]
    t = np.arange(len(va)) * 0.25
    usable = 1 - ramp(np.maximum(first - t, t - last), 0, 1.5)
    active = gate[np.minimum(np.arange(len(va)), len(gate) - 1)] * usable
    conf = 1 / (1 + ((a - b) / 1.8) ** 2)
    raw = (a + b - 10) / 8
    level = slow(raw * conf * active[:, None], 1.2)
    trend = level - slow(level, 3.8)
    n = min(len(gate), len(va))
    out[:n] = np.c_[level, np.tanh(7 * trend)][:n] * gate[:n, None]
    return out


def agreement(chroma, phrase):
    """A return or a release can briefly encourage order. A drone cannot sustain it."""
    body, rise, crest, repeat, turn, tension, _rich, gate = phrase.T
    z = slow(chroma, 0.38)
    # Pitch-class distribution on the same fifths cycle, with no change to the key estimator.
    theta = 2 * np.pi * (7 * np.arange(12) % 12) / 12
    harmonics = abs(z @ np.exp(1j * theta[:, None] * np.arange(3, 7)))
    focus = np.linalg.norm(z, axis=1)
    context = slow(z, 1.3)
    stability = np.sum(z * context, axis=1) / (focus * np.linalg.norm(context, axis=1) + 1e-6)
    release = np.maximum(0, slow(tension, 2.1) - tension)
    shift = abs(crest) + abs(rise) + 1.4 * release
    cohesion = ramp(stability, 0.79, 0.992) * (0.42 + 0.58 * ramp(focus, 0.32, 0.54))
    return_score = ramp(repeat, 0.67, 0.91) * ramp(shift, 0.074, 0.32)
    opening = ramp(rise + release, 0.10, 0.39) * ramp(turn, 0.12, 0.43)
    flicker = slow(abs(turn - slow(turn, 1.05)), 0.62)
    evidence = gate * ramp(body, 0.115, 0.41) * cohesion * np.maximum(opening, return_score)
    evidence *= 1 - 0.56 * ramp(flicker, 0.025, 0.089)
    # Hysteresis and fatigue on the complete track, independent of page boundaries.
    amount = np.zeros(len(body))
    memory = strength = 0.0
    opened = False
    for i, signal in enumerate(evidence):
        memory += 0.105 * (signal - memory)
        if signal < 0.26 or memory > 0.45:
            opened = False
        elif signal > 0.68 and memory < 0.34:
            opened = True
        target = signal**0.5 if opened else 0.0
        strength += (target - strength) * (0.47 if target > strength else 0.18)
        amount[i] = strength
    return np.c_[slow(amount, 0.21) * gate, slow(harmonics, 0.73)]


class Alignment:
    """Track moments of the moving mass, including their phase, not a screen orientation."""

    def __init__(self):
        self.memory = np.zeros(4, complex)
        self.force = 0.0

    def update(self, p, amount, support):
        x, y, z = (p - p.mean(0)).T
        radius = np.sqrt(x * x + y * y + 0.025)
        axis = (x + 1j * y) / radius
        cubic = axis * axis * axis
        modes = np.array([cubic, cubic * axis, cubic * axis * axis, cubic * cubic])
        weights = radius / (0.31 + radius) / (1 + 0.48 * z * z)
        self.memory += 0.21 * (modes @ weights / weights.sum() - self.memory)
        amp = abs(self.memory)
        confidence = (amp**2) * np.exp(3.2 * (support - support.mean()))
        direction = (confidence / (confidence.sum() + 0.004) * self.memory.conj() / (amp + 0.045)) @ modes
        # Radial pressure and angular transport. Deeper material turns more slowly.
        flow = axis * (direction.real - 1.08j * direction.imag)
        force = np.column_stack((flow.real, flow.imag, 0.52 * direction.imag))
        force *= ((6.8 * amount) * radius / (radius + 0.26) * (1 + 0.29 * np.tanh(z * 2)))[:, None]
        return force - force.mean(0)
