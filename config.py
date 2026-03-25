"""Configuración global de MeetScribe — Zen Studio Edition."""
import os

# Cargar variables de entorno desde .env si existe
_env_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
if os.path.exists(_env_file):
    with open(_env_file) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())

class Config:
    # ── Modelo ─────────────────────────────────────────────────────────
    WHISPER_MODEL  = "large-v3-turbo"
    BACKEND        = "openvino"
    COMPUTE_TYPE   = "int8"
    LANGUAGE       = None
    OPENVINO_MAX_NEW_TOKENS = 128
    OPENVINO_NUM_BEAMS      = 1

    # ── Audio ───────────────────────────────────────────────────────────
    SAMPLE_RATE          = 16_000
    WINDOW_SECONDS       = 4.0
    HOP_SECONDS          = 0.6
    MIN_WINDOW_SECONDS   = 1.2
    IDLE_COMMIT_SECONDS  = 1.6
    SILENCE_THRESH       = 0.008
    PARTIAL_KEEP_TAIL_WORDS = 2
    PARTIAL_MAX_WORDS       = 20
    COMMIT_LINE_WORDS       = 24
    COMMIT_CLAUSE_WORDS     = 12
    COMMITTED_CONTEXT_WORDS = 32

    # ── UI — Zen Studio Theme ──────────────────────────────────────────
    WINDOW_WIDTH   = 520
    WINDOW_HEIGHT  = 640
    WINDOW_OPACITY = 0.97
    FONT_SIZE      = 13
    MAX_LINES      = 500
    ALWAYS_ON_TOP  = True
    WINDOW_X       = 100
    WINDOW_Y       = 80

    # Colores — Warm Dark + Amber Accent
    BG_COLOR       = "#1a1a1a"   # Negro cálido
    BG_SECONDARY   = "#222222"   # Gris oscuro suave
    BG_TERTIARY    = "#2a2a2a"   # Elevación sutil
    TEXT_COLOR      = "#e8e4df"   # Blanco cálido
    TEXT_SECONDARY = "#8a8580"   # Gris cálido
    TEXT_MUTED     = "#5a5550"   # Gris apagado
    ACCENT_COLOR   = "#d4a574"   # Amber dorado
    ACCENT_DIM     = "#d4a57433" # Amber transparente
    STATUS_ON      = "#7cb87c"   # Verde suave
    STATUS_OFF     = "#c47070"   # Rojo suave
    BORDER_COLOR   = "#333333"   # Borde sutil
    HEADER_BG      = "#1e1e1e"   # Header ligeramente más claro

    # Fuentes
    FONT_FAMILY    = "'SF Pro Display', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif"
    FONT_MONO      = "'JetBrains Mono', 'SF Mono', 'Fira Code', monospace"

    # ── Diarización ───────────────────────────────────────────────────
    # Configurar con variable de entorno: export HF_TOKEN="hf_tu_token"
    HF_TOKEN = os.environ.get("HF_TOKEN", "")

    BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
    MODELS_DIR = os.path.join(BASE_DIR, "models")
    LOGS_DIR   = os.path.join(BASE_DIR, "logs")

    def __init__(self):
        os.makedirs(self.MODELS_DIR, exist_ok=True)
        os.makedirs(self.LOGS_DIR,   exist_ok=True)
