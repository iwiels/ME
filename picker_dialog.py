"""
AppPickerDialog — Ventana para elegir qué aplicación transcribir.

Muestra todas las apps que están reproduciendo audio ahora mismo,
con su nombre, PID, y un botón de refresh.
"""

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QWidget, QFrame, QSizePolicy, QComboBox,
    QGraphicsOpacityEffect, QGraphicsDropShadowEffect
)
from PyQt5.QtCore  import Qt, QTimer, QSize, QPropertyAnimation, QEasingCurve, QPoint, pyqtProperty
from PyQt5.QtGui   import QIcon, QFont, QColor

from app_picker import AppInfo, get_running_audio_apps


# ── Íconos de aplicación conocidas (emoji fallback) ───────────────────
APP_ICONS = {
    "chrome":   "🌐", "chromium":   "🌐", "firefox":    "🦊",
    "teams":    "🟣", "zoom":       "🔵", "slack":      "💬",
    "discord":  "💬", "spotify":    "🎵", "vlc":        "🎬",
    "mpv":      "🎬", "totem":      "🎬", "skype":      "💙",
    "telegram": "✈️",  "whatsapp":   "📱", "meet":       "🟢",
}

def _icon_for(app: AppInfo) -> str:
    binary = (app.binary or app.name or "").lower()
    for key, emoji in APP_ICONS.items():
        if key in binary:
            return emoji
    return "🔊"


LANGUAGE_OPTIONS = [
    ("Auto-detectar", None),
    ("Español", "es"),
    ("English", "en"),
    ("Português", "pt"),
    ("Français", "fr"),
    ("Deutsch", "de"),
    ("Italiano", "it"),
]


class AppCard(QWidget):
    """Tarjeta visual para una app en la lista."""

    def __init__(self, app: AppInfo, parent=None):
        super().__init__(parent)
        self.app = app
        self._setup()

    def _setup(self):
        self.setFixedHeight(56)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setStyleSheet("background: transparent;")

        row = QHBoxLayout(self)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(12)

        # Emoji / ícono con fondo sutil
        icon_container = QWidget()
        icon_container.setFixedSize(36, 36)
        icon_container.setStyleSheet("background: rgba(255,255,255,0.05); border-radius: 18px;")
        ic_ly = QVBoxLayout(icon_container)
        ic_ly.setContentsMargins(0,0,0,0)
        
        emoji_lbl = QLabel(_icon_for(self.app))
        emoji_lbl.setAlignment(Qt.AlignCenter)
        emoji_lbl.setStyleSheet("font-size: 18px; background: transparent;")
        ic_ly.addWidget(emoji_lbl)
        row.addWidget(icon_container)

        # Info
        info_col = QVBoxLayout()
        info_col.setSpacing(2)

        name_lbl = QLabel(self.app.name or self.app.binary or f"App #{self.app.sink_input_index}")
        name_lbl.setStyleSheet("color: #efefef; font-size: 13px; font-weight: 600; background: transparent;")

        detail = []
        if self.app.binary:  detail.append(self.app.binary)
        if self.app.pid:     detail.append(f"PID {self.app.pid}")
        detail_lbl = QLabel("  ·  ".join(detail) or "—")
        detail_lbl.setStyleSheet("color: #777; font-size: 10px; background: transparent;")

        info_col.addWidget(name_lbl)
        info_col.addWidget(detail_lbl)
        row.addLayout(info_col, 1)

        # Badge índice
        idx_lbl = QLabel(f"#{self.app.sink_input_index}")
        idx_lbl.setStyleSheet("color: #555; font-size: 10px; font-weight: bold; background: transparent;")
        idx_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row.addWidget(idx_lbl)


class AppPickerDialog(QDialog):
    """
    Diálogo que lista apps con audio activo y permite elegir una.
    """

    def __init__(self, config, on_selected, parent=None):
        super().__init__(parent,
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.config      = config
        self.on_selected = on_selected
        self._apps       = []
        self._drag_pos   = None

        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(480, 440)
        self._setup_ui()
        self._refresh()

        # Animación de entrada
        self.setWindowOpacity(0)
        self._fade_anim = QPropertyAnimation(self, b"windowOpacity")
        self._fade_anim.setDuration(400)
        self._fade_anim.setStartValue(0)
        self._fade_anim.setEndValue(0.98)
        self._fade_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._fade_anim.start()

        # Actualizar lista cada 3 segundos mientras está abierto
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._refresh)
        self._timer.start(3000)

    @pyqtProperty(QPoint)
    def pos_prop(self): return self.pos()
    @pos_prop.setter
    def pos_prop(self, p): self.move(p)

    # ─────────────────────────────────────────────────────────────────
    def _setup_ui(self):
        cfg = self.config
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 12, 12, 12)

        # Contenedor con sombra
        frame = QFrame()
        frame.setObjectName("frame")
        frame.setStyleSheet(f"""
            QFrame#frame {{
                background: {cfg.BG_COLOR};
                border: 1px solid {cfg.BORDER_COLOR};
                border-radius: 16px;
            }}
        """)
        
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(25)
        shadow.setColor(QColor(0, 0, 0, 200))
        shadow.setOffset(0, 6)
        frame.setGraphicsEffect(shadow)

        fl = QVBoxLayout(frame)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(0)
        outer.addWidget(frame)

        # ── Header ────────────────────────────────────────────────────
        header = QWidget()
        header.setFixedHeight(50)
        header.setStyleSheet(f"""
            background: {cfg.HEADER_BG};
            border-top-left-radius: 16px;
            border-top-right-radius: 16px;
            border-bottom: 1px solid {cfg.BORDER_COLOR};
        """)
        hrow = QHBoxLayout(header)
        hrow.setContentsMargins(18, 0, 12, 0)

        title = QLabel("🎙  Seleccionar Aplicación")
        title.setStyleSheet(f"color: {cfg.ACCENT_COLOR}; font-size: 14px; font-weight: bold;")
        hrow.addWidget(title)
        hrow.addStretch()

        self._count_lbl = QLabel("")
        self._count_lbl.setStyleSheet("color: #666; font-size: 11px; margin-right: 8px;")
        hrow.addWidget(self._count_lbl)

        for icon, tip, slot in [
            ("↻", "Actualizar", self._refresh),
            ("✕", "Cerrar",      self.reject),
        ]:
            b = QPushButton(icon)
            b.setFixedSize(30, 30)
            b.setToolTip(tip)
            b.setStyleSheet(f"""
                QPushButton {{ background: transparent; color: #777; font-size: {16 if icon=='↻' else 13}px;
                              border: none; border-radius: 6px; }}
                QPushButton:hover {{ color: #ccc; background: rgba(255,255,255,0.08); }}
            """)
            b.clicked.connect(slot)
            hrow.addWidget(b)

        fl.addWidget(header)

        # ── Selector de Idioma ───────────────────────────────────────
        lang_row = QWidget()
        lang_row.setStyleSheet(f"background: {cfg.SECONDARY_BG}; border-bottom: 1px solid {cfg.BORDER_COLOR};")
        lang_ly = QHBoxLayout(lang_row)
        lang_ly.setContentsMargins(18, 10, 18, 10)
        lang_ly.setSpacing(12)

        lang_lbl = QLabel("Idioma:")
        lang_lbl.setStyleSheet("color: #888; font-size: 12px; font-weight: 500;")
        lang_ly.addWidget(lang_lbl)

        self._lang_combo = QComboBox()
        self._lang_combo.setFixedHeight(30)
        self._lang_combo.setStyleSheet(f"""
            QComboBox {{
                background: rgba(255,255,255,0.05);
                color: {cfg.TEXT_COLOR};
                border: 1px solid {cfg.BORDER_COLOR};
                border-radius: 6px;
                padding: 0 10px;
                font-size: 11px;
                min-width: 180px;
            }}
            QComboBox:hover {{ border-color: {cfg.ACCENT_COLOR}; }}
            QComboBox::drop-down {{ border: none; width: 24px; }}
            QComboBox QAbstractItemView {{
                background: #1a1a1a;
                color: {cfg.TEXT_COLOR};
                selection-background-color: {cfg.ACCENT_COLOR}33;
                border: 1px solid {cfg.BORDER_COLOR};
                outline: none;
            }}
        """)
        for label, code in LANGUAGE_OPTIONS:
            self._lang_combo.addItem(label, code)
        
        # Seleccionar actual
        current_language = self.config.LANGUAGE
        for idx, (_, code) in enumerate(LANGUAGE_OPTIONS):
            if code == current_language:
                self._lang_combo.setCurrentIndex(idx)
                break
        
        lang_ly.addWidget(self._lang_combo)
        lang_ly.addStretch()
        fl.addWidget(lang_row)

        # ── Lista ─────────────────────────────────────────────────────
        self._list = QListWidget()
        self._list.setStyleSheet(f"""
            QListWidget {{
                background: transparent;
                border: none;
                outline: none;
                padding: 10px;
            }}
            QListWidget::item {{
                background: rgba(255,255,255,0.02);
                border-radius: 8px;
                margin-bottom: 6px;
                border: 1px solid transparent;
            }}
            QListWidget::item:selected {{
                background: {cfg.ACCENT_COLOR}1a;
                border: 1px solid {cfg.ACCENT_COLOR}4d;
            }}
            QListWidget::item:hover {{
                background: rgba(255,255,255,0.05);
            }}
        """)
        self._list.setSpacing(4)
        self._list.itemDoubleClicked.connect(self._confirm)
        fl.addWidget(self._list, 1)

        # ── Footer ────────────────────────────────────────────────────
        footer = QWidget()
        footer.setFixedHeight(60)
        footer.setStyleSheet(f"""
            background: {cfg.HEADER_BG};
            border-top: 1px solid {cfg.BORDER_COLOR};
            border-bottom-left-radius: 16px;
            border-bottom-right-radius: 16px;
        """)
        frow = QHBoxLayout(footer)
        frow.setContentsMargins(18, 0, 18, 0)

        self._no_audio_lbl = QLabel("")
        self._no_audio_lbl.setStyleSheet("color: #ffa726; font-size: 11px;")
        frow.addWidget(self._no_audio_lbl, 1)

        btn_cancel = QPushButton("Cancelar")
        btn_cancel.setFixedSize(90, 34)
        btn_cancel.setStyleSheet(f"""
            QPushButton {{ 
                background: rgba(255,255,255,0.05); 
                color: #aaa; 
                border: 1px solid {cfg.BORDER_COLOR};
                border-radius: 8px; 
                font-size: 12px; 
                font-weight: 500;
            }}
            QPushButton:hover {{ color: #eee; background: rgba(255,255,255,0.1); border-color: #444; }}
        """)
        btn_cancel.clicked.connect(self.reject)
        frow.addWidget(btn_cancel)

        self._btn_ok = QPushButton("▶  Transcribir")
        self._btn_ok.setFixedSize(130, 34)
        self._btn_ok.setStyleSheet(f"""
            QPushButton {{ 
                background: {cfg.ACCENT_COLOR}; 
                color: #0d47a1;
                border: none; 
                border-radius: 8px; 
                font-size: 12px;
                font-weight: 800; 
            }}
            QPushButton:hover {{ background: #90caf9; }}
            QPushButton:disabled {{ background: #1a237e33; color: #1a237e66; }}
        """)
        self._btn_ok.clicked.connect(self._confirm)
        self._btn_ok.setEnabled(False)
        frow.addWidget(self._btn_ok)
        fl.addWidget(footer)

        self._list.itemSelectionChanged.connect(
            lambda: self._btn_ok.setEnabled(len(self._list.selectedItems()) > 0)
        )

    # ─────────────────────────────────────────────────────────────────
    def _refresh(self):
        self._apps = get_running_audio_apps()
        self._list.clear()

        if not self._apps:
            self._no_audio_lbl.setText("⚠  No hay apps con audio activo.")
            self._btn_ok.setEnabled(False)
            item = QListWidgetItem("  Sin apps de audio detectadas")
            item.setForeground(QColor("#555"))
            item.setFlags(Qt.NoItemFlags)
            self._list.addItem(item)
        else:
            self._no_audio_lbl.setText("")
            for app in self._apps:
                item = QListWidgetItem()
                item.setData(Qt.UserRole, app)
                item.setSizeHint(QSize(0, 56))
                self._list.addItem(item)
                card = AppCard(app)
                self._list.setItemWidget(item, card)

        self._count_lbl.setText(
            f"{len(self._apps)} app{'s' if len(self._apps) != 1 else ''}"
        )

    def _confirm(self, *_):
        selected = self._list.selectedItems()
        if not selected:
            return
        app = selected[0].data(Qt.UserRole)
        if app and self.on_selected:
            self._timer.stop()
            self.on_selected(app, self._lang_combo.currentData())
            self.accept()

    # ── Drag ──────────────────────────────────────────────────────────
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_pos = e.globalPos() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if e.buttons() == Qt.LeftButton and self._drag_pos:
            self.move(e.globalPos() - self._drag_pos)

    def mouseReleaseEvent(self, e):
        self._drag_pos = None
