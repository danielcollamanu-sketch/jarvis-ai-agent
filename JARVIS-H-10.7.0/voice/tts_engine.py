"""TTS local previo a RVC: XTTS-v2 (coqui-tts) con respaldo Piper.

Adaptado del módulo aportado por el usuario. XTTS necesita un WAV de
referencia (voz base en español; no tiene que ser la voz objetivo,
porque RVC transforma esa voz hacia el modelo). Si XTTS no está
instalado o no hay referencia, el pipeline puede usar Piper (el mismo
motor local que ya usa JARVIS-H) como voz base: RVC convierte igual.
Nada se descarga en frío desde aquí: los pesos deben estar en disco.
"""
from __future__ import annotations

import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any

from .rvc_engine import VoiceEngineError


def _check_wav(path: Path) -> Path:
    if not path.is_file() or path.is_symlink() or path.stat().st_size <= 44:
        raise VoiceEngineError(f"No se generó un WAV válido: {path}")
    with path.open("rb") as handle:
        if handle.read(4) != b"RIFF":
            raise VoiceEngineError(f"El motor generó un archivo que no es WAV: {path}")
    return path


class LocalXTTS:
    """XTTS-v2 local en español; carga perezosa de torch/coqui-tts."""

    def __init__(self, language: str = "es", device: str = "cuda"):
        try:
            import torch
            from TTS.api import TTS
        except ImportError as exc:
            raise VoiceEngineError(
                "Falta coqui-tts/PyTorch para XTTS. Instala "
                "requirements-voice-clone.txt en el entorno de voz.") from exc
        use_gpu = str(device).lower().startswith("cuda") and torch.cuda.is_available()
        self._tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2", gpu=use_gpu)
        self.device = "cuda" if use_gpu else "cpu"
        self.language = language
        self._lock = threading.Lock()

    def synthesize(self, text: str, speaker_wav: Path, output_wav: Path) -> Path:
        if not text or not text.strip():
            raise ValueError("El texto está vacío.")
        speaker_wav, output_wav = Path(speaker_wav), Path(output_wav)
        if not speaker_wav.is_file():
            raise VoiceEngineError(
                f"No existe el WAV de referencia XTTS: {speaker_wav}. "
                "Coloca una voz base WAV en español en esa ruta.")
        output_wav.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            self._tts.tts_to_file(
                text=text.strip(),
                speaker_wav=str(speaker_wav),
                language=self.language,
                file_path=str(output_wav),
            )
        return _check_wav(output_wav)


def synthesize_with_piper(text: str, output_wav: Path,
                          app_config: dict[str, Any] | None = None) -> Path:
    """Voz base con Piper (mismo criterio que voice/local_voice.py)."""
    from core.settings import PROJECT_ROOT

    voice_cfg = (app_config or {}).get("voice", {}) \
        if isinstance((app_config or {}).get("voice", {}), dict) else {}
    executable = shutil.which(str(voice_cfg.get("piper_executable", "piper") or "piper"))
    if not executable:
        raise VoiceEngineError(
            "No hay motor TTS local disponible: instala XTTS "
            "(requirements-voice-clone.txt) con su WAV de referencia, "
            "o Piper con su modelo (requirements-voice-local.txt).")
    model_raw = voice_cfg.get("piper_model", "models/es_ES-sharvard-medium.onnx")
    model = Path(str(model_raw))
    if not model.is_absolute():
        model = PROJECT_ROOT / model
    if not model.is_file() or model.is_symlink():
        raise VoiceEngineError(f"No se encontró un modelo Piper local válido: {model}")
    output_wav = Path(output_wav)
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    try:
        result = subprocess.run(
            [executable, "--model", str(model), "--output_file", str(output_wav)],
            input=text, capture_output=True, text=True, timeout=90,
            check=False, shell=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise VoiceEngineError("Piper superó el límite de 90 segundos.") from exc
    except OSError as exc:
        raise VoiceEngineError(f"No se pudo ejecutar Piper: {type(exc).__name__}.") from exc
    if result.returncode != 0:
        raise VoiceEngineError("Piper no pudo generar la voz base para RVC.")
    return _check_wav(output_wav)
