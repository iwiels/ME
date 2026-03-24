"""
AudioCapture — Captura audio de UNA aplicación específica.

Estrategia (PulseAudio / PipeWire-pulse):
  1. Crear un null-sink virtual llamado "meetscribe_cap"
  2. Mover el sink-input de la app elegida a ese sink virtual
  3. Grabar desde el monitor del sink virtual → solo suena esa app
  4. Al parar: devolver el sink-input a su sink original y eliminar el virtual

También soporta pw-record (PipeWire nativo) como alternativa más sencilla.
"""

import threading
import queue
import subprocess
import time
import numpy as np
import sounddevice as sd

from app_picker import AppInfo


NULL_SINK_NAME   = "meetscribe_cap"
NULL_SINK_DESC   = "MeetScribe Capture"
MONITOR_SOURCE   = f"{NULL_SINK_NAME}.monitor"


class AudioCapture:
    def __init__(self, config):
        self.config   = config
        self.on_chunk = None          # callback(np.ndarray float32)

        self._q           = queue.Queue()
        self._running     = False
        self._stream      = None
        self._reader_th   = None

        self._app_info        = None   # AppInfo seleccionada
        self._original_sink   = None   # sink original de la app
        self._null_sink_module= None   # módulo PA cargado
        self._pw_proc         = None   # proceso pw-record (alternativa)
        self._use_pw_record   = False

    # ─────────────────────────────────────────────────────────────────
    # API pública
    # ─────────────────────────────────────────────────────────────────
    def start(self, app: AppInfo):
        """Inicia la captura del audio de `app`."""
        self._app_info = app
        self._running  = True

        if self._try_pipewire_native(app):
            return                  # pw-record lanza su propio thread

        self._setup_virtual_sink(app)
        self._start_sounddevice()

    def stop(self):
        """Detiene la captura y limpia los recursos."""
        self._running = False

        if self._pw_proc:
            self._pw_proc.terminate()
            self._pw_proc.wait(timeout=3)
            self._pw_proc = None

        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None

        if self._reader_th:
            self._reader_th.join(timeout=3)
            self._reader_th = None

        self._teardown_virtual_sink()
        print("✓ Captura detenida")

    # ─────────────────────────────────────────────────────────────────
    # Estrategia 1: pw-record nativo (PipeWire puro, más limpio)
    # ─────────────────────────────────────────────────────────────────
    def _try_pipewire_native(self, app: AppInfo) -> bool:
        """
        Intenta usar `pw-record --target=<sink_input_index>`.
        Devuelve True si logró arrancar.
        """
        if not self._command_exists("pw-record"):
            return False

        cmd = [
            "pw-record",
            f"--target={app.sink_input_index}",
            "--format=f32",
            "--rate=16000",
            "--channels=1",
            "--latency=50ms",
            "-",           # escribir raw a stdout
        ]

        try:
            self._pw_proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
            self._use_pw_record = True
            self._reader_th = threading.Thread(
                target=self._pw_reader_thread,
                daemon=True, name="pw-reader"
            )
            self._reader_th.start()
            print(f"✓ pw-record escuchando: {app}")
            return True
        except Exception as e:
            print(f"⚠ pw-record falló ({e}), usando virtual-sink")
            return False

    def _pw_reader_thread(self):
        """Lee stdout de pw-record como float32 raw y emite hops cortos."""
        BYTES_PER_SAMPLE = 4                      # float32
        hop_frames       = int(self.config.SAMPLE_RATE * self.config.HOP_SECONDS)
        hop_bytes        = hop_frames * BYTES_PER_SAMPLE
        buf              = b""

        proc = self._pw_proc
        while self._running and proc and proc.poll() is None:
            try:
                data = proc.stdout.read(hop_bytes - len(buf))
                if not data:
                    time.sleep(0.05)
                    continue
                buf += data
                while len(buf) >= hop_bytes:
                    arr = np.frombuffer(buf[:hop_bytes], dtype=np.float32).copy()
                    buf = buf[hop_bytes:]
                    self._maybe_send(arr)
            except Exception:
                break

    # ─────────────────────────────────────────────────────────────────
    # Estrategia 2: Virtual null-sink (PulseAudio / PipeWire-pulse)
    # ─────────────────────────────────────────────────────────────────
    def _setup_virtual_sink(self, app: AppInfo):
        # 1. Crear el null-sink
        try:
            out = subprocess.check_output([
                "pactl", "load-module", "module-null-sink",
                f"sink_name={NULL_SINK_NAME}",
                f"sink_properties=device.description={NULL_SINK_DESC}",
                "rate=16000", "channels=1",
            ], text=True, stderr=subprocess.DEVNULL).strip()
            self._null_sink_module = out
            print(f"✓ Null-sink creado (módulo {out})")
        except Exception as e:
            print(f"✗ No se pudo crear null-sink: {e}")
            return

        # 2. Guardar el sink original de la app y moverla al virtual
        try:
            self._original_sink = self._get_sink_of_input(app.sink_input_index)
            subprocess.check_call([
                "pactl", "move-sink-input",
                str(app.sink_input_index),
                NULL_SINK_NAME,
            ], stderr=subprocess.DEVNULL)
            print(f"✓ App '{app.name}' movida a {NULL_SINK_NAME}")
        except Exception as e:
            print(f"⚠ No se pudo mover sink-input: {e}")

    def _teardown_virtual_sink(self):
        if self._app_info and self._original_sink:
            # Devolver la app a su sink original
            try:
                subprocess.check_call([
                    "pactl", "move-sink-input",
                    str(self._app_info.sink_input_index),
                    self._original_sink,
                ], stderr=subprocess.DEVNULL)
                print(f"✓ App devuelta a sink: {self._original_sink}")
            except Exception:
                pass

        if self._null_sink_module:
            try:
                subprocess.check_call([
                    "pactl", "unload-module",
                    self._null_sink_module,
                ], stderr=subprocess.DEVNULL)
                print("✓ Null-sink eliminado")
            except Exception:
                pass
            self._null_sink_module = None

    def _get_sink_of_input(self, sink_input_index: int) -> str:
        """Obtiene el nombre del sink actual de un sink-input."""
        try:
            import pulsectl
            with pulsectl.Pulse("meetscribe-get-sink") as pulse:
                for si in pulse.sink_input_list():
                    if si.index == sink_input_index:
                        sink = pulse.sink_list()[si.sink]
                        return sink.name
        except Exception:
            pass
        # Fallback: pactl
        try:
            raw = subprocess.check_output(
                ["pactl", "list", "sink-inputs"], text=True,
                stderr=subprocess.DEVNULL
            )
            in_block = False
            for line in raw.splitlines():
                if f"Sink Input #{sink_input_index}" in line:
                    in_block = True
                if in_block and "Sink:" in line:
                    return line.split("Sink:")[1].strip()
        except Exception:
            pass
        return "0"   # default sink

    # ─────────────────────────────────────────────────────────────────
    # sounddevice stream (para la estrategia de virtual-sink)
    # ─────────────────────────────────────────────────────────────────
    def _start_sounddevice(self):
        monitor_idx = self._find_monitor_device()

        def _sd_callback(indata, frames, time_info, status):
            audio = indata[:, 0] if indata.ndim > 1 else indata.flatten()
            self._q.put(audio.copy())

        self._stream = sd.InputStream(
            samplerate  = self.config.SAMPLE_RATE,
            channels    = 1,
            dtype       = "float32",
            device      = monitor_idx,
            blocksize   = int(self.config.SAMPLE_RATE * 0.1),
            callback    = _sd_callback,
        )
        self._stream.start()
        print(f"✓ sounddevice escuchando: {MONITOR_SOURCE}")

        self._reader_th = threading.Thread(
            target=self._sd_reader_thread,
            daemon=True, name="sd-reader"
        )
        self._reader_th.start()

    def _sd_reader_thread(self):
        hop_size   = int(self.config.SAMPLE_RATE * self.config.HOP_SECONDS)
        flush_size = int(self.config.SAMPLE_RATE * max(self.config.HOP_SECONDS * 0.5, 0.2))
        buf = np.array([], dtype=np.float32)

        while self._running:
            try:
                data = self._q.get(timeout=0.5)
                buf  = np.concatenate([buf, data])
                while len(buf) >= hop_size:
                    hop = buf[:hop_size]
                    buf = buf[hop_size:]
                    self._maybe_send(hop)
            except queue.Empty:
                if len(buf) >= flush_size:
                    self._maybe_send(buf.copy())
                    buf = np.array([], dtype=np.float32)

    def _find_monitor_device(self) -> object:
        """Busca el índice sounddevice del monitor del null-sink."""
        for i, d in enumerate(sd.query_devices()):
            if MONITOR_SOURCE in d["name"] or NULL_SINK_NAME in d["name"]:
                return i
        # Fallback: cualquier .monitor
        for i, d in enumerate(sd.query_devices()):
            if "monitor" in d["name"].lower() and d["max_input_channels"] > 0:
                return i
        return None

    # ─────────────────────────────────────────────────────────────────
    # Filtro de silencio → envío al transcriptor
    # ─────────────────────────────────────────────────────────────────
    def _maybe_send(self, arr: np.ndarray):
        rms = float(np.sqrt(np.mean(arr ** 2)))
        if rms >= self.config.SILENCE_THRESH and self.on_chunk:
            self.on_chunk(arr)

    # ─────────────────────────────────────────────────────────────────
    # Utilidades
    # ─────────────────────────────────────────────────────────────────
    @staticmethod
    def _command_exists(cmd: str) -> bool:
        return subprocess.run(
            ["which", cmd], capture_output=True
        ).returncode == 0
