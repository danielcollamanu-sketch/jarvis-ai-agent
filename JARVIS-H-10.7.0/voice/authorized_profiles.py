from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.settings import PROJECT_ROOT
from voice.local_voice import LocalVoiceService


class VoiceProfileError(ValueError):
    """Invalid or unauthorized voice profile operation."""


class AuthorizedVoiceProfiles:
    """Optional XTTS adapter guarded by explicit consent and local-only model files.

    A user checkbox is an attestation, not identity verification. The feature refuses
    to infer permission from possession of a downloaded video or audio sample.
    """

    PROFILE_ID = re.compile(r"^[a-z][a-z0-9_-]{1,39}$")
    EXTENSIONS = {".wav", ".mp3", ".ogg", ".flac", ".m4a"}
    LANGUAGES = {"ar", "cs", "de", "en", "es", "fr", "hu", "it", "ja", "ko",
                 "nl", "pl", "pt", "ru", "tr", "zh-cn"}
    MAX_SAMPLE_BYTES = 15 * 1024 * 1024
    MAX_OUTPUT_BYTES = 25 * 1024 * 1024

    def __init__(self, config: dict[str, Any] | None = None,
                 uploads: Path | None = None, store_path: Path | None = None) -> None:
        cfg = (config or {}).get("voice", {})
        self.enabled = cfg.get("voice_clone_enabled", False) is True
        self.model_path = self._configured_path(cfg.get("xtts_model_path", "models/xtts/model.pth"))
        self.config_path = self._configured_path(cfg.get("xtts_config_path", "models/xtts/config.json"))
        self.gpu = cfg.get("xtts_gpu", False) is True
        self.uploads = Path(uploads or PROJECT_ROOT / "workspace" / "uploads").expanduser()
        self.store_path = Path(store_path or PROJECT_ROOT / "data" / "voice_profiles.json")
        self._lock = threading.RLock()
        self._tts = None
        self._profiles = self._load()

    @staticmethod
    def _configured_path(value: Any) -> Path:
        path = Path(str(value)).expanduser()
        return path if path.is_absolute() else PROJECT_ROOT / path

    def _load(self) -> dict[str, dict[str, Any]]:
        try:
            payload = json.loads(self.store_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            return {}
        rows = payload.get("profiles", {}) if isinstance(payload, dict) else {}
        if not isinstance(rows, dict):
            return {}
        clean: dict[str, dict[str, Any]] = {}
        for profile_id, item in rows.items():
            if not isinstance(profile_id, str) or not self.PROFILE_ID.fullmatch(profile_id) or not isinstance(item, dict):
                continue
            filename = item.get("sample_filename")
            digest = item.get("sample_sha256")
            label = item.get("label")
            if (isinstance(filename, str) and Path(filename).name == filename
                    and isinstance(digest, str) and re.fullmatch(r"[a-f0-9]{64}", digest)
                    and isinstance(label, str)):
                clean[profile_id] = {
                    "label": label[:60], "sample_filename": filename,
                    "sample_sha256": digest, "consent_confirmed": item.get("consent_confirmed") is True,
                    "consent_recorded_at": str(item.get("consent_recorded_at", ""))[:40],
                }
        return clean

    def _save_locked(self) -> None:
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.store_path.with_name(self.store_path.name + f".{secrets.token_hex(4)}.tmp")
        try:
            temp.write_text(json.dumps({"schema_version": 1, "profiles": self._profiles},
                                       ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
            temp.replace(self.store_path)
        finally:
            temp.unlink(missing_ok=True)

    def _sample(self, filename: str) -> tuple[Path, str]:
        if (not isinstance(filename, str) or not filename or len(filename) > 180
                or Path(filename).name != filename or filename in {".", ".."}
                or "/" in filename or "\\" in filename or "\x00" in filename):
            raise VoiceProfileError("El audio debe ser un archivo importado con nombre simple.")
        root = Path(self.uploads.expanduser())
        try:
            root_absolute = Path(__import__("os").path.abspath(root))
            if any(part.exists() and part.is_symlink() for part in (root_absolute, *root_absolute.parents)):
                raise VoiceProfileError("La carpeta de importaciones no puede contener enlaces simbólicos.")
            root_resolved = root_absolute.resolve(strict=True)
            source = root_resolved / filename
            if source.is_symlink() or not source.is_file():
                raise VoiceProfileError("No se encontró una muestra de voz regular dentro de workspace/uploads.")
            source = source.resolve(strict=True)
            source.relative_to(root_resolved)
            if source.suffix.lower() not in self.EXTENSIONS:
                raise VoiceProfileError("La muestra debe ser WAV, MP3, OGG, FLAC o M4A.")
            raw = source.read_bytes()
        except VoiceProfileError:
            raise
        except (OSError, ValueError) as exc:
            raise VoiceProfileError("No se pudo acceder de forma segura a la muestra de voz.") from exc
        if not 4096 <= len(raw) <= self.MAX_SAMPLE_BYTES:
            raise VoiceProfileError("La muestra debe tener entre 4 KB y 15 MB.")
        try:
            LocalVoiceService._audio_extension(raw)
        except ValueError as exc:
            raise VoiceProfileError(str(exc)) from exc
        return source, hashlib.sha256(raw).hexdigest()

    def status(self) -> dict[str, Any]:
        model_ready = (self.model_path.is_file() and not self.model_path.is_symlink()
                       and self.config_path.is_file() and not self.config_path.is_symlink())
        try:
            from importlib.util import find_spec
            package_ready = find_spec("TTS") is not None
        except (ImportError, ValueError):
            package_ready = False
        return {"enabled": self.enabled, "engine_installed": package_ready,
                "local_model_ready": model_ready, "loaded": self._tts is not None,
                "profiles": len(self._profiles), "supported_languages": sorted(self.LANGUAGES),
                "note": "La posesión de un audio o vídeo no acredita consentimiento. Se exige confirmación explícita y el modelo local; no se descargan modelos automáticamente."}

    def list_profiles(self) -> list[dict[str, str]]:
        with self._lock:
            result = []
            for profile_id, item in sorted(self._profiles.items()):
                result.append({"id": profile_id, "label": item["label"],
                               "consent_recorded_at": item["consent_recorded_at"]})
            return result

    def register(self, profile_id: str, label: str, sample_filename: str,
                 consent_confirmed: bool) -> dict[str, Any]:
        if not self.enabled:
            raise RuntimeError("La creación de perfiles está desactivada. Habilita voice.voice_clone_enabled.")
        if not isinstance(profile_id, str) or not self.PROFILE_ID.fullmatch(profile_id):
            raise VoiceProfileError("El ID debe usar minúsculas, números, guion o guion bajo.")
        if not isinstance(label, str) or not 1 <= len(label.strip()) <= 60:
            raise VoiceProfileError("El nombre del perfil debe tener entre 1 y 60 caracteres.")
        if consent_confirmed is not True:
            raise PermissionError("Debes confirmar que eres titular de la voz o tienes permiso expreso de su titular.")
        _, digest = self._sample(sample_filename)
        with self._lock:
            if profile_id in self._profiles:
                raise VoiceProfileError("Ese perfil ya existe. Elimínalo antes de reemplazarlo.")
            item = {"label": label.strip(), "sample_filename": sample_filename,
                    "sample_sha256": digest, "consent_confirmed": True,
                    "consent_recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            self._profiles[profile_id] = item
            self._save_locked()
        return {"status": "registered", "id": profile_id, "label": label.strip(),
                "consent_attested": True, "sample_sha256": digest}

    def delete(self, profile_id: str) -> dict[str, Any]:
        with self._lock:
            if profile_id not in self._profiles:
                raise VoiceProfileError("No existe ese perfil.")
            del self._profiles[profile_id]
            self._save_locked()
        # The original imported sample is intentionally retained; removing the profile
        # revokes its use by this feature, without deleting the user's source media.
        return {"status": "deleted", "id": profile_id, "sample_deleted": False}

    def synthesize(self, profile_id: str, text: str, language: str = "es") -> dict[str, str]:
        if not self.enabled:
            raise RuntimeError("La imitación de voz está desactivada. Habilita voice.voice_clone_enabled.")
        if not isinstance(profile_id, str) or not self.PROFILE_ID.fullmatch(profile_id):
            raise VoiceProfileError("ID de perfil no válido.")
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= 1200:
            raise VoiceProfileError("El texto debe tener entre 1 y 1200 caracteres.")
        language = str(language or "").lower()
        if language not in self.LANGUAGES:
            raise VoiceProfileError("El idioma no está admitido por el perfil multilingüe configurado.")
        with self._lock:
            profile = self._profiles.get(profile_id)
            if not isinstance(profile, dict) or profile.get("consent_confirmed") is not True:
                raise PermissionError("El perfil no tiene una autorización registrada.")
            sample, digest = self._sample(profile["sample_filename"])
            if not secrets.compare_digest(digest, profile["sample_sha256"]):
                raise PermissionError("La muestra cambió desde que se registró el consentimiento. Registra el perfil de nuevo.")
            if not (self.model_path.is_file() and not self.model_path.is_symlink()
                    and self.config_path.is_file() and not self.config_path.is_symlink()):
                raise RuntimeError("Faltan los archivos locales del modelo XTTS; JARVIS-H no los descargará automáticamente.")
            try:
                from TTS.api import TTS
            except ImportError as exc:
                raise RuntimeError("Falta Coqui TTS. Instala las dependencias opcionales indicadas en VOICE_CLONE_SETUP.md.") from exc
            if self._tts is None:
                self._tts = TTS(model_path=str(self.model_path), config_path=str(self.config_path),
                                gpu=self.gpu, progress_bar=False)
            with tempfile.TemporaryDirectory(prefix="jarvis_voice_profile_") as folder:
                output = Path(folder) / "generated.wav"
                try:
                    self._tts.tts_to_file(text=text.strip(), speaker_wav=str(sample),
                                          language=language, file_path=str(output))
                except Exception as exc:
                    raise RuntimeError(f"El motor local de voz no pudo sintetizar ({type(exc).__name__}).") from exc
                if not output.is_file() or output.is_symlink():
                    raise RuntimeError("El motor local no produjo un archivo de audio.")
                raw = output.read_bytes()
                if not raw.startswith(b"RIFF") or len(raw) > self.MAX_OUTPUT_BYTES:
                    raise RuntimeError("El motor produjo un WAV no válido o demasiado grande.")
                return {"audio_base64": base64.b64encode(raw).decode("ascii"),
                        "mime_type": "audio/wav", "provider": "xtts-local",
                        "profile_id": profile_id}
