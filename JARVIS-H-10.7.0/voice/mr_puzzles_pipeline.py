"""Pipeline completo de voz Mr. Puzzles: texto → TTS local → RVC → WAV.

Adaptado del paquete aportado por el usuario e integrado con la
configuración de JARVIS-H (`voice.mr_puzzles` en config.yaml + variables
de entorno) y con sus límites habituales: texto acotado, temporales
fuera del workspace público, salida solo en el directorio de trabajo
configurado y retención acotada de los WAV generados. La síntesis es
síncrona y pesada: el backend la ejecuta en threadpool con su propio
rate-limit; `aspeak` existe para consumidores asyncio.

La emoción (estado facial actual) desplaza el pitch ±2 semitonos como
máximo dentro del rango permitido (-12..12): un gesto expresivo, no una
imitación nueva.
"""
from __future__ import annotations

import asyncio
import secrets
import threading
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from .player import play_wav
from .rvc_config import VoiceConfig, mr_puzzles_status
from .rvc_engine import RVCConverter, VoiceEngineError
from .tts_engine import LocalXTTS, synthesize_with_piper

MAX_TEXT_CHARS = 1000
_KEEP_WAVS = 20

EMOTION_PITCH: dict[str, int] = {
    "neutral": 0, "calm": 0,
    "curious": 1, "confident": 1, "proud": 1,
    "excited": 2, "happy": 2, "playful": 2, "cheerful": 2,
    "concern": -1, "concerned": -1, "empathetic": -1, "sad": -1,
}


class MrPuzzlesVoice:
    """Text → XTTS/Piper local → RVC (modelo Mr. Puzzles) → WAV final."""

    def __init__(self, config: dict[str, Any] | None = None, environ: Any = None,
                 voice_config: VoiceConfig | None = None):
        self.app_config: dict[str, Any] = config if isinstance(config, dict) else {}
        self.config = voice_config or VoiceConfig.from_config(self.app_config, environ)
        self.rvc = RVCConverter(self.config)
        self._tts: LocalXTTS | None = None
        self._lock = threading.Lock()

    def status(self) -> dict[str, Any]:
        return mr_puzzles_status(self.app_config, voice_config=self.config)

    def work_dir(self) -> Path:
        return self.config.resolve(self.config.work_dir)

    def _get_xtts(self) -> LocalXTTS:
        if self._tts is None:
            self._tts = LocalXTTS(
                self.config.language,
                self.config.device,
                model_path=self.config.resolve(self.config.xtts_model_path),
                config_path=self.config.resolve(self.config.xtts_config_path),
            )
        return self._tts

    def _synthesize_base(self, text: str, dest: Path) -> Path:
        reference = self.config.resolve(self.config.reference_wav)
        if reference.is_file():
            try:
                return self._get_xtts().synthesize(text, reference, dest)
            except VoiceEngineError:
                # XTTS no disponible o incompleto: Piper puede hacer la voz base.
                return synthesize_with_piper(
                    text, dest, self.app_config, project_root=self.config.project_root)
        return synthesize_with_piper(
            text, dest, self.app_config, project_root=self.config.project_root)

    def _resolve_output_path(self, output_wav: str | Path | None) -> Path:
        """Resolve an output path while keeping every WAV inside the private work directory."""
        work = self.work_dir().resolve()
        work.mkdir(parents=True, exist_ok=True)
        if output_wav is None:
            return work / f"mr_puzzles_{secrets.token_hex(6)}.wav"

        candidate = Path(output_wav).expanduser()
        if not candidate.is_absolute():
            candidate = work / candidate
        if candidate.is_symlink():
            raise ValueError("La ruta de salida no puede ser un enlace simbólico.")
        if not candidate.name or candidate.name in {".", ".."}:
            raise ValueError("El nombre del archivo de salida no es válido.")
        parent = candidate.parent.resolve()
        try:
            parent.relative_to(work)
        except ValueError as exc:
            raise ValueError(
                "Por seguridad, los WAV de Mr. Puzzles solo pueden guardarse "
                f"dentro de {work}."
            ) from exc
        parent.mkdir(parents=True, exist_ok=True)
        return parent / candidate.name

    def _prune_work_dir(self) -> None:
        work = self.work_dir()
        try:
            wavs = sorted(
                (p for p in work.glob("mr_puzzles_*.wav") if p.is_file()),
                key=lambda p: p.stat().st_mtime, reverse=True)
        except OSError:
            return
        for stale in wavs[_KEEP_WAVS:]:
            try:
                stale.unlink()
            except OSError:
                pass

    def synthesize(self, text: str, output_wav: str | Path | None = None,
                   emotion: str | None = None) -> Path:
        if not isinstance(text, str):
            raise ValueError("El texto debe ser una cadena.")
        clean = text.strip()
        if not clean or len(clean) > MAX_TEXT_CHARS or not any(c.isalnum() for c in clean):
            raise ValueError(
                f"El texto debe contener entre 1 y {MAX_TEXT_CHARS} caracteres legibles.")
        delta = EMOTION_PITCH.get(str(emotion or "").strip().lower(), 0)
        pitch = max(-12, min(12, self.config.pitch + delta))
        with self._lock:
            final = self._resolve_output_path(output_wav)
            with TemporaryDirectory(prefix="jarvis_voice_") as tmp:
                base = Path(tmp)
                source = base / "tts_source.wav"
                converted = base / "mr_puzzles.wav"
                self._synthesize_base(clean, source)
                self.rvc.convert(source, converted, pitch_override=pitch)

                # Escritura atómica: una interrupción no deja un WAV parcial publicado.
                temporary_final = final.with_name(f".{final.name}.{secrets.token_hex(4)}.tmp")
                try:
                    temporary_final.write_bytes(converted.read_bytes())
                    temporary_final.replace(final)
                finally:
                    try:
                        temporary_final.unlink(missing_ok=True)
                    except OSError:
                        pass
        self._prune_work_dir()
        return final

    def speak(self, text: str, emotion: str | None = None) -> Path:
        result = self.synthesize(text, emotion=emotion)
        if self.config.play_audio:
            play_wav(result)
        return result

    async def aspeak(self, text: str, emotion: str | None = None) -> Path:
        return await asyncio.to_thread(self.speak, text, emotion)


__all__ = ["MrPuzzlesVoice", "VoiceEngineError", "MAX_TEXT_CHARS", "EMOTION_PITCH"]
