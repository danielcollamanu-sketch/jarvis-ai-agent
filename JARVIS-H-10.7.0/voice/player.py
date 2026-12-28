"""Reproducción local opcional del WAV convertido (solo PC del operador).

La interfaz web reproduce el audio por URL; este reproductor es para el
uso en escritorio (`speak()` en la máquina donde corre JARVIS-H). Las
dependencias son opcionales: sin sounddevice/soundfile el error es
claro y el WAV queda generado igualmente.
"""
from __future__ import annotations

from pathlib import Path

from .rvc_engine import VoiceEngineError


def play_wav(path: str | Path) -> Path:
    target = Path(path)
    if not target.is_file():
        raise VoiceEngineError(f"No existe el audio a reproducir: {target}")
    try:
        import sounddevice as sd
        import soundfile as sf
    except ImportError as exc:
        raise VoiceEngineError(
            "Para reproducir en el PC instala sounddevice y soundfile "
            "(requirements-voice-clone.txt), o escucha el WAV desde la web.") from exc
    audio, sample_rate = sf.read(str(target), dtype="float32", always_2d=False)
    sd.play(audio, sample_rate)
    sd.wait()
    return target
