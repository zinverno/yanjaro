"""Public fixtures. No provider session, audio or user storage."""
from dataclasses import replace
import os
from pathlib import Path
import tempfile
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PySide6.QtCore import QCoreApplication, QEvent, QPointF, Qt
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtTest import QTest
from yanjaro import atlas
from yanjaro.api import Page, Stream, artwork, track_model
from yanjaro.controller import PlaybackController
from test_api import track
from test_desktop import until, visual_items
from test_resonance import SOUNDS, ROWS, TRACKS, database
from test_wave import StubPlayer


class AtlasTests(unittest.TestCase):
    def setUp(self):
        self.stop = Event()
        self.graph = atlas.build(ROWS,SOUNDS,set(SOUNDS),None,self.stop)
        self.prefs = dict(events=[],ratings={})

    def test_graph_cache_insertion_order_and_projection(self):
        before = atlas.build(ROWS[:-1],SOUNDS,set(),None,self.stop)
        after = atlas.build(ROWS[::-1]+[ROWS[0]],SOUNDS,set(),before,self.stop)
        self.assertEqual(self.graph.links,after.links)
        self.assertEqual(len(set(after.positions.values())),len(SOUNDS))
        for key,pair in before.positions.items():
            self.assertEqual(pair,after.positions[key])
        self.assertEqual(atlas.build(ROWS,SOUNDS,set(),replace(before,version='old'),self.stop).positions,
                         self.graph.positions)
        for key,edges in after.links.items():
            self.assertLessEqual(len(edges),atlas.K)
            for other,d in edges.items():
                self.assertEqual(d,atlas.distance(SOUNDS[key],SOUNDS[other]))
        with patch.object(atlas,'distance',side_effect=AssertionError):
            cached = atlas.build(ROWS,SOUNDS,set(),after,self.stop)
            self.assertEqual(cached.positions,after.positions)
        self.stop.set()
        self.assertIsNone(atlas.build(ROWS,SOUNDS,set(),None,self.stop))

    def test_sound_groups_count_only_direct_links_once(self):
        links = {k:{} for k in SOUNDS}
        links['1'] = {'2':.22,'3':.15}
        links['2'] = {'3':.18}
        rows = replace(self.graph,links=links).view()
        self.assertEqual(sum(r['groupSize'] for r in rows),len(SOUNDS))
        self.assertEqual([(r['id'],r['groupSize']) for r in rows if r['groupSize']>1],[('1',3)])
        self.assertEqual([r['groupTitle'] for r in rows if r['groupTitle']],[self.graph.rows['1']['title']])

    def test_metadata_islands_and_no_fake_audio_paths(self):
        rows = [dict(r,albumId='') for r in ROWS]
        g = atlas.build(rows,{'2':SOUNDS['2']},set(),None,self.stop)
        self.assertEqual(set(g.neighborhood('1')),{'1','7','13'})
        self.assertIsNone(g.center('1'))
        self.assertFalse(g.links['2'])
        unavailable = dict(kind='track',id='101:3',title='Трек недоступен',duration=0,available=False)
        item = atlas.build([unavailable],{},set(),None,self.stop).view()[0]
        self.assertFalse(item['available'])
        self.assertEqual(item['artist'],'')
        self.assertIsNone(atlas.preview(g,['1','7'])[1]['transition'])
        with self.assertRaises(atlas.Unreachable):
            atlas.plan(g,['1','7'],900,.5,0,self.prefs,self.stop)
        with self.assertRaises(atlas.Unreachable):
            atlas.plan(replace(self.graph,links=dict(self.graph.links,**{'1':{}})),['1','2'],900,0,0,self.prefs,self.stop)

    def test_waypoints_drift_explore_and_exclusions(self):
        self.prefs['ratings']['4'] = {'value':-2}
        rows = [dict(r) for r in ROWS]
        rows[4]['available'] = False
        rows[5].update(artist=rows[0]['artist'],title=rows[0]['title']+' (Remastered 2024)')
        sounds = dict(SOUNDS)
        sounds['7'] = sounds['1']
        g = atlas.build(rows,sounds,{'1','2','10'},None,self.stop)
        def plan(outside,drift=False):
            return atlas.plan(g,['1'] if drift else ['1','10','2'],1800,.5,outside,self.prefs,self.stop,['8'],drift)
        self.assertEqual(plan(0),['1','10','2'])
        path = plan(2)
        self.assertEqual(path,plan(2))
        self.assertEqual([k for k in path if k in g.liked],['1','10','2'])
        self.assertLessEqual(len(set(path)-g.liked),2)
        for path in (path,plan(8,True)):
            self.assertGreater(len(path),2)
            self.assertFalse(set(path)&set('45678'))
            self.assertEqual(len(path),len(set(path)))
            self.assertTrue(all(b in g.links[a] for a,b in zip(path,path[1:])))
        for goal in '14567':
            with self.assertRaises(atlas.Unreachable):
                atlas.plan(g,['1',goal],600,.5,3,self.prefs,self.stop)
        self.stop.set()
        self.assertEqual(plan(2),[])

    def test_cover_host_and_album_fallback(self):
        host = 'music-avatars.music.yandex.net'
        uri = host+'/get-music-content/a/%%'
        album = SimpleNamespace(cover_uri=uri,id=3)
        self.assertEqual(track_model(track(cover_uri='bad.host/%%',albums=[album])).cover,
                         'https://'+host+'/get-music-content/a/100x100')
        for prefix in ('','//','https://'):
            self.assertTrue(artwork(prefix+uri,'600x600').endswith('/600x600'))
        for invalid in ('http://'+uri,host+'.other.invalid/a','user@'+uri,host+':123/a',
                        uri+'?token=bad',uri+'#x',uri+'\n','https://[bad','fake\\@'+uri):
            self.assertFalse(artwork(invalid))


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.api = Mock()
        self.api.stream.side_effect = lambda key,cancel=None:Stream(TRACKS[key],'synthetic')
        self.c = PlaybackController(StubPlayer(),self.api)
        self.c._state['signedIn'] = True
        self.j = self.c.studio.journey
        self.addCleanup(self.c.close)

    def test_discovery_consent_validation_and_disconnect(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,HOME=tmp,XDG_DATA_HOME=tmp):
            root = Path(tmp)/'yanjaro-personal-acoustic'
            for folder in ('current','wrong','broken'):
                d = root/folder
                d.mkdir(parents=True,mode=0o700)
                path = d/'index.sqlite3'
                if folder=='broken':
                    path.write_bytes(b'bad')
                    path.chmod(0o600)
                else:
                    database(path,folder=='wrong')
            studio = self.c.studio
            studio.discover()
            until(lambda:studio.found is not None)
            self.assertEqual(studio.state['candidates'],[16])
            self.assertFalse(studio.sounds)
            self.api.candidates.assert_not_called()
            studio.connect_found(0)
            until(lambda:studio.state['indexSize']==16)
            studio.disconnect_index()
            self.assertFalse(studio.sounds)
            self.assertEqual(self.j.mapJson,'[]')

    def test_page_loading_keeps_map_and_queue_separate(self):
        c = self.c
        c.pages['likes'].update(status='ready',ids=tuple(SOUNDS),rows=ROWS[:6],more=True,page=0)
        self.api.likes.side_effect = [Page(ROWS[6:10],more=True),Page(ROWS[10:])]
        c.liked_ids = set(SOUNDS)
        c.show('atlas')
        until(lambda:self.j.graph and len(self.j.graph.rows)==6)
        positions = self.j.graph.positions.copy()
        c.load_favorites()
        until(lambda:self.j.graph and len(self.j.graph.rows)==16 and not c.fill_atlas)
        self.assertEqual(self.api.likes.call_count,2)
        self.assertTrue(positions.items() <= self.j.graph.positions.items())
        original = self.j.graph.positions['16']
        c.pages['likes']['rows'] = ROWS[:6]
        c.liked_ids.discard('15')
        self.j.refresh(False)
        until(lambda:self.j.graph and len(self.j.graph.rows)==15)
        self.assertNotIn('15',self.j.graph.positions)
        self.assertEqual(self.j.graph.positions['16'],original)
        c.studio.option('atlas',False)
        self.assertEqual(c.state['view'],'likes')
        self.assertIsNone(self.j.graph)
        self.assertTrue(c.studio.state['resonance'])
        self.assertFalse(c.queue)
        self.api.stream.assert_not_called()

    def test_replan_preserves_played_prefix_and_rejects_stale_preview(self):
        c,j = self.c,self.j
        c.pages['likes'].update(rows=ROWS,status='ready',ids=tuple(SOUNDS))
        c.studio.sounds = SOUNDS
        c.liked_ids = set(SOUNDS)
        c.show('atlas')
        until(lambda:bool(j.graph and j.graph.rows))
        def prepare(goal,update):
            points = ['1',c.state['currentId'],goal] if update else ['1',goal]
            j.prepare('Journey',points,15,.65,0,update)
            until(lambda:not j.state['busy'])
            self.assertTrue(j.route,j.note)
        prepare('2',False)
        self.assertFalse(c.queue)
        j.play()
        until(lambda:c.state['currentId']=='1' and c.playback_status()=='playing')
        c.next_track()
        until(lambda:c.queue_index==1 and c.playback_status()=='playing')
        prefix = [r.copy() for r in c.queue[:2]]
        goal = next(k for k in SOUNDS if k not in [r['id'] for r in c.queue])
        prepare(goal,True)
        count = self.api.stream.call_count
        j.play()
        self.assertEqual(c.queue[:2],prefix)
        self.assertEqual(c.queue[-1]['id'],goal)
        self.assertEqual(j.route,c.queue)
        self.assertEqual(len(c.queue),len({r['id'] for r in c.queue}))
        self.assertEqual(self.api.stream.call_count,count)
        prepare('2',True)
        c.next_track()
        until(lambda:c.queue_index==2 and c.playback_status()=='playing')
        original = [r.copy() for r in c.queue]
        j.play()
        self.assertEqual(c.queue,original)
        self.assertIn('Пересчитайте',j.note)

    def test_cold_start_and_explicit_provider_expansion(self):
        c = self.c
        c.show('resonance')
        c.studio.build('Resonance',.8,.5,.5)
        self.assertTrue(c.studio.message)
        c.studio.explore(ROWS[0])
        c.studio.build('Resonance',.8,.5,.5)
        until(lambda:c.state['pageStatus']=='ready')
        self.assertEqual(c.content['rows'],[])
        self.api.candidates.assert_not_called()
        self.api.candidates.return_value = [ROWS[0],ROWS[1],dict(ROWS[2],available=False)]
        c.studio.expanded.connect(lambda:c.studio.build('Resonance',.8,.5,.5,True))
        c.studio.expand()
        until(lambda:bool(c.content['rows']))
        self.api.candidates.assert_called_once_with('album','7')
        self.assertEqual([r['id'] for r in c.content['rows']],['2'])
        self.assertTrue(c.studio.metadata)
        self.api.stream.assert_not_called()

    def test_map_to_metadata_panel_without_auto_play_or_layout_recursion(self):
        c = self.c
        c._state['view'] = 'home'
        c.studio.found = [(Path('unused'),4)]
        rows = [dict(ROWS[0],id=str(i),title='Song-long-name '+str(i),
                     artists=[dict(id=str(i//6),title='Artist '+str(i//6))]) for i in range(50)]
        c.pages['likes'].update(status='ready',rows=rows,ids=tuple(r['id'] for r in rows))
        c.liked_ids = set(c.pages['likes']['ids'])
        c.likes_ready = True
        engine = QQmlApplicationEngine()
        alerts = []
        engine.warnings.connect(lambda messages:alerts.extend(item.description() for item in messages))
        engine.setInitialProperties({'music':c})
        engine.load(Path(__file__).parents[1]/'yanjaro/Main.qml')
        w = engine.rootObjects()[0]
        w.resize(1366,820)
        try:
            for expected in (20,1):
                if expected==1:
                    for row in rows:
                        row['artist'] = row['artists'][0]['title'] = 'Artist'
                c.show('atlas')
                until(lambda:self.j.graph and not self.j.state['busy'])
                QTest.qWait(120)
                button = next(x for x in visual_items(w.contentItem()) if x.objectName()=='atlasSimilar' and x.property('text')=='Найти похожие' and x.isVisible())
                pos = button.mapToScene(QPointF(button.width()/2,button.height()/2)).toPoint()
                QTest.mouseClick(w,Qt.LeftButton,Qt.NoModifier,pos)
                until(lambda:c.state['view']=='resonance' and c.state['pageStatus']=='ready')
                QTest.qWait(120)
                self.assertEqual(len(c.content['rows']),expected)
                self.assertTrue(c.studio.metadata)
                self.api.stream.assert_not_called()
            self.assertFalse([x for x in alerts if 'recursive rearrange' in x or 'binding loop' in x.lower()])
        finally:
            w.close()
            del engine

    def test_shutdown_discards_queued_completion(self):
        c = PlaybackController(StubPlayer(),Mock())
        c._result.emit(c.account_generation,'test',(None,None),'')
        c.close()
        c._completed = Mock()
        QCoreApplication.sendPostedEvents(c,QEvent.Type.MetaCall)
        c._completed.assert_not_called()
