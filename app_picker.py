"""
AppPicker — Detecta aplicaciones que están produciendo audio en este momento
usando pulsectl (PulseAudio / PipeWire).

Devuelve:  AppInfo(name, pid, sink_input_index, binary, icon_name)
"""

import subprocess
from dataclasses import dataclass, field
from typing import Optional, List


@dataclass
class AppInfo:
    name:             str
    sink_input_index: int
    pid:              int   = 0
    binary:           str   = ""
    icon_name:        str   = ""
    extra:            dict  = field(default_factory=dict)

    def __str__(self):
        base = self.name or self.binary or f"App #{self.sink_input_index}"
        return f"{base} (PID {self.pid})" if self.pid else base


# ─────────────────────────────────────────────────────────────────────────────
def get_running_audio_apps() -> List[AppInfo]:
    """
    Lista todas las aplicaciones que tienen un sink-input activo
    (es decir, están reproduciendo audio ahora mismo).
    Funciona con PulseAudio y PipeWire (pipewire-pulse).
    """
    try:
        import pulsectl
        return _via_pulsectl(pulsectl)
    except ImportError:
        pass

    # Fallback: pactl por línea de comandos
    return _via_pactl()


def _via_pulsectl(pulsectl) -> List[AppInfo]:
    apps = []
    with pulsectl.Pulse("meetscribe-picker") as pulse:
        for si in pulse.sink_input_list():
            p    = si.proplist
            name = (
                p.get("application.name") or
                p.get("media.name") or
                p.get("application.process.binary") or
                f"Sink-input #{si.index}"
            )
            apps.append(AppInfo(
                name             = name,
                sink_input_index = si.index,
                pid              = int(p.get("application.process.id", 0) or 0),
                binary           = p.get("application.process.binary", ""),
                icon_name        = p.get("application.icon_name", ""),
                extra            = dict(p),
            ))
    return apps


def _via_pactl() -> List[AppInfo]:
    """
    Parsea la salida de `pactl list sink-inputs` cuando pulsectl no está.
    """
    try:
        raw = subprocess.check_output(
            ["pactl", "list", "sink-inputs"], text=True, stderr=subprocess.DEVNULL
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        return []

    apps   = []
    cur    = {}
    idx    = None

    for line in raw.splitlines():
        line = line.strip()
        if line.startswith("Sink Input #"):
            if idx is not None and cur:
                apps.append(_build_from_pactl(idx, cur))
            idx = int(line.split("#")[1])
            cur = {}
        elif "=" in line:
            k, _, v = line.partition("=")
            cur[k.strip().strip('"')] = v.strip().strip('"')

    if idx is not None and cur:
        apps.append(_build_from_pactl(idx, cur))

    return apps


def _build_from_pactl(idx: int, props: dict) -> AppInfo:
    name = (
        props.get("application.name") or
        props.get("media.name") or
        props.get("application.process.binary") or
        f"Sink-input #{idx}"
    )
    return AppInfo(
        name             = name,
        sink_input_index = idx,
        pid              = int(props.get("application.process.id", 0) or 0),
        binary           = props.get("application.process.binary", ""),
        icon_name        = props.get("application.icon_name", ""),
        extra            = props,
    )
