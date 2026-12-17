"""Build on Ubuntu (native tools) and Windows (app folder). No host site-packages."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = Path(sys.argv[2]).resolve()
NATIVE = OUT / 'native'
CACHE = OUT / 'cache'
APP = OUT / 'app'
INPUTS = json.loads((HERE / 'inputs.json').read_text(encoding='utf-8'))
SOURCES = json.loads((HERE / 'sources.json').read_text(encoding='utf-8'))


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def fetch(name):
    item = (INPUTS | SOURCES)[name]
    path = CACHE / name
    CACHE.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        subprocess.run(['curl', '--fail', '--location', '--retry', '3', '--silent', '--show-error',
                        '--proto', '=https', '--output', path, item['url']], check=True)
    if digest(path) != item['sha256']:
        raise ValueError(f'Checksum mismatch: {name}')
    return path


def native():
    NATIVE.mkdir(parents=True, exist_ok=True)
    for name in ('llvm.tar.xz', 'ffmpeg-8.0.4.tar.xz'):
        with tarfile.open(fetch(name)) as archive:
            archive.extractall(OUT, filter='data')
    llvm = next(OUT.glob('llvm-mingw-*/bin'))
    os.environ['PATH'] = str(llvm) + os.pathsep + os.environ['PATH']
    ffmpeg = OUT / 'ffmpeg-8.0.4'
    subprocess.run(['bash', HERE / 'audio.sh'], cwd=ffmpeg, check=True)
    for name in ('ffmpeg.exe', 'ffprobe.exe', 'COPYING.LGPLv2.1', 'LICENSE.md'):
        shutil.copy(ffmpeg / name, NATIVE)
    shutil.copy(llvm.parent / 'LICENSE.TXT', NATIVE / 'LLVM.txt')
    subprocess.run(['x86_64-w64-mingw32-windres', 'Sareo.rc', '-o', OUT / 'icon.o'], cwd=HERE, check=True)
    subprocess.run(['x86_64-w64-mingw32-clang', '-municode', '-mwindows', '-Os', '-s',
                    '-Wl,--no-insert-timestamp', HERE / 'launcher.c', OUT / 'icon.o',
                    '-o', NATIVE / 'Sareo.exe'], check=True)
    hashes = {p.name: digest(p) for p in NATIVE.iterdir() if p.suffix == '.exe'}
    if hashes != json.loads((HERE / 'native.json').read_text(encoding='utf-8')):
        raise ValueError(f'Native build changed: {hashes}')


def materials():
    """Keep the upstream code available beside the installer, even after CI expires."""
    NATIVE.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT / 'Sareo-sources.zip', 'w') as bundle, zipfile.ZipFile(
            NATIVE / 'Qt-notices.zip', 'w', compression=zipfile.ZIP_DEFLATED) as notices:
        for name in (*SOURCES, 'ffmpeg-8.0.4.tar.xz', 'engine-recipe.tar.gz'):
            path = fetch(name)
            bundle.write(path, name)
            if '-everywhere-src-' in name:
                with tarfile.open(path) as src:
                    for entry in src:
                        p = Path(entry.name)
                        if entry.isfile() and ('LICENSES' in p.parts or p.name.lower().startswith(
                                ('license', 'copyright', 'copying', 'qt_attribution', 'notice', 'authors', 'ftl.txt'))):
                            notices.writestr(entry.name, src.extractfile(entry).read())
        for name in ('sources.json', 'inputs.json', 'native.json', 'audio.sh', 'build.py', 'NOTICES.md'):
            bundle.write(HERE / name, name)


def needed(name):
    # numpy.testing is imported by SciPy even in a production session.
    if name in ('numpy/_core/tests/__init__.py', 'numpy/_core/tests/_natype.py'):
        return True
    if name.startswith('PySide6/'):
        sub = name.removeprefix('PySide6/')
        if sub.startswith('qml/'):
            parts = sub.split('/')
            if sub.endswith('.qmltypes') or 'designer' in parts:
                return False
            if parts[1] == 'QtQuick':
                return len(parts) == 3 or parts[2] in (
                    'Controls', 'Dialogs', 'Effects', 'Layouts', 'Shapes', 'Templates', 'Window', 'NativeStyle')
            return (parts[1] == 'QtQml' and 'StateMachine' not in parts) or sub.startswith('qml/Qt/labs/folderlistmodel/')
        if sub.startswith('plugins/'):
            return sub.split('/')[1] in ('platforms', 'imageformats', 'iconengines') and sub.endswith(
                ('qwindows.dll', 'qjpeg.dll', 'qsvg.dll', 'qico.dll', 'qsvgicon.dll', 'qgif.dll'))
        if sub.endswith('.pyd'):
            return sub[:-4] in ('QtCore', 'QtGui', 'QtNetwork', 'QtQuick', 'QtQml', 'QtQuickControls2',
                                'QtWidgets', 'QtOpenGL', 'QtTest', 'QtSvg')
        if sub.startswith('Qt6') and sub.endswith('.dll'):
            return sub.startswith(('Qt6QuickControls2', 'Qt6QuickDialogs2', 'Qt6QuickShapes')) or sub[3:-4] in (
                'Core', 'Gui', 'Network', 'Svg', 'OpenGL', 'Widgets', 'Test', 'LabsFolderListModel',
                'Qml', 'QmlMeta', 'QmlModels', 'QmlWorkerScript', 'QmlXmlListModel', 'Quick', 'QuickEffects',
                'QuickLayouts', 'QuickTemplates2')
        return '/' not in sub and sub.endswith(('.dll', '.py')) and sub != 'opengl32sw.dll'
    return not ('/tests/' in name or name.endswith(('.pyi', '.lib', '.exe')))


def assemble():
    APP.mkdir(parents=True)
    notices = APP / 'notices'
    notices.mkdir()
    with zipfile.ZipFile(fetch('python.zip')) as archive:
        archive.extractall(APP)
    for name in INPUTS:
        if name.endswith('.whl'):
            with zipfile.ZipFile(fetch(name)) as archive:
                for path in archive.namelist():
                    if needed(path):
                        archive.extract(path, APP)
    subprocess.run(['7z', 'x', fetch('libmpv.7z'), '-o' + str(OUT / 'engine'), '-y'], check=True)
    engine = OUT / 'engine' / 'libmpv-audio-x86_64-v0.42.0-1'
    dll = engine / 'libmpv-2.dll'
    if digest(dll) != 'acb92e6d5eeabc1d329a96095eb58e533e479dedf80c02f3553fddd3e1867055':
        raise ValueError('mpv binary')
    shutil.copy(dll, APP / 'mpv-2.dll')
    shutil.copytree(engine / 'licenses', notices / 'engine')
    shutil.copy(engine / 'BUILDINFO.txt', notices)
    shutil.copy(fetch('engine-recipe.tar.gz'), notices)
    for name in ('inputs.json', 'sources.json', 'audio.sh', 'NOTICES.md'):
        shutil.copy(HERE / name, notices)
    for name in ('LICENSE', 'LICENSE-STATUS.md'):
        shutil.copy(ROOT / name, notices)
    hashes = json.loads((HERE / 'native.json').read_text(encoding='utf-8'))
    for name in ('ffmpeg.exe', 'ffprobe.exe', 'Sareo.exe'):
        if digest(NATIVE / name) != hashes[name]:
            raise ValueError(name)
        shutil.copy(NATIVE / name, APP)
    shutil.copy(HERE / 'native.json', notices)
    for name in ('COPYING.LGPLv2.1', 'LICENSE.md', 'LLVM.txt', 'Qt-notices.zip'):
        shutil.copy(NATIVE / name, notices)
    for path in subprocess.check_output(['git', 'ls-files', '-z', 'yanjaro'], cwd=ROOT).decode().split('\0'):
        if path and path not in ('yanjaro/api.py', 'yanjaro/mpris.py', 'yanjaro/capture.py'):
            (APP / path).parent.mkdir(exist_ok=True, parents=True)
            shutil.copy(ROOT / path, APP / path)
    for name in ('python313._pth', 'PySide6/plugins/platforms/qwindows.dll', 'PySide6/QtQuick.pyd',
                 'yanjaro/matter.frag.qsb', 'yanjaro/veil.frag.qsb', 'yanjaro/native.py'):
        if not (APP / name).is_file():
            raise ValueError(name)


if __name__ == '__main__':
    {'native': native, 'materials': materials, 'assemble': assemble}[sys.argv[1]]()
