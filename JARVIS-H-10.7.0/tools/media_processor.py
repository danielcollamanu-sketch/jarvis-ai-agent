from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
from pathlib import Path
from typing import Any

from core.settings import PROJECT_ROOT


class MediaError(ValueError):
    pass


class MediaProcessor:
    """Bounded FFmpeg wrapper with strict workspace containment and safe defaults."""

    AUDIO = {"wav", "mp3", "ogg", "flac", "m4a", "aac"}
    VIDEO = {"mp4", "mkv", "mov", "webm", "avi"}
    INPUTS = AUDIO | VIDEO
    OUTPUTS = {"wav", "mp3", "ogg", "mp4", "webm"}
    MAX_INPUT_BYTES = 30 * 1024 * 1024
    MAX_OUTPUT_BYTES = 500 * 1024 * 1024
    MAX_DURATION_SECONDS = 60 * 60

    def __init__(self, uploads: Path | None = None, exports: Path | None = None) -> None:
        self.uploads = self._prepare_root(uploads or PROJECT_ROOT / "workspace" / "uploads")
        self.exports = self._prepare_root(exports or PROJECT_ROOT / "workspace" / "exports" / "media")

    @staticmethod
    def _prepare_root(value: Path) -> Path:
        raw = Path(value).expanduser()
        if not raw.is_absolute():
            raw = PROJECT_ROOT / raw
        raw = Path(os.path.abspath(raw))
        # Reject symlinked path components; resolving first would hide the link itself.
        for part in (raw, *raw.parents):
            if part.exists() and part.is_symlink():
                raise MediaError("La carpeta multimedia no puede contener enlaces simbólicos.")
        raw.mkdir(parents=True, exist_ok=True)
        resolved = raw.resolve(strict=True)
        if not resolved.is_dir():
            raise MediaError("La ruta multimedia no es una carpeta válida.")
        return resolved

    def _source(self, filename: str) -> Path:
        if (not isinstance(filename, str) or not filename or len(filename) > 180
                or Path(filename).name != filename or filename in {".", ".."}
                or "/" in filename or "\\" in filename or "\x00" in filename):
            raise MediaError("El archivo debe ser un nombre simple dentro de workspace/uploads.")
        path = self.uploads / filename
        try:
            if path.is_symlink() or not path.is_file():
                raise MediaError("No se encontró un archivo regular autorizado.")
            resolved = path.resolve(strict=True)
            resolved.relative_to(self.uploads)
        except (OSError, ValueError) as exc:
            raise MediaError("La ruta del archivo no pertenece al área de importación autorizada.") from exc
        try:
            size = resolved.stat().st_size
        except OSError as exc:
            raise MediaError("No se pudo inspeccionar el archivo multimedia.") from exc
        if size <= 0:
            raise MediaError("El archivo multimedia está vacío.")
        if size > self.MAX_INPUT_BYTES:
            raise MediaError("El medio supera el límite de entrada de 30 MB.")
        if resolved.suffix.lower().lstrip(".") not in self.INPUTS:
            raise MediaError("Extensión multimedia no permitida.")
        return resolved

    def _new_target(self, stem: str, output_format: str) -> Path:
        clean_stem = "".join(ch for ch in stem if ch.isalnum() or ch in "-_ ").strip().replace(" ", "-")[:48]
        target = self.exports / f"{clean_stem or 'media'}-{secrets.token_hex(6)}.{output_format}"
        if target.parent.resolve(strict=True) != self.exports or target.exists() or target.is_symlink():
            raise MediaError("No se pudo reservar un destino de exportación seguro.")
        return target

    def status(self) -> dict[str, Any]:
        return {"ffmpeg": shutil.which("ffmpeg") is not None, "ffprobe": shutil.which("ffprobe") is not None,
                "input_formats": sorted(self.INPUTS), "output_formats": sorted(self.OUTPUTS),
                "audio_extraction": True, "max_input_mb": 30, "max_output_mb": 500,
                "max_duration_minutes": 60}

    def inspect(self, filename: str) -> dict[str, Any]:
        source = self._source(filename)
        probe = shutil.which("ffprobe")
        if not probe:
            raise RuntimeError("ffprobe no está instalado. Instala FFmpeg para inspeccionar medios.")
        try:
            result = subprocess.run(
                [probe, "-v", "error", "-protocol_whitelist", "file,pipe", "-show_entries",
                 "format=format_name,duration,size,bit_rate:stream=codec_type,codec_name,width,height,sample_rate,channels",
                 "-of", "json", str(source)],
                capture_output=True, text=True, timeout=20, check=False, shell=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise MediaError("La inspección superó 20 segundos.") from exc
        if result.returncode != 0:
            raise MediaError("ffprobe no pudo leer el archivo multimedia.")
        try:
            payload = json.loads(result.stdout[:1_000_000])
        except (json.JSONDecodeError, TypeError) as exc:
            raise MediaError("ffprobe devolvió metadatos no válidos.") from exc
        if not isinstance(payload, dict):
            raise MediaError("ffprobe devolvió una estructura inesperada.")
        fmt = payload.get("format", {})
        if not isinstance(fmt, dict):
            fmt = {}
        raw_streams = payload.get("streams", [])
        streams = []
        if isinstance(raw_streams, list):
            for raw in raw_streams[:12]:
                if not isinstance(raw, dict):
                    continue
                streams.append({key: raw.get(key) for key in
                                ("codec_type", "codec_name", "width", "height", "sample_rate", "channels")
                                if isinstance(raw.get(key), (str, int, float)) and not isinstance(raw.get(key), bool)})
        duration = _number(fmt.get("duration"))
        if duration is not None and (duration < 0 or duration > self.MAX_DURATION_SECONDS * 24):
            duration = None
        return {"filename": filename, "format": str(fmt.get("format_name", ""))[:120] or None,
                "duration_seconds": duration, "size_bytes": _integer(fmt.get("size")),
                "bit_rate": _integer(fmt.get("bit_rate")), "streams": streams}

    def convert(self, filename: str, output_format: str) -> dict[str, Any]:
        source = self._source(filename)
        if not isinstance(output_format, str):
            raise MediaError("Formato de salida no permitido.")
        output_format = output_format.lower().lstrip(".")
        if output_format not in self.OUTPUTS:
            raise MediaError("Formato de salida no permitido.")
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("ffmpeg no está instalado. Instala FFmpeg para convertir medios.")
        target = self._new_target(source.stem, output_format)
        command = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                   "-protocol_whitelist", "file,pipe", "-i", str(source)]
        if output_format in {"wav", "mp3", "ogg"}:
            command += ["-map", "0:a:0?", "-vn"]
        command += ["-map_metadata", "-1", "-t", str(self.MAX_DURATION_SECONDS),
                    "-fs", str(self.MAX_OUTPUT_BYTES)]
        if output_format == "wav":
            command += ["-c:a", "pcm_s16le"]
        elif output_format == "mp3":
            command += ["-c:a", "libmp3lame", "-b:a", "192k"]
        elif output_format == "ogg":
            command += ["-c:a", "libvorbis", "-q:a", "5"]
        elif output_format == "mp4":
            command += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-c:a", "aac", "-movflags", "+faststart"]
        elif output_format == "webm":
            command += ["-c:v", "libvpx-vp9", "-deadline", "good", "-cpu-used", "4", "-c:a", "libopus"]
        command.append(str(target))
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=600, check=False, shell=False)
        except subprocess.TimeoutExpired as exc:
            target.unlink(missing_ok=True)
            raise MediaError("La conversión superó el límite de 10 minutos y fue detenida.") from exc
        except OSError as exc:
            target.unlink(missing_ok=True)
            raise MediaError("No se pudo iniciar FFmpeg.") from exc
        if result.returncode != 0 or not target.is_file() or target.is_symlink():
            target.unlink(missing_ok=True)
            raise MediaError("FFmpeg no pudo convertir el archivo: " + str(result.stderr or "")[-300:])
        try:
            target.resolve(strict=True).relative_to(self.exports)
            output_size = target.stat().st_size
        except (OSError, ValueError) as exc:
            target.unlink(missing_ok=True)
            raise MediaError("El destino de exportación salió del área autorizada.") from exc
        if output_size <= 0 or output_size > self.MAX_OUTPUT_BYTES:
            target.unlink(missing_ok=True)
            raise MediaError("El archivo convertido está vacío o supera 500 MB.")
        return {"status": "converted", "filename": target.name, "size_bytes": output_size,
                "download_path": f"/api/media/exports/{target.name}",
                "audio_only": output_format in {"wav", "mp3", "ogg"},
                "source_filename": filename}

    def extract_audio(self, filename: str) -> dict[str, Any]:
        """Extract the first audio stream from an imported audio/video file into WAV."""
        result = self.convert(filename, "wav")
        return {**result, "operation": "audio_extracted", "audio_only": True}


def _number(value: Any) -> float | None:
    try:
        number = float(value)
        return round(number, 3) if number >= 0 and number < float("inf") else None
    except (TypeError, ValueError, OverflowError):
        return None


def _integer(value: Any) -> int | None:
    try:
        number = int(value)
        return number if number >= 0 else None
    except (TypeError, ValueError, OverflowError):
        return None
