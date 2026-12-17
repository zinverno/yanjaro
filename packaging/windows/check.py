"""Use the product session, actual QML window, local import and libmpv clock."""
from pathlib import Path
from time import monotonic, sleep
import json
import os
import sys

start = monotonic()
from yanjaro.native import WINDOWS, BIN, prepare_runtime, which

prepare_runtime()
from PySide6.QtCore import QUrl, QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuickControls2 import QQuickStyle
from yanjaro.sources import Sources
from yanjaro.openmusic.embedded import cover
from yanjaro.openmusic.library import owner_record
from yanjaro.openmusic.dsp import decode

media = Path(sys.argv[1]).resolve() / 'Мои записи'
out = Path(sys.argv[2]).resolve()
out.mkdir(parents=True, exist_ok=True)
assert media.is_dir()
first = media / 'Образец 1.mp3'
if WINDOWS:
    assert all(Path(which(x)).parent == BIN for x in ('ffmpeg', 'ffprobe'))
    assert (BIN / 'mpv-2.dll').is_file()
import mpv

QQuickStyle.setStyle('Fusion')
app = QGuiApplication(['Sareo'])
app.setApplicationName('Sareo')
sources = Sources(app, audio_output='null')
report = dict(os=sys.platform, audio='mpv ao=null')


def until(test, what, timeout=30):
    end = monotonic() + timeout
    while monotonic() < end:
        app.processEvents()
        if test():
            return
        sleep(.012)
    raise RuntimeError(what)


def screenshot(name):
    image = window.grabWindow()
    assert not image.isNull() and image.save(str(out / (name + '.png')))
    assert len({image.pixel(x, y) for x in range(0, image.width(), 19)
                for y in range(0, image.height(), 19)}) > 64


try:
    sources.start('personal')
    s = sources.active
    c, lib, window = s.controller, s.library, s.window
    until(window.isExposed, 'window')
    report['window_ms'] = round((monotonic() - start) * 1000)
    report['renderer'] = window.rendererInterface().graphicsApi().name
    report['dpi'] = window.devicePixelRatio()
    print(report, flush=True)
    assert c.player.state['ready'], c.player.error
    until(lambda: not lib.busy, 'library')
    assert not lib.failed
    assert owner_record(first)['title'] == 'Спектр 1'
    assert len(decode(first)) > 0
    lib.add([QUrl.fromLocalFile(str(first))], True)
    until(lambda: not lib.busy, 'import')
    assert c.api.tracks, (lib.note, lib.details)
    key = next(iter(c.api.tracks))
    assert cover(first, c.api.stamps[key], 64)
    t = monotonic()
    c.show('files')
    c.play(key)
    until(lambda: c.player.state['loaded'] and c.player.state['position'] > 0, 'clock')
    report['clock_ms'] = round((monotonic() - t) * 1000)
    c.show('home')
    motion = c.studio.motion
    until(lambda: motion.atPlayer() and motion.measured, 'motion')
    assert window.findChild(QObject, 'paper').property('hardware')
    report['motion'] = motion.atPlayer()[:9]
    screenshot('listen')
    print(report, flush=True)
finally:
    (out / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    sources.close()
