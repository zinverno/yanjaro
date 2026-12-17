"""Visual envelopes for one authorized, bounded PCM page. Adapted from Sareo Flow."""

import math
from bisect import bisect_right
from dataclasses import dataclass

import numpy as np
from scipy import fft, ndimage, signal

from ..relief import HOP, RATE, WIN

HZ = RATE / HOP
COLUMNS = ("low", "sustain", "impact", "spark", "height", "colour", "activity", "contrast")


@dataclass(frozen=True)
class Motion:
    features: np.ndarray
    duration: float
    phrase: np.ndarray
    events: tuple
    layers: np.ndarray
    currents: np.ndarray | None = None
    accents: tuple = ()
    material: object = None
    articulation: np.ndarray | None = None

    def __post_init__(self):
        if self.features.ndim != 2 or self.features.shape[0] == 0 or self.features.shape[1] != len(COLUMNS):
            raise ValueError("bad timeline shape")
        if (
            not math.isfinite(self.duration)
            or self.duration <= 0
            or abs(self.duration * HZ - len(self.features)) > 1.01
        ):
            raise ValueError("invalid duration")
        if not np.all(np.isfinite(self.features)) or self.features.min() < 0 or self.features.max() > 1:
            raise ValueError("invalid envelopes")
        self.features.setflags(write=False)

        if self.phrase.shape != (len(self.features), 16) or not np.isfinite(self.phrase).all():
            raise ValueError("invalid phrase")
        self.phrase.setflags(write=False)
        if self.layers.shape != (len(self.features), 15) or self.layers.min() < 0 or self.layers.max() > 1:
            raise ValueError("invalid optical layers")
        self.layers.setflags(write=False)
        if self.articulation is not None:
            if self.articulation.shape != (len(self.features), 6) or not np.isfinite(self.articulation).all():
                raise ValueError("invalid articulation")
            self.articulation.setflags(write=False)
        # Uniform-grid monotone Hermite tangents. A peak or a flat interval has
        # zero tangent, so sampling between observations cannot create an onset.
        blocks = [self.features, self.phrase, self.layers]
        if self.currents is not None:
            if self.currents.shape != (len(self.features), 4):
                raise ValueError("invalid currents")
            self.currents.setflags(write=False)
            blocks.append(self.currents)
        values = np.column_stack(blocks).astype("f")
        if not np.isfinite(values).all():
            raise ValueError("invalid light field")
        diff = np.diff(values, axis=0)
        a, b = diff[:-1], diff[1:]
        slopes = np.zeros_like(values)
        np.divide(2 * a * b, a + b, out=slopes[1:-1], where=a * b > 0)
        for key, block in (("_values", values), ("_slopes", slopes)):
            block.setflags(write=False)
            object.__setattr__(self, key, block)

    def scene(self, seconds):
        if not math.isfinite(seconds):
            raise ValueError("invalid time")
        t = min(len(self._values) - 1, max(0.0, seconds * HZ))
        i = int(t)
        j = min(i + 1, len(self._values) - 1)
        u = t - i
        a, b = self._values[i], self._values[j]
        return (
            a * ((1 - u) ** 2 * (1 + 2 * u))
            + b * (u * u * (3 - 2 * u))
            + u * (1 - u) * ((1 - u) * self._slopes[i] - u * self._slopes[j])
        ).tolist()

    def light(self, seconds, origin):
        """A discrete onset must not be interpolated across hops or page seams."""
        n = bisect_right(self.accents, (seconds, math.inf))
        if n:
            at, gain, place = self.accents[n - 1]
            if seconds - at < 0.5:
                return [at + origin, gain, place]
        return []

    def at(self, seconds: float, phrase=False):
        """Subframe interpolation with no mutable playback state. Getter uses O(1) memory."""
        if not math.isfinite(seconds):
            raise ValueError("invalid time")
        p = min(len(self.features) - 1, max(0.0, seconds * HZ))
        i = int(p)
        j = min(i + 1, len(self.features) - 1)

        def read(track):
            return (track[i] + (track[j] - track[i]) * (p - i)).tolist()

        return read(self.features) + (read(self.phrase) if phrase else [])


def _envelope(x, attack, release):
    a = 1 - math.exp(-1 / (HZ * attack))
    r = 1 - math.exp(-1 / (HZ * release))
    v = 0.0
    out = []
    for z in x.tolist():
        v += (z - v) * (a if z > v else r)
        out.append(v)
    return np.array(out, np.float32)


def _median(rows):
    # Feed the rolling 1D implementation. The halos isolate adjacent rows
    # and precisely reproduce the old nearest-edge 15-bin HPSS masks.
    padded = np.pad(rows, ((0, 0), (7, 7)), mode="edge")
    return ndimage.median_filter(padded.ravel(), size=15).reshape(padded.shape)[:, 7:-7]


def _summary(s, cancel):
    # Overlapped blocks keep working spectral memory independent of track length.
    win = signal.windows.hann(WIN, sym=False).astype("f")
    total = math.ceil(len(s) / HOP)
    pad = np.pad(s, (WIN // 2, WIN // 2))
    frames = np.lib.stride_tricks.sliding_window_view(pad, WIN)[::HOP][:total]
    hz = fft.rfftfreq(WIN, 1 / RATE)
    low = (hz > 28) & (hz <= 158)
    mid = (hz >= 160) & (hz <= 2600)
    bright = (hz > 3000) & (hz <= 10500)
    out = np.empty((total, 7), "f")
    edges = np.searchsorted(hz, [32, 100, 240, 520, 1050, 2100, 4050, 8000])
    bands = np.empty_like(out)
    # Shorter rolling-median calls during look-ahead. Halos and every output
    # hop are identical. A seek drops the wait on the next block.
    block = 48 if getattr(cancel, "ahead", False) else 256
    for start in range(0, total, block):
        if getattr(cancel, "ahead", False):
            cancel.wait(0.005)
        if cancel and cancel.is_set():
            raise InterruptedError
        end = min(total, start + block)
        l = max(0, start - 12)
        h = min(total, end + 12)
        x = frames[l:h]
        mag = np.abs(fft.rfft(x * win, axis=1, workers=1))
        core = mag[start - l : end - l, : edges[-1]]
        bands[start:end] = np.sqrt(np.add.reduceat(core * core, edges[:-1], axis=1))
        # Soft harmonic/percussive mask. It is not instrument separation.
        hp = _median(mag.T).T ** 2
        pp = _median(mag) ** 2
        perc = mag * pp / (pp + hp + 1e-10)
        tonal = (mag - perc)[:, mid] ** 2
        onset = np.maximum(0, np.diff(perc, axis=0, prepend=perc[:1]))
        features = np.column_stack(
            (
                np.linalg.norm(mag[:, low], axis=1),
                np.sqrt(tonal.sum(1)),
                np.linalg.norm(onset, axis=1),
                np.linalg.norm(onset[:, bright], axis=1),
                (tonal * np.log(hz[mid])).sum(1) / (tonal.sum(1) + 1e-8),
                (mag * np.log1p(hz)).sum(1) / (mag.sum(1) + 1e-8),
                np.sqrt((x * x).mean(1)),
            )
        )
        out[start:end] = features[start - l : end - l]
    return out.T, bands


def _events(kick, treble, held, energy, gate):
    # Positive tonal flux can be strong even when the percussive mask is quiet.
    rise = np.maximum(0, held - np.pad(held, (3, 0))[:-3])
    strength = np.maximum(kick, np.maximum(0.8 * treble, 1.65 * rise))
    threshold = ndimage.uniform_filter1d(strength, 17) * 1.18 + 0.105
    peaks = signal.find_peaks(strength, height=threshold, prominence=0.106, distance=5)[0]
    start, polarity = 0.4, 1
    for k, i in enumerate(peaks):
        if gate[i] < 0.4:
            continue
        gap = (peaks[k + 1] - i) / HZ if k + 1 < len(peaks) else 1.35
        # Stop measuring the release at the next attack. A following note
        # can overlap this one but cannot artificially lengthen its tail.
        tail = energy[i : i + max(2, round(min(1.3, gap) * HZ))]
        decay = np.count_nonzero(tail > 0.42 * tail.max()) / HZ
        dry = float(kick[i] / (strength[i] + 1e-6))
        band = float(treble[i] / (0.22 + treble[i] + kick[i]))
        focus = 0.29 + 0.56 * band + 0.14 * float(held[i])
        if not k or i - peaks[k - 1] > 16:
            polarity = 1 if focus < 0.53 else -1
            start = focus
        else:
            start += 0.36 * (focus - start)
        travel = polarity * (0.065 + 0.245 * dry)
        duration = min(0.46, 0.081 + 0.36 * gap)
        # Sustained notes pass to the rear layer. Keep the local focus finite.
        release = min(0.30, 0.072 + 0.32 * decay + 0.13 * (1 - dry))
        power = min(1.0, float(strength[i]) ** 0.72)
        yield int(i), power, start, travel, duration, release


def wave(events, n):
    """Single-pass arrival and local release at 13 fixed sites on the near surface."""
    sites = np.linspace(0, 1, 13)
    field = np.zeros((n, len(sites)), "f")
    for i, power, start, travel, duration, release in events:
        dst = field[i : i + round((duration + release * 6) * HZ)]
        along = np.clip((sites - start) / travel, 0, 1)
        t = np.arange(len(dst))[:, None] / HZ - duration * along
        # Smooth transverse profile outside the finite path. No wrapping.
        spread = np.exp(-(((sites - start - travel * along) / 0.125) ** 2))
        age = np.maximum(t, 0)
        light = (1 - np.exp(-age / 0.018)) * np.exp(-age / release)
        dst += power * spread * light * (1 - 0.5 * along)
    return np.tanh(field * 1.65)


def accents(events, features, level):
    """Keep local leaders only. A treble-only peak or a quiet tail gives no exposure."""
    low, _, impact, treble = features.T[:4]
    candidates = []
    for i, power, focus, *_ in events:
        if i < 10 or power < 0.64 or level[i] < 0.105:
            continue
        floor = impact[max(0, i - 30) : i - 2].mean()
        contrast = impact[i] - floor
        bass = min(0.55, max(0.0, low[i] - low[i - 6]))
        score = 0.48 * power + 0.62 * contrast + 0.48 * bass - 0.245 * treble[i]
        if score < 0.595 or contrast + bass < 0.24:
            continue
        strength = min(1.0, (score - 0.46) * 1.86) * min(1.0, level[i] * 3.2)
        candidates.append((i / HZ, float(strength), float(focus)))
    # _events enforces five hops between peaks. Five neighbours cover 550 ms.
    for j, event in enumerate(candidates):
        if all(
            abs(other[0] - event[0]) >= 0.55 or (other[1], -other[0]) <= (event[1], -event[0])
            for other in candidates[max(0, j - 5) : j + 6]
        ):
            yield event


def openings(low, level, transients):
    """Only a sharp return after a sparse bass history can part the two planes."""

    # The window ends three hops before this frame. Keep the attack out of its own baseline.
    def history(x):
        return ndimage.uniform_filter1d(np.pad(x, (3, 0), mode="edge")[:-3], 60, origin=29, mode="nearest")

    floor = history(low)
    step = low - np.pad(low, (3, 0), mode="edge")[:-3]
    change = np.clip((level - history(level)) * 1.8, 0, 1)
    contrast = np.clip((low - floor - 0.25) * 1.65, 0, 1)
    gain = contrast * np.clip((0.29 - floor) * 5, 0, 1) * np.clip((step - 0.12) * 2.4, 0, 1)
    # Regular kicks can have a low mean in the gaps. A recent comparable
    # bass crest rules out a large return regardless of instantaneous level.
    preceding = ndimage.maximum_filter1d(
        np.pad(low, (5, 0), mode="edge")[:-5], 88, origin=43, mode="nearest"
    )
    gain *= np.clip((low - preceding - 0.12) * 2.4, 0, 1)
    gain *= 0.38 + 0.47 * change + 0.15 * np.clip(transients * 2, 0, 1)
    # Three causal envelopes: the front, the nearby bank and the returning current.
    ages = np.arange(72)[:, None] / HZ - np.array([0, 0.095, 0.201])
    rise = np.clip(ages / [0.100, 0.130, 0.174], 0, 1)
    tail = np.clip((ages - [0.100, 0.130, 0.174]) / [0.72, 0.96, 1.30], 0, 1)
    kernel = rise**2 * (3 - 2 * rise) * (1 - tail**2 * (3 - 2 * tail))
    span = np.zeros((len(low), 3), "f")
    next_allowed = 40
    for i in signal.find_peaks(gain, height=0.28, plateau_size=1)[1]["left_edges"]:
        if i < next_allowed:
            continue
        target = span[i : i + len(kernel)]
        target += kernel[: len(target)] * gain[i]
        next_allowed = i + 56
    return np.tanh(1.47 * span)


def build(samples, rate: int, cancel=None) -> Motion:
    if not isinstance(rate, (int, np.integer)) or rate < 8000 or rate > 384000:
        raise ValueError("unsupported rate")
    a = np.asarray(samples)
    if a.ndim not in (1, 2) or not len(a) or (a.ndim == 2 and not 1 <= a.shape[1] <= 8):
        raise ValueError("bad PCM")
    if a.dtype.kind == "u":
        a = (a.astype("f") - 2 ** (8 * a.dtype.itemsize - 1)) / 2 ** (8 * a.dtype.itemsize - 1)
    elif a.dtype.kind == "i":
        a = a.astype("f") / float(2 ** (8 * a.dtype.itemsize - 1))
    elif a.dtype.kind == "f":
        a = a.astype("f", copy=False)
    else:
        raise ValueError("bad PCM type")
    if not np.isfinite(a).all() or np.max(abs(a)) > 16:
        raise ValueError("nonfinite or unscaled input")
    spread = None
    if a.ndim == 2:
        if a.shape[1] == 2:
            side = (a[:, 0] - a[:, 1]) * 0.5
            size = max(1, round(rate / HZ))
            power = np.add.reduceat(side**2, np.arange(0, len(side), size))
            spread = np.sqrt(power / size)
        a = a.mean(1)
    duration = len(a) / rate
    if rate != RATE:
        d = math.gcd(RATE, rate)
        a = signal.resample_poly(a, RATE // d, int(rate) // d).astype("f", copy=False)
    summary, bands = _summary(a, cancel)
    bass, held, hit, spark, mid, centroid, energy = summary
    peak = max(float(np.quantile(energy, 0.975)), 1e-5)
    gate = np.clip((energy - max(1.0e-5, peak * 0.002)) / (peak * 0.024), 0, 1)
    active = gate > 0.55

    # For a periodic Hann window, sum(w²) = 3N/8. One-sided FFT norms
    # are ~N√(3/16) times RMS. Comparing raw FFT bins to RMS made leakage
    # on a held low note look like repeated attacks after local normalization.
    reference = peak * WIN * math.sqrt(3 / 16)

    def norm(x, lo=0.08, hi=0.98, floor=0.0):
        if not active.any():
            return np.zeros_like(energy)
        if floor:
            x = np.maximum(0, x - floor * reference)
        p, q = np.quantile(x[active], [lo, hi])
        if q <= 1e-8:
            return np.zeros_like(energy)
        return np.clip((x - min(p, 0.92 * q)) / max(q - min(p, 0.92 * q), 1e-7), 0, 1).astype("f") * gate

    def env(x, up, down):
        return _envelope(x, up, down)

    kick = norm(hit, 0.12, 0.988, 0.012)
    dense = ndimage.gaussian_filter1d(kick, 0.62 * HZ)
    light = ndimage.gaussian_filter1d(centroid, 0.65 * HZ)
    level = ndimage.gaussian_filter1d(energy, 0.88 * HZ)
    colour = norm(light + 2.35 * dense + 0.46 * np.log1p(level / peak), 0.07, 0.94)
    # Continuous local change, not a chorus detector.
    vertical = norm(mid, 0.15, 0.87) * np.clip((held / reference - 0.025) / 0.06, 0, 1)
    slow = ndimage.gaussian_filter1d(colour, 2.4 * HZ)
    drift = norm(abs(colour - slow), 0.12, 0.96)
    y = np.column_stack(
        (
            env(norm(bass, floor=0.03), 0.045, 0.28),
            env(norm(held, floor=0.025), 0.115, 0.41),
            env(kick, 0.012, 0.14),
            env(norm(spark, 0.17, 0.993, 0.007), 0.014, 0.092),
            env(vertical, 0.21, 0.23),
            env(colour, 0.92, 1.35),
            env(gate, 0.18, 0.55),
            env(drift, 0.55, 1.4),
        )
    )
    # Preserve order as well as mean timbre. Absolute fractions use the Hann
    # reference of each frame. Causal event taps survive a seek or a missed frame.
    scale = np.maximum(energy, 1e-6) * WIN * math.sqrt(3 / 16)
    sustain = np.clip(held / scale, 0, 1) * gate

    def mean(z, seconds=0.64):
        return ndimage.gaussian_filter1d(z, seconds * HZ, truncate=3)

    def delay(z, frames):
        return np.pad(z, (frames, 0), mode="edge")[: len(z)]

    weight = mean(sustain, 0.22)
    pitch = mean(mid * sustain, 0.22) / np.maximum(weight, 0.001)
    # A signed difference of reliable log-frequency centres, not pitch detection.
    slope = np.tanh((pitch - delay(pitch, 23)) * 3.6) * np.minimum(weight, delay(weight, 23))
    bright = mean((centroid - 6.46) * gate)
    taps = [delay(y[:, 2], j) for j in range(0, 41, 5)]
    phr = np.column_stack(
        (
            mean(np.clip(bass / scale, 0, 1) * gate),
            mean(sustain),
            np.tanh(bright),
            mean(slope, 0.22),
            mean(gate),
            dense,
            np.tanh(bright - delay(bright, 48)),
            *taps,
        )
    )
    # Relative to this page's measured floor. Sustained energy opens a rear
    # surface. A percussive accent can cross it without inflating the silhouette.
    tone = np.clip(held / reference, 0, 1) * gate
    # A relative peak on a nearly stationary chord may only be leakage.
    # Require supporting flux relative to that frame, independent of gain.
    evidence = np.clip((hit + spark) * 7 / scale, 0, 1)
    events = tuple(_events(kick * evidence, norm(spark, 0.17, 0.993, 0.007) * evidence, tone, energy, gate))
    rear = env(np.clip(1.42 * tone, 0, 1), 0.78, 1.58)
    body = env(np.sqrt(tone), 0.15, 0.55)
    field = np.column_stack((rear, body, wave(events, len(y)))).astype("f")
    split = openings(bass / reference, energy / peak, kick)
    width = np.zeros_like(energy)
    if spread is not None:
        side = np.interp(np.arange(len(y)) * (rate / HZ) / size, np.arange(len(spread)), spread)
        width = env(side / np.maximum(0.01 * peak, np.hypot(side, energy)) * gate, 0.55, 1.2)
    currents = np.column_stack((split, width)).astype("f")
    lights = tuple(accents(events, y, energy / peak))
    from .phrasing import profile

    articulation = profile(bands, np.minimum(energy / peak, 1) * gate, sustain, 1 / HZ)
    return Motion(
        np.clip(y, 0, 1).astype("<f4"),
        duration,
        phr.astype("<f4"),
        events,
        field,
        currents,
        lights,
        articulation=articulation,
    )
