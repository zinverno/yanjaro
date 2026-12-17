"""Platform boundaries for local media and the portable Windows runtime."""
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys

WINDOWS = sys.platform == 'win32'
BIN = Path(sys.executable).parent
CHILD = {'creationflags': subprocess.CREATE_NO_WINDOW} if WINDOWS else {}


def prepare_runtime():
    global _qt_directory
    if WINDOWS and (BIN / 'python313._pth').is_file():
        # Keep ctypes.util.find_library (python-mpv) and Qt out of the launch directory.
        # The GUI launcher excludes PATH for LoadLibrary. QML plugins need Qt's private DLLs.
        _qt_directory = os.add_dll_directory(BIN / 'PySide6')
        # Keep D3D11 and the Python-backed Quick scene on one thread, including on WARP.
        os.environ['QSG_RENDER_LOOP'] = 'basic'
        os.environ['PATH'] = str(BIN)
        os.environ.pop('SAREO_VOLUME_PROFILES', None)
        for key in ('QML2_IMPORT_PATH', 'QT_QPA_PLATFORM_PLUGIN_PATH', 'QT_QUICK_BACKEND',
                    'QT_PLUGIN_PATH', 'QML_IMPORT_PATH', 'QT_QPA_PLATFORM'):
            os.environ.pop(key, None)
        os.environ['QT_PLUGIN_PATH'] = str(BIN / 'PySide6' / 'plugins')
        os.environ['QML_IMPORT_PATH'] = str(BIN / 'PySide6' / 'qml')


def which(name):
    if WINDOWS and (BIN / 'python313._pth').is_file():
        exe = BIN / (name + '.exe')
        return str(exe) if exe.is_file() else None
    return shutil.which(name)


def open_media(path):
    if not WINDOWS:
        return open(path, 'rb', opener=lambda p, flags: os.open(p, flags | os.O_NOFOLLOW | os.O_NONBLOCK))
    import _winapi
    import msvcrt

    # Open the reparse point itself. Deny writers and deletion while the descriptor is live.
    handle = _winapi.CreateFile(str(path), 0x80000000, 1, 0, 3, 0x00200000, 0)
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except BaseException:
        _winapi.CloseHandle(handle)
        raise
    stream = os.fdopen(fd, 'rb')
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise OSError('Expected a regular audio file')
        return stream
    except BaseException:
        stream.close()
        raise


def read_block(pipe, cancel):
    if not WINDOWS:
        from select import select
        if not select([pipe], [], [], 0.1)[0]:
            return None
    else:
        import _winapi
        import msvcrt
        try:
            available, _ = _winapi.PeekNamedPipe(msvcrt.get_osfhandle(pipe.fileno()), 0)
        except BrokenPipeError:
            return b''
        if not available:
            cancel.wait(.01)
            return None
    return os.read(pipe.fileno(), 65536)
