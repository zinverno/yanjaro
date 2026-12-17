"""Use the product session, actual QML window, local import and libmpv clock."""
from pathlib import Path
from time import monotonic, sleep
import json
import os
import tempfile
import sys

if sys.platform == 'win32':
    if os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted':
        raise RuntimeError('Use a disposable CI runner')
    import faulthandler
    import ctypes
    faulthandler.dump_traceback_later(180, exit=True)
    assert ctypes.windll.kernel32.SetDefaultDllDirectories(0x1000)
else:
    profile = Path(sys.argv[2]).resolve().parent / 'profile'
    os.environ['HOME'] = str(profile)
    for kind in ('CONFIG', 'STATE', 'CACHE', 'DATA'):
        os.environ['XDG_' + kind + '_HOME'] = str(profile / kind)

start = monotonic()
from yanjaro.native import WINDOWS, BIN, prepare_runtime, which

prepare_runtime()
from PySide6.QtCore import QUrl, QObject, Qt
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
if WINDOWS:
    assert Path(mpv.dll).resolve() == BIN / 'mpv-2.dll'

QQuickStyle.setStyle('Fusion')
# Keep the folder picker inside Qt so a headless runner can confirm the selected URL.
QGuiApplication.setAttribute(Qt.AA_DontUseNativeDialogs)
app = QGuiApplication(['Sareo'])
app.setApplicationName('Sareo')
errors = []


def unhandled(kind, value, tb):
    errors.append(kind.__name__)
    sys.__excepthook__(kind, value, tb)


sys.excepthook = unhandled
mode = sys.argv[3] if len(sys.argv) > 3 else 'full'
device = mode == 'reinstalled' and WINDOWS
sources = Sources(app, audio_output=None if device else 'null')
report = dict(os=sys.platform, audio='default output' if device else 'mpv ao=null')


def until(test, what, timeout=30):
    end = monotonic() + timeout
    while monotonic() < end:
        app.processEvents()
        if test():
            return
        sleep(.012)
    raise RuntimeError(what)


def screenshot(name):
    print('Grabbing', name, flush=True)
    image = window.grabWindow()
    assert not image.isNull() and image.save(str(out / (name + '.png')))
    assert len({image.pixel(x, y) for x in range(0, image.width(), 5)
                for y in range(0, image.height(), 5)}) > 64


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
    if mode in ('restored', 'reinstalled'):
        assert len(c.api.tracks) == 9
        until(lambda: len(c.liked_ids) == 1, 'favorite after restart')
        expected = json.loads((out.parent / 'full' / 'report.json').read_text(encoding='utf-8'))
        assert c.studio.journey.saved[0]['ids'] == expected['route']
        assert c.studio.settings['playerPinned']
        if lib.canResume:
            lib.retry()
            until(lambda: not lib.busy, 'restart interrupted import')
        lib.add([QUrl.fromLocalFile(str(media))], True)
        until(lambda: not lib.busy, 'reimport')
        assert not lib.failed and len(c.api.tracks) == 9
        report['restored'] = True
        assert abs(report['dpi'] - (1.5 if mode == 'restored' else 1)) < .01
        c.show('files')
        until(window.isExposed, 'library window')
        if device:
            c.play(next(iter(c.api.tracks)))
            until(lambda: c.state['playerError'] or c.player.state['position'] > .25, 'default audio')
            report['output_error'] = c.state['playerError']
            report['active_ao'] = c.player.engine.current_ao
            print('Default audio', report['output_error'], report['active_ao'], flush=True)
            if report['output_error']:
                c.retry_play()
                until(lambda: c.state['playerError'] and not c.state['loading'], 'retry after output error')
                report['retry_error'] = c.state['playerError']
        screenshot(mode)
        sys.exit(0)
    assert not c.api.tracks
    button = window.findChild(QObject, 'openImport')
    assert button.isVisible()
    button.clicked.emit()
    consent = window.findChild(QObject, 'musicConsent')
    until(lambda: consent.property('opened'), 'import consent')
    screenshot('import')
    consent.close()
    until(lambda: not consent.property('visible'), 'close consent')
    assert not lib.busy and not c.api.tracks
    assert owner_record(first)['title'] == 'Спектр 1'
    assert len(decode(first)) > 0
    print('FFmpeg and metadata OK', flush=True)
    files = window.findChild(QObject, 'musicFiles')
    assert files.setProperty('selectedFile', QUrl.fromLocalFile(str(first)))
    files.accepted.emit()
    assert lib.busy
    until(lambda: not lib.busy, 'import')
    assert c.api.tracks, (lib.note, lib.details)
    key = next(k for k, p in c.api.files.items() if p == first)
    assert cover(first, c.api.stamps[key], 64)
    t = monotonic()
    c.show('files')
    c.play(key)
    until(lambda: c.player.state['loaded'] and c.player.state['position'] > 0, 'clock')
    report['clock_ms'] = round((monotonic() - t) * 1000)
    c.show('home')
    motion = c.studio.motion
    from yanjaro.relief import decode as page
    from threading import Event
    page(c.api.visual_source(key), 0, Event())
    print('Verified page OK', flush=True)
    until(lambda: motion.atPlayer() and motion.measured, 'motion')
    assert window.findChild(QObject, 'paper').property('hardware')
    report['motion'] = motion.atPlayer()[:9]
    screenshot('listen')
    print(report, flush=True)
    from PySide6.QtTest import QTest
    from yanjaro.providers import ApiError

    def wait_ms(ms):
        deadline = monotonic() + ms / 1000
        until(lambda: monotonic() >= deadline, 'frame')

    def add(paths):
        lib.add([QUrl.fromLocalFile(str(p)) for p in paths], True)
        assert lib.busy
        until(lambda: not lib.busy, 'import', 80)
        assert not lib.failed, lib.note

    def item(name):
        obj = window.findChild(QObject, name)
        assert obj, name
        return obj

    def goto(name):
        btn = item(name)
        assert btn.isVisible(), name
        btn.clicked.emit()
        wait_ms(520)

    def playing(k):
        return (c.state['currentId'] == k and c.player.state['loaded'] and not c.state['loading']
                and not c.player.state['paused'] and c.player.state['position'] > 0)

    def compare():
        report['files'] = {k: c.api.sounds[k].digest for k in keys}
        report['neighbors'] = {k: j.neighbors(k) for k in keys}
        report['route'] = [r['id'] for r in j.route]
        readings = {}
        for k in keys[:3]:
            m = page(c.api.visual_source(k), 0, Event())
            readings[k] = [list(map(float, m.at(t))) for t in (1, 4.25, 8, 12.5)]
        report['samples'] = readings

    player = c.player.state
    c.set_paused(True)
    until(lambda: player['paused'], 'pause')
    c.seek(5)
    until(lambda: abs(player['position'] - 5) < .35 and not player['seeking'], 'paused seek')
    assert player['paused']
    c.play_resume()
    until(lambda: playing(key), 'resume')
    c.seek(2)
    until(lambda: 1.8 < player['position'] < 4 and not player['seeking'], 'active seek')
    c.volume(32)
    until(lambda: player['volume'] == 32, 'volume')
    window.requestActivate()
    until(window.isActive, 'active')
    QTest.keyClick(window, Qt.Key_F6)
    until(lambda: item('pauseButton').hasActiveFocus(), 'F6')
    QTest.keyClick(window, Qt.Key_F11)
    until(lambda: window.property('listening'), 'F11')
    wait_ms(550)
    screenshot('fullscreen')
    QTest.keyClick(window, Qt.Key_F11)
    until(lambda: not window.property('listening'), 'F11 exit')
    c.set_paused(True)
    c.show('files')
    folder = item('musicFolder')
    assert folder.setProperty('currentFolder', QUrl.fromLocalFile(str(media.parent)))
    folder.open()
    until(lambda: folder.property('visible'), 'folder picker', 5)
    wait_ms(450)
    assert folder.setProperty('selectedFolder', QUrl.fromLocalFile(str(media)))
    until(lambda: folder.property('selectedFolder') == QUrl.fromLocalFile(str(media)), 'selection', 5)
    folder.accept()
    assert lib.busy
    until(lambda: not lib.busy, 'folder', 80)
    assert len(c.api.tracks) == 9, (lib.note, lib.details)
    add([first, media / 'Образец 2.flac', media / 'Образец 3.wav', first])
    assert len(c.api.tracks) == 9
    keys = sorted(c.api.tracks, key=lambda k: c.api.tracks[k].title)
    assert keys[0] == key
    assert all(c.api.tracks[k].artist == 'Синтез' for k in keys)
    assert cover(c.api.files[keys[1]], c.api.stamps[keys[1]], 64)
    goto('navFiles')
    screenshot('library')
    print('Transport, keyboard and folder OK', flush=True)
    j = c.studio.journey
    goto('atlasMode2')
    until(lambda: j.graph and len(j.graph.rows) == 9 and 'map' not in c.studio.jobs, 'graph')
    sound_map = item('soundMap')
    assert sound_map.isVisible()
    before = sound_map.property('span')
    sound_map.zoom(1.5, 350, 240)
    until(lambda: sound_map.property('span') > before, 'zoom')
    wait_ms(500)
    screenshot('map')
    goto('atlasMode0')
    j.prepare('Journey', [keys[0], keys[-1]], 2, .35, 0, False)
    until(lambda: 'trip' not in c.studio.jobs, 'route')
    assert len(j.route) >= 2, j.note
    wait_ms(400)
    screenshot('path')
    j.save_route()
    assert j.saved
    c.show('resonance')
    c.studio.build('Resonance', .8, .5, .5)
    until(lambda: bool(c.pages['resonance']['rows']), 'similar')
    wait_ms(480)
    screenshot('similar')
    compare()
    c.studio.option('playerPinned', True)
    if key not in c.liked_ids:
        c.toggle_like(key, c.api.tracks[key].album_id)
    until(lambda: key in c.liked_ids, 'favorite')
    print('Map, similar and route OK', flush=True)
    # Inspect rendered samples separately from the interactive null-output clock.
    with tempfile.TemporaryDirectory() as tmp:
        pcm = Path(tmp) / 'render.raw'
        output = mpv.MPV(config=False, vo='null', video=False, ao='pcm', ao_pcm_file=str(pcm),
                         ao_pcm_waveheader=False, audio_format='s16', audio_channels='stereo',
                         audio_samplerate=44100, access_references=False)
        try:
            t = monotonic()
            output.play(str(first))
            until(lambda: pcm.exists() and pcm.stat().st_size > 8192, 'PCM output')
            report['pcm_file_ms'] = round((monotonic() - t) * 1000)
            until(lambda: output.idle_active, 'PCM end')
        finally:
            output.terminate()
        import numpy as np
        signal = np.fromfile(pcm, '<i2')
        report['pcm_peak'] = int(abs(signal.astype(int)).max())
        report['pcm_samples'] = len(signal)
        assert report['pcm_peak'] > 100 and 15.9 < len(signal)/88200 < 16.1
    c.show('files')
    seq = [r['id'] for r in c.pages['files']['rows']]
    c.play(seq[1])
    until(lambda: playing(seq[1]), 'full song')
    until(lambda: playing(seq[2]), 'automatic advance', 28)
    times = []
    for i in range(20):
        target = seq[(i + 3) % len(seq)]
        t = monotonic()
        c.play(target)
        until(lambda: playing(target), 'switch', 10)
        times.append(round((monotonic() - t) * 1000))
    report['switch_ms'] = times
    c.set_paused(True)
    until(lambda: player['paused'], 'pause after switches')
    lost = next(k for k in keys if k != target and k != key and k != seq[(i + 4) % len(seq)])
    original = c.api.files[lost]
    sandbox = tempfile.TemporaryDirectory()
    c.api.files[lost] = Path(sandbox.name) / original.name
    try:
        try:
            c.api.stream(lost)
        except ApiError:
            report['missing'] = 'rejected'
        else:
            raise AssertionError('missing media')
        c.api.files[lost].write_bytes(b'changed')
        try:
            c.api.stream(lost)
        except ApiError:
            report['replaced'] = 'rejected'
        else:
            raise AssertionError('changed media')
    finally:
        c.api.files[lost] = original
        sandbox.cleanup()
    lib.add([QUrl.fromLocalFile(str(media))], True)
    lib.cancel()
    until(lambda: not lib.busy, 'cancel')
    assert lib.canResume
    lib.retry()
    until(lambda: not lib.busy, 'resume import')
    assert not lib.canResume and len(c.api.tracks) == 9
    lib.add([QUrl.fromLocalFile(str(media))], True)
    assert lib.busy
    report['suite'] = 'ok'
    print('Full track, automatic advance, switches, recovery OK', times, flush=True)
finally:
    (out / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print('Closing all sessions', flush=True)
    if WINDOWS:
        faulthandler.dump_traceback_later(35, exit=True)
        if sources.sessions:
            sources.active.window.destroyed.connect(lambda: print('Window destroyed', flush=True))
            sources.active.engine.destroyed.connect(lambda: print('Engine destroyed', flush=True))
    sources.close()
    assert not errors, errors
    print('Sessions closed', flush=True)
