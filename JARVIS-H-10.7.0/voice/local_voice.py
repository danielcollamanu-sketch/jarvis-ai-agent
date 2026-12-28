from __future__ import annotations

import base64
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Any

from core.settings import PROJECT_ROOT


class LocalVoiceService:
    """Local STT/TTS providers with bounded input, lazy loading and serialized inference."""

    AUDIO_SIGNATURES = (
        (b"RIFF", ".wav", lambda data: len(data) >= 12 and data[8:12] == b"WAVE"),
        (b"OggS", ".ogg", lambda data: True),
        (b"fLaC", ".flac", lambda data: True),
        (b"ID3", ".mp3", lambda data: True),
        (b"\x1aE\xdf\xa3", ".webm", lambda data: True),
        (b"\xff\xfb", ".mp3", lambda data: True),
        (b"\xff\xf3", ".mp3", lambda data: True),
        (b"\xff\xf2", ".mp3", lambda data: True),
    )

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        cfg = (config or {}).get("voice", {})
        self.enabled_stt = cfg.get("local_stt_enabled", False) is True
        self.enabled_tts = cfg.get("local_tts_enabled", False) is True
        self.whisper_model_name = str(cfg.get("whisper_model", "small"))[:80]
        self.whisper_device = str(cfg.get("whisper_device", "cpu"))[:20]
        self.whisper_compute_type = str(cfg.get("whisper_compute_type", "int8"))[:30]
        self.piper_executable = str(cfg.get("piper_executable", "piper"))[:120]
        model = Path(str(cfg.get("piper_model", "models/es_ES-sharvard-medium.onnx"))).expanduser()
        self.piper_model = model if model.is_absolute() else PROJECT_ROOT / model
        self._whisper = None
        self._lock = threading.RLock()

    def status(self) -> dict[str, Any]:
        return {
            "local_stt_enabled": self.enabled_stt,
            "local_tts_enabled": self.enabled_tts,
            "whisper_loaded": self._whisper is not None,
            "piper_available": bool(shutil.which(self.piper_executable)),
            "piper_model_exists": self.piper_model.is_file() and not self.piper_model.is_symlink(),
            "note": "Los proveedores de voz son opcionales; STT/TTS permanecen desactivados hasta habilitarlos en config/config.yaml.",
        }

    @classmethod
    def _audio_extension(cls, raw: bytes) -> str:
        if not isinstance(raw, bytes) or len(raw) < 12:
            raise ValueError("El audio parece estar vacío o incompleto.")
        for prefix, extension, check in cls.AUDIO_SIGNATURES:
            if raw.startswith(prefix) and check(raw):
                return extension
        # ISO Base Media File Format, used by M4A/MP4 audio containers.
        if len(raw) >= 12 and raw[4:8] == b"ftyp":
            return ".m4a"
        raise ValueError("El archivo no parece ser WAV, MP3, OGG, FLAC, WebM o M4A válido.")

    @classmethod
    def _decode_audio(cls, encoded: str) -> bytes:
        if not isinstance(encoded, str) or not encoded or len(encoded) > 20_000_000:
            raise ValueError("El audio está vacío o supera el límite de tamaño.")
        try:
            raw = base64.b64decode(encoded, validate=True)
        except Exception as exc:
            raise ValueError("El audio Base64 no es válido.") from exc
        if len(raw) > 15 * 1024 * 1024:
            raise ValueError("El audio supera el límite de 15 MB.")
        cls._audio_extension(raw)
        return raw

    @staticmethod
    def _language_code(language: str) -> str:
        if not isinstance(language, str) or not re.fullmatch(r"[a-zA-Z]{2,3}(?:-[a-zA-Z]{2})?", language.strip()):
            raise ValueError("El idioma debe ser un código válido, como es, en o es-PE.")
        return language.strip().split("-")[0].lower()

    def transcribe(self, audio_base64: str, language: str = "es") -> dict[str, Any]:
        if not self.enabled_stt:
            raise RuntimeError("El reconocimiento local está desactivado. Habilita voice.local_stt_enabled.")
        language_code = self._language_code(language)
        audio = self._decode_audio(audio_base64)
        extension = self._audio_extension(audio)
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise RuntimeError("Falta faster-whisper. Instala requirements-voice-local.txt.") from exc
        with self._lock:
            if self._whisper is None:
                self._whisper = WhisperModel(
                    self.whisper_model_name, device=self.whisper_device,
                    compute_type=self.whisper_compute_type,
                )
            with tempfile.TemporaryDirectory(prefix="jarvis_voice_") as folder:
                source = Path(folder) / f"input_audio{extension}"
                source.write_bytes(audio)
                try:
                    segments, info = self._whisper.transcribe(
                        str(source), language=language_code, beam_size=5,
                        vad_filter=True, condition_on_previous_text=False,
                    )
                    # Consume the iterator while holding the lock: faster-whisper models
                    # are not assumed to be safe for concurrent generator inference.
                    parts = [str(segment.text).strip() for segment in segments
                             if getattr(segment, "text", "").strip()]
                except Exception as exc:
                    raise RuntimeError(f"El motor de reconocimiento local falló ({type(exc).__name__}).") from exc
            text = " ".join(parts).strip()
            return {"text": text[:30000], "language": getattr(info, "language", language_code),
                    "provider": "faster-whisper-local", "audio_saved": False}

    def synthesize(self, text: str) -> dict[str, str]:
        if not self.enabled_tts:
            raise RuntimeError("La síntesis local está desactivada. Habilita voice.local_tts_enabled.")
        if not isinstance(text, str):
            raise ValueError("El texto debe ser una cadena.")
        text = text.strip()
        if not text or len(text) > 5000 or not any(char.isalnum() for char in text):
            raise ValueError("El texto debe contener entre 1 y 5000 caracteres legibles.")
        executable = shutil.which(self.piper_executable)
        if not executable:
            raise RuntimeError("No se encontró Piper. Instala requirements-voice-local.txt o configura piper_executable.")
        if not self.piper_model.is_file() or self.piper_model.is_symlink():
            raise RuntimeError("No se encontró un modelo Piper local válido.")
        with self._lock, tempfile.TemporaryDirectory(prefix="jarvis_tts_") as folder:
            output = Path(folder) / "speech.wav"
            try:
                result = subprocess.run(
                    [executable, "--model", str(self.piper_model), "--output_file", str(output)],
                    input=text, capture_output=True, text=True, timeout=90, check=False, shell=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError("Piper superó el límite de 90 segundos.") from exc
            if result.returncode != 0 or not output.is_file() or output.is_symlink():
                raise RuntimeError("Piper no pudo generar el audio. Revisa el modelo y su configuración.")
            data = output.read_bytes()
            if (len(data) <= 44 or data[:4] != b"RIFF" or data[8:12] != b"WAVE"
                    or len(data) > 15 * 1024 * 1024):
                raise RuntimeError("Piper generó un WAV RIFF/WAVE no válido o demasiado grande.")
            encoded = base64.b64encode(data).decode("ascii")
        return {"audio_base64": encoded, "mime_type": "audio/wav", "provider": "piper-local"}
