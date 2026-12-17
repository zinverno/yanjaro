"""Contracts for light transport and density. No account, audio device or index required."""

import base64
import json
from threading import Event
from types import SimpleNamespace
from unittest import TestCase, skipIf

from PySide6.QtGui import QImage
from test_evolution import run_js

from yanjaro.living import Living

try:
    import numpy as np

    from yanjaro.openmusic import motion
    from yanjaro.openmusic.sleeves import mist
except ImportError:
    np = None


class Inside(TestCase):
    def test_phrase_settle_has_velocity_and_is_independent_of_accents(self):
        for fps, convergence, delta, error in run_js("""
const result=[]
for(const fps of [30,60,120]) {
    const f=Array(59).fill(0)
    f[9]=f[24]=1
    let a=quiet(f),b=quiet(f),error=0
    f[20]=.96
    const base=a.form[10]
    for(let i=1;i<=fps;i++) {
        f[0]=i/fps
        f[56]=.2;f[57]=1;f[58]=.45
        a=evolve(a,f,1/fps,0,false)
        f[57]=0
        b=evolve(b,f,1/fps,0,false)
        if(JSON.stringify(shape(a,1,0))!==JSON.stringify(shape(b,1,0)))error++
    }
    const speed=a.rate[10]
    f[20]=0
    const next=evolve(a,f,1e-7,0,false)
    result.push([fps,(a.form[10]-base)/(1-base),next.rate[10]-speed,error])
}
JSON.stringify(result)
"""):
            self.assertAlmostEqual(convergence, 0.92, delta=0.015, msg=fps)
            self.assertLess(abs(delta), 1e-5)
            self.assertEqual(error, 0)

    def test_pulse_is_local_clocked_and_latched(self):
        times, off, moved, peak, late = run_js("""
const f=Array(59).fill(0)
f[9]=f[24]=1; f[0]=1.01; f[56]=1; f[57]=1; f[58]=.22
const a=evolve(still(),f,.016,0,false)
f[58]=.85;f[0]=1.1
const b=evolve(a,f,.09,0,false)
const line=Array.from({length:25},(_,i)=>[i*35,180-Math.sin(i*.25)*66,.12*690,.11*690])
const g={scale:690,knots:line,back:line,edge:line,route:0,atlas:0}
const peaks=Array(5).fill(0),ms=Array(5).fill(0)
for(let t=0;t<=500;t++) {
    illuminate(g,a.accent,1+t/1000).forEach((l,i)=>{
        if(l.v>peaks[i]) {peaks[i]=l.v;ms[i]=t}
    })
}
const off=[illuminate(g,a.accent,.999),illuminate(g,a.accent,1.51),
           illuminate(g,null,1.12),illuminate(g,a.accent,1.12)]
for(const p of line)p[2]=p[3]=0
off.push(illuminate(g,a.accent,1.12))
const seek=evolve(still(),f,.05,0,true), late=evolve(still(),f,.016,0,false)
JSON.stringify([ms,off.map(l=>l.length),a.accent.site!==b.accent.site,peaks,[seek.accent,late.accent]])
""")
        self.assertEqual(times, [41, 75, 109, 143, 177])
        self.assertEqual(off, [0, 0, 0, 5, 0])
        self.assertFalse(moved)
        self.assertTrue(0 < min(peak) <= max(peak) <= 1)
        self.assertEqual(late, [None, None])

    def test_display_snapshot_preserves_duplicate_occurrences(self):
        line = [{"entryId": k, "id": "41", "title": 'Лёд "2026"'} for k in ("a", "b")]
        self.assertEqual(json.loads(Living.lineJson(SimpleNamespace(line=line))), line)


@skipIf(np is None, "optional local visual analysis")
class Worker(TestCase):
    def test_silence_highs_and_double_hits(self):
        frames = np.zeros((96, 8))
        frames[[15, 20, 45, 75], 2] = [0.8, 0.99, 0.42, 0.91]
        frames[45, 3] = 1
        events = [(i, 1, 0.4) for i in [15, 20, 45, 75]]
        self.assertEqual(list(motion.accents(events, frames, np.zeros(96))), [])
        self.assertEqual([e[0] for e in motion.accents(events, frames, np.ones(96))], [0.5, 1.875])
        page = SimpleNamespace(accents=((0.5, 0.82, 0.44),))
        self.assertEqual(motion.Motion.light(page, 0.499, 35), [])
        self.assertEqual(motion.Motion.light(page, 0.5, 35), [35.5, 0.82, 0.44])
        self.assertEqual(motion.Motion.light(page, 1, 35), [])

    def test_world_masks_include_outlier_and_clear_gutter(self):
        points = {str(i): (1 + i / 200, 1.0) for i in range(6)}
        points["remote"] = (84.0, -23.0)
        stop = Event()
        self.assertFalse(mist({}, stop))
        for positions in (points, {"one": (0, 0)}):
            levels = mist(positions, stop)
            self.assertEqual(len(levels), 3)
            for level in levels:
                image = QImage.fromData(base64.b64decode(level["url"].split(",")[1]))

                def alpha(x, y, image=image, level=level):
                    u = int((x - level["x"]) * image.width() / level["w"])
                    v = int((y - level["y"]) * image.height() / level["h"])
                    return image.pixelColor(u, v).alpha()

                self.assertGreater(min(alpha(*xy) for xy in positions.values()), 20)
                self.assertEqual(image.pixelColor(0, 0).alpha(), 0)
                if len(positions) > 1:
                    self.assertEqual(alpha(42, -11), 0)
        stop.set()
        with self.assertRaises(InterruptedError):
            mist(points, stop)
