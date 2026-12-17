"""One bounded Qt texture. The Qt thread only hands over immutable snapshots."""

from concurrent.futures import ThreadPoolExecutor
from time import monotonic
from typing import NamedTuple

from PySide6.QtCore import Property, QObject, Qt, Signal, Slot
from PySide6.QtGui import QImage
from PySide6.QtQml import qmlEngine
from PySide6.QtQuick import QQuickImageProvider


class Snapshot(NamedTuple):
    position: float
    page: object
    seconds: float
    previous: object = None
    old_seconds: float = 0
    weight: float = 1

    def sample(self):
        state = self.page.sample(self.seconds)
        if self.previous is not None:
            u = self.weight
            state += (self.previous.sample(self.old_seconds) - state) * ((1 - u) ** 2 * (1 + 2 * u))
        return state

    def tangent(self):
        v = self.page.tangent(self.seconds)
        if self.previous is not None:
            u = self.weight
            v += (self.previous.tangent(self.old_seconds) - v) * ((1 - u) ** 2 * (1 + 2 * u))
            v += (self.page.sample(self.seconds)[:, :3] - self.previous.sample(self.old_seconds)[:, :3]) * (
                12 * u * (1 - u)
            )
        return v


class Transfer:
    """One epoch. Only the single rendering worker fills the matching plan."""

    def __init__(self, visible, kind, now):
        self.visible = visible
        self.kind = kind
        self.request = now
        self.match = self.preview = self.preview_at = self.after = None


class Request(NamedTuple):
    generation: int
    frame: Snapshot | None
    pos: float
    transition: Transfer | None
    locked: object
    ink: list
    route: float
    pins: list
    mono: bool
    sequence: int
    revision: int
    sample: float
    preview: tuple | None
    speed: float
    gpu: bool
    small: bool


class Delivery(NamedTuple):
    job: Request
    state: object
    tangent: object
    image: QImage
    cost: float
    centres: list
    fraction: float
    source: str


class Texture(QQuickImageProvider):
    """Synchronous return of an implicitly shared image on the GUI thread."""

    def __init__(self):
        super().__init__(QQuickImageProvider.Image)
        self.image = QImage()

    def requestImage(self, key, size, requested):
        size.setWidth(self.image.width())
        size.setHeight(self.image.height())
        return self.image


class Surface(QObject):
    ready = Signal(object)
    rendered = Signal(float, float)
    movingChanged = Signal()

    def __init__(self, clock):
        super().__init__(clock)
        self.clock = clock
        self.texture = Texture()
        self.centres = []
        self.pool = ThreadPoolExecutor(1, "matter")
        self.ready.connect(self.present, Qt.QueuedConnection)
        self.pending = self.pose = self.transition = self.last = None
        self.cost = 0.0
        self.map_sample = None
        self.slow = False
        self.still = None
        self.locked = None
        self.busy = self.closed = False
        self.generation = self.sequence = self.accepted = 0
        self.visible = None
        self.source = "quiet"
        self.fraction = 1.0
        self._moving = False

    @Property(bool, notify=movingChanged)
    def transferring(self):
        return self._moving

    def animate(self, value):
        if self._moving != value:
            self._moving = value
            self.movingChanged.emit()

    def interrupt(self, kind):
        self.generation += 1
        self.last = self.pending = self.still = self.map_sample = None
        self.transition = Transfer(self.visible, kind, monotonic()) if self.visible is not None else None
        self.animate(bool(self.transition))

    @Slot(QObject)
    def attach(self, item):
        engine = qmlEngine(item)
        if engine is not None and not engine.imageProvider("matter"):
            engine.addImageProvider("matter", self.texture)

    @Slot()
    def close(self):
        self.closed = True
        self.pool.shutdown(wait=True, cancel_futures=True)

    @Slot("QVariantList", float, "QVariantList", bool, bool, bool, bool)
    def request(self, ink, route, pins, mono, reduced, gpu, small):
        clock = self.clock
        if self.closed:
            return
        frame = clock.frame if not reduced else None
        identity = clock.c.play_revision
        paused = clock.c.player.state["paused"]
        # Lock only the physical state. The same material can still fan out
        # through a queue or move with the camera while the theme is pinned.
        if clock.studio.pin:
            if self.locked is None:
                self.locked = self.pose
        else:
            self.locked = None
        pos = frame.position if frame else clock.clock()
        now = monotonic()
        if self.last:
            track = identity != self.last[0]
            cut = pos - self.last[2] < -0.115 or pos - self.last[2] > 0.36
            if track or (not self.transition and (cut or bool(frame) != self.last[1])):
                self.interrupt("track" if track else "seek")
            elif (
                self.transition
                and self.transition.match is not None
                and (not frame or now - self.last[3] > 0.17)
            ):
                # A hidden/stalled window has not displayed the missing part of the transfer.
                self.interrupt(self.transition.kind)
        self.last = identity, bool(frame), pos, now
        if reduced or self.locked is not None:
            self.transition = None
            self.animate(False)
        elif self.transition and frame is not None:
            self.animate(True)
        elif self.transition and now - self.transition.request >= 0.95:
            self.animate(False)
        preview = clock.preview if not frame and not reduced else None
        if (not frame or paused) and not self._moving:
            key = (
                identity,
                (frame.position if frame else None),
                ink,
                route,
                pins,
                mono,
                reduced,
                gpu,
                small,
            )
            if key == self.still and (paused or preview is None):
                return
            self.still = key
        else:
            self.still = None
        # On Atlas the local volume covers only the marker's surroundings.
        # Sample once per physical step. Camera transforms still run in Quick
        # on every frame, including drags and reversals between samples.
        if small and frame and not paused and not route and not self.transition:
            sample = (self.generation, int(frame.seconds * frame.page.hz), mono, gpu)
            if self.map_sample == sample:
                return
            self.map_sample = sample
        else:
            self.map_sample = None
        # One job and one replaceable request. Navigation never waits here.
        self.sequence += 1
        self.pending = Request(
            self.generation,
            frame,
            pos,
            self.transition,
            self.locked,
            ink,
            route,
            pins,
            mono,
            self.sequence,
            identity,
            now,
            preview,
            0.0
            if paused or clock.c.player.state.get("buffering")
            else clock.c.player.state.get("speed", 1.0),
            gpu,
            small,
        )
        if not self.busy:
            self.submit()

    def submit(self):
        job, self.pending = self.pending, None
        self.busy = True
        width = (168 if self.slow else 188) if job.gpu else (216 if self.slow else 260)
        if job.small:
            width = 144
        self.pool.submit(self.draw, job, width).add_done_callback(self.completed)

    def refresh_pending(self):
        """A replaceable job can have waited most of a frame for the previous worker."""
        job = self.pending
        f = job.frame
        if not f or f.previous is not None or job.transition or not job.speed or job.locked is not None:
            return
        player = self.clock.c.player.state
        if player["paused"] or player.get("seeking") or player.get("buffering") or not player["loaded"]:
            return
        pos = self.clock.clock()
        dt = pos - f.position
        # Never extrapolate, cross a page or reuse a pose through a transport cut.
        from .relief import PAGE

        if 0 < dt < 0.08 and int(pos // PAGE) == int(f.position // PAGE):
            self.pending = job._replace(
                frame=f._replace(position=pos, seconds=f.seconds + dt), pos=pos, sample=monotonic()
            )

    def completed(self, future):
        if not self.closed and not future.cancelled():
            try:
                self.ready.emit(future)
            except RuntimeError:
                pass  # The source window was just destroyed.

    @staticmethod
    def draw(job, width):
        from .openmusic.volume import currents, quiet, render

        start = monotonic()
        frame = job.frame
        state = job.locked if job.locked is not None else frame.sample() if frame else None
        tangent = frame.tangent() * job.speed if frame and job.locked is None else None
        source = "solver" if frame else "preview" if job.preview is not None else "coast"
        fraction = 1.0
        if job.transition:
            from .openmusic.continuity import carry

            state, tangent, fraction = carry(job.transition, state, tangent, job.sample, job.preview)
        elif state is None:
            state = quiet()
        if tangent is None:
            tangent = state[:, 3:6] * 0
        image = render(state, job.ink, job.route, job.pins, width, job.mono, job.gpu)
        centres = [float(x) for current in currents(state, job.route) for x in current] if job.gpu else []
        return Delivery(job, state, tangent, image, monotonic() - start, centres, fraction, source)

    @Slot(result="QVariantList")
    def vortices(self):
        return self.centres

    @Slot(object)
    def present(self, future):
        self.busy = False
        if self.closed:
            return
        try:
            result = future.result()
        except ImportError:
            return  # The account-only installation has no numerical dependencies.
        finally:
            if self.pending:
                self.refresh_pending()
                self.submit()
        job = result.job
        if (
            job.generation != self.generation
            or job.revision != self.clock.c.play_revision
            or job.sequence <= self.accepted
        ):
            return
        self.accepted = job.sequence
        self.source, self.fraction = result.source, result.fraction
        if job.transition and job.transition is self.transition and self.fraction == 1.0:
            self.transition = None
            self.animate(False)
        self.pose, self.texture.image, self.centres = result.state, result.image, result.centres
        self.cost += 0.04 * (result.cost - self.cost)
        # Leave room for upload and the scene graph on a high-refresh display.
        budget = 0.0065 if job.gpu else 0.010
        if self.cost > budget:
            self.slow = True
        elif self.cost < 0.5 * budget:
            self.slow = False
        # onRendered synchronously binds this provider image to a new QML serial.
        self.visible = self.pose, result.tangent
        self.rendered.emit(job.pos, result.cost)
