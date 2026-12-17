"""Public synthetic inputs only. No account, external audio, or personal index."""
from copy import deepcopy
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from PySide6.QtCore import QUrl
from PySide6.QtGui import QImage
from yanjaro.api import Track, Stream
from yanjaro import acoustics, atmosphere, resonance
from yanjaro.controller import PlaybackController
from yanjaro.recommend import Profile
from yanjaro.storage import account_path
from test_desktop import APP, until
from test_wave import StubPlayer


PROFILES = json.loads((Path(__file__).parent/'studio/tones.json').read_text())
SOUNDS = {str(i):acoustics.normalize(p) for i,p in enumerate(PROFILES,1)}
TRACKS = {k:Track(k,'Трек '+k,'Исполнитель '+str(int(k)%6),180,True,'7') for k in SOUNDS}
ROWS = [t.row() for t in TRACKS.values()]


def brightness(color):
    rgb = [int(color[k:k+2],16)/255 for k in (1,3,5)]
    return sum(w*(v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4)
               for w,v in zip((.2126,.7152,.0722),rgb))


def contrast(a,b):
    x,y = sorted((brightness(a),brightness(b)))
    return (y+.05)/(x+.05)


def database(path, invalid=False):
    with sqlite3.connect(path) as db:
        db.execute('PRAGMA user_version=3')
        db.execute('CREATE TABLE records (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
        db.execute('INSERT INTO records VALUES (?,?)', ('unbound',json.dumps({'source':'file'})))
        for tid,t in TRACKS.items():
            key = 'yandex-stream-'+tid
            p = dict(PROFILES[int(tid)-1],id=key,title=t.title,recording_group=key,
                     sample_rate=48000,start_sample=0,end_sample_exclusive=576000)
            record = dict(schema='yanjaro.personal-acoustic-index.v3',source='yandex_stream',artists=[t.artist],
                          profile=p,quality=dict(policy='observed-pcm-v2',status='ACCEPTED'),
                          identity=dict(requested_id=tid,observed_id='99' if invalid else tid,
                                        observed_id_reason='AUTHORIZED_API_TRACK_ID'),
                          capture=dict(method='authorized-yandex-stream-ffmpeg',extractor_schema=acoustics.SCHEMA,
                                       seconds=12,start_seconds=1,metadata=dict(id=tid,title=t.title,artists=[t.artist],
                                       duration_seconds=180,album_id='7',album_title='Альбом')))
            db.execute('INSERT INTO records VALUES (?,?)',(key,json.dumps(record)))
    db.close()
    path.chmod(0o600)


class SoundTests(unittest.TestCase):
    def rank(self, mode='Resonance', rows=ROWS, sounds=SOUNDS, energy=.5, ratings=None):
        data = dict(Profile().data,ratings=ratings or {})
        return resonance.build(rows[0],rows,sounds,mode,.8,energy,.5,data,set(),threading.Event())

    def test_read_only_private_index_id_binding_and_abort(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'index.sqlite3'
            database(path)
            before = hashlib.sha256(path.read_bytes()).digest()
            stop = threading.Event()
            sounds, rows = acoustics.read_index(path,stop)
            self.assertEqual(len(sounds),16)
            self.assertEqual(sounds['2'].blocks,SOUNDS['2'].blocks)
            self.assertTrue(rows['3']['unverified'])
            self.assertEqual(before,hashlib.sha256(path.read_bytes()).digest())
            stop.set()
            with self.assertRaises((ValueError,sqlite3.Error)):
                acoustics.read_index(path,stop)
            stop.clear()
            path.chmod(0o644)
            with self.assertRaises(ValueError): acoustics.read_index(path,stop)
            wrong = path.with_name('wrong.sqlite3')
            database(wrong,True)
            with self.assertRaises(ValueError): acoustics.read_index(wrong,stop)

    def test_invalid_missing_and_tempo_only_never_rank(self):
        for value in (float('nan'),float('inf'),-2,True,0.2):
            raw = deepcopy(PROFILES[0])
            raw['blocks']['tempo'][0] = value
            with self.assertRaises(ValueError): acoustics.normalize(raw)
        raw = deepcopy(PROFILES[0])
        for k in acoustics.BLOCKS.keys()-{'tempo'}:
            raw['blocks'][k]=None
            raw['missing_reasons'][k]='ABSTAIN'
        solo = acoustics.normalize(raw)
        self.assertEqual(self.rank(sounds={'1':solo,'2':SOUNDS['2']}),[])
        self.assertAlmostEqual(resonance.route_distance({'темп':1,'энергия':0}),.125)
        self.assertIsNone(resonance.compare(solo,replace(solo,blocks=dict.fromkeys(acoustics.BLOCKS))))

    def test_dedup_remasters_likes_and_diversity(self):
        rows = [dict(r) for r in ROWS]
        rows[1]['available'] = False
        rows[2].update(artist=rows[0]['artist'],title=rows[0]['title']+' (Remastered 2024)')
        sounds = dict(SOUNDS)
        sounds['4'] = SOUNDS['1']
        sounds['5'] = replace(sounds['5'],group=sounds['1'].group)
        for mode in resonance.MODES:
            result = self.rank(mode,rows+[rows[5]],sounds,ratings={'7':{'value':-2}})
            self.assertEqual(result,self.rank(mode,rows[:1]+rows[:0:-1],sounds,ratings={'7':{'value':-2}}))
            ids = [r['id'] for r in result]
            self.assertGreater(len(ids),2)
            self.assertFalse(set(ids)&set('123457'))
            self.assertEqual(len(ids),len(set(ids)))
            people = [r['artist'] for r in result]
            self.assertTrue(all(i!=j for i,j in zip(people,people[1:])))
            self.assertLessEqual(max(map(people.count,people)),1 if mode=='Discovery' else 3)
        self.assertNotEqual(self.rank('Journey',energy=0),self.rank('Journey',energy=1))
        fallback = self.rank(sounds={})
        self.assertTrue(all(r['level'] is None and 'звуку' not in r['reason'] for r in fallback))

    def test_uncertain_skips_and_repeats(self):
        def score(actions,likes=()):
            events = [dict(id='1',seconds=s,cause=c) for c,s in actions]
            return resonance.affinities(events,{},set(likes),{'1':ROWS[0]})[0]['1']
        early = [('manual-skip',6)]
        self.assertEqual(score(early),0)
        self.assertEqual(score([('error',4),('navigation',3),('manual-skip',1)]),0)
        self.assertLess(score(early*2),0)
        self.assertGreater(score([('finished',171)]*2),score([('finished',171)]))
        self.assertGreater(score([],['1']),0)

    def test_palette_preserves_opposite_hues_and_ignores_empty_pixels(self):
        image = QImage(16, 16, QImage.Format_ARGB32)
        image.fill(0)
        self.assertIsNone(atmosphere.palette(image))
        for i in range(16):
            image.setPixel(i, 0, 0xffff0000 if i<9 else 0xff00ffff)
        hue, sat, light, split = atmosphere.palette(image)
        self.assertAlmostEqual(hue, 0)
        self.assertAlmostEqual(sat, 1, delta=1/65535)  # QColor channels have 16 bits.
        self.assertAlmostEqual(light, .5, places=4)
        self.assertAlmostEqual(abs(split), .5)
        image.fill(0xff807f80)
        self.assertEqual(atmosphere.palette(image)[-1], 0)

    def test_light_uses_observations_and_only_explicit_tonality(self):
        cover = (.4,.6,.54)
        a = atmosphere.environment(ROWS[0], SOUNDS['1'], cover)
        b = atmosphere.environment(ROWS[0], SOUNDS['2'], cover)
        self.assertTrue(a['musical'])
        self.assertTrue(all(a[k]!=b[k] for k in ('light','silk','pace','tilt','spread')))
        self.assertNotIn('Тональность', a['reading'])
        empty = replace(SOUNDS['1'], blocks=dict.fromkeys(acoustics.BLOCKS))
        art = atmosphere.environment(ROWS[0], None, cover)
        self.assertEqual(atmosphere.environment(ROWS[0], empty, cover), art)
        self.assertFalse(art['musical'])
        self.assertEqual(atmosphere.fifths(0,'major'), atmosphere.fifths(9,'minor'))
        self.assertEqual(atmosphere.fifths(7,'major'), 1/12)
        self.assertEqual(atmosphere.fifths(6,'major'), .5)
        for key in (-1, 12, True, None, 'C'):
            self.assertIsNone(atmosphere.fifths(key,'major'))
        self.assertIsNone(atmosphere.fifths(0,'unknown'))
        major = atmosphere.environment(dict(ROWS[0],tonic=0,mode='major'), SOUNDS['1'], cover)
        minor = atmosphere.environment(dict(ROWS[0],tonic=9,mode='minor'), SOUNDS['1'], cover)
        self.assertGreater(major['light'],minor['light'])
        self.assertIn('Тональность',minor['reading'])

    def test_continuous_color_and_text_contrast(self):
        profiles = [atmosphere.environment(ROWS[0],s,(h/360,sat,light)) for h in range(0,360,15)
                    for sat,light in ((0,0),(.9,.5),(0,1)) for s in SOUNDS.values()]
        self.assertGreater(len({p['pace'] for p in profiles}),8)
        self.assertEqual({p['day'] for p in profiles}, {True, False})
        for p in profiles:
            bg = bytes.fromhex(p['mist'][1:])
            fg = bytes.fromhex(p['accent'][1:])
            selected = '#' + bytes(round(.92*b+.08*f) for b,f in zip(bg,fg)).hex()
            for color in (p['text'], p['secondary'],p['accent']):
                self.assertGreaterEqual(contrast(color,selected),4.5)
        self.assertTrue(all(contrast(p['accent'],p['accentText']) >= 4.5 for p in profiles))
        self.assertTrue(all(contrast(fg,p[bg]) >= 4.5 for p in profiles
                            for fg in (p['text'],p['secondary'],p['accent']) for bg in ('base','panel','mist','glow')))


class StudioTests(unittest.TestCase):
    def setUp(self):
        self.api = Mock()
        self.api.stream.side_effect = lambda key,cancel:Stream(TRACKS[key],'synthetic')
        self.c = PlaybackController(StubPlayer(),self.api)
        self.c._state.update(signedIn=True)
        self.c.pages['likes'].update(status='ready',rows=ROWS)
        self.studio = self.c.studio

    def tearDown(self):
        self.c.close()

    def test_reject_other_provider_track_before_play(self):
        c = self.c
        c._set_current(ROWS[0])
        c.show('resonance')
        c.studio.build('Discovery',.9,.7,.3)
        until(lambda:c.state['pageStatus']=='ready')
        self.api.stream.side_effect = lambda key,cancel:Stream(TRACKS['1'],'synthetic')
        c.play_page()
        until(lambda:c.playback_status()=='error')
        self.assertIn('другой трек',c.state['playerError'])
        self.assertFalse(c.player.played)

    def test_async_index_route_snapshot_and_unplug(self):
        c,studio = self.c,self.studio
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'index.sqlite3'
            database(path)
            studio.connect_index(QUrl.fromLocalFile(str(path)))
            until(lambda:not studio.state['indexing'])
        studio.from_index('2')
        c.show('resonance')
        c.set_shuffle(True)
        studio.build('Journey',.8,.7,.5)
        until(lambda:c.state['pageStatus']=='ready')
        self.assertGreater(len(c.content['rows']),2)
        self.assertFalse(self.api.mock_calls)
        first,second = [r['id'] for r in c.content['rows'][:2]]
        c.play_page()
        until(lambda:c.play_session is not None)
        self.assertEqual(c.state['source'],'Journey')
        self.assertFalse(c.state['shuffle'])
        self.assertEqual(c.queueRows[0]['routeStep'],1)
        studio.disconnect_index()
        self.assertEqual(studio.entries,[])
        self.assertFalse(c.content['rows'])
        c.next_track()
        until(lambda:c.player.played==[first,second])
        c.previous_track()
        until(lambda:c.player.played==[first,second,first])

    def test_disable_discards_late_ranking_and_logout_clears(self):
        c,studio = self.c,self.studio
        c._set_current(ROWS[0])
        c.show('resonance')
        started,gate = threading.Event(),threading.Event()
        def work(*args):
            started.set(); gate.wait(2)
            return ROWS
        with patch('yanjaro.resonance.build',work):
            studio.build('Discovery',.9,.7,.3)
            until(started.is_set)
            studio.option('resonance',False)
            gate.set()
            until(studio.pool.submit(lambda:None).done)
        APP.processEvents()
        self.assertEqual(c.pages['resonance']['rows'],[])
        self.assertEqual(c.state['view'],'home')
        studio.sounds = SOUNDS
        c.logout()
        until(lambda:not c.state['authBusy'])
        self.assertFalse(studio.sounds)
        self.assertFalse(studio.current)

    def test_palette_cache_lock_and_no_history_by_default(self):
        c,s = self.c,self.studio
        c._set_current(dict(ROWS[0],cover='cover1'))
        image = QImage(32,32,QImage.Format_RGB32)
        image.fill(0xffcc3917)
        s.sample('other',image)
        self.assertNotIn('cover',s.jobs)
        s.sample('cover1',image)
        until(lambda:s.state['colors'])
        scene = s.scene
        s.pin_scene()
        c._set_current(ROWS[1])
        self.assertEqual(s.scene,scene)
        s.pin_scene()
        self.assertNotEqual(s.scene,scene)
        s.option('adapt',False)
        self.assertEqual(s.scene,atmosphere.environment())
        s.rate(1)
        s.seconds=10
        s.record('off','2','manual-skip')
        self.assertFalse(s.profile.data['events'] or s.profile.data['ratings'])

    def test_journey_carries_one_real_predecessor_without_feedback(self):
        c, s = self.c, self.studio
        s.sounds = SOUNDS.copy()
        c.queue_page_key = 'atlas'
        c._state['source'] = 'Journey'
        c.queue = [dict(r,routeStep=i+1) for i,r in enumerate(ROWS[:3])]
        c.queue_index = 1
        c._set_current(c.queue[1])
        a = atmosphere.environment(ROWS[0], SOUNDS['1'])
        b = atmosphere.environment(ROWS[1], SOUNDS['2'])
        target = s.scene.copy()
        self.assertEqual(target['progress'],.5)
        self.assertAlmostEqual(target['light'],.75*b['light']+.25*a['light'])
        s.refresh()
        self.assertEqual(s.scene,target)
        del s.sounds['1']
        s.refresh()
        self.assertEqual(s.scene,b | dict(progress=.5))
        c._state['source'] = 'Рядом'
        s.refresh()
        self.assertEqual(s.scene,b)

    def test_persistence_history_reset_and_unknown_schema(self):
        c,s = self.c,self.studio
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,XDG_STATE_HOME=tmp):
            c.store=Mock()
            c.account_id='A'
            s.reset()
            c._set_current(ROWS[0])
            s.option('enabled',True)
            s.rate(1)
            s.seconds=40
            s.record('p','1','finished')
            s.reset()
            self.assertTrue(s.learning)
            self.assertEqual(s.profile.data['events'][0]['seconds'],40)
            s.clear(False)
            self.assertFalse(s.profile.data['events'])
            self.assertTrue(s.profile.data['ratings'])
            s.clear(True)
            self.assertFalse(s.profile.data['ratings'])
            c.account_id='B'
            s.reset()
            self.assertFalse(s.learning)
            path = account_path('A','resonance.json')
            path.write_text('{"version":999}')
            c.account_id='A'
            s.reset()
            s.option('reduced',True)
            self.assertEqual(path.read_text(),'{"version":999}')
            self.assertTrue(s.warning)
            path.write_text('{"version":1,"events":[42],"ratings":{}}')
            s.reset()
            self.assertIsNone(s.profile.path)
            self.assertFalse(s.learning)
            c.store=None
