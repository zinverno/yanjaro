"""Finite-memory material in song time. Only the licensed local decoder calls this."""

from dataclasses import dataclass

import numpy as np
from scipy import fft, ndimage

from .motion import HZ
from .phrases import Alignment, agreement, temporal
from .phrasing import internal, traction

DT = 1 / HZ
PUSH_TAIL = 0.32
N = 64
# Low-discrepancy material coordinates, common to every track. They also
# identify which bit of the outgoing volume to inherit across a track change.
j = np.arange(N) + 0.5
U = 2 * j / N - 1
V = 2 * np.mod(j * 0.61803398875, 1) - 1
Z = 2 * np.mod(j * 0.41421356237, 1) - 1


def voice(signature, character):
    """Use only the calibrated heads admitted by character.predict, never the labels."""
    trust, *axes = signature or [0.65] + [0.0] * 10

    def axis(estimate):
        if not estimate:
            return 0.0
        certainty = (1 - estimate.radius) * min(1, character.dsp_coverage * 1.4)
        return estimate.value * certainty * (0.6 if character.caution else 1)

    return (*axes, axis(character and character.valence), axis(character and character.activation), trust)


def smooth(a, seconds, hz=HZ):
    return ndimage.gaussian_filter1d(a, hz * seconds, axis=0, truncate=3)


def structure(pcm, cancel, digest=None):
    """Quarter-second song context. Repeated spectral sequences, not lyric labels."""
    sr, step, size = 6000, 1500, 2048
    windows = np.lib.stride_tricks.sliding_window_view(np.pad(pcm, size // 2), size)[::step]
    freq = fft.rfftfreq(size, 1 / sr)
    bands = np.searchsorted(freq, np.geomspace(36, 2900, 15))
    keep = (freq > 82) & (freq < 1750)
    notes = 12 * np.log2(freq[keep] / 440)
    bins = np.eye(12, dtype="f")[np.round(notes).astype(int) % 12]
    win = np.hanning(size).astype("f")
    spectrum = []
    for i in range(0, len(windows), 192):
        if cancel.is_set():
            raise InterruptedError
        m = np.abs(fft.rfft(windows[i : i + 192] * win, workers=1))
        peaks = np.maximum(0, m[:, keep] - ndimage.uniform_filter1d(m[:, keep], 13))
        spectrum.append(np.c_[np.sqrt(np.add.reduceat(m * m, bands, axis=1)), peaks @ bins])
    spec = np.concatenate(spectrum)
    energy = np.linalg.norm(spec[:, :15], axis=1)
    gate = np.clip(energy / max(0.001, np.percentile(energy, 95) * 0.17), 0, 1)
    level = np.clip(energy / max(0.001, np.percentile(energy, 96)), 0, 1)
    features = np.log1p(12 * spec / (energy[:, None] + 0.001))
    chrome = spec[:, 15:]
    chrome /= chrome.sum(axis=1, keepdims=True) + 0.001
    # Change of tonal distribution with respect to the surrounding key context.
    harmonic = np.linalg.norm(smooth(chrome, 0.5, 4) - smooth(chrome, 4, 4), axis=1)
    tension = np.tanh(harmonic * 8) * gate
    rich = np.sum(features[:, :15] > 0.75, axis=1) / 15
    a = smooth(features, 0.48, 4)
    boundary = np.tanh(0.21 * np.linalg.norm(a - np.roll(a, 6, axis=0), axis=1))
    boundary[:6] = 0
    # Only preceding sections count. One smoothed descriptor per second and
    # a four-second ordered patch bound the search on long recordings.
    d = a[::4]
    patch = np.lib.stride_tricks.sliding_window_view(np.pad(d, ((3, 0), (0, 0)), mode="edge"), 4, axis=0)
    patch = (patch - d.mean(axis=0)[:, None]).reshape(len(d), -1)
    patch /= np.maximum(0.25, np.linalg.norm(patch, axis=1, keepdims=True))
    recurrence = np.zeros(len(d))
    for k in range(0, len(d), 64):
        if cancel.is_set():
            raise InterruptedError
        corr = patch[k : k + 64] @ patch[: k + 64].T
        corr[np.arange(corr.shape[1])[None, :] > (k + np.arange(len(corr))[:, None] - 9)] = 0
        recurrence[k : k + len(corr)] = corr.max(axis=1)
    repeat = smooth(np.repeat(recurrence, 4)[: len(a)], 1.2, 4)
    body = smooth(level, 1.2, 4)
    development = body - smooth(level, 6, 4)
    rise = np.gradient(body) * 4 if len(body) > 1 else np.zeros_like(body)
    phrase = smooth(
        np.c_[
            body, np.tanh(6 * rise), np.tanh(development * 5), repeat, boundary, tension, rich * gate, gate
        ],
        0.42,
        4,
    ).astype("f")
    return np.c_[phrase, agreement(chrome, phrase), temporal(digest, gate)].astype("f")


def drive(motion, score, start):
    """Separate articulation from the music's slower accumulation and release."""
    low, held, hit, _treble, pitch, _, activity, _ = motion.features.T
    foot, tone, bright, rise, gate, dense, change = motion.phrase.T[:7]
    n = len(low)
    details = np.zeros((n, 9))
    if score is not None:
        times = (start + np.arange(n) * DT) * 4
        level, build, crest, familiar, turn, tension, richness, sounding = (
            np.interp(times, np.arange(len(column)), column) for column in score.T[:8]
        )
        if score.shape[1] > 8:
            details = np.stack(
                [np.interp(times, np.arange(len(column)), column) for column in score.T[8:]], axis=1
            )
    else:
        level = smooth(0.44 * low + 0.56 * held, 0.85)
        build = np.tanh(6 * HZ * np.gradient(level)) if n > 1 else np.zeros(n)
        crest = np.tanh(4 * (level - smooth(level, 3)))
        familiar = np.zeros(n)
        turn, tension, richness, sounding = abs(change), abs(rise), dense, gate
    width = motion.currents[:, 3] if motion.currents is not None else np.zeros(n)
    continuity = smooth(np.minimum(1, held * 1.6) * (1 - hit * 0.5), 0.7)
    articulation = smooth(abs(np.diff(held, prepend=held[0])), 0.46)
    pulse = np.tanh((dense - 0.09) * 5 + 2.4 * articulation)
    sweep = np.tanh(smooth((pitch - 0.45) * tone, 0.65) * 5 + rise * 1.8 + change)
    # A calm interval can actually be still. There is no clock-driven oscillator.
    active = np.minimum(activity, sounding + 0.12 * gate)
    # Fast, irregular trains weaken coherence. Never use an affect estimate for an attack.
    details[:, 0] *= 1 - 0.64 * smooth(abs(hit - smooth(hit, 0.3)), 0.56).clip(0, 1)
    details[:, 5:] *= active[:, None]
    return np.column_stack(
        (
            active,
            foot,
            tone,
            bright,
            pulse,
            sweep,
            width,
            level,
            build,
            crest,
            familiar,
            turn,
            tension,
            richness,
            continuity,
            details,
        )
    )


def equilibrium(d, style):
    """Fold a three-dimensional patch with two free tangents and an independent depth."""
    air, bass, pace, span, beat, grain, change, tilt, focus, scatter, val, arousal, _ = style
    (
        _active,
        foot,
        tone,
        bright,
        pulse,
        sweep,
        width,
        level,
        build,
        crest,
        repeat,
        turn,
        tension,
        rich,
        held,
    ) = d[:, :15].T
    order = d[:, 15]
    va, ar, dv, da = d[:, -4:].T
    val = val + 0.53 * va + 0.18 * dv
    arousal = arousal + 0.5 * ar + 0.14 * da
    # Distinct forces at both ends of a phrase. Sustained overtones wind the
    # rear plane while a dense passage pulls the nearer sheet across it.
    angle = (
        0.76 * tilt - 0.55 * pace + 0.35 * air + 0.53 * sweep + 0.36 * build + 0.4 * val - 0.37 * tension
    )
    reach = 1.02 + 0.21 * span + 0.19 * beat + 0.24 * held - 0.17 * arousal + 0.19 * width
    opening = (
        0.16 + 0.18 * change + 0.18 * focus + 0.37 * width + 0.23 * turn + 0.24 * tension + 0.23 * crest
    )
    twist = 0.58 + 1.25 * scatter - 1.06 * bass + 1.05 * bright + 0.82 * sweep + 0.77 * pulse
    bend = 0.7 * air - 0.88 * grain + 1.12 * val + 0.65 * repeat + 0.73 * build - 0.71 * foot
    pitch = 0.42 * beat + 0.46 * tilt + 0.88 * (rich - 0.5) + 0.78 * crest - 0.59 * sweep
    # Unwind some of the long-axis shear before radial transport.
    reach = reach * (1 - 0.23 * order)
    opening = opening + 0.17 * order + 0.12 * da
    phi = U * twist[:, None] * 1.47 + V * pitch[:, None] + (tone + bright - 0.6)[:, None]
    radial = (0.36 + 0.23 * level + 0.21 * scatter + 0.11 * arousal)[:, None] * V + opening[
        :, None
    ] * np.tanh(4 * V) * 0.68
    arc = np.sin(U * 2.85 + 0.9 * V)
    x = U * reach[:, None] + 0.22 * Z + 0.38 * np.sin(phi) * radial - 0.16 * arc * pulse[:, None]
    y = radial * np.cos(phi) + (U * U - 0.33) * bend[:, None] + 0.18 * Z + 0.21 * arc * sweep[:, None]
    z = (0.45 + 0.2 * bass) * Z + radial * np.sin(phi) + 0.35 * U * bright[:, None]
    # The outer wings can return behind the core. No left/right ordering.
    theta = angle[:, None] + 0.59 * U * bend[:, None] + 0.45 * Z * twist[:, None] + 0.34 * V * turn[:, None]
    c, s = np.cos(theta), np.sin(theta)
    return np.stack((x * c - y * s, y * c + x * s, z), axis=2), angle


def impacts(motion):
    """Keep contrast and spacing. A sustained loud signal alone has no impulse."""
    low, _, attack, high = motion.features.T[:4]
    leaders = {round(sec * HZ): power for sec, power, _ in motion.accents}
    events = {}
    for i, power, site, travel, _, decay in motion.events:
        bass = max(0.0, float(low[i] - low[max(0, i - 6)]))
        contrast = max(0.0, float(attack[i] - attack[max(i - 22, 0) : max(1, i)].mean()))
        gain = power * (0.1 + 0.68 * bass + 0.48 * contrast) * (1 - 0.6 * high[i])
        force = min(1.32, 0.64 * gain + 0.91 * leaders.get(i, 0))
        if force > 0.055:
            events[i] = (force, site, travel, decay)
    return events


@dataclass(frozen=True)
class Material:
    hz = HZ
    states: np.ndarray
    controls: np.ndarray

    def sample(self, sec):
        """Every hop is a checkpoint. Position uses the simulated tangent."""
        t = min(len(self.states) - 1, max(0.0, sec * HZ))
        i = int(t)
        if i + 1 == len(self.states):
            return self.states[i].copy()
        a, b = self.states[i : i + 2]
        t -= i
        out = a + (b - a) * t
        out[:, :3] = (
            a[:, :3]
            + (b[:, :3] - a[:, :3]) * t * t * (3 - 2 * t)
            + DT * t * (1 - t) * ((1 - t) * a[:, 3:6] - t * b[:, 3:6])
        )
        return out

    def tangent(self, sec):
        """Actual derivative of sample(), distinct from the physical velocity."""
        t = min(len(self.states) - 1, max(0.0, sec * HZ))
        i = int(t)
        if i + 1 == len(self.states):
            return self.states[i, :, 3:6]
        a, b = self.states[i : i + 2]
        t -= i
        return (
            (b[:, :3] - a[:, :3]) * (6 * HZ * t * (1 - t))
            + a[:, 3:6] * (1 - 4 * t + 3 * t * t)
            + b[:, 3:6] * (3 * t * t - 2 * t)
        )


def simulate(motion, style, score, start, cancel, events=None):
    """Damped, weakly compressible flow with distributed travelling pressure."""
    controls = drive(motion, score, start)
    rest, axis = equilibrium(controls, style)
    rows = motion.articulation
    load = traction(rest, axis, rows) if rows is not None and style[-1] > 0 else None
    tail = np.zeros((N, 3))
    events = impacts(motion) if events is None else events
    state = np.empty((len(rest), N, 10), "f")
    _air, bass, pace, span, _beat, _grain, _change, tilt, _focus, _scatter, val, arousal, trust = style
    p = rest[0].copy()
    v = np.zeros_like(p)
    heat = np.zeros(N)
    rotation = np.zeros(N)
    dye = 0.5 + 0.26 * V - 0.17 * Z
    radius = np.full(N, 0.235)
    force = np.zeros((len(rest) + 15, N, 3))
    ramp = np.arange(15)[:, None] * DT
    # Symmetric neighbour weights conserve pairwise force. The spring keeps
    # long integrations bounded, and lets the last note come to rest.
    alignment = Alignment()
    for i, target in enumerate(rest):
        # Let the texture worker regain the GIL between tiny array operations.
        # Only look-ahead pays this cost (up to 600 waits in a padded page).
        if not i % 2 and getattr(cancel, "ahead", False) and cancel.wait(0.0015):
            raise InterruptedError
        if not i % 64 and cancel.is_set():
            raise InterruptedError
        (
            live,
            foot,
            _tone,
            bright,
            pulse,
            sweep,
            width,
            _level,
            build,
            _crest,
            _repeat,
            _turn,
            tension,
            _rich,
            held,
        ) = controls[i, :15]
        order = controls[i, 15]
        va, ar, dv, da = controls[i, -4:]
        state[i, :, :3], state[i, :, 3:6] = p, v
        state[i, :, 6], state[i, :, 7], state[i, :, 8] = dye, heat, radius
        state[i, :, 9] = rotation
        x, y, z = p.T
        if i in events:
            power, site, travel, decay = events[i]
            angle = 2.2 * (site - 0.42) + 1.2 * sweep + 0.8 * bright + travel + 0.73 * tilt
            axis = np.array([np.cos(angle), np.sin(angle), 0.64 - 1.6 * foot])
            # Freeze a patch in the moving fluid, with the local velocity as
            # part of its heading. Each neighbour receives the force once.
            at = (0.55 * sweep + 0.72 * site - 0.36) * U + (foot - 0.46) * Z + (0.43 - 1.2 * bright) * V
            w = np.exp(2.7 * at)
            w /= w.sum()
            axis += 0.57 * (w @ v)
            axis /= np.linalg.norm(axis) + 1e-8
            rel = p - w @ p
            along = rel @ axis
            normal = rel - along[:, None] * axis
            side = np.sum(normal * normal, axis=1)
            packet = np.exp(-2.2 * side - 0.55 * along * along)
            t = ramp - 0.18 * np.clip(0.45 + along * 0.63, 0, 1)
            envelope = np.exp(-(((t - 0.05) / (0.032 + 0.054 * decay)) ** 2)) * (t >= 0)
            shove = (2.65 * normal + 0.62 * axis + 0.72 * np.cross(axis, rel)) * packet[:, None]
            force[i : i + 15] += (envelope * (2.85 * power * trust))[:, :, None] * shove
        if live < 0.001 and not force[i].any() and not tail.any():
            v *= 0.86
            p += DT * v
            heat *= 0.86
            continue
        r2 = np.sum(p * p, axis=1)
        w = np.exp((2 * (p @ p.T) - r2[:, None] - r2) * 3.65)
        rho = w.sum(axis=1, keepdims=True)
        pressure = (rho * p - w @ p) * (0.75 + 0.26 * bass + 0.42 * foot + 0.21 * ar + 0.22 * da)
        inertia = 1 / (0.8 + 0.036 * rho)
        shear = (w @ v) / rho - v
        drag = 3.6 + 1.4 * held - 0.62 * arousal
        stiffness = max(4.5, 11 + 4.3 * pace + 4 * pulse + 3.6 * arousal)
        spin = (0.72 + width + 0.57 * build) * np.column_stack(
            (-y + z * sweep, x + 0.68 * z, -0.68 * y - x * sweep)
        )
        coupling = 2.4 + 0.84 * held + 0.87 * foot - 0.69 * ar
        drag -= 0.46 * ar
        if not i % 4:
            alignment.force = alignment.update(p, order, controls[i, 16:20])
        spin *= 1 - 0.56 * order
        a = (target - p) * stiffness + pressure + shear * coupling + spin
        push = np.tanh(force[i] * 0.78)
        impulse = push * 0.56 * np.sqrt(inertia)
        instant = impulse
        if load is not None:
            confidence = trust * (1 - 0.72 * order)
            drag += confidence * rows[i, 5]
            a += trust * internal(p, load[i], order) - 0.31 * confidence * rows[i, 4] * spin
            # Only momentum crosses a hop boundary. Light still receives the unsplit packet.
            impulse, tail = (1 - PUSH_TAIL) * impulse + tail, PUSH_TAIL * impulse
        v += live * DT * inertia * (a + alignment.force) + impulse
        damping = np.exp(-DT * drag)
        v *= damping
        p += DT * v
        # A local pressure packet can light the fold immediately. Advect its
        # angular momentum more slowly, before sampling at display cadence.
        rotation += 0.052 * (x * v[:, 1] - y * v[:, 0] - rotation)
        work = np.linalg.norm(shear, axis=1) * 0.84 + np.linalg.norm(push, axis=1)
        # Pressure work for the light uses this hop's full impulse, without its mechanical tail.
        lit = v if load is None else v + damping * (instant - impulse)
        light = np.tanh(work * 1.23 + np.maximum(0, np.sum(-lit * pressure, axis=1)) * 0.26)
        heat += (light - heat) * np.where(light > heat, 0.49, 0.108)
        dye += (
            0.49
            + 0.27 * V
            - 0.24 * z
            + 0.16 * val
            + 0.2 * va
            + 0.09 * dv
            + 0.095 * tension
            + 0.08 * bright
            - dye
        ) * (0.023 * live)
        dye += 0.015 * live * ((w @ dye) / rho[:, 0] - dye)
        radius += (
            0.268
            + 0.026 * span
            + 0.047 * held
            - 0.025 * pulse
            + 0.038 * z
            - 0.024 * heat
            - 0.018 * order
            - radius
        ) * (0.09 * live)
    if not np.isfinite(state).all():
        raise ValueError("invalid material state")
    state.setflags(write=False)
    return Material(state, controls)
