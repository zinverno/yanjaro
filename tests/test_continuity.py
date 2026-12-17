"""Media discontinuities are material transfers, independent of display cadence."""

import unittest
from concurrent.futures import Future
from types import SimpleNamespace

from PySide6.QtCore import QObject
from PySide6.QtGui import QImage

from yanjaro.surface import Delivery, Request, Snapshot, Surface, Transfer

try:
    import numpy as np

    from yanjaro.openmusic import continuity as ct
    from yanjaro.openmusic import matter, volume
    from yanjaro.relief import first_light
except ImportError:
    np = None


@unittest.skipIf(np is None, "optional local renderer")
class ContinuityTests(unittest.TestCase):
    def setUp(self):
        self.a = volume.quiet().astype(float)
        self.a[:, 7] = 0.64
        self.v = np.column_stack((matter.V, -matter.U, matter.Z)) * 0.2
        self.b = self.a[::-1].copy()
        self.b[:, 0] += 0.4
        self.b[:, 1] += 0.27 * matter.V
        self.b[:, 2] *= 0.8
        self.b[:, 7] = 0

    def test_wait_for_media_then_land_exactly(self):
        for delay in (0.066, 1.1, 2.25):
            for mode in ("seek", "track"):
                cut = Transfer((self.a, self.v), mode, 12.0)
                coast, v, _ = ct.carry(cut, None, None, 12 + delay, None)
                self.assertIsNone(cut.match)
                self.assertGreater(np.linalg.norm(coast[:, :3] - self.a[:, :3]), 0)
                self.assertLess(float(coast[:, 7].max()), 0.64)
                p, u, w = ct.carry(cut, self.b, self.v, 12 + delay, None)
                _, length, order = cut.match
                self.assertEqual(w, 0)
                np.testing.assert_array_equal(coast[order], p[:, :10])
                np.testing.assert_allclose(v[order], u, atol=1e-8)
                for x, y in zip(volume.optical(coast, 0, [], 96), volume.optical(p, 0, [], 96), strict=True):
                    np.testing.assert_allclose(x, y, atol=5e-6)
                last, vel, w = ct.carry(cut, self.b, self.v, 12 + delay + length + 0.001, None)
                np.testing.assert_array_equal(last, self.b)
                np.testing.assert_array_equal(vel, self.v)
                self.assertEqual(w, 1)

    def test_moving_target_and_reversal_keep_derivative(self):
        cut = Transfer((self.a, self.v), "track", 0.0)

        def at(t):
            target = self.b.copy()
            target[:, :3] += self.v * t
            return ct.carry(cut, target, self.v, t, None)

        at(0.0)
        for t in (0.05, 0.22, 0.38, 0.50):
            p, dp, _ = at(t)
            approx = (at(t + 0.0001)[0][:, :3] - at(t - 0.0001)[0][:, :3]) / 0.0002
            np.testing.assert_allclose(dp, approx, atol=2e-5)
            restart = Transfer((p, dp), "seek", t)
            q, dq, _ = ct.carry(restart, self.a, self.v, t, None)
            np.testing.assert_allclose(q, p[restart.match[2]], atol=1e-8)
            np.testing.assert_allclose(dq, dp[restart.match[2]], atol=1e-8)
        np.testing.assert_array_equal(at(0.22)[0], at(0.22)[0])

    def test_seek_does_not_invent_percussion(self):
        self.assertFalse(np.any(first_light(np.zeros((4800, 2), "f"))))
        cut = Transfer((self.a, self.v), "track", 0.0)
        ct.carry(cut, None, None, 0.4, (0.4, 0.1))
        lit = ct.carry(cut, None, None, 0.55, (0.4, 0.1))[0]
        self.assertGreater(np.ptp(lit[:, 7]), 0.02)
        np.testing.assert_array_equal(
            lit[:, 7][ct.match(np.column_stack((lit, ct.REST)), self.b)],
            ct.carry(cut, self.b, self.v, 0.55, None)[0][:, 7],
        )
        self.b[:, 7] = np.linspace(0, 1, len(self.b))
        p, _, w = ct.carry(cut, self.b, self.v, 0.63, None)
        self.assertLess(w, 0.1)
        np.testing.assert_allclose(p[:, 7], self.b[:, 7])

    def test_tangent_including_overlap(self):
        data = np.stack([self.a, self.b, self.a])
        a = matter.Material(data, None)
        b = matter.Material(data[::-1] * 0.83, None)

        def snap(t):
            return Snapshot(t, a, t, b, t, 0.3 + 2 * t)

        at = 0.011
        diff = (snap(at + 0.00001).sample() - snap(at - 0.00001).sample()) / 0.00002
        np.testing.assert_allclose(diff[:, :3], snap(at).tangent(), rtol=1e-5)

    def test_light_does_not_move_geometry_and_bilinear_is_stable(self):
        from scipy.ndimage import map_coordinates

        aa = volume.optical(self.a, 0, [], 112)
        self.a[:, 7] = 0
        bb = volume.optical(self.a, 0, [], 112)
        for i in [0, 1, 3]:
            np.testing.assert_array_equal(aa[i], bb[i])
        self.assertGreater(abs(aa[2] - bb[2]).max(), 0.03)
        coords = np.mgrid[-0.77:85.5:1.04, -0.42:114.8:1.38].astype("f")
        for actual, field in zip(volume.sample(aa, coords.copy()), aa, strict=True):
            np.testing.assert_allclose(
                actual, map_coordinates(field, coords, order=1, mode="nearest"), atol=4e-7
            )


class PublicationTests(unittest.TestCase):
    def test_reverse_completion_old_seek_and_old_track(self):
        owner = QObject()
        owner.c = SimpleNamespace(play_revision=3)
        s = Surface(owner)
        self.addCleanup(s.close)
        shown = []
        s.rendered.connect(lambda pts, cost: shown.append(pts))

        def give(generation, revision, seq):
            job = Request(
                generation, None, seq, None, None, [], 0, [], False, seq, revision, 0, None, 1, False, False
            )
            f = Future()
            f.set_result(Delivery(job, seq, 0, QImage(), 0, [], 1, "solver"))
            s.present(f)

        give(0, 3, 2)
        give(0, 3, 1)
        s.interrupt("seek")
        give(0, 3, 3)
        give(1, 2, 4)
        give(1, 3, 5)
        self.assertEqual(shown, [2, 5])
        self.assertEqual(s.visible, (5, 0))
