"""Contracts at the audio hop, the material frame and the replaceable texture slot."""

import unittest
from dataclasses import replace
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

from PySide6.QtCore import QObject

from yanjaro.surface import Request, Snapshot, Surface

try:
    import numpy as np

    from yanjaro.openmusic import matter, motion, phrasing
except ImportError:
    np = None


@unittest.skipIf(np is None, "local analysis")
class Phrasing(unittest.TestCase):
    def test_internal_load_before_inverse_mass(self):
        rng = np.random.default_rng(42)
        p = rng.normal(size=(64, 3))
        m = rng.uniform(0.8, 2.4, (64, 1))
        row = np.array([[0.66, 0.35, 0.27, -0.63, 0.66, 0.05]])

        def test(q, order=0, axis=0.3):
            load = phrasing.traction(q[None], np.array([axis]), row)[0]
            a = phrasing.internal(q, load, order) / m
            delta = q - (q * m).sum(0) / m.sum()
            self.assertLess(float(np.max(np.linalg.norm(m * a, axis=1))), 4.52)
            np.testing.assert_allclose((a * m).sum(0), 0, atol=2e-10)
            np.testing.assert_allclose(np.cross(delta, a * m).sum(0), 0, atol=1.0e-8)
            self.assertLess(abs((a * m * delta).sum()), 1.0e-8)
            return a

        f = test(p)
        self.assertGreater(np.linalg.norm(f), 1)
        np.testing.assert_allclose(test(p + [5, -1, 2]), f, atol=2e-12)
        np.testing.assert_allclose(test(p, 1), 0.28 * f)
        mat = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]])
        np.testing.assert_allclose(test(p @ mat.T, axis=0.3 + np.pi / 2), f @ mat.T, atol=1e-10)
        test(p * 0)
        test(p * [1, 0, 0])

    def test_same_level_and_timing_different_register(self):
        t = np.arange(4 * motion.RATE) / motion.RATE

        def sound(hz):
            return motion.build(0.3 * np.sin(2 * np.pi * t * hz), motion.RATE)

        a, b = sound(70), sound(184)
        self.assertGreater(float(a.articulation[-1, 3] - b.articulation[-1, 3]), 1)
        self.assertFalse(a.articulation.flags.writeable)
        np.testing.assert_array_equal(sound(0).articulation, 0)
        with self.assertRaises(ValueError):
            replace(a, articulation=np.zeros((len(a.features), 4)))

    def test_no_future_energy_or_tempo_key(self):
        a = np.ones((240, 7))
        e = np.full(240, 0.68)
        x = phrasing.profile(a, e, e, 0.025)
        e[120:] = 0
        y = phrasing.profile(2 * a, e, e, 0.025)
        np.testing.assert_allclose(x[:120], y[:120], atol=1e-7)
        self.assertLess(y[-1, 4], 0.001)
        self.assertGreater(y[130, 5], x[130, 5])

    def test_attack_light_and_seek(self):
        t = np.arange(3 * motion.RATE) / motion.RATE
        m = motion.build(0.2 * np.sin(t * 440 * np.pi), motion.RATE)

        def run():
            return matter.simulate(
                m, matter.voice([], None), None, 0, Event(), {40: (1, 0.34, 0.24, 0.18)}
            )

        a = run()
        with patch.object(matter, "PUSH_TAIL", 0):
            b = run()
        np.testing.assert_array_equal(a.states[:41], b.states[:41])
        np.testing.assert_array_equal(a.states[41, :, 7], b.states[41, :, 7])
        self.assertGreater(np.linalg.norm(a.states[41, :, 3:6] - b.states[41, :, 3:6]), 0)
        before = a.sample(1.237)
        a.sample(2.1)
        np.testing.assert_array_equal(before, run().sample(1.237))
        np.testing.assert_array_equal(a.sample(1.237), before)


class Pending(unittest.TestCase):
    def test_refresh_only_on_single_live_page(self):
        owner = QObject()
        owner.c = SimpleNamespace(player=SimpleNamespace(state={"paused": False, "loaded": True}))
        surface = Surface(owner)
        self.addCleanup(surface.close)
        owner.clock = lambda: 20.04

        def sample(at, previous=None):
            f = Snapshot(at, object(), 5.0, previous)
            surface.pending = Request(
                1, f, at, None, None, [], 0, [], False, 2, 1, 1, None, 1, False, False
            )
            surface.refresh_pending()
            return surface.pending

        x = sample(20.02)
        self.assertAlmostEqual(x.pos, 20.04)
        self.assertAlmostEqual(x.frame.seconds, 5.02)
        for t in (19.99, 19, 21):
            self.assertEqual(sample(t).pos, t)
        self.assertEqual(sample(20.02, object()).pos, 20.02)
        owner.c.player.state["paused"] = True
        self.assertEqual(sample(20.02).pos, 20.02)


class Priorities(unittest.TestCase):
    def test_promote_ahead_without_duplicate_or_stale_work(self):
        from concurrent.futures import Future

        from yanjaro.relief import Accompaniment

        events = []

        def submit(fn, work, number, event, *args):
            events.append(event)
            return Future()

        s = SimpleNamespace(
            pool=SimpleNamespace(submit=submit),
            jobs={},
            pages={},
            verified=[],
            scores={},
            finished=SimpleNamespace(emit=lambda *args: None),
        )
        a, b = ("x", 0), ("x", 1)
        Accompaniment.schedule(s, {a: (), b: ()}, a)
        self.assertFalse(events[0].ahead)
        self.assertTrue(events[1].ahead)
        Accompaniment.schedule(s, {b: ()}, b)
        self.assertEqual(len(events), 2)
        self.assertTrue(events[0].is_set())
        self.assertFalse(events[1].ahead)
        self.assertFalse(events[1].is_set())

    @unittest.skipIf(np is None, "optional")
    def test_prefetch_preserves_halos_and_audio_hops(self):
        from yanjaro.openmusic.motion import _summary
        from yanjaro.relief import RATE, PageRequest

        a = np.random.default_rng(42).standard_normal(7 * RATE).astype("f")
        page = PageRequest(True)
        for actual, expected in zip(_summary(a, page), _summary(a, Event()), strict=True):
            np.testing.assert_array_equal(actual, expected)
        page.set()
        with self.assertRaises(InterruptedError):
            _summary(a, page)
