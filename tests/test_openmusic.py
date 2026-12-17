"""Optional numerical and local-file contracts. No corpus, account or network."""
from copy import deepcopy
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import wave

try:
    import numpy as np
    import scipy
except ImportError:
    np = None

if np is not None:
    from cohort import split
    from yanjaro.openmusic import dsp, metric, store, geography, passage, transitions
    from yanjaro.openmusic.library import owner_record, snapshot
    from yanjaro import atlas, atmosphere, resonance


@unittest.skipIf(np is None,'install optional open-music dependencies')
class OpenMusic(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = store.database(self.root)
        self.addCleanup(self.db.close)
        self.cancel = threading.Event()

    def wav(self,n=24,name='No tags',frequency=330):
        path = self.root/(name+'.wav')
        x = np.arange(n*16000)/16000
        y = .2*np.sin(frequency*x*2*np.pi)*(.6+.4*np.cos(x*13)) if frequency else np.zeros(len(x))
        with wave.open(str(path),'wb') as f:
            f.setparams((2,2,16000,0,'NONE',''))
            f.writeframes(np.repeat((32000*y).astype('<i2'),2).tobytes())
        return path,owner_record(path)

    def test_explicit_favorites_are_private_and_survive_rescans(self):
        from concurrent.futures import ThreadPoolExecutor
        from yanjaro.openmusic.library import Collection
        from yanjaro.providers import ApiError
        from yanjaro.storage import read_json

        def reopen(keys):
            provider = Collection()
            provider.like_lock = lock
            provider.favorites = self.root/'favorites.json'
            provider.tracks = dict.fromkeys(keys)
            provider.track_rows = list
            return provider

        lock = threading.Lock()
        ids = [str(i) for i in range(12)]
        first = reopen(ids)
        self.assertEqual(first.likes().ids,())
        self.assertFalse(first.favorites.exists())
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda key:first.set_track_liked(key,True,''),ids))
        self.assertEqual(first.favorites.stat().st_mode & 0o777,0o600)
        partial = reopen(ids[1:])
        self.assertEqual(set(partial.likes().ids),set(ids[1:]))
        partial.set_track_liked('1',False,'')
        self.assertEqual(set(reopen(ids).likes().ids),set(ids)-{'1'})
        self.assertEqual(set(read_json(first.favorites)),{'version','ids'})
        previous = first.favorites.read_bytes()
        with patch('yanjaro.openmusic.library.write_json',side_effect=OSError):
            with self.assertRaises(ApiError):
                partial.set_track_liked('2',False,'')
        self.assertEqual(first.favorites.read_bytes(),previous)
        for value in ('{','{"version":2,"ids":[]}', '{"version":1,"ids":[false]}'):
            first.favorites.write_text(value)
            with self.assertRaises(ApiError):
                first.set_track_liked('3',True,'')
            self.assertEqual(first.favorites.read_text(),value)

    def test_opening_current_index_does_not_write(self):
        self.db.close()
        path = self.root/store.DB
        before = path.read_bytes()
        store.database(self.root).close()
        self.assertEqual(path.read_bytes(),before)

    def test_analysis_resume_version_corruption(self):
        path,r = self.wav()
        self.assertEqual(store.process(self.db,r,path),'ok')
        self.assertEqual(store.process(self.db,r,path),'cached')
        self.assertEqual(len(store.sections(self.db,r['id'])),2)
        with patch.object(store,'VERSION','future'):
            self.assertFalse(store.load(self.db)[0])
            self.assertEqual(store.process(self.db,r,path),'ok')
        self.assertEqual(store.process(self.db,r,path),'ok')
        self.db.execute("update profiles set features=x'00'")
        self.db.commit()
        self.assertFalse(store.load(self.db)[0])
        self.assertEqual(store.process(self.db,r,path),'ok')
        collection,_,hybrid = snapshot(self.root,True)
        self.assertFalse(hybrid)
        k = next(iter(collection.tracks))
        self.assertEqual(collection.stream(k).track.id,k)
        self.assertEqual(collection.tracks[k].artist,'Без имени')
        path.write_bytes(b'changed')
        from yanjaro.api import ApiError
        with self.assertRaises(ApiError):
            collection.stream(k)
        self.assertEqual(store.process(self.db,r,path),'checksum')

    def test_refusals(self):
        path,r = self.wav(3)
        for override in [dict(license_url='https://invalid.org'),dict(research=False),dict(redistribute=True)]:
            with self.assertRaises(ValueError):
                store.process(self.db,r|override,path)
        self.assertEqual(store.process(self.db,r,path),'duration')
        path,r = self.wav(14,frequency=0)
        self.assertEqual(store.process(self.db,r,path),'silence')
        path.write_bytes(b'not wave')
        self.assertEqual(store.process(self.db,owner_record(path),path),'decode')
        self.assertFalse(store.load(self.db)[0])

    def test_split(self):
        rows = {k:dict(title=t,artist=a,sha256=k,source_id=i) for i,(k,t,a) in enumerate(
            [('h1','Wind','One'),('f2','wind [Remastered]','Two'),('d1','New','two'),('d2','Else','Else')])}
        data = split(rows)
        self.assertEqual([data[k] for k in ('h1','f2','d1')],['external']*3)
        self.assertNotEqual(data['d2'],'external')
        self.assertEqual(data,split(dict(reversed(list(rows.items())))))

    def profiles(self,n=30):
        rng = np.random.default_rng(42)
        out = {}
        for i in range(n):
            key = str(i+1)
            q = dict(db=-24+i/8,segments=3,caution=False,centroid=1000+i*10,onsets=i/5,dynamics=12,
                     beat=.4,bpm=96,tempo_spread=5,tonic=None,mode=None,bass=.15)
            v = {k:rng.normal(i/75,.024,size) for k,size in store.SHAPES.items()}
            e = rng.normal(size=1280)
            out[key] = store.Profile(key,key,v,q,e/np.linalg.norm(e),'fixture')
        return out

    def test_passage_owner_sections_read_only_digest_version_and_corruption(self):
        path,row = self.wav()
        self.assertEqual(store.process(self.db,row,path),'ok')
        api,_,_ = snapshot(self.root,True)
        key = next(iter(api.tracks))
        def load():
            return transitions.timelines(api.profile_root,api.sounds,self.cancel)
        before = (self.root/store.DB).read_bytes()
        self.assertTrue(np.isfinite(load()[key].body).all())
        self.assertEqual(before,(self.root/store.DB).read_bytes())
        with patch.object(store,'VERSION','future'):
            self.assertEqual(load(),{})
        self.db.execute("UPDATE profiles SET sections=x'1234'")
        self.db.commit()
        self.assertEqual(load(),{})

    def passage(self):
        profiles = self.profiles(12)
        links = {k:{} for k in profiles}   # deliberately no mutual edges or screen positions
        times = {}
        rows = {}
        for i,(k,p) in enumerate(profiles.items()):
            p.embedding,p.model = None,''
            p.quality.update(duration=36,coverage=1)
            rows[k] = dict(id=k,artist=k,title=k,available=True,duration=120)
            parts = [dict(start=12*j,seconds=12,timbre=[.02*i+.10*j]*30,hist=[0]*18,
                          chroma=[1/12]*12,db=-24,dynamics=12,confidence=0,bpm=0,
                          onsets=2,certainty=0,quality=1) for j in range(3)]
            times[k] = transitions.timeline(parts,p)
        g = atlas.Graph(rows,profiles,set(),links,{})
        return passage.Planner(g,transitions.build(g,times,self.cancel))

    def test_optional_character_artifacts_and_uncertainty(self):
        from yanjaro.openmusic import character as ch
        from hashlib import sha256
        from types import SimpleNamespace
        path = self.root/'head'
        path.write_bytes(b'{}')
        h = sha256(b'{}').hexdigest()
        self.assertEqual(ch.artifact(path,h),{})
        path.write_bytes(b'[]')
        self.assertIsNone(ch.artifact(path,h))
        link = self.root/'link'
        link.symlink_to(path)
        self.assertIsNone(ch.artifact(link,sha256(b'[]').hexdigest()))
        h = dict(w=[0.]*82,b=6.,radius=1.2,passed=True,high=True,low=False)
        model = dict(heads=[h,dict(h,passed=False)],mean=[0.]*82,scale=[1.]*82)
        pkg = dict(embedding='known',version=ch.VERSION,core=store.VERSION,models={'dsp':model})
        p = SimpleNamespace(embedding=np.ones(1280),model='other',digest='ok',caution=False,
                            features={k:np.zeros(n) for k,n in store.SHAPES.items()},quality={'coverage':.9})
        rows = {k:deepcopy(p) for k in ('ok','caution','outlier')}
        rows.update({str(i):p for i in range(260)})
        rows['outlier'].features['energy']+=40
        rows['caution'].caution = True
        rows['caution'].digest = 'other'
        with patch.object(ch,'artifact',side_effect=[pkg,['ok']]):
            profiles = ch.predict(rows)
        self.assertEqual(set(profiles),set(rows))
        self.assertEqual(profiles['259'],profiles['ok'])
        self.assertEqual(profiles['ok'].valence,ch.Estimate(.25,.3,'high'))
        self.assertIsNone(profiles['ok'].activation)
        self.assertIsNone(profiles['outlier'].valence)
        self.assertFalse(profiles['caution'].valence.pole)
        self.assertEqual(profiles['ok'].neural_coverage,0.)
        self.assertEqual(profiles['caution'].instrumental,'unknown')
        with patch.object(ch,'artifact',return_value=None):
            self.assertFalse(ch.predict(rows))

    def test_intent_preserves_edges_and_locked_next(self):
        from yanjaro.openmusic.character import Character, Estimate
        from yanjaro.openmusic.intents import Curve
        p = self.passage()
        profiles = {k:Character(None,Estimate((i-6)/12,.24),'test',1.,0.,False)
                    for i,k in enumerate(p.keys)}
        work = Curve(profiles,'work',720)
        direct = Curve(profiles,'work',720,direct=True)
        self.assertLess(work.at(0),work.at(720))
        self.assertEqual(direct.at(0),work.at(720))
        with self.assertRaises(atlas.Unreachable):
            Curve(profiles,'light',720)
        with self.assertRaises(atlas.Unreachable):
            work.endpoints(p,self.cancel,{},area=[])
        a,b = p.keys[:2]
        points = work.endpoints(p,self.cancel,{},fixed=[a,b],elapsed=12)
        plan = p.plan(points,720,{},self.cancel,curve=work,keep_next=True,elapsed=12)
        self.assertEqual(plan.keys[:2],[a,b])
        self.assertEqual(plan.keys[-1],points[-1])
        self.assertTrue(all(j in p.roads.links[i] for i,j in zip(plan.keys,plan.keys[1:])))
        rows = p.preview(plan.keys,points)
        work.annotate(rows,plan.keys,12)
        self.assertEqual(rows[0]['character']['line'][0][0],12)
        self.assertEqual(rows[-1]['character']['line'][-1][1],work.at(plan.seconds))
        self.cancel.set()
        with self.assertRaises(InterruptedError):
            direct.endpoints(p,self.cancel,{})

    def test_directed_cost_reversal_confidence_and_cancellation(self):
        p = self.passage()
        r = p.roads
        a,b = '1','7'
        self.assertFalse(p.graph.links[a])
        self.assertNotEqual(r.links[a][b],r.links[b][a])
        self.assertAlmostEqual(r.links[a][b],transitions.pair(a,b,r.times,p.graph.sounds),places=6)
        self.assertEqual(r.links[a][b],r.incoming[b][a])
        self.assertNotIn('темп',r.describe(a,b))
        self.assertGreater(r.times[a].variation,0)
        self.cancel.set()
        with self.assertRaises(InterruptedError):
            p.plan([a,b],900,{},self.cancel)
        with self.assertRaises(InterruptedError):
            transitions.build(p.graph,r.times,self.cancel)

    def test_passage_budget_waypoints_manual_next_and_drift(self):
        p = self.passage()
        p.graph.rows['5']['available'] = False
        points = ['1','2','6','11']
        prefs = dict(learning=True,ratings={'4':{'value':-2}},events=[])
        result = p.plan(points,960,prefs,self.cancel,keep_next=True,blocked=['3'],elapsed=40)
        self.assertTrue(result.fits)
        self.assertEqual(result.keys[:2],points[:2])
        self.assertEqual([k for k in result.keys if k in points],points)
        self.assertFalse(set(result.keys)&{'3','4','5'})
        self.assertEqual(len(result.keys),len(set(result.keys)))
        self.assertEqual(result.seconds,len(result.keys)*120-40)
        rows = p.preview(result.keys,points)
        self.assertTrue(any(r.get('bridge') for r in rows))
        self.assertTrue(all(r.get('connection') for r in rows[1:]))
        long = p.plan(points,10800,{},self.cancel)
        self.assertFalse(long.fits)
        self.assertTrue(long.note)
        self.assertEqual(long.keys[-1],'11')
        drift = p.plan(['1'],600,{},self.cancel,drift=True,linger=True)
        self.assertEqual(drift.keys[0],'1')
        self.assertTrue(drift.fits)

    def test_passage_no_fake_edges_or_duplicates(self):
        p = self.passage()
        p.graph.rows['3']['available'] = False
        del p.roads.times['5']
        p.tags['6'] = p.tags['1']
        for goal in ['1','3','5','6','unknown']:
            with self.assertRaises(atlas.Unreachable):
                p.plan(['1',goal],300,{},self.cancel)
        p.roads.incoming['7'].clear()
        for row in p.roads.links.values():
            row.pop('7',None)
        self.assertTrue(p.roads.links['7'])
        with self.assertRaises(atlas.Unreachable):
            p.plan(['1','7'],300,{},self.cancel)
        with self.assertRaises(atlas.Unreachable):
            p.plan(['1','7','2'],300,{},self.cancel,keep_next=True)

    def test_passage_learning_off_and_accidental_skip(self):
        p = self.passage()
        def route(**kwargs):
            return p.plan(['1','12'],840,kwargs,self.cancel).keys
        base = route()
        event = dict(id=base[1],cause='manual-skip',seconds=8)
        self.assertEqual(base,route(learning=True,events=[event]))
        self.assertEqual(base,route(learning=False,events=[event]*2,ratings={base[1]:dict(value=-2)}))
        self.assertNotIn(base[1],route(learning=True,events=[event]*2,ratings={base[1]:dict(value=-2)}))

    def test_matrix_missing_and_focus(self):
        a,b = list(self.profiles(2).values())
        for focus in metric.DIRECTIONS:
            self.assertAlmostEqual(metric.compare(a,b,focus)[1],metric.matrix([a,b],direction=focus)[0,1],places=6)
        b.model = 'other'
        b.features.pop('energy')
        self.assertNotIn('модель',metric.compare(a,b)[2])
        self.assertAlmostEqual(metric.compare(a,b)[1],metric.matrix([a,b])[0,1],places=6)
        b.features = {'timbre':b.features['timbre']}
        self.assertIsNone(metric.compare(a,b))
        self.assertTrue(np.isinf(metric.matrix([a,b])[0,1]))
        self.assertTrue(atmosphere.environment({},a)['musical'])

    def test_batch_keeps_embedding_identity_and_missing_vectors(self):
        rows = list(self.profiles(6).values())
        for p,m in zip(rows,['model-A','model-B','model-A','','model-B','model-A']):
            p.model = m
        rows[-1].embedding = None
        dist = metric.matrix(rows)
        expected = [[metric.compare(a,b)[1] for b in rows] for a in rows]
        np.testing.assert_allclose(dist,expected,atol=2e-6)
        cosine = metric.matrix(rows,'B3')
        self.assertTrue(np.isinf(cosine[0,[1,3,4,5]]).all())
        self.assertTrue(np.isfinite(cosine[0,2]))

    def test_invalid_layout_ignored(self):
        manifest = dict(selected='B4',cohort='locked')
        data = dict(version=geography.VERSION,model='B4',cohort='locked',positions={'1':[.12,.34]})
        self.assertEqual(geography.cached_layout(data,manifest,{'1'}),data['positions'])
        self.assertIsNone(geography.cached_layout(data,manifest,{'2'}))
        self.assertIsNone(geography.cached_layout(data,manifest|dict(selected='B2'),{'1'}))
        self.assertIsNone(geography.cached_layout(data|dict(positions={'1':[float('nan'),0]}),manifest,{'1'}))

    def test_graph_incremental_and_stops(self):
        sounds = self.profiles()
        for p in sounds.values():
            p.embedding,p.model = None,''
        rows = [dict(kind='track',id=k,artist=k,title=k,available=True,duration=110) for k in sounds]
        def build(previous=None):
            return atlas.build(rows if previous else rows[:-2],deepcopy(sounds),set(sounds),previous,self.cancel)
        g = build()
        h = build(g)
        self.assertTrue(all(g.positions[k]==h.positions[k] for k in g.rows))
        self.assertTrue(all(k in h.links[j] for k in h.links for j in h.links[k]))
        self.assertEqual(len(h.view()),30)
        for key,members in h.regions.items():
            self.assertEqual(h.area(key)[0],key)
            self.assertEqual(set(h.area(key)),set(members))
        prefs = dict(events=[],ratings={})
        self.assertTrue(resonance.build(rows[0],rows,sounds,'Resonance',.8,.5,.5,prefs,set(),self.cancel))
        self.cancel.set()
        self.assertIsNone(build())
        self.assertEqual(resonance.build(rows[0],rows,sounds,'Resonance',.8,.5,.5,prefs,set(),self.cancel),[])

    def test_duplicate_and_island(self):
        graph = geography.nearest(np.array([[0,.3,.7],[.3,0,.8],[.7,.8,0]]),10,.57)
        self.assertEqual(graph,[{1:.3},{0:.3},{}])
        sounds = self.profiles(3)
        sounds['2'].group = sounds['1'].group
        directed = geography.nearest(np.zeros((3,3)),1,.57,profiles=list(sounds.values()))
        self.assertNotIn(1,directed[0])

    def test_listening_guide_and_rhythm(self):
        from yanjaro.openmusic import navigation
        profiles = self.profiles(42)
        rows = [dict(kind='track',id=k,artist=str(int(k)%5),title=k,available=True,duration=110)
                for k in profiles]
        g,_ = navigation.build(rows,profiles,set(profiles),None,self.cancel,None,None)
        keys = list(profiles)
        positions,links = deepcopy(g.positions), deepcopy(g.links)
        scene = dict(areas=[dict(members=keys[:10]),dict(members=keys[10:])])
        nodes = [dict(id=k,bands=1<<11 if int(k)<9 else 0) for k in keys]
        navigation.listening_guide(g,scene,nodes,self.cancel)
        a,b = scene['areas']
        self.assertEqual((a['trait'],a['matching'],a['mixed']),(11,8,False))
        self.assertIn('8 из 10',a['facts'])
        self.assertEqual(len({g.rows[k]['artist'] for k in a['reps']}),4)
        self.assertTrue(b['mixed'])
        self.assertEqual(set(a['members']+b['members']),set(keys))
        self.assertEqual((g.positions,g.links),(positions,links))
        profiles['2'].quality['beat'] = .01
        profiles['3'].features['rhythm'] = None
        profiles['4'].features['rhythm'] += 10
        profiles['5'].features['rhythm'] = profiles['1'].features['rhythm']
        g.rows['6']['available'] = False
        peers = navigation.rhythm_lookup(g)
        self.assertFalse(peers('2'))
        self.assertEqual(peers('1')[0],'5')
        self.assertFalse(set(peers('1')) & {'1','2','3','4','6'})
        self.cancel.set()
        with self.assertRaises(InterruptedError):
            navigation.listening_guide(g,scene,nodes,self.cancel)

    def test_spatial_cache_and_membership(self):
        from yanjaro.openmusic import navigation
        profiles = self.profiles(42)
        rows = [dict(kind='track',id=k,artist=k,title='Private example',available=True,duration=110) for k in profiles]
        path = self.root/'atlas.json'
        def build():
            return navigation.build(rows,profiles,set(profiles),None,self.cancel,None,path)
        graph,scene = build()
        self.assertNotIn('Private example',path.read_text())
        self.assertTrue(scene['groups'] and scene['areas'])
        all_keys = [k for region in scene['areas'] for k in region['members']]
        self.assertEqual(len(set(all_keys)),len(all_keys))
        self.assertEqual({group['id'] for group in scene['groups']},set(graph.regions))
        for group in scene['groups']:
            for target in group['links']:
                self.assertTrue(any(graph.links[k].keys() & set(graph.regions[target]) for k in group['members']))
        with patch.object(atlas,'build',side_effect=AssertionError):
            same,cached = build()
            self.assertEqual(graph.positions,same.positions)
            self.assertEqual(graph.links,same.links)
            self.assertEqual(scene,cached)
        path.write_text('{"payload": null}')
        self.assertEqual(build()[0].links,graph.links)
        profiles['1'].features['energy']+=.09
        with patch.object(atlas,'build',wraps=atlas.build) as changed:
            build()
            changed.assert_called_once()
        self.cancel.set()
        with self.assertRaises(InterruptedError):
            navigation.build(rows,profiles,set(profiles),None,self.cancel,None,None)

    def test_filters_require_actual_measurements(self):
        from yanjaro.openmusic.navigation import flags
        self.assertEqual(flags({}),0)
        self.assertEqual(flags(dict(db=-12,onsets=3.4,bpm=140,beat=.03)),18)
        self.assertEqual(flags(dict(bpm=125,beat=.7,mode='minor',agreement=.5,segments=5)),8)
        self.assertEqual(flags(dict(mode='major',agreement=.9,segments=5,key_score=.4)),1<<13)
        self.assertEqual(flags(dict(mode='major',agreement=.9,segments=5,key_score=.1)),0)

    def test_partial_sort_preserves_tied_rank_and_exclusions(self):
        profiles = list(self.profiles(62).values())
        for p in profiles[:20]:
            p.group='same'
        d = np.round(metric.matrix(profiles),1)
        packed = metric.prepare(profiles)
        part = metric.matrix(profiles,queries=range(3),prepared=packed)
        np.testing.assert_array_equal(np.round(part,1),d[:3])
        actual = geography.nearest(d,10,.57,profiles=profiles)
        for i,row in enumerate(d):
            expected = [j for j in np.argsort(row,kind='stable')
                        if profiles[j].group!=profiles[i].group and row[j]<=.57][:10]
            self.assertEqual(list(actual[i]),expected)
