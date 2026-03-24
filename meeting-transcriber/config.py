"""Configuración global de MeetScribe."""
import os

class Config:
    # ── Modelo ─────────────────────────────────────────────────────────
    # "tiny" / "base" / "small" / "large-v3-turbo"
    WHISPER_MODEL = "large-v3-turbo"
    BACKEND = "faster-whisper"
    COMPUTE_TYPE  = "int8"       # int8 = más rápido en CPU
    LANGUAGE      = None         # None = auto-detect, "es", "en" …
    OPENVINO_MAX_NEW_TOKENS = 128
    OPENVINO_NUM_BEAMS      = 1   # beam search > 1 falla en WhisperPipeline sobre GPU

    # ── Audio ───────────────────────────────────────────────────────────
    SAMPLE_RATE          = 16_000
    WINDOW_SECONDS       = 4.0    # contexto para cada inferencia
    HOP_SECONDS          = 0.6    # cadencia de actualización del texto
    MIN_WINDOW_SECONDS   = 1.2    # espera mínima antes de la primera parcial
    IDLE_COMMIT_SECONDS  = 1.6    # confirma el texto tras una pausa real
    SILENCE_THRESH       = 0.008  # RMS mínimo para enviar hop
    PARTIAL_KEEP_TAIL_WORDS = 2   # palabras aún inestables que no se confirman
    PARTIAL_MAX_WORDS       = 20  # recorta el parcial visible al tramo reciente
    COMMIT_LINE_WORDS       = 24  # solo fallback si no aparece fin de oración
    COMMIT_CLAUSE_WORDS     = 12  # permite cortar por coma/pausa si la frase ya creció
    COMMITTED_CONTEXT_WORDS = 32  # contexto usado para quitar solapes ya confirmados

    # ── UI ──────────────────────────────────────────────────────────────
    WINDOW_WIDTH   = 720
    WINDOW_HEIGHT  = 280
    WINDOW_OPACITY = 0.95
    FONT_SIZE      = 13
    MAX_LINES      = 10
    ALWAYS_ON_TOP  = True
    WINDOW_X       = 60
    WINDOW_Y       = 60

    # Colores (Modernos/Glass)
    BG_COLOR       = "#121212"
    TEXT_COLOR     = "#e0e0e0"
    PARTIAL_COLOR  = "#9e9e9e"
    ACCENT_COLOR   = "#64b5f6"  # Un azul un poco más suave y moderno
    STATUS_ON      = "#4caf50"
    STATUS_OFF     = "#f44336"
    BORDER_COLOR   = "#2c2c2c"
    HEADER_BG      = "#1e1e1e"
    SECONDARY_BG   = "#181818"

    # ── Rutas ───────────────────────────────────────────────────────────
    BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
    MODELS_DIR = os.path.join(BASE_DIR, "models")
    LOGS_DIR   = os.path.join(BASE_DIR, "logs")

    def __init__(self):
        os.makedirs(self.MODELS_DIR, exist_ok=True)
        os.makedirs(self.LOGS_DIR,   exist_ok=True)
