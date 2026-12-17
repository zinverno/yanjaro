import subprocess
import sys
import unittest
from threading import Event

from test_desktop import until
from test_wave import StubPlayer
from yanjaro.api import MusicApi
from yanjaro.controller import PlaybackController
from yanjaro.local import LocalCollection
from yanjaro.providers import Provider, Track, Stream


class SourcesTest(unittest.TestCase):
    def test_core_without_service_sdk(self):
        subprocess.run([sys.executable,'-c',
            "import sys; from yanjaro import atlas, atmosphere, acoustics, resonance, journey; "
            "assert not {'yandex_music','yanjaro.api'} & sys.modules.keys()"],check=True)
        for provider in (MusicApi(),LocalCollection()):
            self.assertIsInstance(provider,Provider)
            self.assertFalse(provider.capabilities.can_import)
            self.assertEqual(provider.capabilities.analysis,'forbidden')

    def test_background_stream_stays_paused(self):
        started,release = Event(),Event()
        row = Track('23','Test','Artist',120,True)
        class Slow(LocalCollection):
            def stream(self,key,cancel=None):
                started.set()
                release.wait(5)
                return Stream(row,'local')

        c = PlaybackController(StubPlayer(),Slow())
        try:
            c._state.update(signedIn=True,local=True)
            c.start_wave('user:onyourwave')
            self.assertFalse(c.wave_station)
            c.queue = [row.row()]
            c.queue_index = 0
            c._play_queue()
            until(started.is_set)
            c.suspend()
            release.set()
            until(lambda:c.player.state['loaded'])
            self.assertTrue(c.player.state['paused'])
            until(lambda:c.playback_status()=='paused')
            self.assertEqual(c.queue[0]['id'],'23')
        finally:
            release.set()
            c.close()
