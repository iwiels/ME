#!/bin/bash
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$DIR/venv/bin/activate"
export LIBVA_DRIVER_NAME=iHD
export MESA_VK_WSI_PRESENT_MODE=mailbox
cd "$DIR"
python3 main.py "$@"
