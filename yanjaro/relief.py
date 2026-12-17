"""One libmpv clock. No device input, URLs, background library scan or disk cache."""

import math
import os
from concurrent.futures import ThreadPoolExecutor
from subprocess import DEVNULL, PIPE, Popen
from threading import Event
from time import monotonic

from PySide6.QtCore import Property, QObject, Qt, Signal, Slot

from .surface import Snapshot, Surface
from .native import CHILD, WINDOWS, open_media, read_block, which

VERSION = "phrasing-01"
PAGE, PAD, RATE, HOP, WIN = 20, 5, 24000, 600, 2048
QUIET = [0.0] * 8


def sector(profile):
    """Signed Camelot sector. Reuse actual multi-window evidence from the DSP index."""
    from .atmosphere import fifths

    q = profile.quality if profile else {}
    pos = fifths(q.get("tonic"), q.get("mode"))
    if pos is None or not (
        q.get("key_score", 0) >= 0.32 and q.get("agreement", 0) >= 0.55 and q.get("segments", 0) >= 2
    ):
        return 0
    return (1 + (7 + round(pos * 12)) % 12) * (-1 if q["mode"] == "minor" else 1)


def signature(profile):
    """Fixed visual calibration for the aggregate DSP profile, independent of the library."""
    if profile is None or "timbre" not in profile.features:
        return []
    q, f = profile.quality, profile.features
    t = f["timbre"]
    clipped = q.get("clipped", 0.0)
    if not isinstance(clipped, (int, float)) or not 0 <= clipped <= 1:
        return []
    trust = max(0.0, min(1.0, q["coverage"] / 0.8)) * (1 - min(1.0, clipped * 6))
    # Keep gain out. Inputs are frequency, ratios, events/s, dB *range*, not level.
    scales = (
        (q["centroid"], 1450, 620),
        (q["bass"], 0.23, 0.102),
        (q["onsets"], 3.72, 1.33),
        (q["dynamics"], 11, 5.2),
        (q["beat"], 0.45, 0.22),
        (t[27], 0.84, 0.57),
        (t[12:24].mean(), 0.36, 0.12),
        (t[1], 0.016, 0.32),
        (f["harmony"][0], 0.606, 0.108),
        (f["rhythm"][-1], 0.205, 0.138),
    )
    if not all(math.isfinite(x) for x, _, _ in scales) or not math.isfinite(trust):
        return []
    return [trust] + [math.tanh((float(x) - origin) / width) * trust for x, origin, width in scales]


def first_light(pcm):
    """Two measured envelopes from the verified page, before HPSS and simulation."""
    import numpy as np

    # Mean and first difference separate broad, overlapping energy bands.
    x = pcm[: len(pcm) // HOP * HOP].reshape(-1, HOP, 2)
    if not len(x):
        return ()
    a = x[:, 1:] + x[:, :-1]
    b = x[:, 1:] - x[:, :-1]
    levels = np.stack((np.mean(a * a, (1, 2)), np.mean(b * b, (1, 2))), axis=1)
    levels = np.sqrt(levels)
    levels = levels / (levels + [0.19, 0.044])
    for i in range(1, len(levels)):
        levels[i] = levels[i - 1] + (levels[i] - levels[i - 1]) * 0.32
    return levels.tolist()


def decode(
    source,
    page,
    cancel,
    verified=None,
    style=None,
    duration=0,
    scores=None,
    preview=None,
):
    from hashlib import sha256

    import numpy as np

    from .local import stamp
    from .openmusic.motion import build

    path, original, digest = source
    if cancel.is_set() or path.is_symlink() or stamp(path) != original:
        raise InterruptedError
    start = max(0, page * PAGE - PAD)
    length = (page + 1) * PAGE + PAD - start
    # Hold the same descriptor through verification and decode. No playlist demuxers.
    with open_media(path) as f:
        info = os.fstat(f.fileno())
        if (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns) != original:
            raise InterruptedError
        identity = (original, info.st_ctime_ns, digest)
        # Windows ctime can be creation time. Never reuse that as a change token.
        if WINDOWS or verified is None or identity not in verified:
            h = sha256()
            for block in iter(lambda: f.read(256 * 1024), b""):
                if cancel.is_set():
                    raise InterruptedError
                h.update(block)
            if h.hexdigest() != digest or cancel.is_set():
                raise InterruptedError
            if verified is not None:
                verified.append(identity)
                del verified[:-3]

        def read(start, length, rate=RATE, channels=2):
            os.lseek(f.fileno(), 0, os.SEEK_SET)
            ffmpeg = which("ffmpeg")
            if not ffmpeg:
                raise OSError("Missing FFmpeg")
            # fd: on Windows gets the same seekable file via inherited standard input.
            handles = dict(stdin=f) if WINDOWS else dict(pass_fds=(f.fileno(),))
            cmd = [
                ffmpeg,
                "-nostdin",
                "-loglevel",
                "error",
                "-threads",
                "1",
                "-protocol_whitelist",
                "fd" if WINDOWS else "file",
                "-format_whitelist",
                "mp3,wav,flac,ogg,mov,aac,matroska,aiff,asf,ape,wv",
                "-ss",
                str(start),
                "-i",
                "fd:" if WINDOWS else f"/proc/self/fd/{f.fileno()}",
                "-t",
                str(length),
                "-vn",
                "-sn",
                "-dn",
                "-ac",
                str(channels),
                "-ar",
                str(rate),
                "-f",
                "f32le",
                "pipe:1",
            ]
            pcm = bytearray()
            with Popen(cmd, **handles, **CHILD, stdout=PIPE, stderr=DEVNULL) as proc:
                try:
                    deadline = monotonic() + 30
                    while True:
                        if cancel.is_set() or monotonic() > deadline:
                            raise InterruptedError
                        block = read_block(proc.stdout, cancel)
                        if block is None:
                            continue
                        if not block:
                            break
                        if len(pcm) + len(block) > (length + 1) * rate * channels * 4:
                            raise ValueError("oversized page")
                        pcm.extend(block)
                    if proc.wait(timeout=2) or not pcm or stamp(path) != original:
                        raise ValueError("decode")
                finally:
                    if proc.poll() is None:
                        proc.kill()
            return np.frombuffer(pcm, "<f4")

        pcm = read(start, length).reshape(-1, 2)
        if preview is not None and not cancel.is_set():
            preview(first_light(pcm))
        if style is None:
            return build(pcm, RATE, cancel)
        from dataclasses import replace

        from .openmusic.matter import simulate, structure

        # A compact score for ordinary songs, never a second full-rate PCM copy.
        # Longer recordings retain bounded, overlapping local phrase analysis.
        score = None
        if scores is not None and 0 < duration <= 600:
            if digest not in scores:
                scores[digest] = structure(read(0, math.ceil(duration), 6000, 1), cancel, digest)
                if len(scores) > 3:
                    del scores[next(iter(scores))]
            score = scores[digest]
    if stamp(path) != original or cancel.is_set():
        raise InterruptedError
    motion = build(pcm, RATE, cancel)
    return replace(motion, material=simulate(motion, style, score, start, cancel))


def prepare(work, page, cancel, verified, scores, preview=None):
    # Keep numerical imports and track calibration off the GUI thread.
    from .openmusic.matter import voice

    source, profile, character = work
    style = voice(signature(profile), character)
    length = profile.quality["duration"] if profile else 0
    return decode(source, page, cancel, verified, style, length, scores, preview)


class PageRequest(Event):
    """Cancellation also wakes a speculative solver. A seek promotes it in place."""

    def __init__(self, ahead):
        super().__init__()
        self.ahead = ahead


class Accompaniment(QObject):
    changed = Signal()
    sampleReady = Signal()
    finished = Signal(object, object, object)
    decoded = Signal(object, object, object)

    def __init__(self, studio):
        super().__init__(studio)
        self.studio = studio
        self.c = studio.c
        self.pool = ThreadPoolExecutor(1, "relief")
        self.finished.connect(self.receive, Qt.QueuedConnection)
        self.decoded.connect(self.partial, Qt.QueuedConnection)
        self.c.positionChanged.connect(self.observe)
        self.preview = self.aim = self.recent = None
        self.envelopes = {}
        self.seek_generation = 0
        self.closed = self.available = False
        self.jobs, self.pages = {}, {}
        self._surface = Surface(self)
        self.scores = {}
        self.frame = None
        self.verified = []  # Only the single worker mutates this bounded list.
        self.last = None
        self.bias = 0.0
        self.anchor = monotonic()
        self.owner = None
        self.profile = None
        self.signature = []
        self.key = 0

    @Property(QObject, constant=True)
    def surface(self):
        return self._surface

    def interrupt(self, position=None):
        self.frame = self.preview = None
        self.last = None
        self.aim = (position, monotonic()) if position is not None else None
        self.status(False)
        if position is not None:
            self.seek_generation += 1
        self.surface.interrupt("track" if position is None else "seek")

    @Slot(object, object, object)
    def partial(self, key, event, result):
        if not event.is_set() and key in self.jobs and self.jobs[key][0] is event:
            self.envelopes[key] = result
            self.sampleReady.emit()

    def observe(self):
        p = self.c.player.state
        sample = tuple(p.get(k) for k in ("position", "paused", "speed", "buffering", "loaded", "seeking"))
        if sample != self.last:
            now = monotonic()
            bias = 0.0
            if (
                self.last
                and sample[1:] == self.last[1:]
                and p["loaded"]
                and not (p["paused"] or p.get("buffering") or p.get("seeking"))
            ):
                speed = p.get("speed", 1.0)
                age = min(0.24, now - self.anchor)
                error = self.last[0] + age * speed + self.bias * math.exp(-age / 0.14) - sample[0]
                # Preserve the displayed position across small mpv corrections.
                # Larger gaps, seeks and transport changes establish a new origin.
                if abs(error) < 0.105 * speed:
                    bias = error
            self.anchor, self.last, self.bias = now, sample, bias

    @Slot(result=float)
    def navigationTime(self):
        return monotonic()

    def clock(self):
        p = self.c.player.state
        pos = max(0.0, p["position"])
        if p["loaded"] and not (p["paused"] or p.get("buffering") or p.get("seeking")):
            age = min(0.24, monotonic() - self.anchor)
            pos += age * p.get("speed", 1.0) + getattr(self, "bias", 0.0) * math.exp(-age / 0.14)
        return max(0.0, pos)

    @Property(bool, notify=changed)
    def measured(self):
        return self.available

    def status(self, value):
        if self.available != value:
            self.available = value
            self.changed.emit()

    @Slot()
    def clear(self):
        for event, job in self.jobs.values():
            event.set()
            job.cancel()
        self.jobs.clear()
        self.envelopes.clear()
        self.preview = self.aim = self.recent = None
        self.surface.visible = self.surface.locked = None
        self.surface.interrupt("track")
        self.scores = {}
        self.frame = None
        self.verified = []
        self.pages.clear()
        self.owner = None
        self.profile = None
        self.signature = []
        self.key = 0
        self.status(False)

    def close(self):
        self.closed = True
        self.surface.close()
        self.clear()
        self.pool.shutdown(wait=True, cancel_futures=True)

    @Slot(object, object, object)
    def receive(self, key, event, job):
        if event.is_set():
            return
        self.jobs.pop(key, None)
        self.envelopes.pop(key, None)
        self.pages[key] = None if job.exception() else job.result()
        self.sampleReady.emit()

    def schedule(self, sources, current=None):
        # A session only holds pages for the current/next entry. No persisted sidecar.
        for key in self.jobs.keys() - sources.keys():
            event, job = self.jobs.pop(key)
            event.set()
            job.cancel()
            if hasattr(self, "envelopes"):
                self.envelopes.pop(key, None)
        for key in self.pages.keys() - sources.keys():
            del self.pages[key]
        for key, work in sources.items():
            if key in self.jobs and key == current:
                self.jobs[key][0].ahead = False
            if key not in self.pages and key not in self.jobs:
                event = PageRequest(key != current)

                def preview(values, k=key, e=event):
                    if not e.is_set():
                        self.decoded.emit(k, e, values)

                job = self.pool.submit(prepare, work, key[-1], event, self.verified, self.scores, preview)
                self.jobs[key] = event, job
                job.add_done_callback(lambda future, k=key, e=event: self.finished.emit(k, e, future))

    @Slot(result="QVariantList")
    def atPlayer(self):
        c, s = self.c, self.studio
        pos = self.clock()
        self.frame = self.preview = None
        local = getattr(c.api, "visual_source", None)
        if (
            self.closed
            or c.suspended
            or not c._state["local"]
            or not local
            or c.capabilities.analysis not in ("consent", "licensed-offline")
            or s.pin
        ):
            if self.owner:
                self.clear()
            return [pos] + QUIET
        if self.owner is not c.api:
            self.clear()
            self.owner = c.api
        # Keep prefetched pages through libmpv's stop / file-loaded gap.
        if not c.player.state["loaded"] or c._state["loading"]:
            self.status(False)
            return [pos] + QUIET
        if self.aim is not None:
            target, issued = self.aim
            # A restart from the penultimate seek can arrive first.
            if c.player.state.get("seeking") or (
                monotonic() - issued < 0.5
                and (getattr(c.player, "_seeking", False) or abs(pos - target) > 0.32)
            ):
                return [pos] + QUIET
            self.aim = None
        key = c._state["currentId"]
        source = local(key)
        if not source:
            self.clear()
            return [pos] + QUIET

        profile = getattr(c.api, "sounds", {}).get(key)
        if profile is not self.profile:
            self.profile, self.signature = profile, signature(profile)
            self.key = sector(profile)
        static = [pos] + QUIET + self.signature
        if self.signature:
            static += [0.0] * 35 + [self.key]
        if s.settings["reduced"] or not s.settings["adapt"]:
            if self.jobs or self.pages:
                self.schedule({})
            self.status(False)
            return static

        # The in-memory key includes the extractor revision and page geometry.
        def job(src, k):
            return (
                src,
                getattr(c.api, "sounds", {}).get(k),
                getattr(c.api, "characters", {}).get(k),
            )

        def page(work, n):
            src, sound, character = work
            return (
                src[2],
                src[1],
                VERSION,
                getattr(sound, "model", None),
                character,
                RATE,
                HOP,
                WIN,
                PAGE,
                PAD,
                n,
            )

        n = int(pos // PAGE)
        active = job(source, key)
        i = page(active, n)
        wanted = {i: active}
        duration = c.player.state["duration"]
        if duration > (n + 1) * PAGE and (n + 1) * PAGE - pos < 5:
            wanted[page(active, n + 1)] = wanted[i]
        if n and pos - n * PAGE < 1 and page(active, n - 1) in self.pages:
            wanted[page(active, n - 1)] = wanted[i]
        j = c.queue_index + 1
        if 0 < j < len(c.queue) and not c.shuffle_enabled:
            next_key = c.queue[j]["id"].split(":")[0]
            nxt = local(next_key)
            if nxt:
                following = job(nxt, next_key)
                wanted[page(following, 0)] = following
        # Retain exactly one completed return page of this recording, never a speculative job.
        if self.recent != i and self.recent in self.pages and self.recent[:-1] == i[:-1]:
            self.return_page = self.recent
        self.recent = i
        back = getattr(self, "return_page", None)
        if back in self.pages and back[:-1] == i[:-1]:
            wanted[back] = active
        # A seek must not queue behind a speculative next track.
        # Preserve ready neighbours, even while a cold page is being fetched.
        self.schedule(
            wanted if self.pages.get(i) else {k: v for k, v in wanted.items() if k == i or k in self.pages},
            i,
        )
        current = self.pages.get(i)
        self.status(current is not None)
        origin = max(0, n * PAGE - PAD)
        if not current:
            data = self.envelopes.get(i)
            if data:
                at = min(len(data) - 1, max(0.0, (pos - origin) * RATE / HOP))
                a = int(at)
                self.preview = tuple(
                    x + (y - x) * (at - a) for x, y in zip(data[a], data[min(a + 1, len(data) - 1)])
                )
            return static
        self.frame = Snapshot(pos, current.material, pos - origin)
        values = current.scene(pos - origin)
        light = current.light(pos - origin, origin)
        previous = self.pages.get(page(active, n - 1))
        if previous:
            blend = min(1.0, (pos - n * PAGE) * 2)
            start = max(0, (n - 1) * PAGE - PAD)
            if blend < 1:
                self.frame = Snapshot(
                    pos,
                    current.material,
                    pos - origin,
                    previous.material,
                    pos - start,
                    blend,
                )
            old = previous.scene(pos - start)
            # An onset belongs to the page in which it was heard. Do not mix
            # timestamps or switch a running exposure midway through its tail.
            if pos - n * PAGE < 0.5 and (not light or light[0] < n * PAGE):
                prior = previous.light(pos - start, start)
                light = prior if prior and prior[0] < n * PAGE else []
            values = [a + (b - a) * blend for a, b in zip(old, values)]
        return [pos] + values[:8] + (self.signature or [0.72] + [0.0] * 10) + values[8:] + [self.key] + light
