#!/usr/bin/env python3
"""
MeetScribe — Transcriptor por aplicación
Elige qué app transcribir (Chrome, Teams, Zoom…) desde la UI.
"""

import sys
import signal
from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import Qt

from config import Config
from overlay import OverlayWindow


def main():
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    app.setApplicationName("MeetScribe")
    app.setQuitOnLastWindowClosed(True)
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    config  = Config()
    window  = OverlayWindow(config)
    window.show()

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
