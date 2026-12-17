"""One foreground session. Keep queues, profile IDs and image providers source-local."""
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path

from PySide6.QtCore import Qt, QObject, Property, Signal, Slot, QCoreApplication, QEvent, QEventLoop, QTimer
from PySide6.QtQml import QQmlApplicationEngine

from .controller import PlaybackController
from .desktop import ArtworkNetwork
from .native import WINDOWS, which
from .player import Player
from .storage import MUSIC_ROOT as OPEN, SecretStore, data_path, read_json, write_json

ROOTS = {'listening': OPEN.with_name('sareo-listening-v1'), 'personal': OPEN/'personal', 'open': OPEN}
TITLES = {'listening':'Listening Collection', 'personal':'Мои файлы', 'open':'Открытая музыка', 'account':'Яндекс Музыка'}


@dataclass
class Session:
    engine: QQmlApplicationEngine
    controller: PlaybackController
    library: QObject | None = None

    def __post_init__(self):
        # Keep the QQuickWindow wrapper alive along with its contentItem.
        self.window = self.engine.rootObjects()[0]

    def close(self):
        if WINDOWS:
            if self.window.isVisible():
                self.window.close()
            self.window.releaseResources()
        if self.library:
            self.library.close()
        self.controller.close()
        if WINDOWS:
            # Retire the scene and its image requests before deleting the engine.
            loop = QEventLoop()
            self.window.destroyed.connect(self.engine.deleteLater, Qt.QueuedConnection)
            self.engine.destroyed.connect(loop.quit)
            QTimer.singleShot(0, self.window.deleteLater)
            loop.exec()
            return
        self.engine.deleteLater()
        QCoreApplication.sendPostedEvents(self.engine,QEvent.Type.DeferredDelete)


class Sources(QObject):
    changed = Signal()

    def __init__(self, app, *, roots=ROOTS, audio_output=None):
        super().__init__()
        self.app = app
        self.roots = roots
        self.audio_output = audio_output
        self.sessions = {}
        self.current = ''
        self.config = data_path('config','source.json')
        self.bus = None
        self.artwork = ArtworkNetwork()

    @property
    def active(self):
        return self.sessions[self.current]

    @Property(str,notify=changed)
    def title(self):
        return TITLES.get(self.current,'')

    @Property(str,notify=changed)
    def selected(self):
        return self.current

    @Property('QVariantList',notify=changed)
    def options(self):
        local = all(find_spec(k) for k in ('numpy','scipy'))
        items = []
        for key,title in TITLES.items():
            if WINDOWS and key != 'personal':
                continue
            disabled = ''
            if key=='account':
                note = 'Вход в аккаунт · без анализа потока'
            elif not local:
                disabled = 'Для локальной музыки нужны NumPy и SciPy'
            elif key=='personal':
                note = 'Анализ на устройстве с вашего согласия'
                if not which('ffmpeg'):
                    note = 'Для добавления файлов нужен FFmpeg'
            else:
                root = self.roots[key]
                if not all((root/name).is_file() for name in ('fma_full.json','observations.sqlite')):
                    disabled = 'Локальная коллекция пока не установлена'
                note = 'Независимая музыка · локально' if key=='listening' else 'Исследовательская коллекция FMA'
            items.append(dict(key=key,title=title,detail=disabled or note,available=not disabled))
        return items

    def _create(self, key):
        if key!='account':
            from .openmusic.library import create
            return Session(*create(key=='personal',self.audio_output,self.roots[key],sources=self))
        c = PlaybackController(Player(self.audio_output),store=SecretStore())
        engine = QQmlApplicationEngine()
        engine.setNetworkAccessManagerFactory(self.artwork)
        engine.setInitialProperties(dict(music=c,sources=self,visible=False))
        engine.load(Path(__file__).with_name('Main.qml'))
        if not engine.rootObjects():
            c.close()
            raise RuntimeError('Main.qml')
        c.restore_account()
        return Session(engine,c)

    def start(self, key=None):
        if WINDOWS:
            key = 'personal'
        if not key:
            saved = read_json(self.config).get('source')
            key = next((o['key'] for o in self.options if o['key']==saved and o['available']),'account')
        self.sessions[key] = self._create(key)
        self.current = key
        self.changed.emit()
        self.active.window.show()
        if not WINDOWS:
            from .mpris import Mpris
            self.bus = Mpris(self.active.controller,self.activate,self.app.quit)

    def activate(self):
        w = self.active.window
        if w.windowState()==Qt.WindowMinimized:
            w.showNormal()
        w.raise_()
        w.requestActivate()

    @Slot(str,result=bool)
    def choose(self,key):
        if key==self.current:
            return True
        if not any(o['key']==key and o['available'] for o in self.options):
            return False
        previous = self.active
        if previous.controller.state['authBusy']:
            return False
        if key not in self.sessions:
            # Creating another Quick engine may outlast the remaining audio.
            active = previous.controller
            pause = active.player.state['loaded'] and not active.desired_paused
            if pause:
                active.player.set_pause(True)
            try:
                self.sessions[key] = self._create(key)
            except (ImportError,RuntimeError,OSError):
                if pause:
                    active.player.set_pause(False)
                return False
        dest = self.sessions[key]
        previous.controller.suspend()
        dest.controller.suspended = False
        self.current = key
        if self.bus:
            self.bus.switch(dest.controller)
        self.changed.emit()
        window = dest.window
        window.setGeometry(previous.window.geometry())
        window.setVisibility(previous.window.visibility())
        previous.window.hide()
        self.activate()
        try:
            write_json(self.config,dict(version=1,source=key))
        except OSError:
            dest.controller.notice.emit('Выбор медиатеки сохранён только до закрытия.')
        return True

    def close(self):
        if self.bus:
            self.bus.close()
        for session in self.sessions.values():
            session.close()
        self.sessions.clear()
