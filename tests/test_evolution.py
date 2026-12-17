"""No imports from diagnostic scripts, audio corpus or provider accounts."""

import json
import unittest
from concurrent.futures import Future
from pathlib import Path
from threading import Event
from types import SimpleNamespace

from PySide6.QtQml import QJSEngine
from test_desktop import APP

from yanjaro.relief import Accompaniment, signature

try:
    import numpy as np

    from yanjaro.openmusic import motion
except ImportError:
    np = None


def run_js(code):
    js = QJSEngine(APP)
    src = Path(__file__).parents[1] / "yanjaro/Stream.js"
    result = js.evaluate(src.read_text().split("\n", 1)[1] + code)
    assert not result.isError(), result.toString()
    return json.loads(result.toString())


class FlowEvolution(unittest.TestCase):
    def test_return_to_same_page_ignores_late_analysis(self):
        key = ("approved", 1)
        old, new = Event(), Event()
        late, pending = Future(), Future()
        late.set_running_or_notify_cancel()
        session = SimpleNamespace(jobs={key: (old, late)}, pages={})
        Accompaniment.schedule(session, {})
        self.assertTrue(old.is_set())
        session.jobs[key] = (new, pending)
        late.set_result("old")
        Accompaniment.receive(session, key, old, late)
        self.assertFalse(session.pages)
        self.assertEqual(session.jobs[key], (new, pending))

    def test_static_identity_and_geography(self):
        a, b, count, angle = run_js("""
const f=Array(20).fill(0)
f[9]=1;f[10]=.9;f[11]=-.8
const a=shape(quiet(f),1,0)
f[10]=-.4;f[11]=.65
const b=shape(quiet(f),1,0)
const points={a:{x:1,y:4},b:{x:3,y:2},c:{x:5,y:0}}
const field=geography(points,{areas:[{members:["a","b","c"]}]},{})
JSON.stringify([a,b,field[0][0].size,field[0][0].angle])
""")
        self.assertNotEqual(a["knots"], b["knots"])
        self.assertNotEqual(a["gold"], b["gold"])
        self.assertEqual(count, 3)
        self.assertAlmostEqual(angle, -0.78539816)

    def test_no_phantom_attack_after_seek_and_stop(self):
        peak, seek, quiet = run_js("""
let s=still(),f=Array(36).fill(0)
f[9]=1;f[24]=1
s=evolve(s,f,.025,0,false)
f[2]=1
let hit=evolve(s,f,.025,0,false),moved=evolve(s,f,.025,0,true)
for(let i=0;i<80;i++)hit=evolve(hit,f,.025,0,false)
JSON.stringify([evolve(s,f,.025,0,false).form[17],moved.form[17],hit.form[17]])
""")
        self.assertGreater(peak, 0.1)
        self.assertEqual(seek, 0)
        self.assertLess(quiet, 0.001)

    @unittest.skipIf(np is None, "local DSP extras")
    def test_gain_independent_signature_and_soft_confidence(self):
        self.assertEqual(signature(None), [])
        q = {
            "coverage": 0.99,
            "clipped": 0,
            "centroid": 920,
            "bass": 0.15,
            "onsets": 3,
            "dynamics": 12,
            "beat": 0.54,
            "db": -14,
        }
        p = SimpleNamespace(
            quality=q, features={"timbre": np.zeros(36), "rhythm": [0.23], "harmony": [0.51]}
        )
        a = signature(p)
        q["db"] -= 12
        self.assertEqual(signature(p), a)
        q["coverage"] = 0.27
        self.assertLess(np.linalg.norm(signature(p)), np.linalg.norm(a))

    @unittest.skipIf(np is None, "local DSP extras")
    def test_phrase_order_and_reentry(self):
        hz = motion.RATE
        notes = [
            np.sin(2 * np.pi * f * np.arange(hz // 2) / hz) * np.hanning(hz // 2)
            for f in (220, 247, 277, 311, 349, 392, 440, 494)
        ]
        a, b = [motion.build(0.2 * np.concatenate(x), hz) for x in (notes, notes[::-1])]
        self.assertGreater(float(a.phrase[30:-10, 3].mean()), 0.06)
        self.assertLess(float(b.phrase[30:-10, 3].mean()), -0.06)
        frame = a.at(2.2, phrase=True)
        a.at(0.35, phrase=True)
        self.assertEqual(frame, a.at(2.2, phrase=True))
        self.assertEqual(frame[:8], a.at(2.2))
        self.assertEqual(len(frame), 24)
