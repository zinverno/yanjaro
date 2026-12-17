"""Reconstruct translucent material in a bounded off-screen buffer, off the UI thread."""

from functools import lru_cache

import numpy as np
from PySide6.QtGui import QImage
from scipy.ndimage import uniform_filter

from .matter import N, U, V, Z

# The projected volume is compact. Changing the camera moves the texture in
# Quick, without asking the worker to resample the world at every wheel tick.
EXTENT = 3.2


def material_shear(u, v, z):
    return (v - 0.29 * z + 0.40 * u + 1.15 * u * z - 0.67 * u * v).astype("f")


SHEAR = material_shear(U, V, Z)


def labels(pose):
    return pose[:, 10:].T if pose.shape[1] > 10 else (U, V, Z)


@lru_cache(maxsize=5)
def axes(size):
    x = (np.arange(size, dtype="f") + 0.5) * (2 * EXTENT / size) - EXTENT
    y = (np.arange(size * 3 // 4, dtype="f") + 0.5) * (2 * EXTENT / size) - EXTENT * 0.75
    fade = (
        np.clip((EXTENT - abs(x)) / 0.65, 0, 1)[None, :]
        * np.clip((EXTENT * 0.75 - abs(y)) / 0.56, 0, 1)[:, None]
    )
    return x, y, fade * fade * (3 - 2 * fade)


def advect(values):
    """Estimate the tangent of the local density at each support before splatting."""
    x, y, z, vx, vy, _, dye, _, r, spin = values[:, :10].T
    dx = x - x[:, None]
    dy = y - y[:, None]
    dz = z - z[:, None]
    # Sliding past neighbours at the same depth costs 64², independent of DPR.
    q = np.exp(-(dx * dx + dy * dy + 0.64 * dz * dz) / (r * r * 2.7 + 0.13))
    q /= q.sum(1, keepdims=True)
    nx, ny = q @ x - x, q @ y - y
    slip = nx * (vy - q @ vy) - ny * (vx - q @ vx)
    amount = 0.157 * np.tanh(1.48 * z + 1.6 * spin + 4.0 * slip - 2.7 * (dye - q @ dye))
    turn = amount / np.sqrt(nx * nx + ny * ny + 0.021)
    u, v = -ny * turn, nx * turn
    return x + u - u.mean(), y + v - v.mean()


def project(values, route, pins):
    """Transport all quantities together. Pins are the actual queue in Quick coordinates."""
    x, y, z, _, _, _, dye, heat, radius, rotation = values[:, :10].T
    U, V, Z = labels(values)
    x, y = advect(values)
    x = x + 0.15 * z
    y = y - 0.095 * z
    # Soft vertical confinement keeps dense folds clear of the header.
    y = y / np.sqrt(1 + 0.23 * y * y)
    stretch = 1.0
    if route and len(pins):
        points = np.asarray(pins, dtype="f")
        t = np.clip(0.48 * U + 0.5 + 0.095 * V, 0, 1)
        if len(points) > 1:
            slot = t * (len(points) - 1)
            t -= np.sin(2 * np.pi * slot) * 0.13 / (len(points) - 1)
        at = np.linspace(0, 1, len(points))
        px = np.interp(t, at, points[:, 0])
        py = np.interp(t, at, points[:, 1])
        x = x * (1 - 0.82 * route) + route * px
        y = y * (1 - 0.56 * route) + route * py
        stretch = 1 + 0.13 * route
    rx = radius * stretch * (1.07 + 0.23 * Z)
    ry = radius * (0.94 + 0.23 * V) * (1 - 0.29 * route)
    # Material vorticity and pigment both survive a change of view.
    curl = np.tanh(1.6 * rotation)
    tint = 2.65 * (dye - 0.5) + 0.46 * U - 0.28 * Z + 0.15 * curl
    return np.array([x, y, rx, ry, z, tint, heat], dtype="f")


def optical(values, route, pins, size, layers=5):
    """Integrate soft depth bins near first. Pack just four moments for both backends."""
    xx, yy, edge = axes(size)
    x, y, rx, ry, z, tint, heat = project(values, route, pins)
    # Avoid subnormal products in the separable Gaussian tails.
    gx = np.exp(-0.5 * np.minimum(48, ((xx - x[:, None]) / rx[:, None]) ** 2))
    gy = np.exp(-0.5 * np.minimum(48, ((yy - y[:, None]) / ry[:, None]) ** 2))
    depths = np.linspace(1.18, -1.18, layers, dtype="f")
    share = np.exp(-0.5 * ((z - depths[:, None]) / (1.65 / layers)) ** 2)
    share /= np.maximum(share.sum(0), 1e-12)
    mass = 0.034 / (rx * ry) * (1 + 0.22 * route)
    # The incoming energy has its own distribution along the optical path.
    weights = (
        np.vstack(
            [
                share,
                share * heat,
                share * tint,
                SHEAR if values.shape[1] == 10 else material_shear(*labels(values)),
            ]
        )
        * mass
    )
    # Each depth slab is contiguous. Avoid packing and copying a strided 3D array.
    grid = np.multiply(weights[:, None, :], gy.T, order="C") @ gx
    shear = grid[-1]
    # Front-to-back extinction, with visible depth and local self-shadow.
    tau, fluences, dyes = np.split(grid[:-1], 3)
    pigment = dyes.sum(0)
    total = tau.sum(0)
    trans = np.ones_like(total)
    depth = np.zeros_like(total)
    shadow = np.zeros_like(total)
    energy = np.zeros_like(total)
    relief = np.zeros_like(total)
    exposed = np.zeros_like(total)
    # Oblique optical path through the overlying slices. Beyond the grid is air.
    step = max(1, round(0.055 * size / layers))
    incident = np.ones_like(total)
    for plane, thickness, packet, dye in zip(depths, tau, fluences, dyes, strict=True):
        absorb = np.exp(-thickness)
        visibility = trans * (1 - absorb)
        depth += plane * visibility
        shadow += visibility * thickness
        relief += (incident - trans) * thickness
        exposed += trans * dye
        energy += packet * (0.28 + 0.36 * trans * (1 + absorb))
        trans *= absorb
        incident *= absorb
        incident[step:, 2 * step :] = incident[:-step, : -2 * step]
        incident[:step, :] = 1
        incident[:, : 2 * step] = 1
    alpha = 1 - trans
    inv = 1 / (total + 0.15)
    parallax = (exposed - pigment * (0.4 + 0.55 * trans)) * inv
    under = np.tanh(1.9 * relief * inv + 2.6 * parallax)
    flow = np.tanh(3.25 * shear * inv - 0.7 * depth + 0.64 * under)
    d = np.tanh(2.1 * depth - 0.58 * pigment * inv - 0.34 * flow - 0.57 * alpha)
    core = shadow / (shadow + 0.73)
    # Occlusion by the first two broad layers. Where either one crosses
    # a deeper fold the lit side and the shaded side move independently.
    face = np.tanh(2.15 * (tau[1] - 0.48 * tau[2] + 0.42 * tau[0] + 0.43 * under - 0.55))
    pool = np.tanh(1.74 * (tau[-2] - 0.54 * tau[-3] + 0.48 * tau[-1] - 0.32 * under - 0.33))
    # Shear along a front whose optical path is long enough to reveal a second fold.
    window = np.tanh(0.99 * (total - 4.25 + 1.15 * under + 0.56 * flow))
    hollow = np.tanh(3.6 * (under + 0.21 * flow - 0.23 * depth - 0.29 * d + 0.095))
    scatter = (
        0.46 * (1 - window * window) * (0.65 + 0.45 * hollow) + 0.36 * (1 - hollow * hollow) - 0.252
    ) * alpha
    d = np.clip(0.78 * d + 0.12 * hollow + (0.22 * face - 0.10 * window) * alpha, -1, 1)
    flow = np.clip(0.82 * flow + 0.13 * hollow + (0.23 * pool - 0.16 * window) * alpha, -1, 1)
    scatter += alpha * (0.34 * (1 - face * face) + 0.185 * (1 - pool * pool) - 0.255)
    warm = np.clip(
        0.354 + 0.205 * np.tanh(2 * pigment * inv) - 0.28 * core + 0.10 * under + scatter,
        0.015,
        0.92,
    )
    # Reserve headroom even in deep shadow. Extinction limits the response.
    warm += (1 - warm) * (1 - np.exp(-1.63 * energy * inv))
    return d, flow, warm, alpha * edge


def currents(pose, route):
    x, y, z, _, _, _, dye, _, _, rotation = pose[:, :10].T
    U, V, Z = labels(pose)
    circulation = np.tanh(3.5 * np.mean(rotation))
    spin = np.tanh(z @ U * 0.166 + x @ Z * 0.12 - y @ V * 0.135)
    for side in (-1, 1):
        mass = (1 + side * np.tanh(4 * (dye - 0.5) + 0.73 * U)) ** 2.5
        mass /= mass.sum()
        strength = (1 - route * 0.76) * (0.85 * circulation + side * (0.81 + 0.89 * spin) + 0.46 * spin)
        yield np.float32(mass @ x), np.float32(mass @ y), np.float32(strength)


def sample(fields, coords):
    """Reuse the same bilinear footprint for every optical channel."""
    h, w = fields[0].shape
    v, u = coords
    np.clip(u, 0, w - 1, out=u)
    np.clip(v, 0, h - 1, out=v)
    left = np.minimum(u.astype(np.int32), w - 2)
    top = np.minimum(v.astype(np.int32), h - 2)
    u -= left
    v -= top
    start = top * w + left
    right = start + 1
    below = start + w
    last = below + 1
    for a in fields:
        r = a.ravel()
        p = np.take(r, start, mode="clip")
        p += u * (np.take(r, right, mode="clip") - p)
        q = np.take(r, below, mode="clip")
        q += u * (np.take(r, last, mode="clip") - q)
        yield p + v * (q - p)


def refract(fields, pose, route, size):
    # Compose two area-preserving twists about the moving pigment centres.
    x, y, _ = axes(size)
    u, v = x[None, :], y[:, None]
    for cx, cy, strength in currents(pose, route):
        a, b = u - cx, v - cy
        angle = strength * np.exp(-1.17 * (a * a + b * b))
        cs, sn = np.cos(angle), np.sin(angle)
        u, v = cx + a * cs - b * sn, cy + b * cs + a * sn
    coords = np.array(
        [(v - y[0]) * (size / (2 * EXTENT)), (u - x[0]) * (size / (2 * EXTENT))],
        dtype="f",
    )
    return sample(fields, coords)


def render(pose, ink, route, pins, size, mono, gpu=False):
    d, shadow, warmth, alpha = optical(pose, route, pins, size)
    h = len(alpha)
    bgra = np.empty((h, size, 4), np.uint8)
    if gpu:
        a = np.rint(alpha * 255)
        bgra[:, :, 0] = a * warmth + 0.5
        bgra[:, :, 1] = a * (0.5 + 0.5 * shadow) + 0.5
        bgra[:, :, 2] = a * (0.5 + 0.5 * d) + 0.5
        bgra[:, :, 3] = a
        return QImage(bgra.data, size, h, size * 4, QImage.Format_ARGB32_Premultiplied).copy()
    # Light through the twisted rear layers and the foreground bent by a
    # shorter optical path. Both sample the same advected material.
    shift = size * 0.037 * (1 - 0.59 * route)
    u = shift * (1.28 * shadow + 0.78 * d)
    v = shift * (d - 0.86 * shadow + 0.54 * alpha)
    coords = np.array([np.arange(h, dtype="f")[:, None] + v, np.arange(size, dtype="f") + u])

    far, skin, mist = sample((d, shadow, alpha), coords)
    # Shorter path through the front layer. Compare the same material on both
    # sides of a density gradient; the rear fold is visible through thin parts.
    (front,) = sample(
        (d,),
        (np.arange(h, dtype="f")[:, None] - 0.93 * v, np.arange(size, dtype="f") - 0.84 * u),
    )
    passage = np.tanh(2.3 * (front + 0.27 * skin - 0.46 * far + 0.34 * shadow - 0.23 * d + 0.03))
    cross = np.tanh(2.6 * (0.68 * skin - 0.44 * shadow - 0.63 * d + 0.28 * far + 0.09))
    overlap = np.tanh(2.7 * (0.72 * far + 0.24 * skin - 0.48 * shadow + 0.25 * d - 0.12))
    scatter = 0.49 * mist + 0.51 * alpha
    veil = (1 - cross * cross) ** 2 * (0.22 - 0.12 * d)
    inner = (1 - overlap * overlap) * (0.31 + 0.19 * shadow)
    glint = 0.68 * far + 0.26 * skin + 0.34 * d - 0.52 * shadow + 0.36 * mist - 0.29
    band = 1 / (1 + glint * glint * 45)
    lum = 0.13 + 0.87 * warmth + 0.11 * cross - 0.085 * overlap - 0.075 * skin
    lum += (veil + inner - 0.21 + (0.059 + 0.057 * skin) * band) * scatter
    lum += (0.25 * (1 - passage * passage) * (0.84 - 0.52 * skin) - 0.105 * (front - far)) * scatter
    # A shorter refracted path catches light behind the first turning surface.
    fold = np.tanh(1.86 * (0.64 * d + 0.62 * far - 0.53 * skin - 0.57 * front - 0.11))
    lum += (0.21 * (1 - fold * fold) - 0.09 * fold - 0.085) * mist * alpha
    # The thinner, more oblique veil between two layers. Keep the two
    # responses broad enough to remain resolved through a tight turn.
    niche = np.tanh(2.3 * (front + 0.57 * d - 0.82 * far - 0.39 * shadow + 0.54 * skin + 0.39))
    lum += (0.285 * (1 - niche * niche) - 0.085) * scatter
    lum = 0.45 + 0.55 * np.tanh(2.08 * (lum - 0.40))
    alpha = np.clip(scatter * (0.96 - 0.19 * cross * overlap + 0.08 * shadow), 0, 0.993) * np.clip(
        alpha * 16, 0, 1
    )
    # Integrate the footprint before the final twist only where a refracted
    # edge would undersample. Leave the exterior transmittance untouched.
    average = uniform_filter(lum, size=3)
    lum += (average - lum) * np.clip(6 * abs(average - lum), 0, 0.83)
    lum, alpha = refract((lum, alpha), pose, route, size)
    if mono:
        ink = [[0.2] * 3, [0.45] * 3, [0.68] * 3, [0.9] * 3]
    ramp = np.asarray(ink, dtype="f")[:, ::-1]
    # Premultiply before Qt filters the texture. A small palette LUT avoids
    # converting several complete RGB planes for every material step.
    keys = np.arange(512, dtype="f")
    table = np.stack([np.interp(keys, [0, 209, 343, 511], c) for c in ramp.T], axis=1).astype("f")
    alpha = np.rint(alpha * 255)
    ix = np.clip(lum * 511, 0, 511).astype(np.int32)
    bgra[:, :, :3] = np.take(table, ix, axis=0) * alpha[:, :, None] + 0.5
    bgra[:, :, 3] = alpha
    return QImage(bgra.data, size, h, size * 4, QImage.Format_ARGB32_Premultiplied).copy()


def quiet():
    """Unmeasured soundtrack. No activity, pulse, or invented musical event."""
    a = np.zeros((N, 10), "f")
    a[:, 0], a[:, 1], a[:, 2] = U * 1.12, V * 0.42 + U * U * 0.3, Z * 0.75
    a[:, 6], a[:, 8] = 0.52 + 0.25 * V, 0.34
    return a
