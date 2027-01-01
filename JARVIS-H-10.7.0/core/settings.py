from __future__ import annotations

from pathlib import Path
from typing import Any
import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _load_local_env() -> None:
    """Load simple KEY=VALUE entries from the private project .env file once at import."""
    env_path = PROJECT_ROOT / ".env"
    try:
        lines = env_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key.replace("_", "").isalnum():
            import os
            os.environ.setdefault(key, value)


_load_local_env()


def load_yaml(path: str | Path, default: dict[str, Any] | None = None) -> dict[str, Any]:
    file_path = Path(path)
    if not file_path.is_absolute():
        file_path = PROJECT_ROOT / file_path
    if not file_path.exists():
        return default.copy() if default else {}
    with file_path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ValueError(f"La configuración {file_path} debe contener un objeto YAML.")
    return data


def resolve_project_path(path: str | Path) -> Path:
    candidate = Path(path).expanduser()
    if not candidate.is_absolute():
        candidate = PROJECT_ROOT / candidate
    return candidate.resolve()


def get_config(config_path: str | Path = "config/config.yaml") -> dict[str, Any]:
    return load_yaml(config_path)


# --------------------------------------------------------- validación producción

APP_EDITION = "production"

_ENVIRONMENTS = ("development", "production")
_LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "[::1]", ""})


def environment_name(environ: Any = None) -> str:
    """`production` solo si JARVIS_ENV lo declara; el resto es desarrollo."""
    import os
    env = os.environ if environ is None else environ
    raw = str(env.get("JARVIS_ENV", "") or "").strip().lower()
    if raw in ("production", "prod"):
        return "production"
    return "development"


def is_loopback_host(host: Any) -> bool:
    return str(host or "").strip().lower() in _LOOPBACK_HOSTS


def resolve_bind(config: dict[str, Any] | None = None, environ: Any = None) -> tuple[str, int]:
    """Host/puerto efectivos: variable de entorno > YAML > loopback:8000."""
    import os
    env = os.environ if environ is None else environ
    app_cfg = (config or {}).get("app", {}) if isinstance(config, dict) else {}
    host = str(env.get("JARVIS_HOST") or app_cfg.get("host") or "").strip()
    if not host:
        # v55: con la vista previa optada (JARVIS_ALLOW_PREVIEW_HOSTS=1) y sin
        # host explícito, enlazar a 0.0.0.0 para que el proxy de
        # previsualización conecte aunque falte JARVIS_HOST al reiniciar.
        host = "0.0.0.0" if str(env.get("JARVIS_ALLOW_PREVIEW_HOSTS", "")).strip() == "1" else "127.0.0.1"
    raw_port = env.get("JARVIS_PORT") or app_cfg.get("port", 8000)
    try:
        port = int(float(raw_port))  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        port = 8000
    return host, port


def validate_runtime_config(config: dict[str, Any] | None = None, environ: Any = None) -> list[str]:
    """Problemas que impedirían un arranque serio. Lista vacía = válido.

    En desarrollo conserva el comportamiento histórico (loopback por
    defecto, preview opt-in permitido). En producción además: nada de
    hosts de preview, token obligatorio si se enlaza fuera de loopback y
    variables JARVIS_LOG_* dentro de rango.
    """
    import os
    env = os.environ if environ is None else environ
    cfg = config if isinstance(config, dict) else {}
    app_cfg = cfg.get("app", {}) if isinstance(cfg.get("app", {}), dict) else {}
    issues: list[str] = []

    raw_env = str(env.get("JARVIS_ENV", "") or "").strip().lower()
    if raw_env and raw_env not in ("development", "dev", "production", "prod"):
        issues.append(f"JARVIS_ENV debe ser development o production (recibido: {raw_env!r}).")
    production = environment_name(env) == "production"

    host_raw = env.get("JARVIS_HOST") or app_cfg.get("host", "127.0.0.1")
    host = str(host_raw or "").strip()
    if not host:
        issues.append("El host de enlace está vacío.")
    elif any(ch.isspace() for ch in host):
        issues.append("El host de enlace no debe contener espacios.")

    raw_port = env.get("JARVIS_PORT") or app_cfg.get("port", 8000)
    try:
        port = int(float(raw_port))  # type: ignore[arg-type]
        if isinstance(raw_port, bool) or not 1 <= port <= 65535:
            issues.append(f"El puerto debe ser un entero entre 1 y 65535 (recibido: {raw_port!r}).")
    except (TypeError, ValueError, OverflowError):
        issues.append(f"El puerto no es un número válido: {raw_port!r}.")

    log_level = str(env.get("JARVIS_LOG_LEVEL") or app_cfg.get("log_level", "INFO")).strip().upper()
    if log_level not in _LOG_LEVELS:
        issues.append(f"El nivel de log debe ser uno de {_LOG_LEVELS} (recibido: {log_level!r}).")
    log_format = str(env.get("JARVIS_LOG_FORMAT", "") or "").strip().lower()
    if log_format and log_format not in ("text", "json"):
        issues.append("JARVIS_LOG_FORMAT debe ser text o json.")
    for var, low, high in (("JARVIS_LOG_MAX_MB", 1, 100), ("JARVIS_LOG_BACKUPS", 0, 20)):
        raw = env.get(var)
        if raw not in (None, ""):
            try:
                value = int(float(raw))  # type: ignore[arg-type]
                if not low <= value <= high:
                    issues.append(f"{var} debe estar entre {low} y {high}.")
            except (TypeError, ValueError, OverflowError):
                issues.append(f"{var} debe ser un entero entre {low} y {high}.")

    preview_on = str(env.get("JARVIS_ALLOW_PREVIEW_HOSTS", "")).strip() == "1"
    if production and preview_on:
        issues.append("JARVIS_ALLOW_PREVIEW_HOSTS no está permitido en producción.")
    if production and host and not is_loopback_host(host):
        token = str(env.get("JARVIS_API_TOKEN", "") or "").strip()
        if not token:
            issues.append(
                "En producción, enlazar fuera de loopback exige JARVIS_API_TOKEN "
                "(o enlaza solo a 127.0.0.1 tras un reverse proxy)."
            )
    return issues
