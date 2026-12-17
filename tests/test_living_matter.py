"""Contracts of the new physical renderer, independent of the historical optics tests."""

import unittest
from threading import Event
from types import SimpleNamespace

from yanjaro.surface import Snapshot

try:
    import numpy as np
    from scipy import ndimage

    from yanjaro.openmusic import matter, motion, volume
except ImportError:
    np = None


@unittest.skipIf(np is None, "optional local analysis")
class MatterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        t = np.arange(4 * motion.RATE) / motion.RATE
        cls.held = motion.build(0.3 * np.sin(440 * np.pi * 2 * t), motion.RATE)
        cls.style = matter.voice([], None)
        cls.style = (*cls.style[:-1], 1.0)
        cls.calm = matter.simulate(cls.held, cls.style, None, 0, Event(), {})
        cls.hit = matter.simulate(cls.held, cls.style, None, 0, Event(), {40: (1.0, 0.34, 0.24, 0.18)})

    def test_exact_rolling_mask_at_row_and_block_edges(self):
        for shape in [(1, 3), (122, 1025)]:
            v = np.cos(np.arange(np.prod(shape)).reshape(shape) * 0.79).astype("f")
            for rows in [v, v.T]:
                np.testing.assert_array_equal(
                    motion._median(rows), ndimage.median_filter(rows, size=(1, 15), mode="nearest")
                )

    def test_force_moves_a_region_and_dissipates_without_camera_transform(self):
        before, after = self.calm.states, self.hit.states
        np.testing.assert_array_equal(before[:41], after[:41])
        dr = np.linalg.norm(after[:, :, :3] - before[:, :, :3], axis=-1)
        self.assertLess(dr[41].max(), 0.025)
        self.assertGreater((dr[53] > 0.035).sum(), 12)
        self.assertGreater(np.ptp(dr[53]), 0.10)
        self.assertGreater(np.ptp(after[48, :, 7] - before[48, :, 7]), 0.25)
        self.assertLess(dr[-1].max(), 0.03)
        self.assertLess(np.quantile(dr[43], 0.2), np.quantile(dr[43], 0.8))

    def test_seek_and_frame_rate_do_not_reintegrate(self):
        ref = self.hit.sample(1.235)
        for rate in [30, 60, 120]:
            for i in range(3 * rate):
                s = self.hit.sample(i / rate)
                if i % (rate // 30) == 0:
                    np.testing.assert_array_equal(s, self.hit.sample((i * 30 // rate) / 30))
        np.testing.assert_array_equal(self.hit.sample(1.235), ref)
        self.assertFalse(self.hit.states.flags.writeable)
        new = Snapshot(1.235, self.hit, 1.235, self.calm, 1.235, 1)
        np.testing.assert_array_equal(new.sample(), ref)
        old = Snapshot(1.235, self.hit, 1.235, self.calm, 1.235, 0)
        np.testing.assert_allclose(old.sample(), self.calm.sample(1.235), atol=2e-7)

    def test_silence_has_no_oscillator_and_analysis_can_be_cancelled(self):
        pcm = np.zeros(motion.RATE * 2)
        quiet = motion.build(pcm, motion.RATE)
        timeline = matter.simulate(quiet, self.style, matter.structure(pcm[::4], Event()), 0, Event())
        np.testing.assert_array_equal(timeline.sample(1.8), timeline.sample(0))
        self.assertFalse(timeline.states[:, :, 3:6].any())
        stop = Event()
        stop.set()
        with self.assertRaises(InterruptedError):
            matter.simulate(self.held, self.style, None, 0, stop)
        with self.assertRaises(InterruptedError):
            matter.structure(pcm, stop)

    def test_expressed_character_optional_and_bounded_by_confidence(self):
        c = SimpleNamespace(
            activation=SimpleNamespace(value=0.8, radius=0.25),
            valence=None,
            dsp_coverage=0.9,
            caution=False,
        )
        self.assertEqual(matter.voice([], None)[-3:-1], (0, 0))
        measured = matter.voice([], c)
        self.assertAlmostEqual(measured[-2], 0.6)
        c.caution = True
        self.assertLess(matter.voice([], c)[-2], measured[-2])
        c.dsp_coverage = 0
        self.assertEqual(matter.voice([], c), matter.voice([], None))

    def test_software_and_shader_inputs_are_premultiplied_and_bounded(self):
        pose = self.hit.sample(1.2)
        for gpu in (False, True):
            for q in (0.0, 0.42, 1.0):
                image = volume.render(pose, [[0.3] * 3] * 4, q, [[-1.0, 0.0], [1.0, 0.25]], 192, True, gpu)
                data = np.frombuffer(image.constBits(), np.uint8).reshape(144, 192, 4)
                self.assertTrue((data[:, :, :3] <= data[:, :, 3:4]).all())
                self.assertGreater(data[:, :, 3].max(), 100)
                self.assertLess(data[[0, -1]].max(), 2)
                self.assertLess(data[:, [0, -1]].max(), 2)
