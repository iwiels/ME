# MeetScribe

Transcriptor inteligente de reuniones y videos con diarización de hablantes. Captura audio de cualquier aplicación o procesa archivos de video/audio con timestamps precisos.

![Platform](https://img.shields.io/badge/platform-Linux%20%7C%20Windows-blue)
![GPU](https://img.shields.io/badge/GPU-Intel%20Arc%20%7C%20NVIDIA%20%7C%20AMD-green)
![License](https://img.shields.io/badge/license-MIT-blue)

## Características

- **Transcripción en tiempo real** — Captura audio de Chrome, Teams, Zoom, Discord, etc.
- **Procesamiento de archivos** — Transcribe videos y audios con timestamps precisos
- **Diarización de hablantes** — Identifica automáticamente quién habla
- **GPU Intel Arc** — Aceleración por hardware con OpenVINO
- **Detección automática** — Detecta tu GPU y configura las dependencias correctas
- **Multiplataforma** — Funciona en Linux y Windows

## Hardware soportado

| GPU | Backend | Estado |
|---|---|---|
| Intel Arc (A750/A770/B580) | OpenVINO + PyTorch XPU | ✅ |
| NVIDIA (CUDA) | PyTorch CUDA | ✅ |
| AMD (ROCm) | PyTorch ROCm | ✅ |
| CPU | PyTorch CPU | ✅ |

## Instalación

### Linux

```bash
git clone https://github.com/tu-usuario/meetscribe.git
cd meetscribe
python3 -m venv venv
source venv/bin/activate
python setup.py
./run.sh
```

### Windows

```powershell
git clone https://github.com/tu-usuario/meetscribe.git
cd meetscribe
python -m venv venv
venv\Scripts\activate
python setup.py
run.bat
```

### Manual

```bash
# PyTorch según tu GPU
# Intel Arc:
pip install torch torchaudio --index-url https://download.pytorch.org/whl/xpu
# NVIDIA:
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu124
# CPU:
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu

# Dependencias
pip install openvino openvino-genai PyQt5 faster-whisper pyannote.audio librosa soundfile numpy psutil pulsectl
```

## Uso

### Transcripción en tiempo real

1. Ejecuta `./run.sh` (Linux) o `run.bat` (Windows)
2. Haz clic en **◎ Aplicación** o presiona `Ctrl+P`
3. Selecciona la aplicación de la que quieres capturar audio
4. Elige el idioma (o déjalo en Auto)
5. La transcripción aparece en tiempo real

### Procesamiento de archivos

1. Haz clic en **◇ Archivo**
2. Selecciona un video o audio (mp4, mkv, avi, mp3, wav, m4a)
3. Se ejecuta diarización + transcripción con timestamps

### Atajos de teclado

| Atajo | Acción |
|---|---|
| `Ctrl+P` | Elegir aplicación |
| `Ctrl+S` | Guardar transcripción |
| `Ctrl+Q` | Salir |
| `Ctrl+M` | Minimizar |
| `Ctrl+L` | Limpiar |
| `Ctrl+Shift+C` | Copiar todo |

## Configuración

Edita `config.py`:

```python
WHISPER_MODEL = "large-v3-turbo"  # tiny, base, small, large-v3-turbo
LANGUAGE = None                   # None = auto, "es", "en", "fr", etc.
HF_TOKEN = "hf_tu_token"         # Para diarización
```

### Token de Hugging Face (diarización)

1. Crea cuenta en [huggingface.co](https://huggingface.co)
2. Ve a [Settings → Access Tokens](https://huggingface.co/settings/tokens)
3. Crea un token de lectura
4. Acepta los términos de [pyannote/speaker-diarization-3.1](https://huggingface.co/pyannote/speaker-diarization-3.1)
5. Pega el token en `config.py`

## Arquitectura

```
┌──────────────────────────────────────────────────┐
│                  MeetScribe                      │
├──────────────────────────────────────────────────┤
│  ┌────────────┐  ┌────────────┐  ┌────────────┐ │
│  │  Overlay   │  │Transcriber │  │   Audio    │ │
│  │  (PyQt5)   │  │  Engine    │  │  Capture   │ │
│  └─────┬──────┘  └─────┬──────┘  └─────┬──────┘ │
│        └───────────────┴───────────────┘         │
│                        │                         │
│        ┌───────────────┴───────────────┐         │
│        │         Backends              │         │
│        ├───────────────────────────────┤         │
│        │ OpenVINO (GPU) │ faster-whisper│         │
│        │ Tiempo real    │ Archivos      │         │
│        ├────────────────┴──────────────┤         │
│        │    pyannote (Diarización)     │         │
│        └───────────────────────────────┘         │
└──────────────────────────────────────────────────┘
```

### Archivos

| Archivo | Descripción |
|---|---|
| `main.py` | Punto de entrada |
| `config.py` | Configuración global |
| `overlay.py` | Ventana principal (PyQt5) |
| `transcriber.py` | Motor de transcripción |
| `audio_capture.py` | Captura de audio por app |
| `app_picker.py` | Detección de apps con audio |
| `picker_dialog.py` | Diálogo de selección |
| `diarize_helper.py` | Diarización en subprocess |
| `setup.py` | Instalador automático |

## Solución de problemas

### Error LLVM con Intel Arc

Se soluciona automáticamente con el ICD legacy de OpenCL:

```bash
export OCL_ICD_VENDORS="/etc/OpenCL/vendors/intel_legacy1.icd"
```

### No detecta GPU

```bash
lspci | grep -i 'vga\|3d\|display'
sudo apt install intel-opencl-icd intel-level-zero-gpu level-zero
```

### Error de audio (Linux)

```bash
sudo apt install pulseaudio
pulseaudio --check
```

## Dependencias

- Python 3.10+
- ffmpeg (extracción de audio de video)
- PulseAudio o PipeWire (Linux)
- Drivers de GPU según tu hardware

## Licencia

MIT

## Créditos

- [OpenVINO](https://github.com/openvinotoolkit/openvino) — Inferencia en GPU Intel
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper) — Transcripción eficiente
- [pyannote](https://github.com/pyannote/pyannote.audio) — Diarización de hablantes
- [Whisper](https://github.com/openai/whisper) — Modelo de transcripción
