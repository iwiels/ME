"""
TranscriptionEngine — transcripción incremental con ventana deslizante.
"""

import queue
import threading
import time
import os
import subprocess
import json
import sys
import librosa

import numpy as np


class TranscriptionEngine:
    def __init__(self, config):
        self.config        = config
        self.on_transcript = None   # callback(text: str, is_partial: bool)
        self.on_error      = None   # callback(msg: str)
        self.on_file_done  = None   # callback()
        self._q            = queue.Queue()
        self._running      = False
        self._thread       = None
        self._model        = None
        self._ov_generation_config = None
        self._cancel_file = False

        self._window_frames = int(
            self.config.SAMPLE_RATE * self.config.WINDOW_SECONDS
        )
        self._min_window_frames = int(
            self.config.SAMPLE_RATE
            * min(self.config.MIN_WINDOW_SECONDS, self.config.WINDOW_SECONDS)
        )

        self._audio_buffer = np.array([], dtype=np.float32)
        self._window_words = []
        self._line_buffer_words = []
        self._committed_context_words = []
        self._last_partial_text = ""
        self._last_audio_at = 0.0
        self._segment_active = False

    def _load_model(self):
        if self.config.BACKEND == "openvino":
            try:
                return self._load_openvino()
            except Exception as e:
                print(f"⚠ OpenVINO falló ({e}). Usando faster-whisper.")
        return self._load_faster_whisper()

    def _language_token(self):
        return f"<|{self.config.LANGUAGE}|>" if self.config.LANGUAGE else None

    def _load_faster_whisper(self):
        from faster_whisper import WhisperModel
        print(f"⏳ Cargando faster-whisper [{self.config.WHISPER_MODEL}] INT8 en CPU…")
        m = WhisperModel(
            self.config.WHISPER_MODEL,
            device="cpu",
            compute_type=self.config.COMPUTE_TYPE,
            download_root=self.config.MODELS_DIR,
            cpu_threads=4,
            num_workers=2,
        )
        print("✓ Modelo listo")
        return ("fw", m)

    def _load_openvino(self):
        import openvino as ov_runtime
        import openvino_genai as ov

        core = ov_runtime.Core()
        print(f"ℹ OpenVINO available_devices: {core.available_devices}")
        if "GPU" not in core.available_devices:
            raise RuntimeError(
                "OpenVINO no detecta ninguna GPU utilizable. "
                "Revisa el driver Intel OpenCL/Level Zero."
            )

        path = f"{self.config.MODELS_DIR}/whisper-ov"
        pipe = ov.WhisperPipeline(path, "GPU")
        cfg = pipe.get_generation_config()
        cfg.max_new_tokens = self.config.OPENVINO_MAX_NEW_TOKENS
        cfg.num_beams = self.config.OPENVINO_NUM_BEAMS
        cfg.return_timestamps = False
        cfg.task = "transcribe"
        cfg.language = self._language_token()
        self._ov_generation_config = cfg

        print("✓ OpenVINO Whisper listo en Arc GPU")
        return ("ov", pipe)

    def process_file(self, file_path):
        """Transcribe un archivo de audio/video completo con diarización.
        Transcripción: faster-whisper (timestamps precisos)
        Diarización: pyannote (subprocess)
        """
        self._cancel_file = False
        try:
            # 1. Extraer audio si es necesario
            audio_path = self._extract_audio(file_path)

            # 2. Diarización en subprocess
            if self._cancel_file: return
            diarization_map = self._run_diarization(audio_path)

            # 3. Transcripción con faster-whisper (timestamps precisos)
            if self._cancel_file: return
            self._transcribe_file_faster_whisper(audio_path, diarization_map)

            # Limpiar archivo temporal si fue extraído
            if audio_path != file_path and audio_path.endswith(".tmp.wav"):
                os.remove(audio_path)

        except Exception as e:
            if self.on_error:
                self.on_error(f"Error procesando archivo: {e}")
            print(f"Error procesando archivo: {e}")
        finally:
            self._cancel_file = False
            if self.on_file_done:
                self.on_file_done()

    def cancel_file_processing(self):
        self._cancel_file = True

    def _extract_audio(self, file_path):
        """Extrae audio de un video usando ffmpeg."""
        if file_path.lower().endswith((".wav", ".mp3", ".m4a", ".flac")):
            return file_path
        
        target = file_path + ".tmp.wav"
        cmd = [
            "ffmpeg", "-y", "-i", file_path,
            "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1",
            target
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return target

    def _transcribe_file_faster_whisper(self, audio_path, diarization_map=None):
        """Transcribe archivo usando faster-whisper con timestamps precisos."""
        from faster_whisper import WhisperModel

        print("⏳ Cargando faster-whisper...")
        model = WhisperModel(
            self.config.WHISPER_MODEL,
            device="cpu",
            compute_type=self.config.COMPUTE_TYPE,
            download_root=self.config.MODELS_DIR,
            cpu_threads=8,
        )

        print("⏳ Transcribiendo archivo...")
        segments, info = model.transcribe(
            audio_path,
            language=self.config.LANGUAGE,
            beam_size=5,
            word_timestamps=True,
            vad_filter=True,
            vad_parameters=dict(
                min_silence_duration_ms=300,
                speech_pad_ms=200,
            ),
        )

        if self.on_transcript:
            self.on_transcript(f"▶  Idioma: {info.language} ({info.language_probability:.0%})", False)

        for segment in segments:
            if self._cancel_file:
                break
            text = segment.text.strip()
            if not text:
                continue

            ts = f"[{self._format_ts(segment.start)}]"
            if diarization_map:
                speaker = self._get_speaker(segment.start, segment.end, diarization_map)
                formatted = f"{ts} [{speaker}] {text}"
            else:
                formatted = f"{ts} {text}"

            if self.on_transcript:
                self.on_transcript(formatted, False)

        print("✓ Transcripción completada")

    def _run_diarization(self, audio_path):
        """Ejecuta diarización en subprocess con GPU Intel Arc (XPU).
        Usa OCL_ICD_VENDORS=/dev/null para evitar conflicto LLVM.
        """
        token = getattr(self.config, "HF_TOKEN", None)
        if not token:
            print("⚠ HF_TOKEN no configurado en config.py. Saltando diarización.")
            return None

        helper_path = os.path.join(os.path.dirname(__file__), "diarize_helper.py")
        python_bin = sys.executable

        try:
            print("⏳ Ejecutando diarización en GPU (subprocess)...")
            # Preparar input JSON
            input_data = json.dumps({"audio_path": audio_path, "token": token})

            # Variables de entorno para el subprocess
            env = os.environ.copy()
            env["OCL_ICD_VENDORS"] = "/etc/OpenCL/vendors/intel_legacy1.icd"

            result = subprocess.run(
                [python_bin, helper_path],
                input=input_data,
                capture_output=True,
                text=True,
                timeout=600,  # 10 min max para GPU
                env=env
            )

            if result.returncode != 0:
                error_msg = result.stdout.strip() or result.stderr.strip()
                print(f"⚠ Error en diarización subprocess: {error_msg}")
                return None

            # Parsear output JSON desde stdout
            output = json.loads(result.stdout)
            if "error" in output:
                print(f"⚠ Error diarización: {output['error']}")
                return None

            segments = output.get("segments", [])
            print(f"✓ Diarización completada: {len(segments)} segmentos")
            return segments

        except subprocess.TimeoutExpired:
            print("⚠ Diarización timeout (5 min)")
            return None
        except Exception as e:
            print(f"⚠ Error ejecutando diarización: {e}")
            return None

    def _transcribe_file_with_diarization(self, audio_path, diarization_map):
        kind, model = self._model
        
        if kind == "ov":
            print("⏳ Transcribiendo con OpenVINO (Intel Arc GPU)...")
            # OpenVINO WhisperPipeline.generate no da timestamps por palabra aún en GenAI.
            # Usaremos una estrategia de ventanas para procesar el archivo.
            self._transcribe_openvino_file(audio_path, diarization_map)
            return

        print("⏳ Transcribiendo con faster-whisper (CPU)...")
        segments, _ = model.transcribe(
            audio_path,
            language=self.config.LANGUAGE,
            beam_size=5,
            word_timestamps=True if diarization_map else False
        )

        for segment in segments:
            if self._cancel_file:
                break
            text = segment.text.strip()
            if not text:
                continue
            
            speaker = "Unknown"
            if diarization_map:
                # Encontrar quién habló en este segmento (por mayoría de tiempo)
                speaker = self._get_speaker(segment.start, segment.end, diarization_map)
                formatted_text = f"[{speaker}] {text}"
            else:
                formatted_text = text
            
            if self.on_transcript:
                self.on_transcript(formatted_text, False)

    def _transcribe_openvino_file(self, audio_path, diarization_map):
        """Procesa un archivo usando OpenVINO en fragmentos."""
        import librosa
        try:
            # Cargar audio completo (16kHz)
            audio, _ = librosa.load(audio_path, sr=self.config.SAMPLE_RATE)
            
            # Si no hay diarización, procesamos en trozos de 30s (máximo de Whisper)
            chunk_size = 30 * self.config.SAMPLE_RATE
            for i in range(0, len(audio), chunk_size):
                if self._cancel_file: break
                
                chunk = audio[i : i + chunk_size]
                if len(chunk) < 0.5 * self.config.SAMPLE_RATE: continue
                
                text = str(self._model[1].generate(chunk.tolist(), self._ov_generation_config)).strip()
                if text:
                    start_s = i / self.config.SAMPLE_RATE
                    end_s = (i + len(chunk)) / self.config.SAMPLE_RATE
                    
                    ts_range = f"[{self._format_ts(start_s)} - {self._format_ts(end_s)}]"
                    
                    speaker = ""
                    if diarization_map:
                        speaker = f"[{self._get_speaker(start_s, end_s, diarization_map)}] "
                    
                    if self.on_transcript:
                        self.on_transcript(f"{ts_range} {speaker}{text}", False)
        except Exception as e:
            print(f"Error en transcripción OpenVINO: {e}")
            if self.on_error: self.on_error(f"Error OpenVINO: {e}")

    def _format_ts(self, seconds):
        m = int(seconds // 60)
        s = int(seconds % 60)
        return f"{m:02d}:{s:02d}"

    def _get_speaker(self, start, end, diarization_map):
        """Asigna un hablante a un segmento de tiempo."""
        # Estrategia: el que más tiempo ocupe en el intervalo [start, end]
        overlap = {}
        for seg in diarization_map:
            # Calcular solape
            s = max(start, seg["start"])
            e = min(end, seg["end"])
            if s < e:
                speaker = seg["speaker"]
                overlap[speaker] = overlap.get(speaker, 0) + (e - s)
        
        if not overlap:
            return "Speaker ?"
        
        return max(overlap, key=overlap.get)

    def _transcribe(self, audio: np.ndarray) -> str:
        kind, model = self._model
        if kind == "fw":
            segs, _ = model.transcribe(
                audio,
                language=self.config.LANGUAGE,
                beam_size=3,
                vad_filter=True,
                vad_parameters=dict(
                    min_silence_duration_ms=300,
                    speech_pad_ms=100,
                ),
                condition_on_previous_text=True,
            )
            return " ".join(s.text.strip() for s in segs if s.text.strip())

        return str(model.generate(audio.tolist(), self._ov_generation_config)).strip()

    def set_language(self, language_code):
        self.config.LANGUAGE = language_code
        if self._ov_generation_config is not None:
            self._ov_generation_config.language = self._language_token()

    @staticmethod
    def _join_words(words) -> str:
        return " ".join(word for word in words if word).strip()

    @staticmethod
    def _normalize_word(word: str) -> str:
        return word.strip(".,!?;:()[]{}\"'").lower()

    @staticmethod
    def _strip_trailing_closers(word: str) -> str:
        return word.rstrip("\"')]}»”")

    def _is_strong_boundary(self, word: str) -> bool:
        trimmed = self._strip_trailing_closers(word)
        return trimmed.endswith((".", "!", "?", "…"))

    def _is_soft_boundary(self, word: str) -> bool:
        trimmed = self._strip_trailing_closers(word)
        return trimmed.endswith((",", ";", ":"))

    def _longest_common_prefix(self, left_words, right_words) -> int:
        size = 0
        for left, right in zip(left_words, right_words):
            if self._normalize_word(left) != self._normalize_word(right):
                break
            size += 1
        return size

    def _find_context_overlap(self, context_words, curr_words) -> int:
        context_norm = [self._normalize_word(word) for word in context_words]
        curr_norm = [self._normalize_word(word) for word in curr_words]
        max_overlap = min(len(context_norm), len(curr_norm))

        for size in range(max_overlap, 0, -1):
            if context_norm[-size:] == curr_norm[:size]:
                return size
        return 0

    def _emit(self, text: str, is_partial: bool):
        if self.on_transcript:
            self.on_transcript(text, is_partial)

    def _clear_stream_state(self, clear_partial: bool):
        had_partial = bool(self._last_partial_text)
        self._audio_buffer = np.array([], dtype=np.float32)
        self._window_words.clear()
        self._line_buffer_words.clear()
        self._committed_context_words.clear()
        self._last_partial_text = ""
        self._last_audio_at = 0.0
        self._segment_active = False
        if clear_partial and had_partial:
            self._emit("", True)

    def _append_audio(self, audio: np.ndarray):
        self._last_audio_at = time.time()
        self._segment_active = True
        if self._audio_buffer.size == 0:
            self._audio_buffer = audio.copy()
        else:
            self._audio_buffer = np.concatenate([self._audio_buffer, audio])

        if len(self._audio_buffer) > self._window_frames:
            self._audio_buffer = self._audio_buffer[-self._window_frames :]

    def _emit_partial(self) -> str:
        preview_words = (self._line_buffer_words + self._window_words)[
            -self.config.PARTIAL_MAX_WORDS :
        ]
        preview = self._join_words(preview_words)
        if preview != self._last_partial_text:
            self._last_partial_text = preview
            self._emit(preview, True)
        return preview

    def _flush_line_buffer(self):
        if not self._line_buffer_words:
            return
        self._emit(self._join_words(self._line_buffer_words), False)
        self._line_buffer_words.clear()

    def _emit_line_words(self, words):
        text = self._join_words(words)
        if text:
            self._emit(text, False)

    def _find_boundary_index(self, words, predicate, limit=None, from_end=False):
        if not words:
            return None

        search = words if limit is None else words[:limit]
        if from_end:
            indices = range(len(search) - 1, -1, -1)
        else:
            indices = range(len(search))

        for idx in indices:
            if predicate(search[idx]):
                return idx
        return None

    def _flush_line_prefix(self, count: int):
        if count <= 0:
            return
        self._emit_line_words(self._line_buffer_words[:count])
        self._line_buffer_words = self._line_buffer_words[count:]

    def _drain_committed_lines(self, force_emit: bool = False):
        while self._line_buffer_words:
            strong_idx = self._find_boundary_index(
                self._line_buffer_words,
                self._is_strong_boundary,
            )
            if strong_idx is not None:
                self._flush_line_prefix(strong_idx + 1)
                continue

            if force_emit:
                self._flush_line_buffer()
                return

            max_words = self.config.COMMIT_LINE_WORDS
            if len(self._line_buffer_words) < max_words:
                return

            clause_idx = self._find_boundary_index(
                self._line_buffer_words,
                self._is_soft_boundary,
                limit=max_words,
                from_end=True,
            )
            if (
                clause_idx is not None
                and clause_idx + 1 >= self.config.COMMIT_CLAUSE_WORDS
            ):
                self._flush_line_prefix(clause_idx + 1)
                continue

            self._flush_line_prefix(max_words)

    def _push_committed_words(self, words, force_emit: bool = False):
        if not words:
            return

        self._line_buffer_words.extend(words)
        self._committed_context_words.extend(words)
        max_context = self.config.COMMITTED_CONTEXT_WORDS
        if len(self._committed_context_words) > max_context:
            self._committed_context_words = self._committed_context_words[-max_context:]

        self._drain_committed_lines(force_emit=force_emit)

    def _update_partial(self, text: str) -> str:
        curr_words = text.split()
        if not curr_words:
            return ""

        overlap = self._find_context_overlap(self._committed_context_words, curr_words)
        if overlap:
            curr_words = curr_words[overlap:]

        if not curr_words:
            return self._emit_partial()

        if not self._window_words:
            self._window_words = curr_words
            return self._emit_partial()

        overlap = self._find_context_overlap(self._window_words, curr_words)
        if overlap:
            commit_words = self._window_words[:-overlap]
            if commit_words:
                self._push_committed_words(commit_words)
            self._window_words = curr_words
            return self._emit_partial()

        common_prefix = self._longest_common_prefix(self._window_words, curr_words)
        commit_count = max(0, common_prefix - self.config.PARTIAL_KEEP_TAIL_WORDS)
        if commit_count > 0:
            self._push_committed_words(self._window_words[:commit_count])
            self._window_words = curr_words[commit_count:]
        else:
            self._window_words = curr_words

        if len(self._window_words) > self.config.COMMIT_LINE_WORDS * 2:
            keep_tail = min(self.config.PARTIAL_KEEP_TAIL_WORDS, len(self._window_words))
            forced_commit = self._window_words[:-keep_tail]
            if forced_commit:
                self._push_committed_words(forced_commit)
                self._window_words = self._window_words[-keep_tail:]

        return self._emit_partial()

    def _run_inference(self, allow_short: bool) -> str:
        if self._audio_buffer.size == 0:
            return ""
        if not allow_short and len(self._audio_buffer) < self._min_window_frames:
            return ""

        text = self._transcribe(self._audio_buffer)
        if not text:
            return ""
        return self._update_partial(text)

    def _commit_segment(self):
        self._push_committed_words(self._window_words, force_emit=True)
        self._window_words.clear()
        self._flush_line_buffer()
        self._emit_partial()
        self._clear_stream_state(clear_partial=False)

    def _maybe_commit_idle(self):
        if not self._segment_active or not self._last_audio_at:
            return
        if time.time() - self._last_audio_at < self.config.IDLE_COMMIT_SECONDS:
            return

        self._run_inference(allow_short=True)
        self._commit_segment()

    def _handle_control(self, action: str, done: threading.Event | None):
        try:
            if action == "flush":
                self._run_inference(allow_short=True)
                self._commit_segment()
            elif action == "reset":
                self._clear_stream_state(clear_partial=True)
            elif action == "stop":
                self._run_inference(allow_short=True)
                self._commit_segment()
                self._running = False
        finally:
            if done:
                done.set()

    def _collect_audio_batch(self, first_audio: np.ndarray):
        audios = [first_audio]
        deferred = None

        while True:
            try:
                item = self._q.get_nowait()
            except queue.Empty:
                break

            action, payload = item
            if action == "audio":
                audios.append(payload)
                continue

            deferred = item
            break

        return audios, deferred

    def _worker(self):
        try:
            self._model = self._load_model()
            self._emit("✓ Modelo listo. Esperando audio…", False)
        except Exception as e:
            self._emit(f"✗ Error modelo: {e}", False)
            return

        deferred = None
        while self._running:
            try:
                item = deferred or self._q.get(timeout=0.2)
                deferred = None
            except queue.Empty:
                self._maybe_commit_idle()
                continue

            action, payload = item
            if action == "audio":
                audios, deferred = self._collect_audio_batch(payload)
                for audio in audios:
                    self._append_audio(audio)

                self._run_inference(allow_short=False)
                continue

            self._handle_control(action, payload)

    def process(self, audio: np.ndarray):
        if not self._running:
            return
        self._q.put(("audio", audio))

    def _send_control(self, action: str, timeout: float = 5.0):
        if not self._running:
            if action == "reset":
                self._clear_stream_state(clear_partial=False)
            return

        done = threading.Event()
        self._q.put((action, done))
        done.wait(timeout=timeout)

    def flush(self):
        self._send_control("flush")

    def reset_stream(self):
        self._send_control("reset")

    def start(self):
        self._running = True
        self._thread = threading.Thread(
            target=self._worker, daemon=True, name="transcriber"
        )
        self._thread.start()

    def stop(self):
        if not self._running:
            return

        self._send_control("stop")
        if self._thread:
            self._thread.join(timeout=5)
