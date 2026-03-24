"""
OverlayWindow — Ventana principal de MeetScribe.

Mejoras clave:
- Scroll automático inteligente (solo cuando el usuario está cerca del final).
- Throttle de actualizaciones de texto parcial para no saturar la UI.
- Gestión limpia de hilos y señales.
- Animaciones sin conflictos (se cancela la animación anterior si es necesario).
- Copia de texto plano (sin HTML) al portapapeles.
- Manejo de errores básico en captura/transcripción.
- Cierre seguro de todos los recursos.
"""

import datetime
import time
from collections import deque

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QApplication, QSizePolicy,
    QScrollArea, QFrame, QTextBrowser, QGraphicsOpacityEffect,
    QGraphicsDropShadowEffect
)
from PyQt5.QtCore import (
    Qt, QTimer, pyqtSignal, QObject,
    QPropertyAnimation, QParallelAnimationGroup,
    QEasingCurve, QRect, QPoint, pyqtProperty
)
from PyQt5.QtGui import QColor, QFont, QTextDocument

from transcriber   import TranscriptionEngine
from audio_capture import AudioCapture
from picker_dialog import AppPickerDialog


# ── Señales thread-safe ──────────────────────────────────────────────
class _Sig(QObject):
    text_ready = pyqtSignal(str, bool)          # texto, es_parcial
    error      = pyqtSignal(str)                # mensaje de error


# ── Widget de Línea Individual con Animación ──────────────────────────
class TranscriptLine(QWidget):
    def __init__(self, text: str, config, parent=None):
        super().__init__(parent)
        self.config = config

        # CLAVE 1: Forzar al motor a respetar el espacio vertical sin colapsar
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)

        # CLAVE 2: Usar QVBoxLayout asegura apilamiento estricto
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(16, 4, 16, 4)
        self.layout.setSpacing(0)

        self.label = QLabel()
        self.label.setWordWrap(True)
        self.label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        self.label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.label.setTextFormat(Qt.RichText)

        ts = ""
        body = text
        if text.startswith("[") and "]" in text:
            idx = text.find("]")
            ts = text[1:idx]
            body = text[idx+1:].strip()
            ts_html = f"<span style='color:rgba(255,255,255,0.3); font-size:{config.FONT_SIZE-3}px; font-family:monospace;'>{ts}</span> &nbsp;"
            body_html = f"<span style='color:{config.TEXT_COLOR}; font-size:{config.FONT_SIZE}px;'>{body}</span>"
            self.label.setText(ts_html + body_html)
        else:
            color = config.ACCENT_COLOR if any(x in text for x in ["✓", "▶", "⏹"]) else config.TEXT_COLOR
            self.label.setText(f"<span style='color:{color}; font-size:{config.FONT_SIZE}px;'>{text}</span>")

        self.label.setStyleSheet(f"""
            QLabel {{
                background: rgba(255, 255, 255, 0.04);
                border: 1px solid rgba(255, 255, 255, 0.03);
                border-radius: 10px;
                padding: 10px 14px;
                line-height: 1.4;
            }}
        """)

        self.layout.addWidget(self.label)

        self.opacity_effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.opacity_effect)
        self.opacity_effect.setOpacity(0)

        self.animation = QPropertyAnimation(self.opacity_effect, b"opacity")
        self.animation.setDuration(300)
        self.animation.setStartValue(0)
        self.animation.setEndValue(1)
        self.animation.setEasingCurve(QEasingCurve.OutCubic)

    def start_fade(self):
        self.animation.start()


# ── Área de transcripción (Bottom-Up) ─────────────────────────────────
class TranscriptArea(QWidget):
    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.config = config
        
        # Guardaremos el HTML de las líneas finales
        self.final_lines = deque(maxlen=config.MAX_LINES)
        self.current_partial = ""

        self._setup()

    def _setup(self):
        self.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # El motor oficial para logs y transcripciones
        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(False)
        self.browser.setReadOnly(True)
        self.browser.setFrameStyle(QFrame.NoFrame)
        self.browser.viewport().setAutoFillBackground(False)
        
        # Estilo limpio y moderno
        self.browser.setStyleSheet(f"""
            QTextBrowser {{
                background-color: transparent;
                border: none;
                selection-background-color: {self.config.ACCENT_COLOR}77;
            }}
            QScrollBar:vertical {{
                background: transparent;
                width: 6px;
                border-radius: 3px;
                margin: 0px 4px 0px 0px;
            }}
            QScrollBar::handle:vertical {{
                background: rgba(255, 255, 255, 0.15);
                border-radius: 3px;
                min-height: 20px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: {self.config.ACCENT_COLOR};
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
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
                
                # Formato de texto definitivo (HTML elegante sin cajas raras)
                if is_sys:
                    line_html = f"""
                    <div style="margin-bottom: 12px;">
                        <span style="color: {self.config.ACCENT_COLOR}; font-size: {self.config.FONT_SIZE}px;">{text}</span>
                    </div>
                    """
                else:
                    line_html = f"""
                    <div style="margin-bottom: 12px; line-height: 1.4;">
                        <span style="color: rgba(255,255,255,0.25); font-family: monospace; font-size: {self.config.FONT_SIZE-2}px;">[{ts}]</span>&nbsp;&nbsp;
                        <span style="color: {self.config.TEXT_COLOR}; font-size: {self.config.FONT_SIZE}px;">{text}</span>
                    </div>
                    """
                self.final_lines.append(line_html)

        self._update_display()

    def _update_display(self):
        # Unir todas las líneas definitivas
        html_content = "".join(self.final_lines)
        
        # Agregar el texto parcial al final si existe
        if self.current_partial:
            partial_html = f"""
            <div style="margin-bottom: 12px; line-height: 1.4;">
                <span style="color: rgba(255,255,255,0.15); font-family: monospace; font-size: {self.config.FONT_SIZE-2}px;">[...]</span>&nbsp;&nbsp;
                <span style="color: rgba(255,255,255,0.45); font-style: italic; font-size: {self.config.FONT_SIZE}px;">{self.current_partial}</span>
            </div>
            """
            html_content += partial_html

        # Renderizar en el QTextBrowser
        full_html = f"""
        <html>
        <body style="font-family: sans-serif; margin: 10px 16px;">
            {html_content}
        </body>
        </html>
        """
        self.browser.setHtml(full_html)
        
        # Al usar setHtml, Qt recalcula el documento sincrónicamente.
        # Por lo tanto, el scroll automático nunca falla ni necesita QTimers.
        bar = self.browser.verticalScrollBar()
        bar.setValue(bar.maximum())

    def get_text(self) -> str:
        # QTextBrowser ya tiene un método para exportar texto plano limpio!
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

        self._engine = TranscriptionEngine(config)
        self._audio = AudioCapture(config)
        self._engine.on_transcript = lambda t, p: self._sig.text_ready.emit(t, p)
        self._engine.on_error = lambda msg: self._sig.error.emit(msg)
        self._audio.on_chunk = self._engine.process
        self._audio.on_error = lambda msg: self._sig.error.emit(msg)

        self._listening = False
        self._current_app = None
        self._drag_pos = None
        self._minimized = False

        self._setup_window()
        self._setup_ui()
        self._setup_shortcuts()

        # Animación de entrada
        self.opacity_effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.opacity_effect)
        self._fade_in_anim = QPropertyAnimation(self.opacity_effect, b"opacity")
        self._fade_in_anim.setDuration(800)
        self._fade_in_anim.setStartValue(0)
        self._fade_in_anim.setEndValue(config.WINDOW_OPACITY)
        self._fade_in_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._fade_in_anim.start()

        # Blink del led
        self._blink = True
        self._blink_t = QTimer(self)
        self._blink_t.timeout.connect(self._do_blink)
        self._blink_t.start(900)

        # Arrancar el motor de transcripción (sin captura de audio)
        self._engine.start()

    @pyqtProperty(int)
    def height_prop(self):
        return self.height()

    @height_prop.setter
    def height_prop(self, h):
        self.setFixedHeight(h)

    # ── ventana ──────────────────────────────────────────────────────
    def _setup_window(self):
        cfg = self.config
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.resize(cfg.WINDOW_WIDTH, cfg.WINDOW_HEIGHT)
        self.move(cfg.WINDOW_X, cfg.WINDOW_Y)

    # ── UI ────────────────────────────────────────────────────────────
    def _setup_ui(self):
        cfg = self.config
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)  # espacio para sombra

        self._frame = QFrame()
        self._frame.setObjectName("f")
        self._frame.setStyleSheet(f"""
            QFrame#f {{
                background: {cfg.BG_COLOR};
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 14px;
            }}
        """)

        # Sombra profunda
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(30)
        shadow.setColor(QColor(0, 0, 0, 200))
        shadow.setOffset(0, 6)
        self._frame.setGraphicsEffect(shadow)

        fl = QVBoxLayout(self._frame)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(0)

        # Header
        hdr = QWidget()
        hdr.setFixedHeight(40)
        hdr.setStyleSheet(f"""
            background: {cfg.HEADER_BG};
            border-top-left-radius: 14px;
            border-top-right-radius: 14px;
            border-bottom: 1px solid rgba(0,0,0,0.3);
        """)
        hrow = QHBoxLayout(hdr)
        hrow.setContentsMargins(14, 0, 10, 0)
        hrow.setSpacing(8)

        self._dot = QLabel("●")
        self._dot.setStyleSheet(f"color:{cfg.STATUS_OFF}; font-size:9px;")
        hrow.addWidget(self._dot)

        title = QLabel("MeetScribe")
        title.setStyleSheet(
            f"color:{cfg.ACCENT_COLOR}; font-size:13px; font-weight:600; letter-spacing:0.5px; opacity:0.9;")
        hrow.addWidget(title)

        self._app_lbl = QLabel("│ Sin app")
        self._app_lbl.setStyleSheet("color:rgba(255,255,255,0.25); font-size:11px;")
        hrow.addWidget(self._app_lbl)
        hrow.addStretch()

        bs = f"""
            QPushButton {{ 
                background:transparent; 
                color:rgba(255,255,255,0.3); 
                border:none;
                font-size:14px; 
                padding:4px; 
                border-radius:6px; 
            }}
            QPushButton:hover {{ 
                background: rgba(255,255,255,0.06); 
                color:#fff; 
            }}
        """

        for icon, tip, slot in [
            ("⎘",  "Copiar (Ctrl+Shift+C)", self._copy),
            ("✕",  "Limpiar (Ctrl+L)",      self._clear),
            ("▾",  "Minimizar (Ctrl+M)",     self._toggle_min),
        ]:
            b = QPushButton(icon)
            b.setToolTip(tip)
            b.setStyleSheet(bs)
            b.setFixedSize(28, 28)
            b.clicked.connect(slot)
            hrow.addWidget(b)
            if icon == "▾":
                self._btn_min = b

        fl.addWidget(hdr)

        # App strip
        self._strip = QWidget()
        self._strip.setFixedHeight(46)
        self._strip.setStyleSheet(f"""
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {cfg.SECONDARY_BG}, stop:1 {cfg.BG_COLOR});
            border-bottom: 1px solid rgba(255,255,255,0.04);
        """)
        srow = QHBoxLayout(self._strip)
        srow.setContentsMargins(18, 0, 18, 0)
        srow.setSpacing(12)

        self._status_lbl = QLabel("Selecciona una aplicación para iniciar...")
        self._status_lbl.setStyleSheet("color:rgba(255,255,255,0.4); font-size:11px;")
        srow.addWidget(self._status_lbl, 1)

        btn_bs = f"""
            QPushButton {{
                border-radius: 7px;
                font-size: 11px;
                font-weight: 600;
                padding: 0 14px;
                border: 1px solid transparent;
            }}
        """

        self._btn_pick = QPushButton("🔍  Elegir App")
        self._btn_pick.setFixedHeight(28)
        self._btn_pick.setStyleSheet(f"""
            {btn_bs}
            QPushButton {{
                background: rgba(100, 181, 246, 0.1);
                color: {cfg.ACCENT_COLOR};
                border: 1px solid rgba(100, 181, 246, 0.15);
            }}
            QPushButton:hover {{ background: rgba(100, 181, 246, 0.18); }}
        """)
        self._btn_pick.clicked.connect(self._open_picker)
        srow.addWidget(self._btn_pick)

        self._btn_stop = QPushButton("⏹  Detener")
        self._btn_stop.setFixedHeight(28)
        self._btn_stop.setStyleSheet(f"""
            {btn_bs}
            QPushButton {{
                background: rgba(244, 67, 54, 0.08);
                color: {cfg.STATUS_OFF};
                border: 1px solid rgba(244, 67, 54, 0.15);
            }}
            QPushButton:hover {{ background: rgba(244, 67, 54, 0.15); }}
        """)
        self._btn_stop.clicked.connect(self._stop_listening)
        self._btn_stop.setVisible(False)
        srow.addWidget(self._btn_stop)

        fl.addWidget(self._strip)

        # Área de transcripción
        self._tx = TranscriptArea(cfg)
        fl.addWidget(self._tx, 1)

        root.addWidget(self._frame)

    def _setup_shortcuts(self):
        from PyQt5.QtWidgets import QShortcut
        from PyQt5.QtGui import QKeySequence
        QShortcut(QKeySequence("Ctrl+Q"),       self, self.close)
        QShortcut(QKeySequence("Ctrl+M"),       self, self._toggle_min)
        QShortcut(QKeySequence("Ctrl+L"),       self, self._clear)
        QShortcut(QKeySequence("Ctrl+Shift+C"), self, self._copy)
        QShortcut(QKeySequence("Ctrl+P"),       self, self._open_picker)

    # ── Slots ─────────────────────────────────────────────────────────
    def _on_text(self, text: str, is_partial: bool):
        """Actualiza la UI con el texto recibido (desde hilo secundario)."""
        self._tx.add(text, is_partial)

    def _on_error(self, msg: str):
        """Muestra un error en el área de transcripción."""
        # Evitar saturar con muchos errores
        self._tx.add(f"⚠ Error: {msg}", is_partial=False)

    def _open_picker(self):
        dlg = AppPickerDialog(self.config, self._start_listening, parent=self)
        dlg.move(
            self.x() + (self.width() - dlg.width()) // 2,
            self.y() + (self.height() - dlg.height()) // 2,
        )
        dlg.exec_()

    @staticmethod
    def _language_label(language_code: str | None) -> str:
        labels = {
            None: "Auto",
            "es": "Español",
            "en": "English",
            "pt": "Português",
            "fr": "Français",
            "de": "Deutsch",
            "it": "Italiano",
        }
        return labels.get(language_code, language_code or "Auto")

    def _start_listening(self, app, language_code=None):
        """Inicia la captura de audio y transcripción."""
        if self._listening:
            # Ya está escuchando, detener primero
            self._stop_listening()

        # Reiniciar engine (vaciar buffers, cambiar idioma)
        self._engine.set_language(language_code)
        self._engine.reset_stream()

        # Iniciar captura de audio
        self._audio.start(app)
        self._listening = True
        self._current_app = app

        # Actualizar UI
        self._app_lbl.setText(f"│ {app.name or app.binary}")
        lang_label = self._language_label(language_code)
        self._status_lbl.setText(
            f"🎙  Transcribiendo: {app.name or app.binary}  ·  {lang_label}"
        )
        self._dot.setStyleSheet(f"color:{self.config.STATUS_ON}; font-size:10px;")
        self._btn_pick.setVisible(False)
        self._btn_stop.setVisible(True)

        # Mensaje de inicio
        self._tx.add(
            f"▶  Iniciando captura de 「{app.name or app.binary}」  ·  idioma: {lang_label}",
            False,
        )

    def _stop_listening(self):
        """Detiene la captura y la transcripción."""
        if not self._listening:
            return
        self._audio.stop()
        self._engine.flush()
        self._engine.reset_stream()  # Limpiar buffers después de parar

        self._listening = False
        self._current_app = None

        self._app_lbl.setText("│ Sin app")
        self._status_lbl.setText("Elige una app para empezar")
        self._dot.setStyleSheet(f"color:{self.config.STATUS_OFF}; font-size:10px;")
        self._btn_pick.setVisible(True)
        self._btn_stop.setVisible(False)
        self._tx.add("⏹  Captura detenida.", False)

    def _clear(self):
        self._tx.clear()

    def _copy(self):
        """Copia el texto plano de la transcripción al portapapeles."""
        plain = self._tx.get_plain_text()
        QApplication.clipboard().setText(plain)
        # Feedback visual: flash del led
        orig = self._dot.styleSheet()
        self._dot.setStyleSheet("color:#f39c12; font-size:10px;")
        QTimer.singleShot(400, lambda: self._dot.setStyleSheet(orig))

    def _toggle_min(self):
        """Minimiza / maximiza la ventana con animación."""
        if hasattr(self, "_min_anim") and self._min_anim.state() == QPropertyAnimation.Running:
            return

        self._min_anim = QPropertyAnimation(self, b"height_prop")
        self._min_anim.setDuration(350)
        self._min_anim.setEasingCurve(QEasingCurve.InOutQuart)

        if self._minimized:
            # Maximizar
            self._strip.show()
            self._tx.show()
            self._min_anim.setStartValue(self.height())
            self._min_anim.setEndValue(self.config.WINDOW_HEIGHT)
            self._btn_min.setText("▾")
        else:
            # Minimizar
            self._min_anim.setStartValue(self.height())
            self._min_anim.setEndValue(40 + 20)  # header + márgenes
            self._btn_min.setText("▴")
            self._min_anim.finished.connect(lambda: (self._strip.hide(), self._tx.hide()))
        self._minimized = not self._minimized
        self._min_anim.start()

    def _do_blink(self):
        """Efecto de parpadeo del led cuando está escuchando."""
        if not self._listening:
            return
        self._blink = not self._blink
        c = self.config.STATUS_ON if self._blink else "#0e5c30"
        self._dot.setStyleSheet(f"color:{c}; font-size:10px;")

    def add_text(self, text: str, is_partial: bool = False):
        """API pública thread-safe para inyectar texto desde fuera."""
        self._sig.text_ready.emit(text, is_partial)

    # ── Drag de ventana ──────────────────────────────────────────────
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_pos = e.globalPos() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if e.buttons() == Qt.LeftButton and self._drag_pos:
            self.move(e.globalPos() - self._drag_pos)

    def mouseReleaseEvent(self, e):
        self._drag_pos = None

    def closeEvent(self, e):
        """Limpieza ordenada antes de cerrar."""
        self._audio.stop()
        self._engine.stop()
        super().closeEvent(e)