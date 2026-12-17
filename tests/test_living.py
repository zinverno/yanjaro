"""In-memory occurrences, explicit edits and reversible planning."""
from copy import copy
from unittest import TestCase
from unittest.mock import Mock
from yanjaro.api import Track, Stream
from yanjaro.controller import PlaybackController
from test_desktop import until
from test_wave import StubPlayer


class Listening(TestCase):
    def setUp(self):
        tracks = [Track(str(i),'Song '+str(i),'',120,True) for i in range(6)]
        api = Mock()
        api.stream.side_effect = lambda id,cancel: Stream(tracks[int(id)], 'https://example.test/a')
        self.c = c = PlaybackController(StubPlayer(),api)
        self.addCleanup(c.close)
        self.live = c.studio.journey.live
        c._state['signedIn'] = True
        c.pages['likes'].update(rows=[t.row() for t in tracks],status='ready',ids=tuple(t.id for t in tracks))
        c.play('0')
        self.wait('0')

    def wait(self, key):
        until(lambda:self.c.play_session and self.c.state['currentId']==key)

    def test_echo_insert_then_undo_preserves_occurrences_and_playback(self):
        c = self.c
        old = [row.token for row in c.queue]
        stream = c.play_session
        c.play_next(c.queue[4])
        c.play_next(c.queue[1])
        self.assertEqual(c.queue[1].token, old[4])
        self.live.undo()
        self.assertEqual([row.token for row in c.queue], old)
        self.assertIs(stream, c.play_session)
        c.play_next(c.queue[4])
        c.next_track()
        self.wait('4')
        self.assertFalse(self.live.edit['undo'])

    def test_move_future_and_repeat_past(self):
        c = self.c
        c.next_track()
        self.wait('1')
        stream = c.play_session
        first = c.queue[0].token
        self.live.next('0',first)
        self.assertEqual([r['id'] for r in c.queue[:4]],['0','1','0','2'])
        repeat = c.queue[2].token
        self.assertNotEqual(first,repeat)
        last = c.queue[-1].token
        self.live.next('5',last)
        self.assertEqual(c.queue[2].token,last)
        self.assertIs(c.play_session,stream)
        self.live.undo()
        self.assertEqual(c.queue[2].token,repeat)
        c.next_track()
        self.wait('0')
        c.previous_track()
        self.wait('1')
        c.next_track()
        self.wait('0')
        self.assertEqual(c.queue_index,2)
        self.assertEqual(c.queue[2].token,repeat)

    def test_preview_keeps_pair_and_pause_and_expires_after_external_edit(self):
        c = self.c
        c.pause()
        old = [r.token for r in c.queue]
        self.live.j.graph = Mock(rows={r['id']:r for r in c.queue},sounds={})
        self.live.guard = self.live._stamp()
        self.live.proposal = [c.queue[4].copy()]
        c.play_next(c.queue[5])
        self.assertFalse(self.live.proposal)
        self.live.accept()
        self.assertFalse(c.state['onJourney'])
        self.live.guard = self.live._stamp()
        self.live.proposal = [c.queue[4].copy()]
        self.live.accept()
        self.assertTrue(c.state['onJourney'])
        self.assertEqual([r.token for r in c.queue[:2]],[old[0],old[5]])
        self.live.undo()
        self.assertEqual([r.token for r in c.queue], [old[0],old[5],*old[1:5]])
        self.assertTrue(c.desired_paused)
        self.assertFalse(c.state['onJourney'])

    def test_manual_step_does_not_inherit_connection(self):
        c = self.c
        c.queue_page_key = 'atlas'
        for i,r in enumerate(c.queue):
            r.update(transition=.1,routeStep=i+1,routeLength=len(c.queue))
        c.queueChanged.emit()
        original = [copy(r) for r in c.queue]
        self.live.next('3',c.queue[3].token)
        self.assertTrue(c.state['onJourney'])
        self.assertEqual([i for i,r in enumerate(c.queue) if 'transition' not in r],[1,2,4])
        self.live.undo()
        self.assertEqual(c.queue,original)

    def test_replaying_saved_selection_preserves_occurrences_and_steps(self):
        c = self.c
        rows = [dict(c.queue[k],routeStep=i+1,routeLength=4) for i,k in enumerate([2,4,2,3])]
        c.studio.journey.start(rows,'Selection')
        self.wait('2')
        self.assertEqual([r['id'] for r in c.queue],['2','4','2','3'])
        self.assertEqual([r['routeStep'] for r in c.queue],[1,2,3,4])
        self.assertEqual(len({r.token for r in c.queue}),4)

    def test_disabling_echo_cancels_context_and_unconfirmed_changes(self):
        self.live.center = '2'
        self.live.near = [self.c.queue[4]]
        self.live.orbit_query = ('2',)
        self.live.target = '3'
        self.live.proposal = [self.c.queue[3]]
        self.c.studio.option('resonance',False)
        self.assertEqual(self.live.near,[])
        self.assertIsNone(self.live.orbit_query)
        self.assertFalse(self.live.proposal)
        self.assertFalse(self.live.target)
