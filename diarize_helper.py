#!/usr/bin/env python3
"""
Helper de Diarización — Se ejecuta como subprocess aislado.

NOTA: El driver Intel con ICD legacy no soporta FFT en GPU.
Usamos CPU para diarización (sigue siendo rápido, ~2-3x más lento que GPU).

Input (stdin): JSON con {"audio_path": "...", "token": "..."}
Output (stdout): JSON con lista de segmentos [{"start": ..., "end": ..., "speaker": "..."}]
"""

import sys
import json
import os

# Evitar conflicto LLVM con OpenVINO
os.environ["OCL_ICD_VENDORS"] = "/etc/OpenCL/vendors/intel_legacy1.icd"


def main():
    try:
        raw = sys.stdin.read()
        params = json.loads(raw)
        audio_path = params["audio_path"]
        token = params.get("token", "")

        if not token:
            print(json.dumps({"error": "No HF_TOKEN provided"}))
            sys.exit(1)

        import torch
        import torchaudio
        from pyannote.audio import Pipeline

        print("⏳ Cargando pipeline de diarización...", file=sys.stderr)

        pipeline = Pipeline.from_pretrained(
            "pyannote/speaker-diarization-3.1",
            token=token
        )

        # Diarización en CPU (driver Intel no soporta FFT en GPU con ICD legacy)
        print("⏳ Ejecutando diarización en CPU...", file=sys.stderr)

        # Cargar audio
        waveform, sr = torchaudio.load(audio_path)

        if waveform.shape[0] > 1:
            waveform = waveform.mean(dim=0, keepdim=True)

        if sr != 16000:
            waveform = torchaudio.transforms.Resample(sr, 16000)(waveform)
            sr = 16000

        diarization = pipeline({"waveform": waveform, "sample_rate": sr})
        annotation = diarization.speaker_diarization

        segments = []
        for turn, _, speaker in annotation.itertracks(yield_label=True):
            segments.append({
                "start": turn.start,
                "end": turn.end,
                "speaker": speaker
            })

        print(json.dumps({"segments": segments}))
        print("✓ Diarización completada", file=sys.stderr)

    except Exception as e:
        print(json.dumps({"error": str(e)}))
        sys.exit(1)


if __name__ == "__main__":
    main()
