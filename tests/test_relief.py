"""Small public fixtures, no provider streams, personal music or physical audio device."""

import tempfile
import os
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    import numpy as np

    from yanjaro.openmusic import area_names, motion
    from yanjaro.openmusic.library import Collection, owner_record
    from yanjaro.openmusic.store import Profile
    from yanjaro.relief import decode
except ImportError:
    np = None


@unittest.skipIf(np is None, "local DSP extras")
class LivingRelief(unittest.TestCase):
    def test_local_replacement_with_same_stamp_and_missing_file(self):
        from yanjaro.local import stamp
        from yanjaro.openmusic.store import file_hash
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / 'Старая запись.wav'
            path.write_bytes(b'old')
            source = path, stamp(path), file_hash(path)
            path.write_bytes(b'new')
            os.utime(path, ns=(source[1][-1], source[1][-1]))
            with patch('yanjaro.relief.Popen') as launch:
                with self.assertRaises(InterruptedError):
                    decode(source, 0, threading.Event())
                path.unlink()
                with self.assertRaises(FileNotFoundError):
                    decode(source, 0, threading.Event())
                launch.assert_not_called()

    def test_stalled_decoder_is_killed_and_reaped(self):
        from yanjaro.local import stamp
        from yanjaro.openmusic.store import file_hash
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / 'Тест с пробелами.wav'
            path.write_bytes(b'watched')
            source = path, stamp(path), file_hash(path)
            with (patch('yanjaro.relief.Popen') as launch,
                  patch('yanjaro.relief.which', return_value='ffmpeg'),
                  patch('yanjaro.relief.monotonic', side_effect=[0, 31])):
                proc = launch.return_value.__enter__.return_value
                proc.poll.return_value = None
                with self.assertRaises(InterruptedError):
                    decode(source, 0, threading.Event())
                proc.kill.assert_called_once()
                launch.return_value.__exit__.assert_called_once()

    def test_components_and_deterministic_seek(self):
        hz = motion.RATE
        t = np.arange(hz * 3) / hz
        silent = motion.build(t * 0, hz)
        self.assertFalse(silent.features.any())
        bass = motion.build(0.3 * np.sin(t * 2 * np.pi * 78), hz)
        tone = motion.build(0.3 * np.sin(t * 2 * np.pi * 440), hz)
        self.assertGreater(bass.at(1)[0] - tone.at(1)[0], 0.5)
        self.assertLess(float(bass.features[8:-8, 2:4].max()), 0.02)
        self.assertLess(float(bass.features[8:-8, 1].max()), 0.02)
        self.assertLess(float(tone.features[8:-8, 0].max()), 0.02)
        pulse = np.zeros_like(t)
        for i in range(0, len(pulse), hz // 2):
            pulse[i : i + 700] = np.random.default_rng(i).normal(0, 0.15, 700) * np.exp(-np.arange(700) / 300)
        burst = motion.build(pulse, hz)
        hit = burst.at(1.025)
        self.assertGreater(hit[2], tone.at(1.025)[2] + 0.35)
        self.assertGreater(hit[3], burst.at(1.35)[3] + 0.35)
        self.assertGreater(tone.at(1.35)[1], burst.at(1.35)[1])
        burst.at(2.9)
        self.assertEqual(hit, burst.at(1.025))
        for bad in ([], [float("inf")], [float("nan")], np.ones((2, 12))):
            with self.assertRaises(ValueError):
                motion.build(bad, hz)

    def test_only_verified_authorized_file_reaches_decoder(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "sample.wav"
            path.write_bytes(b"local")
            record = owner_record(path)
            sound = Profile(record["sha256"], "x", {}, {"duration": 20})
            for personal in [False, True]:
                api = Collection(personal)
                api.add(record, path, sound)
                key = next(iter(api.tracks))
                source = api.visual_source(key)
                self.assertEqual(bool(source), personal)
            with patch("yanjaro.relief.Popen") as launch:
                cancel = threading.Event()
                cancel.set()
                with self.assertRaises(InterruptedError):
                    decode(source, 0, cancel)
                cancel.clear()
                path.write_bytes(b"replaced")
                with self.assertRaises(InterruptedError):
                    decode(source, 0, cancel)
                launch.assert_not_called()
            record["license_url"] = ""
            self.assertIsNone(api.visual_source(key))

    def test_names_require_joint_support_and_are_stable(self):
        quiet = [{"pace": 0.15, "onsets": 0.13}] * 9

        def name(rows, taken=None):
            return area_names.describe(rows, taken or set(), "Music")["title"]

        for extra in ([], [{"pace": 0.9, "onsets": 0.95}], [{"pace": 0.15, "onsets": 0.21}]):
            self.assertEqual(name(quiet + extra), "Штиль")
        for rows in (
            [{"db": 0.1}] * 81,
            quiet[:4],
            quiet + [{}] * 4,
            [{"pace": 0.2, "onsets": 0.9}, {"pace": 0.9, "onsets": 0.2}] * 10,
        ):
            self.assertEqual(name(rows), "Вокруг «Music»")
        self.assertEqual(name(quiet, {"Штиль"}), "Вокруг «Music»")
        for title, _, a, b in area_names.RULES:
            row = {k[1:]: 0.2 if k[0] == "-" else 0.8 for k in (a, b)}
            self.assertEqual(name([row] * 9), title)

    def test_tied_percentiles_and_missing_data(self):
        sounds = {k: Profile(k, k, {"timbre": np.zeros(36)}, {"caution": False, "db": -30}) for k in range(8)}
        ranks = area_names.ranks(sounds)
        self.assertTrue(all(r["db"] == 0.5 and "pace" not in r and "spread" not in r for r in ranks.values()))

    def test_artwork_is_from_admitted_file_and_never_a_link(self):
        from io import BytesIO

        from PySide6.QtCore import QBuffer, QIODevice
        from PySide6.QtGui import QImage

        from yanjaro.local import stamp
        from yanjaro.openmusic.embedded import cover, picture

        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        art = QImage(18, 12, QImage.Format_RGB32)
        art.fill(0xFF3D745B)
        self.assertTrue(art.save(buf, "PNG"))
        png = bytes(buf.data())

        def tag(b, version):
            def length(n):
                return bytes((0, 0, n // 128, n % 128))

            size = length(len(b)) if version == 4 else len(b).to_bytes(4)
            data = b"APIC" + size + b"\0\0" + b
            return b"ID3" + bytes((version, 0, 0)) + length(len(data)) + data

        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "demo.mp3"
            for version in (3, 4):
                path.write_bytes(tag(b"\1image/png\0\3\xff\xfeA\0\0\0" + png, version))
                mark = stamp(path)
                art = cover(path, mark, 90)
                self.assertEqual((art.width(), art.height()), (90, 60))
                self.assertEqual(art.pixelColor(20, 20).name(), "#3d745b")
            path.write_bytes(tag(b"\0-->\0\3\0" + png, 4))
            self.assertIsNone(cover(path, stamp(path), 90))
            self.assertIsNone(cover(path, mark, 90))
            self.assertIsNone(picture(BytesIO(b"ID3\4\0\0\x7f\x7f\x7f\x7fAPIC")))
            block = (3).to_bytes(4) + bytes(24) + len(png).to_bytes(4) + png
            self.assertEqual(picture(BytesIO(b"fLaC\x86" + len(block).to_bytes(3) + block)), png)
