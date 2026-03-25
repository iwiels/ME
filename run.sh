#!/bin/bash
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ── Video / GPU ──────────────────────────────────────────
export LIBVA_DRIVER_NAME=iHD
export MESA_VK_WSI_PRESENT_MODE=mailbox

# ── OpenVINO threading (evita conflicto si se usa CPU fallback) ──
export OV_THREAD=SEQUENTIAL

cd "$DIR"
"$DIR/venv/bin/python3" main.py "$@"
