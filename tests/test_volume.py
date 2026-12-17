"""Numerical and transport invariants. No music, user files or downloads needed."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

from yanjaro.player import Player

try:
    import numpy as np

    from yanjaro.openmusic import matter, motion, phrases, volume
except ImportError:
    np = None


class EndTests(unittest.TestCase):
    def test_only_the_finished_entry_can_skip_stop(self):
        with patch.dict("sys.modules", mpv=None):
            p = Player()
        p.entry = 41
        p.state.update(loaded=True, position=5)
        changes = []
        p.changed.connect(lambda: changes.append(p.state["position"]))
        p.ended.connect(p.stop)
        with patch.object(p, "_command") as command:
            p._receive("ended", (40, None))
            self.assertEqual(changes, [])
            p._receive("ended", (41, None))
            self.assertEqual(changes, [0.0])
            self.assertFalse(p.state["loaded"])
            command.assert_not_called()
            p.stop()
            command.assert_called_once_with("stop")


@unittest.skipIf(np is None, "optional local analysis")
class VolumeTests(unittest.TestCase):
    def test_rotation_and_translation_cannot_select_an_image(self):
        p = volume.quiet()[:, :3].astype(float)
        rot = np.array([[0.6, -0.8, 0], [0.8, 0.6, 0], [0, 0, 1]])
        a, b = phrases.Alignment(), phrases.Alignment()
        for _ in range(12):
            f = a.update(p, 0.71, np.arange(4) * 0.1)
            g = b.update(p @ rot + 0.4, 0.71, np.arange(4) * 0.1)
        self.assertGreater(np.linalg.norm(f), 0.1)
        np.testing.assert_allclose(f.sum(0), 0, atol=1e-10)
        np.testing.assert_allclose(f @ rot, g, atol=1e-10)
        np.testing.assert_array_equal(a.update(p, 0, np.zeros(4)), 0)

    def test_no_periodic_alignment_on_a_drone(self):
        tone = np.tile(np.eye(12)[4], (128, 1))
        phrase = np.zeros((128, 8))
        phrase[:, [0, 3, 7]] = 1
        self.assertFalse(phrases.agreement(tone, phrase)[:, 0].any())
        phrase[24:30, 1] = 0.9
        response = phrases.agreement(tone, phrase)[:, 0]
        self.assertGreater(response.max(), 0.45)
        self.assertGreater(response[31], response[50])
        self.assertLess(response[-1], 1e-5)

    def test_same_total_thickness_at_different_depth_resolutions(self):
        p = volume.quiet()
        a, b, c = [volume.optical(p, 0, [], 96, layers=k) for k in (4, 5, 8)]
        np.testing.assert_allclose(a[-1], c[-1], atol=1e-6)
        np.testing.assert_allclose(a[-1], b[-1], atol=1e-6)
        self.assertGreater(np.abs(a[0] - c[0]).max(), 0.01)
        self.assertGreater(b[-1].max(), 0.8)

    def test_temporal_addition_changes_mass_without_becoming_an_attack(self):
        time = np.arange(2 * motion.RATE) / motion.RATE
        pcm = np.sin(time * 2 * np.pi * 440) * 0.25
        frames = motion.build(pcm, motion.RATE)
        style = matter.voice([], None)
        score = matter.structure(pcm[::4], Event())
        impulses = matter.impacts(frames)
        baseline = matter.simulate(frames, style, score, 0, Event())
        score[:, -4:] = [0.35, 0.2, 0.1, -0.12]
        driven = matter.simulate(frames, style, score, 0, Event())
        np.testing.assert_array_equal(baseline.controls[:, :20], driven.controls[:, :20])
        self.assertEqual(impulses, matter.impacts(frames))
        self.assertGreater(np.linalg.norm(baseline.states[-1, :, :3] - driven.states[-1, :, :3]), 0.1)
        self.assertGreater(np.linalg.norm(baseline.states[-1, :, 6] - driven.states[-1, :, 6]), 0.01)

    def test_light_behind_the_front_layer_is_attenuated(self):
        state = volume.quiet()
        # Two groups at the same projected position at different depths.
        half = len(state) // 2
        state[:half, 2] = 0.75
        state[half:, 2] = -0.75
        state[:, 0] = -0.15 * state[:, 2]
        state[:, 1] = 0.095 * state[:, 2]
        state[:, 6] = 0.5
        state[:, 8] = 0.7  # Keep the superposed layers below optical saturation.
        state[:half, 7] = 0.15
        front = volume.optical(state, 0, [], 96)
        state[:, 7] = state[::-1, 7].copy()
        back = volume.optical(state, 0, [], 96)
        np.testing.assert_array_equal(front[-1], back[-1])
        self.assertGreater(front[2][36, 48], back[2][36, 48] + 0.01)

    def test_stale_malformed_or_silent_estimates_cannot_drive_motion(self):
        digest = "a" * 64
        gate = np.ones(120)
        gate[60:70] = 0
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, SAREO_VOLUME_PROFILES=root):
            p = Path(root) / (digest + ".json")
            data = {
                "audio": digest,
                "version": "mtg-va1",
                "seconds": 30.0,
                "first": 1.48,
                "last": 28.0,
                "va": [[4, 5 + i / 60, 4, 5 + i / 60] for i in range(len(gate))],
            }
            p.write_text(json.dumps(data))
            out = phrases.temporal(digest, gate)
            self.assertTrue(np.all(out[60:70] == 0))
            self.assertLess(out[48, 0], 0)
            self.assertGreater(out[90, 1], out[30, 1])
            self.assertGreater(np.max(np.abs(out[:, 3])), 0)
            for key, value in (
                ("audio", "b" * 64),
                ("version", "old"),
                ("va", [[float("nan")] * 4] * 120),
                ("va", {}),
                ("seconds", 57.0),
            ):
                p.write_text(json.dumps({**data, key: value}))
                self.assertFalse(phrases.temporal(digest, gate).any())
            p.write_text("[")
            self.assertFalse(phrases.temporal(digest, gate).any())
