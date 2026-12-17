"""Private, generated inputs. No media, profile, account or remote source required."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PySide6.QtCore import QUrl

try:
    import numpy
    import scipy
except ImportError:
    numpy = None

if numpy is not None:
    from yanjaro.openmusic import library, store


@unittest.skipIf(numpy is None, 'install optional open-music dependencies')
class PersonalImport(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = store.database(self.root)
        self.addCleanup(self.db.close)

    def tone(self, name, hz=330, **tags):
        if not (shutil.which('ffmpeg') and shutil.which('ffprobe')):
            self.skipTest('requires FFmpeg and ffprobe')
        path = self.root/name
        path.parent.mkdir(parents=True, exist_ok=True)
        args = ['ffmpeg','-nostdin','-v','error','-f','lavfi','-i',
                f'sine=frequency={hz}:sample_rate=16000:duration=14','-map_metadata','-1']
        for k,v in tags.items():
            args += ['-metadata',k+'='+v]
        subprocess.run(args+[str(path)],check=True,timeout=10)
        return path

    def test_real_containers_cyrillic_missing_and_partial(self):
        for ext in ('.wav','.flac','.mp3'):
            with self.subTest(ext=ext):
                path = self.tone('01'+ext, artist='Тихий сигнал', title='Синий час', album='Север')
                row = library.owner_record(path)
                self.assertEqual((row['artist'],row['title'],row['album']),
                                 ('Тихий сигнал','Синий час','Север'))
        row = library.owner_record(self.tone('Someone - Part - Title.wav'))
        self.assertEqual((row['artist'],row['title'],row['album']),('Someone - Part','Title',''))
        row = library.owner_record(self.tone('Группа - Песня.flac',artist=' Автор   1 ', album='Сборник'))
        self.assertEqual((row['artist'],row['title'],row['album']),('Автор 1','Песня','Сборник'))

    def test_folder_is_local_recursive_cancellable_and_ignores_links(self):
        source = self.root / 'Мои записи'
        nested = source / 'Второй диск'
        nested.mkdir(parents=True)
        outside = self.root / 'Чужой каталог'
        outside.mkdir()
        (outside / 'песня.wav').touch()
        (source / 'playlist.m3u').touch()
        (source / 'ссылка').symlink_to(outside, target_is_directory=True)
        (nested / 'копия.wav').symlink_to(outside / 'песня.wav')
        track = nested / 'Новая песня.FLAC'
        track.touch()
        event = Event()
        selection = [str(source), 'relative.wav']
        self.assertEqual(list(library.import_paths(selection, event)), [str(track)])
        event.set()
        self.assertEqual(list(library.import_paths(selection, event)), [])

    def test_container_precedence_local_only_and_invalid_values(self):
        path = self.root/'-a - Title.MP3'
        path.write_bytes(b'fixture')
        data = dict(format=dict(tags=dict(ARTIST=' A  B ',title=' \t ',album='<img src="bad">')),
                    streams=[dict(tags=dict(Artist='ignored',tiTle='Ветер',album='x'*513)),
                             dict(tags=dict(album='second track'))])
        with patch.object(library,'which',return_value='/usr/bin/ffprobe'), patch.object(
                subprocess,'run',return_value=SimpleNamespace(stdout=json.dumps(data).encode())) as run:
            row = library.owner_record(path)
        self.assertEqual((row['artist'],row['title'],row['album']),('A B','Ветер',''))
        args,kw=run.call_args
        cmd,=args
        self.assertEqual(cmd[cmd.index('-protocol_whitelist')+1],'file')
        self.assertEqual(cmd[cmd.index('-f')+1],'mp3')
        self.assertEqual(cmd[cmd.index('-select_streams')+1],'a:0')
        self.assertEqual(cmd[-2:],['-i',str(path)])
        self.assertFalse(kw.get('shell'))
        self.assertIs(kw['stdin'],subprocess.DEVNULL)
        self.assertLessEqual(kw['timeout'],4)

    def test_probe_unavailable_timeout_and_corruption(self):
        path = self.root/'Band - Piece.flac'
        path.write_bytes(b'fixture')
        def check():
            row = library.owner_record(path)
            self.assertEqual((row['artist'],row['title'],row['album']),('Band','Piece',''))
            self.assertNotIn('tag_fields_v1',row)
        with patch.object(library,'which',return_value=None):
            check()
        with patch.object(library,'which',return_value='ffprobe'):
            for error in (subprocess.TimeoutExpired('ffprobe',4),subprocess.CalledProcessError(1,'ffprobe'),OSError()):
                with patch.object(subprocess,'run',side_effect=error):
                    check()
            for data in (b'{',b'\xff',b'null',b'[]',b' '*65537+b'{}'):
                with patch.object(subprocess,'run',return_value=SimpleNamespace(stdout=data)):
                    check()
            malformed=b'{"format":{"tags":{"title":false,"album":"bad\\u0000"}},"streams":[null]}'
            with patch.object(subprocess,'run',return_value=SimpleNamespace(stdout=malformed)):
                row=library.owner_record(path)
                self.assertEqual((row['title'],row['album']),('Piece',''))

    def test_consent_and_local_files_only(self):
        lib = library.Library(True,self.root)
        self.addCleanup(lib.close)
        lib.c=SimpleNamespace(api=library.Collection(True))
        path=self.root/'upload.m3u'
        path.write_text('https://invalid.example/track')
        with patch.object(lib,'start') as start:
            lib.add([QUrl.fromLocalFile(str(path))],False)
            lib.add([QUrl('https://invalid.example/track'),QUrl('file://remote/track')],True)
            start.assert_not_called()
        linked=self.root/'symlink.flac'
        linked.symlink_to(path)
        with patch.object(subprocess,'run') as run:
            with self.assertRaises(ValueError):
                library.owner_record(linked)
            self.assertEqual(store.process(self.db,library.owner_record(path),path),'file')
            run.assert_not_called()

    def test_refresh_old_labels_does_not_replace_features_or_bypass_hash(self):
        p=self.tone('01.flac',title='Blue Hour',artist='Quiet Signal')
        with patch.object(library,'which',return_value=None):
            old=library.owner_record(p,self.db)
        self.assertEqual(store.process(self.db,old,p),'ok')
        def data():
            return self.db.execute('SELECT rowid,sha,quality,features,sections,seconds,cpu FROM profiles').fetchall()
        before=data()
        with patch.object(store,'analyse_file',side_effect=AssertionError('unexpected DSP')):
            new=library.owner_record(p,self.db)
            self.assertEqual(new['id'],old['id'])
            self.assertEqual(store.process(self.db,new,p),'cached')
            self.assertEqual(before,data())
            self.assertEqual(store.load(self.db)[0][old['id']]['title'],'Blue Hour')
            with patch.object(subprocess,'run',side_effect=AssertionError('unexpected subprocess')):
                self.assertEqual(library.owner_record(p,self.db),new)
                self.assertEqual(store.process(self.db,new,p),'cached')
            p.write_bytes(b'X'+p.read_bytes()[1:])
            self.assertEqual(store.process(self.db,old,p),'checksum')

    def test_different_performances_and_identical_copy(self):
        for album,hz in [('Live',330),('Studio',440)]:
            p=self.tone(album+'/North - Echo.mp3',hz,album=album)
            self.assertEqual(store.process(self.db,library.owner_record(p,self.db),p),'ok')
        duplicate=self.root/'Other - Name.mp3'
        shutil.copyfile(p,duplicate)
        with patch.object(subprocess,'run',side_effect=AssertionError('unexpected subprocess')):
            moved=library.owner_record(duplicate,self.db)
            self.assertEqual((moved['artist'],moved['title'],moved['album']),('Other','Name','Studio'))
            self.assertEqual(store.process(self.db,moved,duplicate),'cached')
            self.assertEqual(store.process(self.db,library.owner_record(p,self.db),p),'cached')
            api,excluded,_=library.snapshot(self.root,True)
        self.assertFalse(excluded)
        self.assertEqual(len(api.tracks),2)
        self.assertEqual({r['album'] for r in api.info.values()},{'Studio','Live'})
        self.assertEqual(len(api.search('Echo',0,'track').rows),2)
        self.assertEqual(self.db.execute('SELECT count(*) FROM profiles').fetchone()[0],2)

    def test_relabel_does_not_hide_corrupt_features_or_modified_files(self):
        path=self.tone('Song.wav',title='New')
        row=library.owner_record(path)
        self.assertEqual(store.process(self.db,row,path),'ok')
        self.db.execute("UPDATE profiles SET features=x'00'")
        self.db.commit()
        self.assertEqual(store.process(self.db,dict(row,title='Other'),path),'ok')
        def change(*a,**kw):
            path.write_bytes(b'changed')
            return SimpleNamespace(stdout=b'{}')
        with patch.object(subprocess,'run',side_effect=change), self.assertRaises(ValueError):
            library.owner_record(path)

    def test_fma_keeps_its_own_name_filter(self):
        records=[]
        for i in [1,2]:
            p=self.tone(f'records/f{i}.mp3',220*i)
            r=dict(id=f'f{i}',sha256=store.file_hash(p),source='fma_full',file=p.name,
                   source_id=i,artist='Test',title='Echo',album=str(i),full=True,
                   license='fixture',license_url='https://creativecommons.org/licenses/by/4.0/',
                   source_url='https://freemusicarchive.org/music/test',research=True,
                   redistribute=False,bytes=p.stat().st_size)
            records.append(r)
            self.assertEqual(store.process(self.db,r,p),'ok')
        (self.root/'fma_full.json').write_text(json.dumps(records))
        api,excluded,_=library.snapshot(self.root,False)
        self.assertEqual(len(api.tracks),1)
        self.assertEqual(excluded,{'duplicate':1})
