"""Shared offline playback session. Profile persistence belongs to the calling library."""
from pathlib import Path
from PySide6.QtQml import QQmlApplicationEngine

from .providers import ApiError, Page, Stream, Capabilities
from .controller import PlaybackController
from .player import Player


def stamp(path):
    info = path.stat()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


class LocalCollection:
    capabilities = Capabilities()

    def __init__(self):
        self.tracks, self.files, self.entities, self.stamps = {}, {}, {}, {}
        self.ids = []

    def likes(self, page=0):
        return Page(self.track_rows(self.ids), ids=tuple(self.ids), total=len(self.ids))

    def track_rows(self, ids):
        return [self.tracks[i].row() for i in ids]

    def stream(self, key, cancel=None):
        if key in self.stamps and stamp(self.files[key]) != self.stamps[key]:
            raise ApiError('Файл изменился. Откройте его заново.')
        return Stream(self.tracks[key], str(self.files[key]))

    def set_track_liked(self, key, liked, album):
        if liked:
            self.ids.insert(0,key)
        else:
            self.ids.remove(key)
        return tuple(self.ids)

    def search(self, query, page, kind):
        rows = self.track_rows(self.tracks)+list(self.entities.values())
        return Page([r for r in rows if kind in ('all',r['kind']) and
                     query.casefold() in (r['title']+' '+r['artist']).casefold()])

    def entity(self, kind, key, page):
        if kind == 'artist-albums':
            return Page(self.entity('artist',key,0).meta['albums'])
        tracks = [t for t in self.tracks.values() if key == (t.album_id if kind == 'album' else t.artists[0]['id'] if t.artists else '')]
        info = self.entities[kind,key].copy()
        if kind == 'artist':
            info['albums'] = [self.entities['album',album] for album in dict.fromkeys(t.album_id for t in tracks if t.album_id)]
        return Page([t.row() for t in tracks], meta=info, total=len(tracks))

    def candidates(self, kind, key):
        return self.entity(kind,key,0).rows

    def logout(self): pass
    def report_play(self,*args): pass
    def feedback(self,*args): pass


def session(provider, sounds, *, demo=False, audio_output=None, library=None, sources=None):
    c = PlaybackController(Player(audio_output),provider)
    c._state.update(signedIn=True, demo=demo, local=not demo)
    if not demo:
        c.pages['files'].update(rows=provider.track_rows(provider.tracks),status='ready',total=len(provider.tracks))
    c.studio.sounds = sounds
    c.studio.index = {r['id']:r for r in provider.track_rows(provider.tracks)}
    c.studio.indexChanged.emit()
    c.studio.refresh()
    c.show('home')
    if not demo and not library:
        c._load_page('likes')
    engine = QQmlApplicationEngine()
    if library:
        library.attach(c,engine)
    engine.setInitialProperties({'music':c,'openLibrary':library,'sources':sources,'visible':sources is None})
    engine.load(Path(__file__).with_name('Main.qml'))
    if not engine.rootObjects():
        c.close()
        raise RuntimeError('Не удалось открыть интерфейс')
    return engine,c
