"""Small deterministic tests of the shipped Flow kernel and playback clock."""

import json
from concurrent.futures import Future
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtQml import QJSEngine
from test_desktop import APP

from yanjaro.relief import Accompaniment


class Flow(TestCase):
    def test_phrase_history_seek_and_independent_inputs(self):
        self.assertIsNotNone(APP)
        js = QJSEngine()
        kernel = Path(__file__).parents[1] / "yanjaro/Stream.js"
        result = js.evaluate(
            kernel.read_text().split("\n", 1)[1]
            + """
        function run(lo, tone, hit, dt) {
            let state=still()
            for(let i=0;i<3/dt;i++)
                state=evolve(state,[0,lo,tone,hit,0,.4,.32,1,0],dt,0,false)
            return state
        }
        const low=run(1,0,0,.025), held=run(0,1,0,.025)
        const lead=run(0,0,.8,.025), slower=run(0,0,.8,.05)
        const silence=[0,0,0,0,0,0,0,0,0]
        const seek=evolve(lead,silence,.025,0,true)
        const cut=evolve(lead,silence,.025,1,false)
        let fading=lead
        for(let i=0;i<100;i++) fading=release(fading,.025)
        JSON.stringify([shape(low,1,0),shape(held,1,0),lead,slower,seek,cut,fading])
        """
        )
        self.assertFalse(result.isError(), result.toString())
        low, held, lead, slower, seek, cut, fading = json.loads(result.toString())
        self.assertGreater(low["scaleY"], held["scaleY"])
        self.assertGreater(held["length"], low["length"])
        self.assertAlmostEqual(lead["distance"], slower["distance"], delta=0.04)
        self.assertGreater(cut["distance"], lead["distance"])
        self.assertAlmostEqual(cut["depth"], lead["depth"], delta=0.01)
        self.assertAlmostEqual(cut["speed"], lead["speed"], delta=0.11)
        self.assertEqual(seek["impulse"], 0)
        self.assertEqual(seek["distance"], lead["distance"])
        self.assertGreater(fading["distance"], lead["distance"])
        self.assertLess(fading["speed"], 0.001)
        self.assertLess(fading["impulse"], 0.001)

    def test_late_analysis_cannot_replace_the_new_page(self):
        old, new = Event(), Event()
        job = Future()
        sample = SimpleNamespace(jobs={"page": (new, job)}, pages={})
        old.set()
        Accompaniment.receive(sample, "page", old, job)
        self.assertEqual(sample.pages, {})
        self.assertIs(sample.jobs["page"][0], new)

    def test_mpv_buffer_pause_speed_and_sample_horizon(self):
        state = {"position": 5.0, "speed": 1.5, "loaded": True, "paused": False}
        sample = SimpleNamespace(c=SimpleNamespace(player=SimpleNamespace(state=state)), anchor=10.0)
        with patch("yanjaro.relief.monotonic", return_value=10.12):
            self.assertAlmostEqual(Accompaniment.clock(sample), 5.18)
            for attr in ("seeking", "buffering", "paused"):
                state[attr] = True
                self.assertEqual(Accompaniment.clock(sample), 5)
                state[attr] = False
        with patch("yanjaro.relief.monotonic", return_value=13.0):
            self.assertLess(Accompaniment.clock(sample), 5.37)
