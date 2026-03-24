# MeetScribe 🎙️
**Transcriptor de reuniones — elige qué app escuchar**

Seleccionas Google Meet, Teams, Zoom o cualquier app de audio desde una interfaz visual. Solo el audio de esa app se transcribe, en tiempo real, sobre un overlay transparente encima de tu pantalla.

---

## Instalación

```bash
chmod +x install.sh && ./install.sh
./run.sh
```

---

## Cómo funciona

```
[Elegir App] → AppPickerDialog (lista apps con audio activo)
      ↓
  App elegida → AudioCapture crea un null-sink virtual en PipeWire/PulseAudio
                y mueve el audio de ESA app al sink virtual
      ↓
  sounddevice graba el monitor del sink virtual (solo esa app)
      ↓
  faster-whisper transcribe en INT8 → texto en el overlay
      ↓
  Al detener: devuelve la app a su sink original, elimina el sink virtual
```

---

## Atajos

| Atajo | Acción |
|---|---|
| `Ctrl+P` | Abrir selector de apps |
| `Ctrl+L` | Limpiar texto |
| `Ctrl+Shift+C` | Copiar transcripción |
| `Ctrl+M` | Minimizar/restaurar |
| `Ctrl+Q` | Salir |

---

## Modelos disponibles

| Modelo | Velocidad | Precisión |
|---|---|---|
| `tiny` | ⚡⚡⚡⚡ | ★★ |
| `small` | ⚡⚡ | ★★★★ |
| `large-v3-turbo` | ⚡ | ★★★★★ |

Edita `WHISPER_MODEL` en `config.py`.
