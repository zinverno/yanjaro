import os
import sys
import argparse
from pathlib import Path

from .native import WINDOWS, prepare_runtime

prepare_runtime()

from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtQuickControls2 import QQuickStyle

from .desktop import Instance
from .sources import Sources


def main():
    # Match the local launcher before the first DSP import. Respect explicit overrides.
    for key in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
        os.environ.setdefault(key, '1')
    parser = argparse.ArgumentParser(description="Sareo · Music is a place · Zinverno Labs")
    parser.add_argument("--capture-ui", metavar="DIRECTORY", help="сохранить экраны после входа и запуска музыки, без снимков системных уведомлений")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--open-music", action="store_true", help="локальная исследовательская коллекция FMA")
    source.add_argument("--my-music", action="store_true", help="личная коллекция и локальный анализ файлов")
    source.add_argument("--listening", action="store_true", help="Sareo Listening Collection")
    options = parser.parse_args()
    os.umask(0o077)
    # Unhandled third-party exceptions may contain tokens or signed URLs.
    sys.excepthook = lambda *_: print("Внутренняя ошибка клиента; подробности скрыты для защиты данных.", file=sys.stderr)
    QQuickStyle.setStyle("Fusion")
    app = QGuiApplication(sys.argv)
    app.setApplicationName("Sareo" if WINDOWS else "yanjaro")
    app.setApplicationDisplayName("Sareo")
    app.setDesktopFileName("yanjaro")
    icon = Path(__file__).with_name("icons")
    app.setWindowIcon(QIcon(str(icon / "mark.svg")) if WINDOWS else
                      QIcon.fromTheme("audio-x-generic", QIcon(str(icon / "music.svg"))))
    instance = Instance()
    try:
        if not instance.acquire():
            return 0
    except RuntimeError:
        print("Не удалось запустить единственный экземпляр Sareo. Проверьте доступ к каталогу сеанса.", file=sys.stderr)
        return 1
    sources = Sources(app)
    try:
        key = ('open' if options.open_music else 'personal' if options.my_music else
               'listening' if options.listening else 'account' if options.capture_ui else None)
        try:
            sources.start(key)
        except ImportError:
            print("Проверьте установку модуля локальной музыки.", file=sys.stderr)
            return 1
        instance.activated.connect(sources.activate)
        if WINDOWS:
            # Finish the local session while Qt can still service the scene graph.
            from PySide6.QtCore import Qt
            app.setQuitOnLastWindowClosed(False)

            def finish():
                sources.close()
                app.quit()

            app.lastWindowClosed.connect(finish, Qt.QueuedConnection)
        if options.capture_ui:
            from .capture import Capture
            capture = Capture(sources.active.controller,sources.active.window,options.capture_ui)
        return app.exec()
    finally:
        sources.close()
        instance.close()


if __name__ == "__main__":
    sys.exit(main())
