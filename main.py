#!/usr/bin/env python3
"""
MeetScribe — Transcriptor por aplicación
Elige qué app transcribir (Chrome, Teams, Zoom…) desde la UI.

NOTA: torch NO se importa aquí para evitar conflicto LLVM con openvino.
La diarización (pyannote) se ejecuta en un subprocess aislado.
"""

import sys
import signal
import os

os.environ["TORCH_LOGS"] = "-all"
os.environ["PYTHONWARNINGS"] = "ignore"
os.environ["OPENVINO_NO_LOG"] = "1"

# OpenVINO sin torch en el mismo proceso
try:
    import openvino
except (ImportError, Exception):
    pass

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
