"""One physical mpv playlist and one independent logical history."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from test_desktop import until
from yanjaro.controller import PlaybackController
from yanjaro.local import LocalCollection, stamp
from yanjaro.player import Player
from yanjaro.providers import Track


class BackendTests(unittest.TestCase):
    def test_incompatible_mpv_reports_an_actionable_error(self):
        with patch("mpv.MPV", side_effect=AttributeError("unsupported player option")):
            player = Player()
        self.assertFalse(player.state["ready"])
        self.assertIn("libmpv", player.error)
        player.close()


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        provider = LocalCollection()
        for key in ('1','2','3'):
            f = Path(tmp.name)/key
            f.write_bytes(key.encode())
            provider.files[key] = f
            provider.stamps[key] = stamp(f)
            provider.tracks[key] = Track(key, key, 'local', 20, True)
        with patch.dict('sys.modules',mpv=None):
            p = self.player = Player()
        p.error = ''
        p.engine = Mock()
        p.state.update(ready=True)
        c = self.c = PlaybackController(p,provider)
        self.addCleanup(c.close)
        self.assertIsNone(c._watch)
        c._state.update(signedIn=True,local=True)
        c.pages['files'].update(rows=provider.track_rows(provider.tracks),status='ready')
        c._build_queue('1',origin='files')
        self.loaded(41)
        self.arm()

    def loaded(self, entry):
        p = self.player
        until(lambda:p._awaiting)
        p._receive('accepted',(p.revision,dict(playlist_entry_id=entry)))
        p._receive('loaded',(entry,dict(duration=20,seekable=True,paused=False)))

    def arm(self):
        p = self.player
        p._receive('time-pos',(p.entry,16.0))
        self.c._timer_tick()
        until(lambda:p._queued)
        p._receive('appended',(p._queued[0],dict(playlist_entry_id=p.entry+1)))

    def test_ready_scene_only_on_adopted_occurrence(self):
        c,p = self.c,self.player
        ready=c._next_scene
        until(ready.done)
        expected=c.studio._light(c.queue[1])
        self.assertEqual(c.studio.current['id'],'1')
        with patch('yanjaro.studio.atmosphere.environment',side_effect=AssertionError('recomputed')):
            p._receive('ended',(41,None))
        self.assertIsNone(c._next_scene)
        self.assertEqual(c.studio.current['id'],'2')
        self.assertEqual(c.studio.scene,expected)
        self.assertIs(c.studio.scene,ready.result()[-1])
        self.assertEqual(c.queue_history,['1'])

    def test_reject_stale_pending_or_failed_scene(self):
        from concurrent.futures import Future
        c=self.c
        row=c.queue[1]
        ready=c._next_scene
        until(ready.done)
        self.assertIsNone(c.studio.prepare_scene(dict(row,routeStep=2)))
        updated=dict(row,title='New title')
        self.assertIsNot(c.studio._light(updated,prepared=ready),ready.result()[-1])
        c.studio.palette_cache[row.get('cover')]=(.82,.44,.28)
        expected=c.studio._light(row)
        self.assertEqual(c.studio._light(row,prepared=ready),expected)
        self.assertNotEqual(ready.result()[-1],expected)
        job=Future()
        self.assertEqual(c.studio._light(row,prepared=job),expected)
        job.set_exception(ValueError())
        self.assertEqual(c.studio._light(row,prepared=job),expected)
        cancelled=Future()
        cancelled.cancel()
        self.assertEqual(c.studio._light(row,prepared=cancelled),expected)
        c.seek(2)
        self.assertIsNone(c._next_scene)

    def test_consumption_is_once_per_occurrence(self):
        c,p = self.c,self.player
        self.assertEqual(c.queue_history,['1'])
        p._receive('ended',(41,None))
        self.assertEqual((c.queue_index,p.entry),(1,42))
        p._receive('ended',(41,None))
        p._receive('loaded',(42,dict(duration=20,position=0.0)))
        self.assertEqual(c.queue_history,['1'])
        p._receive('time-pos',(42,.02))
        p._receive('time-pos',(42,.03))
        self.assertEqual(c.queue_history,['1','2'])
        self.assertEqual([x.args[2] for x in p.engine.command_async.call_args_list if x.args[0]=='loadfile'],
                         ['replace','append'])
        self.assertTrue(any(x.args==('playlist-clear',) for x in p.engine.command_async.call_args_list))

    def test_manual_next_then_queued_eof_and_previous(self):
        c,p = self.c,self.player
        c.next_track()
        p._receive('ended',(41,None))
        p._receive('loaded',(42,{}))
        self.loaded(43)
        self.assertEqual((c.queue_index,c.queue_history),(1,['1','2']))
        self.arm()
        c.previous_track()
        p._receive('ended',(43,None))
        self.assertIsNone(p._queued)
        self.loaded(45)
        self.assertEqual(c.current_track.id,'1')
        self.assertEqual(c.queue_history,['1','2'])

    def test_edit_late_reply_and_repeat(self):
        c,p = self.c,self.player
        ticket=p._queued[0]
        c.play_next(c.api.tracks['3'].row())
        until(lambda:c._next_stream is not None)
        self.assertEqual(c._next_stream.track.id,'3')
        p._receive('appended',(ticket,dict(playlist_entry_id=42)))
        self.assertIsNone(p._queued[1])
        c.set_repeat('Track')
        until(lambda:c._next_stream is not None)
        self.assertEqual(c._next_stream.track.id,'1')
        p._receive('appended',(p._queued[0],dict(playlist_entry_id=44)))
        p._receive('ended',(41,None))
        p._receive('loaded',(44,dict(duration=20,position=.1)))
        self.assertEqual((c.queue_index,c.queue_history),(0,['1','1']))

    def test_seek_shuffle_suspend_and_late_eof(self):
        c,p = self.c,self.player
        c.seek(3)
        self.assertIsNone(p._queued)
        self.assertIsNone(c._watch)
        p._receive('time-pos',(41,3))
        p._receive('restart',(41,3))
        self.arm()
        with patch('yanjaro.controller.random.shuffle',lambda rows:rows.reverse()):
            c.set_shuffle(True)
        until(lambda:c._next_stream is not None)
        self.assertEqual(c._next_stream.track.id,'3')
        c.suspend()
        p._receive('ended',(41,None))
        self.assertIsNone(p._queued)
        self.assertEqual((c.queue_index,c.queue_history),(0,['1']))
        c.suspended = False
        c.play_resume()
        self.loaded(44)
        self.assertEqual(c.queue_history,['1','3'])

    def test_file_disappears_or_current_fails(self):
        c,p = self.c,self.player
        c.api.files['2'].unlink()
        until(lambda:not p._queued)
        p._receive('ended',(41,None))
        until(lambda:c.state['playerError'])
        self.assertEqual(c.queue_history,['1'])
        c.next_track()
        self.loaded(43)
        self.assertEqual(c.queue_history,['1','3'])

    def test_error_on_current_does_not_start_orphan(self):
        c,p = self.c,self.player
        p._receive('error',(41,None))
        p._receive('loaded',(42,{}))
        self.assertIsNone(p._queued)
        self.assertEqual(c.queue_history,['1'])
        self.assertTrue(c.state['playerError'])
        self.assertTrue(any(x.args==('stop',) for x in p.engine.command_async.call_args_list))
