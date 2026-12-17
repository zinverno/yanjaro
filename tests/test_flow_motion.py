"""Contracts for the local visual page. No songs, network, GPU or physical sound needed."""

from types import SimpleNamespace
from unittest import TestCase, skipIf
from unittest.mock import patch

from yanjaro.relief import Accompaniment

try:
    import numpy as np

    from yanjaro.openmusic import motion
except ImportError:
    np = None


class Transport(TestCase):
    def test_observation_does_not_restart_the_scenetime(self):
        p = {"position": 12.0, "paused": False, "loaded": True, "seeking": False, "speed": 1.0}
        m = SimpleNamespace(c=SimpleNamespace(player=SimpleNamespace(state=p)), last=None)
        with patch("yanjaro.relief.monotonic") as now:
            now.return_value = 1
            Accompaniment.observe(m)
            now.return_value = 1.068
            prior = Accompaniment.clock(m)
            p["position"] = 12.047
            Accompaniment.observe(m)
            self.assertAlmostEqual(Accompaniment.clock(m), prior)
            now.return_value = 1.091
            self.assertGreater(Accompaniment.clock(m), prior)
            p["position"] = 7.0
            Accompaniment.observe(m)
            self.assertEqual(Accompaniment.clock(m), 7.0)
            p["paused"] = True
            Accompaniment.observe(m)
            now.return_value = 3
            self.assertEqual(Accompaniment.clock(m), 7.0)


@skipIf(np is None, "local DSP extras")
class Surface(TestCase):
    def test_causal_arrival_release_and_superposition(self):
        left = (8, 0.9, 0.25, 0.25, 0.2, 0.17)
        right = (23, 0.9, 0.75, -0.25, 0.25, 0.22)
        one = motion.wave([left], 140)
        both = motion.wave([left, right], 140)
        self.assertFalse(one[:9].any())
        self.assertLess(one[:, 3].argmax(), one[:, 6].argmax())
        self.assertLess(one[-1].max(), 0.001)
        self.assertTrue(np.array_equal(one[:23], both[:23]))
        self.assertGreater(both[25, 9], one[25, 9] + 0.5)

    def test_silence_note_and_reentry(self):
        hz = motion.RATE
        t = np.arange(hz * 6) / hz
        quiet = motion.build(t * 0, hz)
        self.assertFalse(quiet.layers.any())
        note = motion.build(0.2 * np.sin(t * 440 * np.pi * 2) * (t > 0.5) * (t < 3.6), hz)
        self.assertGreater(note.scene(3)[24], 0.6)
        self.assertGreater(note.scene(4.2)[24], note.scene(4.2)[25])
        self.assertLess(note.layers[96:127, 2:].max(), 0.01)
        a = note.scene(1.717)
        note.scene(5.35)
        self.assertEqual(a, note.scene(1.717))
        for t in (0.0, 0.511, 0.547, 1.9, 3.717, 5.984):
            left = note.scene(int(t * 40) / 40)
            right = note.scene((int(t * 40) + 1) / 40)
            p = note.scene(t)
            self.assertTrue(np.all(np.minimum(left, right) <= np.array(p) + 1e-6))
            self.assertTrue(np.all(np.maximum(left, right) >= np.array(p) - 1e-6))
        with self.assertRaises(ValueError):
            note.scene(float("nan"))
