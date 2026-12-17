"""Regression cases for the collection, source boundaries and editable queues."""
import json
import os
import tempfile
from pathlib import Path
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PySide6.QtTest import QTest

from yanjaro.api import ApiError, MusicApi, Page, Stream, Track
from yanjaro.controller import PlaybackController
from yanjaro.resonance import build
from yanjaro.storage import account_path
from test_api import track
from test_desktop import until
from test_resonance import TRACKS, ROWS, SOUNDS
from test_wave import StubPlayer


class Craft(unittest.TestCase):
    def setUp(self):
        self.api = Mock()
        self.api.stream.side_effect = lambda key,cancel:Stream(TRACKS[key],'synthetic')
        self.c = PlaybackController(StubPlayer(),self.api)
        self.c._state.update(signedIn=True)
        self.addCleanup(self.c.close)
        self.j = self.c.studio.journey

    def test_auto_load_all_1086_and_reenter_cached_graph(self):
        ids = tuple(map(str,range(1086)))
        def page(number):
            part = ids[number*50:number*50+50]
            return Page([Track(k,'Test '+k,'Band '+str(int(k)//5),170,True).row() for k in part],
                        part[-1]!=ids[-1], total=len(ids),ids=ids)
        self.api.likes.side_effect = page
        counts = []
        self.j.mapped.connect(lambda:counts.append(len(self.j.graph.rows)) if self.j.graph else None)
        self.c.show('atlas')
        until(lambda:self.j.graph and len(self.j.graph.rows)==len(ids),10)
        self.assertEqual(self.c.state['likesCount'],len(ids))
        self.assertEqual(set(self.j.graph.positions),set(ids))
        self.assertTrue(any(0<n<len(ids) for n in counts))
        graph = self.j.graph
        self.c.show('likes')
        self.c.show('atlas')
        self.assertIs(self.j.graph,graph)
        self.assertEqual([x.args[0] for x in self.api.likes.call_args_list],list(range(22)))
        self.api.stream.assert_not_called()

    def test_player_pin_belongs_to_the_active_account(self):
        c=self.c
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,XDG_STATE_HOME=tmp):
            c.account_id='one'
            c.store=Mock()
            c.studio.reset()
            c.studio.option('playerPinned',True)
            c.account_id='two'
            c.studio.reset()
            self.assertFalse(c.studio.state['playerPinned'])
            c.account_id='one'
            c.studio.reset()
            self.assertTrue(c.studio.state['playerPinned'])
            self.assertFalse(c.studio.learning)

    def test_local_display_accepts_only_known_non_listening_flags(self):
        studio = self.c.studio
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"display.json"
            studio.load_display(path)
            studio.option("playerPinned",True)
            studio.option("enabled",True)
            values = json.loads(path.read_text())
            self.assertEqual(values,dict(version=1,playerPinned=True,reduced=False,adapt=True))
            studio.reset()
            studio.load_display(path)
            self.assertTrue(studio.settings["playerPinned"])
            self.assertFalse(studio.learning)
            for unknown in (dict(version=2),dict(values,adapt="false"),dict(values,enabled=True)):
                path.write_text(json.dumps(unknown))
                studio.reset()
                studio.load_display(path)
                studio.option("reduced",True)
                self.assertEqual(json.loads(path.read_text()),unknown)
                self.assertFalse(studio.learning)

    def test_area_preview_matches_queue_after_filtering_and_metadata_grouping(self):
        c,j=self.c,self.j
        rows=[dict(row,artist='A',albumId='') for row in ROWS[:6]]
        rows[0]['artist']='A, B'
        rows[1]['available']=False
        rows[3].update(artist='A, B',title=rows[0]['title'])
        c.pages['likes'].update(status='ready',rows=rows,ids=tuple(r['id'] for r in rows))
        c.liked_ids=set(c.pages['likes']['ids'])
        c.studio.option('enabled',True)
        c.studio.profile.rate('3',-2)
        c.show('atlas')
        until(lambda:j.graph is not None)
        groups=[(r['groupTitle'],r['groupSize']) for r in j.graph.view() if r['groupSize']]
        self.assertEqual(groups,[('A',6)])
        area=j.area('1')
        self.assertEqual(set(area),{'1','5','6'})
        j.prepare('Stay',['1'],0,0,0,False)
        until(lambda:not j.state['busy'])
        self.assertEqual([r['id'] for r in j.route],area)
        self.assertTrue(all(r['transition'] is None for r in j.route))
        self.api.stream.assert_not_called()
        j.play()
        until(lambda:c.playback_status()=='playing')
        j.play_one('6')
        until(lambda:c.state['currentId']=='6' and c.playback_status()=='playing')
        self.assertEqual([r['id'] for r in c.queue],area)
        j.play_one('2')
        self.assertEqual(c.state['currentId'],'6')

    def test_stop_pagination_on_leave_and_retry_failed_page(self):
        ids = tuple(SOUNDS)
        self.api.likes.side_effect = [Page(ROWS[:4],more=True,ids=ids),ApiError('offline'),Page(ROWS[4:],ids=ids)]
        self.c.show('atlas')
        until(lambda:self.j.graph and len(self.j.graph.rows)==4)
        self.c.show('library')
        QTest.qWait(260)
        self.assertEqual(self.api.likes.call_count,1)
        self.c.show('atlas')
        until(lambda:self.c.state['likesError'])
        self.assertFalse(self.c.state['filling'])
        self.assertEqual(len(self.j.graph.rows),4)
        self.c.retry_page()
        until(lambda:self.j.graph and len(self.j.graph.rows)==len(ids))
        self.assertEqual([x.args[0] for x in self.api.likes.call_args_list],[0,1,1])

    def test_provider_checks_identity_and_honors_cancel(self):
        sdk = Mock()
        client = MusicApi(sdk)
        client.authenticated = True
        response = SimpleNamespace(track=track('2'),similar_tracks=[track('3')])
        sdk.tracks_similar.return_value = response
        with self.assertRaises(ApiError):
            client.candidates('similar','1')
        response.track = track()
        self.assertEqual(client.candidates('similar','1')[0]['id'],'3')
        # Set up both replies before dispatch. The first request is already in
        # flight when the anchor changes, so cancelling its Future cannot stop it.
        started,release = Event(),Event()
        self.addCleanup(release.set)
        def candidates(kind,key):
            if key=='1':
                started.set()
                if not release.wait(5):
                    raise TimeoutError
                return [ROWS[1]]
            return [ROWS[2], ROWS[0], ROWS[0],dict(ROWS[1],available=False),ROWS[3]]
        self.api.candidates.side_effect = candidates
        self.c.show('resonance')
        s = self.c.studio
        s.explore(ROWS[0])
        s.ask_provider()
        request,late = s.request,s.related_job
        self.assertTrue(started.wait(2))
        s.explore(ROWS[2])
        s.related_result(request,[ROWS[1]],'')
        self.assertFalse(self.c.content['rows'])
        s.ask_provider()
        release.set()
        until(lambda:not s.related_job)
        self.assertTrue(late.done())
        self.assertEqual(self.api.candidates.call_count,2)
        s.related_result(request,[ROWS[1]],'')
        self.assertTrue(s.state['provider'])
        self.assertEqual([r['id'] for r in self.c.content['rows']],['1','4'])
        self.assertTrue(all('Яндекс' in r['reason'] for r in self.c.content['rows']))
        self.api.stream.assert_not_called()

    def test_no_random_or_homonymous_metadata_matches(self):
        seed = Track('1','A','Band',180,True,'a',artists=({'id':'1','title':'Band'},)).row()
        rows = [Track('2','B','Other',180,True,'b').row(),
                dict(seed,id='3',title='C',albumId='c',artists=[dict(id='2',title='Band')])]
        def results():
            return build(seed,rows,{},'Discovery',.9,.4,.7,dict(events=[],ratings={}),set(),Event())
        self.assertFalse(results())
        rows.append(dict(seed,id='4',title='D',albumId='c'))
        self.assertEqual([r['reason'] for r in results()],['Общий исполнитель'])

    def test_position_signals_and_append_without_source_change(self):
        c = self.c
        c.pages['likes'].update(status='ready',rows=ROWS[:2])
        c.play('1')
        until(lambda:c.playback_status()=='playing')
        events,notify = [],[]
        c.changed.connect(lambda:events.append(True))
        c.positionChanged.connect(lambda:notify.append(c.position))
        for i in range(120):
            c.player.state['position'] = i
            c.player.changed.emit()
        self.assertEqual(notify,list(range(120)))
        self.assertEqual(events,[])
        c.enqueue([ROWS[0],ROWS[2],dict(ROWS[3],available=False)])
        self.assertEqual([r['id'] for r in c.queue],['1','2','3'])
        self.assertEqual(c.player.played,['1'])
        self.api.entity.return_value = Page([])
        c.open_entity('artist','1')
        c.navigate('home')
        self.assertTrue(c.state['canBack'])
        c.back()
        self.assertEqual(c.state['view'],'artist:1')
        c.back()
        self.assertEqual(c.state['view'],'likes')
        self.assertFalse(c.state['canBack'])
        self.assertEqual(c.state['currentId'],'1')

    def test_saved_route_is_account_scoped_and_rechecked(self):
        self.c.pages['likes'].update(rows=ROWS,status='ready',ids=tuple(SOUNDS))
        self.c.studio.sounds = SOUNDS
        self.c.liked_ids = set(SOUNDS)
        self.c.show('atlas')
        until(lambda:bool(self.j.graph and self.j.graph.rows))
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,XDG_STATE_HOME=d):
            self.c.store = Mock()
            self.c.account_id = 'first'
            self.j.load_saved()
            self.j.prepare('Journey',['1','2'],15,.65,0,False)
            until(lambda:bool(self.j.route))
            ids = [r['id'] for r in self.j.route]
            self.j.save_route()
            path = account_path('first','journeys.json')
            self.assertEqual(path.stat().st_mode & 0o777,0o600)
            self.assertEqual(json.loads(path.read_text())['routes'],[dict(ids=ids,mode='Journey')])
            self.c.account_id='other'
            self.j.load_saved()
            self.assertFalse(self.j.saved)
            self.c.account_id='first'
            self.j.load_saved()
            self.assertEqual(self.j.recall(0),ids)
            self.j.graph.rows['1'] = dict(self.j.graph.rows['1'],available=False)
            self.assertFalse(self.j.recall(0))
            self.assertFalse(self.j.route)
            self.j.forget(0)
            self.assertFalse(self.j.saved)
            path.write_text('{"version":99}')
            self.j.load_saved()
            self.assertIsNone(self.j.saved_path)
            self.assertEqual(json.loads(path.read_text()),{'version':99})
        self.assertFalse(self.c.queue)

    def test_new_transport_command_cancels_pending_intent_but_not_queue(self):
        c = self.c
        c.pages['likes'].update(rows=ROWS,status='ready',ids=tuple(SOUNDS))
        c.show('likes')
        c.play('1')
        until(lambda:c.playback_status()=='playing')
        queue = c.queue.copy()
        c.player.seek = Mock()
        for command in (lambda:c.seek(30),c.pause,c.play_resume,c.stop):
            self.j.intent_guard = (self.j._playing(),c.desired_paused)
            self.j.note = 'Pending'
            command()
            self.assertIsNone(self.j.intent_guard)
            self.assertEqual(c.queue,queue)
        c.player.seek.assert_called_once_with(30)

    def test_failed_or_superseded_intent_cannot_take_over_player(self):
        c, j = self.c,self.j
        c.pages['likes'].update(rows=ROWS,status='ready',ids=tuple(SOUNDS))
        c.play('1')
        until(lambda:c.playback_status()=='playing')
        previous, stream = c.queue, c.play_session
        notes = []
        c.notice.connect(notes.append)
        j.intent_guard = (j._playing(),c.desired_paused)
        j.receive('trip',None)
        self.assertIn('Очередь не менялась', notes[-1])
        token = Event()
        j.intent_guard = (j._playing(),c.desired_paused)
        c.studio.jobs['trip'] = (token,Mock())
        c.navigate('home')
        self.assertTrue(token.is_set())
        c.studio._receive('trip',token,(ROWS,'',None))
        self.assertFalse(j.route)
        self.assertIs(c.play_session,stream)
        self.assertIs(c.queue,previous)
        self.assertEqual(c.state['view'],'home')

    def test_journey_end_replay_and_failure_leave_the_queue_intact(self):
        c = self.c
        c.pages['likes'].update(rows=ROWS,status='ready',ids=tuple(SOUNDS))
        c.studio.sounds = SOUNDS
        c.liked_ids = set(SOUNDS)
        c.show('atlas')
        until(lambda:self.j.graph is not None)
        self.j.prepare('Journey',['1','2'],15,.65,0,False)
        until(lambda:bool(self.j.route))
        self.j.play()
        until(lambda:c.playback_status()=='playing')
        planned = [r['id'] for r in c.queue]
        self.assertGreater(len(planned),2)
        c.play_next(ROWS[2])
        c.enqueue([ROWS[3]])
        self.assertEqual([r['id'] for r in c.queue],planned)
        self.j.clear()
        self.j.inspect_active()
        self.assertEqual([r['id'] for r in self.j.route],planned)
        c.set_shuffle(True)
        self.assertFalse(c.shuffle_enabled)
        stream = self.api.stream.side_effect
        self.api.stream.side_effect = ApiError('offline')
        c.next_track()
        until(lambda:c.playback_status()=='error')
        self.assertEqual([r['id'] for r in c.queue],planned)
        self.assertEqual(c.state['currentId'],planned[1])
        self.api.stream.side_effect = stream
        c.retry_play()
        until(lambda:c.playback_status()=='playing')
        self.assertEqual(c.current_track.id,planned[1])
        c.jump_queue(len(planned)-1)
        until(lambda:c.playback_status()=='playing')
        c.player.ended.emit()
        self.assertTrue(c.state['journeyDone'])
        self.j.play()
        until(lambda:c.playback_status()=='playing')
        self.assertFalse(c.state['journeyDone'])
        self.assertEqual(c.queue_index,0)
        revision = c.play_revision
        self.j.leave()
        self.assertFalse(c.state['onJourney'])
        self.assertEqual([r['id'] for r in c.queue],planned)
        self.assertEqual((c.play_revision,c.queue_index),(revision,0))
        c.show('likes')
        c.play('1')
        until(lambda:c.playback_status()=='playing')
        self.assertFalse(c.activeRoute)
        self.assertEqual(c.queue_page_key,'likes')

    def test_favorite_on_home_keeps_the_stage_and_does_not_restart(self):
        c = self.c
        c.pages['likes'].update(rows=ROWS,status='ready',ids=tuple(SOUNDS))
        c.show('home')
        c.play_favorite('2')
        until(lambda:c.playback_status()=='playing')
        c.play_favorite('2')
        self.assertEqual(c.state['view'],'home')
        self.assertEqual(c.queue_page_key,'likes')
        self.assertEqual(c.queue_index,1)
        self.assertEqual(self.api.stream.call_count,1)
