"""Visual mappings only, with the same Qt JS engine as the client."""

import unittest
from types import SimpleNamespace

from test_evolution import run_js

from yanjaro.relief import sector

try:
    import numpy as np

    from yanjaro.openmusic import motion
except ImportError:
    np = None


class Palette(unittest.TestCase):
    def test_relative_keys_and_boundary(self):
        def code(root, mode="major", **kw):
            q = {"tonic": root, "mode": mode, "segments": 5, "agreement": 0.73, "key_score": 0.4}
            return sector(SimpleNamespace(quality={**q, **kw}))

        self.assertEqual([code(k) for k in (0, 7, 4, 11)], [8, 9, 12, 1])
        for k in range(12):
            self.assertEqual(code(k), -code((k + 9) % 12, "minor"))
        for weak in [{"segments": 1}, {"agreement": 0.48}, {"key_score": 0.31}]:
            self.assertEqual(code(7, **weak), 0)
        self.assertEqual(code(9, None), 0)
        self.assertEqual(sector(None), 0)

    def test_depth_arrives_before_surface_and_interruptions_keep_both(self):
        data = run_js("""
const f=Array(56).fill(0)
let out=[]
for(const [a,b] of [[12,1],[1,12],[8,-8],[8,9],[8,2],[0,8]]) {
    f[55]=a
    const before=tint({},f,Array(17).fill(0),0)
    f[55]=b
    const moving=tint(before,f,Array(17).fill(0),.35)
    const goal=tint({},f,Array(17).fill(0),0)
    f[55]=-2
    const cut=tint(moving,f,Array(17).fill(0),0)
    out.push([before.tone,moving.tone,goal.tone,cut.tone])
}
JSON.stringify(out)
""")
        for a, b, target, cut in data:
            for i in range(6):
                self.assertAlmostEqual(b[i], cut[i])
                self.assertTrue(min(a[i], target[i]) <= b[i] <= max(a[i], target[i]))
            self.assertGreater(abs(b[1] - a[1]), abs(b[4] - a[4]))

    def test_fold_cannot_reverse_at_the_focus(self):
        edge, band = run_js("""
const a=Array.from({length:25},(_,i)=>[-3*i, 0])
const b=a.map(p=>[p[0],p[1]+11])
separate(a,b,13,.44)
JSON.stringify([a,b])
""")
        self.assertEqual(edge[12], [-36, 0])
        for i, (p, q) in enumerate(zip(edge, band, strict=True)):
            self.assertAlmostEqual(q[1] - p[1], 11)
            if i:
                self.assertGreater(p[0], edge[i - 1][0])

    def test_device_aligned_patch_contains_both_banks(self):
        out = run_js("""
let checks=0
for(let d of [1,1.25,1.5]){
    let patch=null
    for(let i=0;i<120;i++){
        const a=Array.from({length:25},(_,j)=>[150+i*5+19*j,189+4*j+.2*i])
        const b=a.map(p=>[p[0]-19,p[1]+77])
        patch=bounds(a,b,1440,800,d,patch)
        if((patch.x*d)%1 || (patch.y*d)%1)throw Error('fractional origin')
        for(let line of [a,b]) for(let [x,y] of line.slice(5,20)) {
            if(Math.min(x-patch.x,patch.x+patch.width-x,y-patch.y,patch.y+patch.height-y)<8)
                throw Error('clipped')
        }
        checks++
    }
}
JSON.stringify(checks)
""")
        self.assertEqual(out, 360)


@unittest.skipIf(np is None, "local DSP extras")
class Mist(unittest.TestCase):
    def test_one_bass_return_with_delayed_mass_transfer(self):
        bass = np.zeros(280)
        bass[100:] = 1.0
        field = motion.openings(bass, bass, bass)
        self.assertFalse(field[:101].any())
        self.assertEqual(field.argmax(axis=0).tolist(), [104, 109, 115])
        self.assertFalse(field[178:].any())
        self.assertFalse(motion.openings(bass * 0, bass, bass).any())
        impulses = np.tile(np.r_[1.0, np.zeros(9)], 28)
        self.assertFalse(motion.openings(impulses, impulses, impulses).any())

    def test_stereo_reentry_not_an_impact(self):
        t = np.arange(motion.RATE * 4) / motion.RATE
        a = np.sin(220 * t * 2 * np.pi) * 0.25
        b = np.sin(410 * t * 2 * np.pi) * 0.15
        mono = motion.build(a, motion.RATE)
        stereo = motion.build(np.column_stack((a + b, a - b)), motion.RATE)
        self.assertFalse(mono.currents.any())
        self.assertFalse(stereo.currents[:, :3].any())
        self.assertGreater(stereo.currents[-1, 3], 0.3)
        self.assertEqual(stereo.scene(2.314), stereo.scene(2.314))
