#!/bin/bash
# MeetScribe — Instalación
set -e

GREEN='\033[0;32m'; CYAN='\033[0;36m'; YELLOW='\033[1;33m'; BOLD='\033[1m'; NC='\033[0m'
log()  { echo -e "${GREEN}[✓]${NC} $1"; }
info() { echo -e "${CYAN}[→]${NC} $1"; }
warn() { echo -e "${YELLOW}[!]${NC} $1"; }

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo -e "${BOLD}${CYAN}"
echo "╔═══════════════════════════════════════╗"
echo "║   MeetScribe — Instalación            ║"
echo "╚═══════════════════════════════════════╝"
echo -e "${NC}"

# ── Sistema ────────────────────────────────────────────────────────
info "Instalando dependencias del sistema..."
sudo apt update -qq
sudo apt install -y \
    python3 python3-pip python3-venv \
    python3-pyqt5 \
    portaudio19-dev \
    libsndfile1 \
    libpulse0 \
    libpulse-dev \
    pulseaudio-utils \
    pipewire-media-session \
    pipewire-audio \
    ffmpeg \
    git 2>/dev/null || true
log "Sistema OK"

# ── Verificar PipeWire/PulseAudio ──────────────────────────────────
if pactl info &>/dev/null; then
    SERVER=$(pactl info | grep "Server Name" | head -1)
    log "Audio server: $SERVER"
else
    warn "pactl no responde. Asegúrate de que PulseAudio o PipeWire esté corriendo."
fi

# ── Entorno virtual ────────────────────────────────────────────────
VENV="$DIR/venv"
if [ ! -d "$VENV" ]; then
    info "Creando entorno virtual…"
    python3 -m venv "$VENV"
fi
source "$VENV/bin/activate"
pip install --upgrade pip -q

# ── Dependencias Python ────────────────────────────────────────────
info "Instalando dependencias Python…"
pip install -r "$DIR/requirements.txt" -q
# PyQt5 también desde apt por si el binario del sistema lo necesita
python3 -c "import PyQt5" 2>/dev/null || pip install PyQt5 -q
log "Python OK"

# ── OpenVINO opcional ──────────────────────────────────────────────
echo ""
read -rp "¿Instalar OpenVINO para Intel Arc GPU? (recomendado) [S/n]: " OV
OV="${OV:-S}"
if [[ "$OV" =~ ^[Ss]$ ]]; then
    info "Instalando OpenVINO…"
    pip install openvino openvino-genai optimum-intel transformers -q
    log "OpenVINO instalado"

    info "Exportando modelo Whisper large-v3-turbo → OpenVINO (~1.5GB, primera vez)…"
    mkdir -p "$DIR/models"
    optimum-cli export openvino \
        --model openai/whisper-large-v3-turbo \
        --task automatic-speech-recognition-with-past \
        "$DIR/models/whisper-ov" && \
        { log "Modelo OpenVINO listo"
          sed -i 's/BACKEND = "faster-whisper"/BACKEND = "openvino"/' "$DIR/config.py"; } || \
        warn "Export OpenVINO falló. Se usará faster-whisper en CPU."
fi

# ── Diarización opcional ───────────────────────────────────────────
echo ""
read -rp "¿Instalar dependencias para Diarización de Hablantes? (torch + pyannote) [s/N]: " DIAR
DIAR="${DIAR:-N}"
if [[ "$DIAR" =~ ^[Ss]$ ]]; then
    info "Instalando dependencias de Diarización (~2GB)..."
    pip install torch pyannote.audio -q
    log "Diarización instalada"
    warn "Recuerda añadir tu HF_TOKEN en config.py para usar esta función."
fi

deactivate

# ── run.sh ─────────────────────────────────────────────────────────
cat > "$DIR/run.sh" << 'RUN'
#!/bin/bash
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$DIR/venv/bin/activate"
export LIBVA_DRIVER_NAME=iHD
export MESA_VK_WSI_PRESENT_MODE=mailbox
cd "$DIR"
python3 main.py "$@"
RUN
chmod +x "$DIR/run.sh"

echo ""
echo -e "${BOLD}${GREEN}╔═══════════════════════════════════════╗${NC}"
echo -e "${BOLD}${GREEN}║   ✓ Listo                             ║${NC}"
echo -e "${BOLD}${GREEN}╚═══════════════════════════════════════╝${NC}"
echo ""
echo "  ./run.sh"
echo ""
echo -e "  ${YELLOW}Primera vez: descargará el modelo Whisper (~1.5GB)${NC}"
echo ""
