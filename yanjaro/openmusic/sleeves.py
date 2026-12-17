"""Small, on-demand local prints for recordings without artwork."""
from collections import OrderedDict
from hashlib import sha256
from math import cos,sin,pi
from PySide6.QtGui import QImage, QPainter, QColor, QLinearGradient, QPainterPath, QPen
from PySide6.QtQuick import QQuickImageProvider

from .embedded import cover


class Sleeves(QQuickImageProvider):
    def __init__(self):
        super().__init__(QQuickImageProvider.Image, QQuickImageProvider.ForceAsynchronousImageLoading)
        self.provider = None
        # The asynchronous image provider serializes requests on its engine thread.
        self._round = OrderedDict()
        self._bytes = 0

    def requestImage(self,key,size,requested):
        circular = key.startswith("round/")
        key = key.removeprefix("round/")
        sampling = ""
        if circular:
            sampling, _, key = key.rpartition("/")
        source = self.provider
        sound = source and source.sounds.get(key)
        if not sound:
            return QImage()
        side = min(600,max(72,requested.width())) if requested.width()>0 else 300
        if circular:
            token = (source.files[key], source.stamps[key], sound.digest, sampling, side)
            cached = self._round.get(token)
            if cached is not None:
                self._round.move_to_end(token)
                size.setWidth(side)
                size.setHeight(side)
                return cached
        img = cover(source.files[key], source.stamps[key], side)
        if img is None:
            img = self.print_for(sound,side)
        else:
            source.originals.add(key)
        size.setWidth(img.width())
        size.setHeight(img.height())
        if not circular:
            return img
        result = QImage(side,side,QImage.Format_ARGB32_Premultiplied)
        result.fill(0)
        painter = QPainter(result)
        painter.setRenderHint(QPainter.Antialiasing)
        mask = QPainterPath()
        mask.addEllipse(0,0,side,side)
        painter.setClipPath(mask)
        painter.drawImage((side-img.width())//2,(side-img.height())//2,img)
        painter.end()
        size.setWidth(side)
        size.setHeight(side)
        self._round[token] = result
        self._bytes += result.sizeInBytes()
        while self._bytes > 16 * 1024 * 1024:
            self._bytes -= self._round.popitem(last=False)[1].sizeInBytes()
        return result

    @staticmethod
    def print_for(sound,side):
        img = QImage(side,side,QImage.Format_RGB32)
        q = sound.quality
        # A private print identifies a recording. Map ink alone does not distinguish neighbors.
        motif = sha256(sound.digest.encode()).digest()
        hue = (sound.print_hue + motif[0]/256 - .5)%1
        theta = 2*pi*(motif[1]/256+q['bass']+q['onsets']/10+q['beat'])
        gradient = QLinearGradient(side*.5*(1+cos(theta)),0,side*.5*(1-cos(theta)),side)
        gradient.setColorAt(0,QColor.fromHslF(hue,.56,.27))
        gradient.setColorAt(.74,QColor.fromHslF((hue+.08+q['beat']*.4)%1,.64,.65))
        gradient.setColorAt(1,QColor.fromHslF(hue,.68,.86))
        p = QPainter(img)
        p.fillRect(img.rect(),gradient)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(side/200,side/200)
        p.translate(100+35*cos(theta),100+30*sin(theta))
        p.scale(.63+q['onsets']/9,.77+q['beat']*.85)
        p.rotate(theta*180/pi)
        p.setPen(QPen(QColor(252,252,239,177),1.6))
        v = sound.features['timbre']
        sides = 3+motif[2]%5
        for i in range(16):
            r = 18+i*(3+q['dynamics']/5)
            curve = QPainterPath()
            curve.moveTo(r,0)
            for j in range(sides):
                t = (j+1)*2*pi/sides
                bend = r*(1.3+.38*float(v[j+1]))+i*1.6
                curve.quadTo(bend*cos(t-pi/sides),bend*sin(t-pi/sides),r*cos(t),r*sin(t))
            p.drawPath(curve)
            p.rotate((1 if motif[3]&1 else -1)*1.2+q['onsets']*1.9)
            p.translate(.7+q['bass']*4,.2)
        p.end()
        return img


def terrain(positions,areas):
    """Render the small overview once in the map worker."""
    import numpy as np
    from scipy.ndimage import gaussian_filter
    from PySide6.QtCore import QBuffer, QIODevice

    xy = np.array(list(positions.values()))
    lo = xy.min(0)
    extent = np.maximum(1.,np.ptp(xy,axis=0))
    pad = max(extent)*.115
    shape = np.maximum(24,np.rint((extent+2*pad)*208/max(extent)).astype(int))
    mass = np.zeros(tuple(shape[::-1]),np.float32)
    color = np.zeros((*mass.shape,3),np.float32)
    unassigned = positions.keys()-{k for area in areas for k in area['members']}
    for area in areas + ([{'members':sorted(unassigned), 'color':'#749da3'}] if unassigned else []):
        points = np.array([positions[k] for k in area['members']])
        u,v = np.rint((points-lo+pad)/(extent+2*pad)*(shape-1)).astype(int).T
        grid = np.zeros_like(mass)
        np.add.at(grid,(v,u),1)
        density = (.41*gaussian_filter(grid,8.,mode='constant')
                   +.44*gaussian_filter(grid,4.2,mode='constant')
                   +.15*gaussian_filter(grid,1.9,mode='constant'))
        mass += density
        color += density[:,:,None]*np.array(QColor(area['color']).getRgb()[:3])
    rgb = np.clip(color/np.maximum(1e-10,mass[:,:,None]),0,255).astype('u1')
    # Only the inset uses this field. No grain or baked screen-space features.
    alpha = (226 * np.sqrt(mass / max(1e-8, mass.max()))).astype("u1")
    h, w = mass.shape
    image = QImage(rgb.data, w, h, rgb.strides[0], QImage.Format_RGB888)
    image.setAlphaChannel(QImage(alpha.data, w, h, w, QImage.Format_Alpha8))
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    if not image.save(buf, "png"):
        raise ValueError("map inset")
    return dict(pad=float(pad), preview="data:image/png;base64," + bytes(buf.data().toBase64()).decode())


def mist(positions, cancel):
    """World-space light and optical depth, built once in the map worker."""
    import numpy as np
    from scipy.ndimage import gaussian_filter
    from PySide6.QtCore import QBuffer, QIODevice

    if not positions:
        return []
    xy = np.asarray(list(positions.values()), dtype=np.float64)
    extent = np.ptp(xy, axis=0)
    unit = max(1.0, *extent)
    masks = []
    # Scale the kernel, not the coordinates. Even an isolated recording has
    # finite support. A four-sigma gutter prevents the rectangle becoming visible.
    fine = max(0.0058, min(0.0092, 0.033 / len(xy) ** 0.24))
    for pixels, radius in ((256, 0.047), (480, 0.0175), (848, fine)):
        if cancel.is_set():
            raise InterruptedError()
        sigma = radius * pixels
        pad = np.ceil(4 * sigma + 2)
        origin = xy.min(0) - pad * unit / pixels
        w, h = np.ceil(extent * pixels / unit + 2 * pad).astype(int)
        points = (xy - origin) * pixels / unit - 0.5
        u, v = points.astype(int).T
        a, b = points.T - (u, v)
        grid = np.zeros((h, w), np.float32)
        for i, j, weight in [
            (0, 0, (1 - a) * (1 - b)),
            (1, 0, a * (1 - b)),
            (0, 1, (1 - a) * b),
            (1, 1, a * b),
        ]:
            np.add.at(grid, (v + j, u + i), weight)

        # The long axis follows local covariance, which is also the Hessian
        # of the log KDE. Soften isolated pairs using the surrounding mass.
        def field(s):
            return gaussian_filter(grid, s, mode="constant") * (2 * pi * s * s)

        bank = field(sigma)
        core = field(0.45 * sigma)
        dy, dx = np.gradient(bank)
        yy, yx = np.gradient(dy)
        _, xx = np.gradient(dx)
        inv = sigma / (bank + 0.065)
        cross = 2 * (yx * sigma - dx * dy * inv) * inv
        axis = ((xx - yy) * sigma - (dx * dx - dy * dy) * inv) * inv
        length = np.sqrt(axis * axis + cross * cross + 0.0225)
        # Diffuse along the ridge and keep a narrow, turning face across it.
        cy, cx = np.gradient(core)
        ridge = core + 0.056 * sigma**2 * (
            np.gradient(cx, axis=1) * (1 + axis / length)
            + np.gradient(cy, axis=0) * (1 - axis / length)
            + 2 * np.gradient(cx, axis=0) * cross / length
        )
        base = 0.24 * bank + 0.76 * ridge
        ref = max(0.72, 0.48 * float(np.quantile(base[base > 0.25], 0.97)))
        depth = 1 - np.exp(-np.maximum(base, 0) / ref)
        dy, dx = np.gradient(depth)
        slope = (dy * 0.82 + dx * 0.44) * sigma
        # Back-light a turn of the surface, allowing foreground occlusion.
        lip = np.exp(-(((slope - 0.51) / 0.39) ** 2)) * np.minimum(1, depth * 2.7)
        lip *= np.minimum(1, bank * 0.47)
        shade = np.clip(0.46 - 0.34 * np.tanh(slope * 1.6) + 0.52 * lip - 0.22 * depth, 0, 1)
        alpha = gaussian_filter(np.minimum(0.98, depth**0.62 * (1 - 0.52 * lip)), max(0.72, sigma * 0.097))
        rgba = np.empty((h, w, 4), np.uint8)
        rgba[:, :, :3] = np.rint(255 * shade[:, :, None])
        rgba[:, :, 3] = np.rint(255 * alpha)
        image = QImage(rgba.data, int(w), int(h), int(w * 4), QImage.Format_RGBA8888)
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        if not image.save(buf, "png"):
            return []
        masks.append(
            dict(
                x=float(origin[0]),
                y=float(origin[1]),
                w=float(w * unit / pixels),
                h=float(h * unit / pixels),
                url="data:image/png;base64," + bytes(buf.data().toBase64()).decode(),
            )
        )
    return masks
