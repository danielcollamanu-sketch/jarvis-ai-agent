"""Logging de producción: rotación acotada + JSON opcional + request-id.

Un proceso serio no deja crecer un log sin límite. Este módulo configura
el logger raíz UNA sola vez (reconfigurar sustituye los handlers propios
sin duplicar líneas) con un `RotatingFileHandler` acotado por
`JARVIS_LOG_MAX_MB`/`JARVIS_LOG_BACKUPS`, nivel por `JARVIS_LOG_LEVEL` y
formato texto (humano, por defecto) o JSON (por defecto en producción,
pensado para agregadores). El `request_id` viaja en una ContextVar que
rellena el middleware HTTP, de modo que cada línea sabe a qué petición
corresponde. Nunca se registran cuerpos de petición ni secretos: solo
metadatos (método, ruta, estado, duración).
"""
from __future__ import annotations

import json
import logging
import logging.handlers
import os
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

request_id_var: ContextVar[str] = ContextVar("jarvis_request_id", default="-")

LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
FORMATS = ("text", "json")
_MANAGED_ATTR = "_jarvis_managed"


def parse_level(raw: Any, default: str = "INFO") -> str:
    value = str(raw or "").strip().upper()
    return value if value in LEVELS else default


def parse_format(raw: Any, default: str = "text") -> str:
    value = str(raw or "").strip().lower()
    return value if value in FORMATS else default


def _bounded_int(raw: Any, default: int, low: int, high: int) -> int:
    try:
        value = int(float(raw))  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        return default
    return value if low <= value <= high else default


class JsonFormatter(logging.Formatter):
    """Una línea JSON por evento: ts, level, logger, message, request_id."""

    def format(self, record: logging.LogRecord) -> str:  # noqa: A003 - API de logging
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id_var.get(),
        }
        if record.exc_info and record.exc_info[0] is not None:
            payload["error"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def log_settings_from_env(environ: Any = None, default_format: str = "text") -> dict[str, Any]:
    """Lee JARVIS_LOG_* con tolerancia total (nunca rompe el arranque)."""
    env = os.environ if environ is None else environ
    return {
        "level": parse_level(env.get("JARVIS_LOG_LEVEL"), "INFO"),
        "format": parse_format(env.get("JARVIS_LOG_FORMAT"), default_format),
        "max_bytes": _bounded_int(env.get("JARVIS_LOG_MAX_MB"), 5, 1, 100) * 1024 * 1024,
        "backups": _bounded_int(env.get("JARVIS_LOG_BACKUPS"), 5, 0, 20),
    }


def configure_logging(
    *,
    level: str = "INFO",
    fmt: str = "text",
    log_file: str | Path | None = None,
    max_bytes: int = 5 * 1024 * 1024,
    backups: int = 5,
) -> Path | None:
    """Configura el logger raíz de forma idempotente. Devuelve el log o None."""
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, _MANAGED_ATTR, False):
            root.removeHandler(handler)
            try:
                handler.close()
            except Exception:
                pass
    formatter: logging.Formatter
    if parse_format(fmt) == "json":
        formatter = JsonFormatter()
    else:
        formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    resolved: Path | None = None
    if log_file:
        resolved = Path(log_file)
        resolved.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.handlers.RotatingFileHandler(
            resolved, maxBytes=max(1024, int(max_bytes)),
            backupCount=max(0, int(backups)), encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        setattr(file_handler, _MANAGED_ATTR, True)
        root.addHandler(file_handler)
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    setattr(stream_handler, _MANAGED_ATTR, True)
    root.addHandler(stream_handler)
    root.setLevel(parse_level(level))
    return resolved
