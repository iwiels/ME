#!/usr/bin/env python3
"""
MeetScribe Setup — Detecta hardware e instala dependencias automáticamente.
Funciona en Windows y Linux.
"""

import os
import sys
import subprocess
import platform


def run(cmd, check=True):
    """Ejecuta comando y retorna resultado."""
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, check=check)


def detect_gpu():
    """Detecta tipo de GPU disponible."""
    gpus = {"intel": False, "nvidia": False, "amd": False, "type": "cpu"}
    
    system = platform.system()
    
    # Detectar NVIDIA
    try:
        result = run("nvidia-smi", check=False)
        if result.returncode == 0:
            gpus["nvidia"] = True
            gpus["type"] = "cuda"
            print("✓ GPU NVIDIA detectada")
            return gpus
    except FileNotFoundError:
        pass
    
    # Detectar Intel
    if system == "Linux":
        try:
            result = run("lspci | grep -i 'vga\\|3d\\|display' | grep -i intel", check=False)
            if "intel" in result.stdout.lower() or "arc" in result.stdout.lower():
                gpus["intel"] = True
                gpus["type"] = "xpu"
                print("✓ GPU Intel detectada")
                return gpus
        except:
            pass
    elif system == "Windows":
        try:
            result = run("wmic path win32_VideoController get name", check=False)
            output = result.stdout.lower()
            if "intel" in output or "arc" in output:
                gpus["intel"] = True
                gpus["type"] = "xpu"
                print("✓ GPU Intel detectada")
                return gpus
            if "nvidia" in output:
                gpus["nvidia"] = True
                gpus["type"] = "cuda"
                print("✓ GPU NVIDIA detectada")
                return gpus
            if "amd" in output or "radeon" in output:
                gpus["amd"] = True
                gpus["type"] = "rocm"
                print("✓ GPU AMD detectada")
                return gpus
        except:
            pass
    
    print("ℹ No se detectó GPU dedicada, usando CPU")
    return gpus


def install_pytorch(gpu_type):
    """Instala PyTorch según el tipo de GPU."""
    print(f"\n📦 Instalando PyTorch para {gpu_type.upper()}...")
    
    if gpu_type == "cuda":
        cmd = f"{sys.executable} -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu124"
    elif gpu_type == "xpu":
        cmd = f"{sys.executable} -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/xpu"
    elif gpu_type == "rocm":
        cmd = f"{sys.executable} -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/rocm6.2"
    else:
        cmd = f"{sys.executable} -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu"
    
    run(cmd)
    print("✓ PyTorch instalado")


def install_openvino():
    """Instala OpenVINO para transcripción."""
    print("\n📦 Instalando OpenVINO...")
    run(f"{sys.executable} -m pip install openvino openvino-genai")
    print("✓ OpenVINO instalado")


def install_other_deps():
    """Instala dependencias restantes."""
    print("\n📦 Instalando dependencias...")
    deps = [
        "PyQt5",
        "faster-whisper",
        "pyannote.audio",
        "librosa",
        "soundfile",
        "numpy",
        "psutil",
        "pulsectl;platform_system=='Linux'",
    ]
    for dep in deps:
        run(f"{sys.executable} -m pip install {dep}", check=False)
    print("✓ Dependencias instaladas")


def setup_models():
    """Descarga modelos necesarios."""
    print("\n📦 Descargando modelos...")
    os.makedirs("models", exist_ok=True)
    
    # faster-whisper descarga automáticamente al usarlo
    print("✓ Modelos se descargarán al primer uso")


def create_run_script(gpu_type):
    """Crea script de ejecución según la plataforma."""
    system = platform.system()
    
    if system == "Windows":
        with open("run.bat", "w") as f:
            f.write(f"@echo off\n")
            f.write(f"set OV_THREAD=SEQUENTIAL\n")
            f.write(f"python main.py %*\n")
        print("✓ Creado run.bat para Windows")
    else:
        with open("run.sh", "w") as f:
            f.write("#!/bin/bash\n")
            f.write('DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"\n')
            f.write("export LIBVA_DRIVER_NAME=iHD\n")
            f.write("export OV_THREAD=SEQUENTIAL\n")
            if gpu_type == "xpu":
                f.write('export OCL_ICD_VENDORS="/etc/OpenCL/vendors/intel_legacy1.icd"\n')
            f.write('cd "$DIR"\n')
            f.write('"$DIR/venv/bin/python3" main.py "$@"\n')
        os.chmod("run.sh", 0o755)
        print("✓ Creado run.sh para Linux")


def main():
    print("=" * 50)
    print("  MeetScribe — Setup automático")
    print("=" * 50)
    
    # Detectar hardware
    print("\n🔍 Detectando hardware...")
    gpus = detect_gpu()
    
    # Instalar dependencias
    install_pytorch(gpus["type"])
    install_openvino()
    install_other_deps()
    setup_models()
    
    # Crear script de ejecución
    create_run_script(gpus["type"])
    
    print("\n" + "=" * 50)
    print("  ✅ Setup completado!")
    print("=" * 50)
    print(f"\nGPU detectada: {gpus['type'].upper()}")
    print(f"\nPara ejecutar:")
    if platform.system() == "Windows":
        print("  run.bat")
    else:
        print("  ./run.sh")


if __name__ == "__main__":
    main()
