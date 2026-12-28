"""TTS local previo a RVC: XTTS-v2 con pesos locales y respaldo Piper.

XTTS usa model.pth + config.json locales y un WAV de referencia; no se
invoca el registro de modelos ni se descargan pesos automáticamente. Si
falta cualquier pieza, el pipeline intenta Piper con su modelo ONNX local.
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
        header = handle.read(12)
        if len(header) < 12 or header[:4] != b"RIFF" or header[8:12] != b"WAVE":
            raise VoiceEngineError(f"El motor generó un archivo que no es WAV RIFF/WAVE: {path}")
    return path


class LocalXTTS:
    """XTTS-v2 local en español; carga perezosa de torch/coqui-tts."""

    def __init__(self, language: str = "es", device: str = "cuda",
                 model_path: str | Path | None = None,
                 config_path: str | Path | None = None):
        if not model_path or not config_path:
            raise VoiceEngineError(
                "XTTS está en modo estrictamente local: configura JARVIS_XTTS_MODEL "
                "y JARVIS_XTTS_CONFIG con los archivos model.pth y config.json."
            )
        raw_model_path = Path(model_path).expanduser()
        raw_config_path = Path(config_path).expanduser()
        if raw_model_path.is_symlink() or raw_config_path.is_symlink():
            raise VoiceEngineError("Las rutas de pesos/configuración XTTS no pueden ser enlaces simbólicos.")
        self.model_path = raw_model_path.resolve()
        self.config_path = raw_config_path.resolve()
        if not self.model_path.is_file() or not self.config_path.is_file():
            raise VoiceEngineError(
                "No se encuentran model.pth y/o config.json de XTTS en las rutas configuradas; "
                "no se descargará nada automáticamente."
            )
        try:
            import torch
            from TTS.api import TTS
        except ImportError as exc:
            raise VoiceEngineError(
                "Falta coqui-tts/PyTorch para XTTS. Instala "
                "requirements-voice-clone.txt en el entorno de voz.") from exc
        use_gpu = str(device).lower().startswith("cuda") and torch.cuda.is_available()
        try:
            # Pasar rutas locales evita ModelManager y cualquier descarga implícita.
            self._tts = TTS(
                model_path=str(self.model_path),
                config_path=str(self.config_path),
                gpu=use_gpu,
            )
        except Exception as exc:
            # Un XTTS instalado a medias o con pesos incompatibles no debe
            # impedir que el pipeline intente el respaldo Piper local.
            raise VoiceEngineError(
                f"No se pudo inicializar XTTS ({type(exc).__name__}). "
                "Comprueba sus pesos locales, PyTorch y la versión de Coqui TTS."
            ) from exc
        self.device = "cuda" if use_gpu else "cpu"
        self.language = language
        self._lock = threading.Lock()

    def synthesize(self, text: str, speaker_wav: Path, output_wav: Path) -> Path:
        if not text or not text.strip():
            raise ValueError("El texto está vacío.")
        speaker_wav, output_wav = Path(speaker_wav), Path(output_wav)
        _check_wav(speaker_wav)
        if output_wav.is_symlink():
            raise VoiceEngineError("La ruta WAV de salida XTTS no puede ser un enlace simbólico.")
        output_wav.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            try:
                self._tts.tts_to_file(
                    text=text.strip(),
                    speaker_wav=str(speaker_wav),
                    language=self.language,
                    file_path=str(output_wav),
                )
            except Exception as exc:
                raise VoiceEngineError(
                    f"XTTS falló durante la síntesis ({type(exc).__name__}); se puede intentar Piper.") from exc
        return _check_wav(output_wav)


def synthesize_with_piper(text: str, output_wav: Path,
                          app_config: dict[str, Any] | None = None,
                          project_root: str | Path | None = None) -> Path:
    """Voz base con Piper (mismo criterio que voice/local_voice.py)."""
    from core.settings import PROJECT_ROOT

    root = Path(project_root).expanduser().resolve() if project_root else PROJECT_ROOT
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
        model = root / model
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
