"""
OverlayWindow — MeetScribe Zen Studio
UI minimalista profesional con estética cálida y elegante.
"""

import datetime
import os
import time
import threading
from collections import deque

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QApplication, QSizePolicy,
    QFrame, QTextBrowser, QGraphicsOpacityEffect,
    QGraphicsDropShadowEffect, QFileDialog, QShortcut
)
from PyQt5.QtCore import (
    Qt, QTimer, pyqtSignal, QObject,
    QPropertyAnimation, QEasingCurve, pyqtProperty
)
from PyQt5.QtGui import QColor, QKeySequence

from transcriber   import TranscriptionEngine
from audio_capture import AudioCapture
from picker_dialog import AppPickerDialog


# ── Señales thread-safe ──────────────────────────────────────────────
class _Sig(QObject):
    text_ready = pyqtSignal(str, bool)
    error      = pyqtSignal(str)
    file_done  = pyqtSignal()


# ── Botón de acción minimal ──────────────────────────────────────────
class ActionBtn(QPushButton):
    def __init__(self, icon="", label="", accent=False, parent=None):
        super().__init__(parent)
        if icon:
            self.setText(f"{icon}  {label}")
        else:
            self.setText(label)

        self.setFixedHeight(36)
        self.setCursor(Qt.PointingHandCursor)

        if accent:
            self.setStyleSheet("""
                QPushButton {
                    background: rgba(212, 165, 116, 0.12);
                    color: #d4a574;
                    border: 1px solid rgba(212, 165, 116, 0.2);
                    border-radius: 8px;
                    padding: 0 18px;
                    font-size: 12px;
                    font-weight: 500;
                    letter-spacing: 0.3px;
                }
                QPushButton:hover {
                    background: rgba(212, 165, 116, 0.2);
                    border-color: rgba(212, 165, 116, 0.35);
                }
                QPushButton:pressed {
                    background: rgba(212, 165, 116, 0.28);
                }
            """)
        else:
            self.setStyleSheet("""
                QPushButton {
                    background: rgba(255, 255, 255, 0.04);
                    color: #8a8580;
                    border: 1px solid rgba(255, 255, 255, 0.06);
                    border-radius: 8px;
                    padding: 0 18px;
                    font-size: 12px;
                    font-weight: 500;
                }
                QPushButton:hover {
                    background: rgba(255, 255, 255, 0.08);
                    color: #e8e4df;
                    border-color: rgba(255, 255, 255, 0.12);
                }
                QPushButton:pressed {
                    background: rgba(255, 255, 255, 0.12);
                }
            """)


# ── Botón de header minimal ─────────────────────────────────────────
class HeaderBtn(QPushButton):
    def __init__(self, icon="", parent=None):
        super().__init__(icon, parent)
        self.setFixedSize(28, 28)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #5a5550;
                border: none;
                font-size: 13px;
                border-radius: 6px;
            }
            QPushButton:hover {
                background: rgba(255, 255, 255, 0.06);
                color: #e8e4df;
            }
        """)


# ── Área de transcripción ───────────────────────────────────────────
class TranscriptArea(QWidget):
    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.config = config
        self.final_lines = deque(maxlen=config.MAX_LINES)
        self.current_partial = ""
        self._setup()

    def _setup(self):
        self.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(False)
        self.browser.setReadOnly(True)
        self.browser.setFrameStyle(QFrame.NoFrame)
        self.browser.viewport().setAutoFillBackground(False)

        cfg = self.config
        self.browser.setStyleSheet(f"""
            QTextBrowser {{
                background-color: transparent;
                border: none;
                font-family: {cfg.FONT_MONO};
                font-size: {cfg.FONT_SIZE}px;
                selection-background-color: {cfg.ACCENT_DIM};
            }}
            QScrollBar:vertical {{
                background: transparent;
                width: 3px;
                margin: 4px 0;
            }}
            QScrollBar::handle:vertical {{
                background: rgba(255, 255, 255, 0.08);
                border-radius: 1.5px;
                min-height: 30px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: rgba(255, 255, 255, 0.15);
            }}
            QScrollBar::add-line:vertical,
            QScrollBar::sub-line:vertical {{
                height: 0;
            }}
        """)

        layout.addWidget(self.browser)

    def add(self, text: str, is_partial: bool):
        if not text and not self.current_partial:
            return

        if is_partial:
            self.current_partial = text
        else:
            self.current_partial = ""
            if text:
                ts = datetime.datetime.now().strftime("%H:%M")
                is_sys = text.startswith(("✓", "✗", "⚠", "▶", "⏹"))

                if is_sys:
                    line_html = f"""
                    <div style="margin-bottom: 12px; padding-left: 2px;">
                        <span style="color: #d4a574; font-family: {self.config.FONT_MONO}; font-weight: 500; font-size: 11px;">{text}</span>
                    </div>
                    """
                else:
                    line_html = f"""
                    <div style="margin-bottom: 12px; line-height: 1.65; padding-left: 2px;">
                        <span style="color: #5a5550; font-family: {self.config.FONT_MONO}; font-size: 10px; letter-spacing: 0.5px;">{ts}</span>
                        <span style="color: #e8e4df; font-family: {self.config.FONT_MONO}; margin-left: 8px;">{text}</span>
                    </div>
                    """
                self.final_lines.append(line_html)

        self._update_display()

    def _update_display(self):
        html_content = "".join(self.final_lines)

        if self.current_partial:
            partial_html = f"""
            <div style="margin-bottom: 12px; line-height: 1.65; padding-left: 2px;">
                <span style="color: #5a5550; font-family: {self.config.FONT_MONO}; font-size: 10px;">···</span>
                <span style="color: #8a8580; font-style: italic; font-family: {self.config.FONT_MONO}; margin-left: 8px;">{self.current_partial}</span>
            </div>
            """
            html_content += partial_html

        full_html = f"""
        <body style="margin: 12px 16px; background: transparent;">
            {html_content}
        </body>
        """
        self.browser.setHtml(full_html)
        bar = self.browser.verticalScrollBar()
        bar.setValue(bar.maximum())

    def get_text(self) -> str:
        return self.browser.toPlainText()

    def get_plain_text(self) -> str:
        return self.get_text()

    def clear(self):
        self.final_lines.clear()
        self.current_partial = ""
        self.browser.clear()


# ── Ventana principal ────────────────────────────────────────────────
class OverlayWindow(QWidget):
    def __init__(self, config):
        super().__init__()
        self.config = config
        self._sig = _Sig()
        self._sig.text_ready.connect(self._on_text)
        self._sig.error.connect(self._on_error)
        self._sig.file_done.connect(self._on_file_done)

        self._engine = TranscriptionEngine(config)
        self._audio = AudioCapture(config)
        self._engine.on_transcript = lambda t, p: self._sig.text_ready.emit(t, p)
        self._engine.on_error = lambda msg: self._sig.error.emit(msg)
        self._engine.on_file_done = lambda: self._sig.file_done.emit()
        self._audio.on_chunk = self._engine.process
        self._audio.on_error = lambda msg: self._sig.error.emit(msg)

        self._listening = False
        self._current_app = None
        self._drag_pos = None
        self._minimized = False

        self._setup_window()
        self._setup_ui()
        self._setup_shortcuts()

        # Animación de entrada suave
        self.opacity_effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.opacity_effect)
        self._fade_in = QPropertyAnimation(self.opacity_effect, b"opacity")
        self._fade_in.setDuration(600)
        self._fade_in.setStartValue(0)
        self._fade_in.setEndValue(config.WINDOW_OPACITY)
        self._fade_in.setEasingCurve(QEasingCurve.OutCubic)
        self._fade_in.start()

        # Pulso del indicador
        self._pulse = True
        self._pulse_timer = QTimer(self)
        self._pulse_timer.timeout.connect(self._do_pulse)
        self._pulse_timer.start(1000)

        self._engine.start()

    @pyqtProperty(int)
    def height_prop(self):
        return self.height()

    @height_prop.setter
    def height_prop(self, h):
        self.setFixedHeight(h)

    # ── Ventana ─────────────────────────────────────────────────────
    def _setup_window(self):
        cfg = self.config
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.resize(cfg.WINDOW_WIDTH, cfg.WINDOW_HEIGHT)
        self.move(cfg.WINDOW_X, cfg.WINDOW_Y)

    # ── UI ──────────────────────────────────────────────────────────
    def _setup_ui(self):
        cfg = self.config
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)

        # Frame principal
        self._frame = QFrame()
        self._frame.setObjectName("main")
        self._frame.setStyleSheet(f"""
            QFrame#main {{
                background: {cfg.BG_COLOR};
                border: 1px solid {cfg.BORDER_COLOR};
                border-radius: 16px;
            }}
        """)

        # Sombra sutil
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(40)
        shadow.setColor(QColor(0, 0, 0, 180))
        shadow.setOffset(0, 8)
        self._frame.setGraphicsEffect(shadow)

        fl = QVBoxLayout(self._frame)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(0)

        # ── Header ─────────────────────────────────────────────────
        header = QWidget()
        header.setFixedHeight(52)
        header.setStyleSheet(f"""
            background: {cfg.HEADER_BG};
            border-top-left-radius: 16px;
            border-top-right-radius: 16px;
            border-bottom: 1px solid {cfg.BORDER_COLOR};
        """)
        hrow = QHBoxLayout(header)
        hrow.setContentsMargins(20, 0, 12, 0)
        hrow.setSpacing(12)

        # Logo + título
        logo_container = QWidget()
        logo_layout = QHBoxLayout(logo_container)
        logo_layout.setContentsMargins(0, 0, 0, 0)
        logo_layout.setSpacing(10)

        self._indicator = QWidget()
        self._indicator.setFixedSize(8, 8)
        self._indicator.setStyleSheet(f"""
            background: {cfg.STATUS_OFF};
            border-radius: 4px;
        """)
        logo_layout.addWidget(self._indicator)

        title = QLabel("MeetScribe")
        title.setStyleSheet(f"""
            color: {cfg.TEXT_COLOR};
            font-size: 14px;
            font-weight: 600;
            letter-spacing: -0.3px;
        """)
        logo_layout.addWidget(title)

        self._mode_label = QLabel("")
        self._mode_label.setStyleSheet(f"""
            color: {cfg.TEXT_MUTED};
            font-size: 11px;
            font-weight: 400;
        """)
        logo_layout.addWidget(self._mode_label)
        logo_layout.addStretch()

        hrow.addWidget(logo_container, 1)

        # Botones de header
        for icon, tip, slot in [
            ("↓",  "Guardar",   self._save_to_file),
            ("⊞",  "Copiar",    self._copy),
            ("○",  "Limpiar",   self._clear),
            ("—",  "Minimizar", self._toggle_min),
        ]:
            btn = HeaderBtn(icon)
            btn.setToolTip(tip)
            btn.clicked.connect(slot)
            hrow.addWidget(btn)
            if icon == "—":
                self._btn_min = btn

        fl.addWidget(header)

        # ── Status bar ─────────────────────────────────────────────
        self._status_bar = QWidget()
        self._status_bar.setFixedHeight(48)
        self._status_bar.setStyleSheet(f"""
            background: {cfg.BG_SECONDARY};
            border-bottom: 1px solid {cfg.BORDER_COLOR};
        """)
        srow = QHBoxLayout(self._status_bar)
        srow.setContentsMargins(20, 0, 20, 0)
        srow.setSpacing(12)

        self._status_text = QLabel("Listo para transcribir")
        self._status_text.setStyleSheet(f"""
            color: {cfg.TEXT_SECONDARY};
            font-size: 12px;
        """)
        srow.addWidget(self._status_text, 1)

        # Botones de acción
        self._btn_app = ActionBtn("◎", "Aplicación", accent=True)
        self._btn_app.clicked.connect(self._open_picker)
        srow.addWidget(self._btn_app)

        self._btn_file = ActionBtn("◇", "Archivo")
        self._btn_file.clicked.connect(self._open_video_picker)
        srow.addWidget(self._btn_file)

        self._btn_stop = ActionBtn("■", "Detener")
        self._btn_stop.setStyleSheet("""
            QPushButton {
                background: rgba(196, 112, 112, 0.1);
                color: #c47070;
                border: 1px solid rgba(196, 112, 112, 0.2);
                border-radius: 8px;
                padding: 0 18px;
                font-size: 12px;
                font-weight: 500;
            }
            QPushButton:hover {
                background: rgba(196, 112, 112, 0.18);
            }
        """)
        self._btn_stop.clicked.connect(self._stop_listening)
        self._btn_stop.setVisible(False)
        srow.addWidget(self._btn_stop)

        fl.addWidget(self._status_bar)

        # ── Área de transcripción ──────────────────────────────────
        self._tx = TranscriptArea(cfg)
        fl.addWidget(self._tx, 1)

        # ── Footer minimal ─────────────────────────────────────────
        footer = QWidget()
        footer.setFixedHeight(28)
        footer.setStyleSheet(f"""
            background: {cfg.BG_SECONDARY};
            border-bottom-left-radius: 16px;
            border-bottom-right-radius: 16px;
            border-top: 1px solid {cfg.BORDER_COLOR};
        """)
        frow = QHBoxLayout(footer)
        frow.setContentsMargins(20, 0, 20, 0)

        self._footer_hint = QLabel("Ctrl+P  ·  Ctrl+S  ·  Ctrl+Q")
        self._footer_hint.setStyleSheet(f"""
            color: {cfg.TEXT_MUTED};
            font-size: 10px;
            font-family: {cfg.FONT_MONO};
        """)
        frow.addWidget(self._footer_hint)
        frow.addStretch()

        self._char_count = QLabel("0")
        self._char_count.setStyleSheet(f"""
            color: {cfg.TEXT_MUTED};
            font-size: 10px;
            font-family: {cfg.FONT_MONO};
        """)
        frow.addWidget(self._char_count)

        fl.addWidget(footer)

        root.addWidget(self._frame)

    def _setup_shortcuts(self):
        QShortcut(QKeySequence("Ctrl+Q"),       self, self.close)
        QShortcut(QKeySequence("Ctrl+M"),       self, self._toggle_min)
        QShortcut(QKeySequence("Ctrl+L"),       self, self._clear)
        QShortcut(QKeySequence("Ctrl+Shift+C"), self, self._copy)
        QShortcut(QKeySequence("Ctrl+S"),       self, self._save_to_file)
        QShortcut(QKeySequence("Ctrl+P"),       self, self._open_picker)

    # ── Slots ───────────────────────────────────────────────────────
    def _save_to_file(self):
        plain = self._tx.get_plain_text()
        if not plain:
            return

        ts = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        default_name = f"transcripcion_{ts}.txt"

        path, _ = QFileDialog.getSaveFileName(
            self, "Guardar", default_name, "Texto (*.txt);;Todos (*.*)")

        if path:
            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(plain)
                self._tx.add(f"✓ Guardado: {os.path.basename(path)}", False)
            except Exception as e:
                self._tx.add(f"⚠ Error: {e}", False)

    def _on_text(self, text: str, is_partial: bool):
        self._tx.add(text, is_partial)
        # Actualizar contador
        count = len(self._tx.get_text())
        self._char_count.setText(f"{count:,}")

    def _on_error(self, msg: str):
        self._tx.add(f"⚠ {msg}", False)

    def _on_file_done(self):
        if self._listening:
            self._stop_listening()
        self._tx.add("✓ Archivo procesado", False)

    def _open_picker(self):
        dlg = AppPickerDialog(self.config, self._start_listening, parent=self)
        dlg.move(
            self.x() + (self.width() - dlg.width()) // 2,
            self.y() + (self.height() - dlg.height()) // 2,
        )
        dlg.exec_()

    @staticmethod
    def _language_label(code: str | None) -> str:
        labels = {
            None: "Auto", "es": "ES", "en": "EN",
            "pt": "PT", "fr": "FR", "de": "DE", "it": "IT",
        }
        return labels.get(code, code or "Auto")

    def _open_video_picker(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Seleccionar archivo", "",
            "Media (*.mp4 *.mkv *.avi *.mp3 *.wav *.m4a);;Todos (*.*)")
        if file_path:
            self._start_video_transcription(file_path)

    def _start_video_transcription(self, file_path):
        if self._listening:
            self._stop_listening()

        self._engine.reset_stream()
        self._listening = True

        filename = os.path.basename(file_path)
        self._mode_label.setText(f"  ◇ {filename[:30]}{'…' if len(filename) > 30 else ''}")
        self._status_text.setText("Procesando archivo…")
        self._indicator.setStyleSheet(f"background: {self.config.STATUS_ON}; border-radius: 4px;")
        self._btn_app.setVisible(False)
        self._btn_file.setVisible(False)
        self._btn_stop.setVisible(True)

        self._tx.add(f"▶  {filename}", False)

        threading.Thread(
            target=self._engine.process_file,
            args=(file_path,),
            daemon=True
        ).start()

    def _start_listening(self, app, language_code=None):
        if self._listening:
            self._stop_listening()

        self._engine.set_language(language_code)
        self._engine.reset_stream()
        self._audio.start(app)
        self._listening = True
        self._current_app = app

        lang = self._language_label(language_code)
        name = app.name or app.binary
        self._mode_label.setText(f"  ◎ {name}  ·  {lang}")
        self._status_text.setText("Transcribiendo…")
        self._indicator.setStyleSheet(f"background: {self.config.STATUS_ON}; border-radius: 4px;")
        self._btn_app.setVisible(False)
        self._btn_file.setVisible(False)
        self._btn_stop.setVisible(True)

        self._tx.add(f"▶  {name}  ·  {lang}", False)

    def _stop_listening(self):
        if not self._listening:
            return
        self._audio.stop()
        self._engine.cancel_file_processing()
        self._engine.flush()
        self._engine.reset_stream()

        self._listening = False
        self._current_app = None

        self._mode_label.setText("")
        self._status_text.setText("Listo para transcribir")
        self._indicator.setStyleSheet(f"background: {self.config.STATUS_OFF}; border-radius: 4px;")
        self._btn_app.setVisible(True)
        self._btn_file.setVisible(True)
        self._btn_stop.setVisible(False)
        self._tx.add("⏹  Detenido", False)

    def _clear(self):
        self._tx.clear()
        self._char_count.setText("0")

    def _copy(self):
        plain = self._tx.get_plain_text()
        QApplication.clipboard().setText(plain)
        # Feedback visual
        orig = self._indicator.styleSheet()
        self._indicator.setStyleSheet("background: #d4a574; border-radius: 4px;")
        QTimer.singleShot(300, lambda: self._indicator.setStyleSheet(orig))

    def _toggle_min(self):
        if hasattr(self, "_min_anim") and self._min_anim.state() == QPropertyAnimation.Running:
            return

        self._min_anim = QPropertyAnimation(self, b"height_prop")
        self._min_anim.setDuration(300)
        self._min_anim.setEasingCurve(QEasingCurve.InOutQuart)

        if self._minimized:
            self._status_bar.show()
            self._tx.show()
            self._min_anim.setStartValue(self.height())
            self._min_anim.setEndValue(self.config.WINDOW_HEIGHT)
            self._btn_min.setText("—")
        else:
            self._min_anim.setStartValue(self.height())
            self._min_anim.setEndValue(52 + 24)
            self._btn_min.setText("+")
            self._min_anim.finished.connect(lambda: (self._status_bar.hide(), self._tx.hide()))
        self._minimized = not self._minimized
        self._min_anim.start()

    def _do_pulse(self):
        if not self._listening:
            return
        self._pulse = not self._pulse
        c = self.config.STATUS_ON if self._pulse else "#4a7a4a"
        self._indicator.setStyleSheet(f"background: {c}; border-radius: 4px;")

    def add_text(self, text: str, is_partial: bool = False):
        self._sig.text_ready.emit(text, is_partial)

    # ── Drag ────────────────────────────────────────────────────────
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_pos = e.globalPos() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if e.buttons() == Qt.LeftButton and self._drag_pos:
            self.move(e.globalPos() - self._drag_pos)

    def mouseReleaseEvent(self, e):
        self._drag_pos = None

    def closeEvent(self, e):
        self._audio.stop()
        self._engine.stop()
        super().closeEvent(e)
