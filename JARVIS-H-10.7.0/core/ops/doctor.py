"""Preflight de producción (`python main.py --doctor`).

Comprueba, sin arrancar el servidor ni tocar estado, lo que un despliegue
serio verifica antes de abrir el puerto: versión de Python, dependencias
base importables, configuración válida para el entorno, directorios
escribibles, integridad rápida (PRAGMA quick_check) de las bases SQLite
existentes, espacio en disco, coincidencia VERSION↔config, y —solo con
`--llm`— que el proveedor LLM responda. Cada chequeo devuelve estado
`ok|warn|error|skip` con un detalle corto y accionable. El proceso sale
con código 1 si hay errores (o con `--strict`, si hay avisos).

Nada de esta función crea bases ni escribe archivos de proyecto: abre las
SQLite en modo solo-lectura y la sonda LLM es un GET acotado con timeout.
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import socket
import sqlite3
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from core.settings import (
    PROJECT_ROOT,
    environment_name,
    get_config,
    resolve_bind,
    validate_runtime_config,
)

# v44: obligatorias (sin ellas no arranca el servidor) vs opcionales
# (degradan una función y lo dicen con precisión, sin tumbar el doctor).
_REQUIRED_DEPS = ("fastapi", "uvicorn", "yaml", "pydantic")
_OPTIONAL_DEPS = {
    "openai": "sin él no hay chat con el modelo (Ollama); el modo local y las herramientas del panel sí funcionan",
    "psutil": "sin él, el diagnóstico del sistema y el consumo del observador quedan degradados",
}
_MIN_PYTHON = (3, 11)
_MIN_FREE_BYTES = 256 * 1024 * 1024


def _check(check_id: str, label: str, status: str, detail: str) -> dict[str, str]:
    return {"id": check_id, "label": label, "status": status, "detail": detail}


def _check_databases(data_dir: Path) -> dict[str, str]:
    databases = sorted(data_dir.glob("*.db")) if data_dir.is_dir() else []
    if not databases:
        return _check("databases", "Bases SQLite", "skip",
                      "Sin bases todavía; se crearán al primer arranque.")
    problems: list[str] = []
    warnings: list[str] = []
    for db_path in databases[:50]:
        try:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=1.0)
            try:
                row = conn.execute("PRAGMA quick_check").fetchone()
            finally:
                conn.close()
        except sqlite3.OperationalError as exc:
            warnings.append(f"{db_path.name}: no verificable ({type(exc).__name__})")
            continue
        except sqlite3.Error as exc:
            problems.append(f"{db_path.name}: dañada ({type(exc).__name__})")
            continue
        if not row or str(row[0]).lower() != "ok":
            problems.append(f"{db_path.name}: quick_check devolvió {row!r}")
    if problems:
        return _check("databases", "Bases SQLite", "error", "; ".join(problems[:3]))
    detail = f"{len(databases)} base(s) superaron quick_check."
    if warnings:
        return _check("databases", "Bases SQLite", "warn",
                      detail + " Avisos: " + "; ".join(warnings[:2]))
    return _check("databases", "Bases SQLite", "ok", detail)


def _check_llm(config: dict[str, Any], timeout: float) -> dict[str, str]:
    ollama = config.get("ollama", {}) if isinstance(config.get("ollama", {}), dict) else {}
    base_url = str(ollama.get("base_url", "http://127.0.0.1:11434/v1")).rstrip("/")
    models_url = base_url if base_url.endswith("/models") else base_url + "/models"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        request = urllib.request.Request(models_url, headers={"Accept": "application/json"})
        with opener.open(request, timeout=max(0.2, float(timeout))) as response:
            status = int(getattr(response, "status", 0) or 0)
        if 200 <= status < 300:
            return _check("llm_endpoint", "Proveedor LLM", "ok",
                          f"Responde en {base_url} (HTTP {status}).")
        return _check("llm_endpoint", "Proveedor LLM", "warn",
                      f"HTTP {status} en {base_url}.")
    except Exception as exc:  # red caída, timeout, URL inválida: el agente degrada, no muere
        return _check("llm_endpoint", "Proveedor LLM", "warn",
                      f"Sin respuesta en {base_url} ({type(exc).__name__}); "
                      "el chat responderá en modo degradado hasta configurarlo.")


def run_doctor(
    *,
    project_root: str | Path | None = None,
    config: dict[str, Any] | None = None,
    environ: Any = None,
    check_llm: bool = False,
    llm_timeout: float = 2.0,
    check_bind: bool = False,
) -> dict[str, Any]:
    """Ejecuta el preflight y devuelve el informe (sin efectos laterales)."""
    env = os.environ if environ is None else environ
    root = Path(project_root) if project_root else PROJECT_ROOT
    cfg = get_config(root / "config" / "config.yaml") if config is None else config
    environment = environment_name(env)
    checks: list[dict[str, str]] = []

    version_tuple = tuple(sys.version_info[:3])
    if version_tuple >= _MIN_PYTHON:
        checks.append(_check("python_version", "Versión de Python", "ok",
                             f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro} "
                             f"(mínimo {_MIN_PYTHON[0]}.{_MIN_PYTHON[1]})."))
    else:
        checks.append(_check("python_version", "Versión de Python", "error",
                             f"Python {version_tuple[0]}.{version_tuple[1]} es menor que "
                             f"{_MIN_PYTHON[0]}.{_MIN_PYTHON[1]}; actualiza el intérprete."))

    missing_required = [name for name in _REQUIRED_DEPS if importlib.util.find_spec(name) is None]
    missing_optional = [name for name in _OPTIONAL_DEPS if importlib.util.find_spec(name) is None]
    if missing_required:
        checks.append(_check("dependencies", "Dependencias base", "error",
                             "Faltan obligatorias: " + ", ".join(missing_required) +
                             ". Instala con: pip install -r requirements.txt"))
    elif missing_optional:
        detail_bits = [f"{name} ({_OPTIONAL_DEPS[name]})" for name in missing_optional]
        checks.append(_check("dependencies", "Dependencias opcionales", "warn",
                             "Faltan opcionales: " + "; ".join(detail_bits) +
                             ". Instala con: pip install -r requirements.txt (opcional)."))
    else:
        checks.append(_check("dependencies", "Dependencias base", "ok",
                             "fastapi, uvicorn, yaml, pydantic, openai y psutil importables."))

    issues = validate_runtime_config(cfg, env)
    if issues:
        checks.append(_check("config", "Configuración", "error", " ".join(issues)))
    else:
        host, port = resolve_bind(cfg, env)
        checks.append(_check("config", "Configuración", "ok",
                             f"Entorno {environment}; enlace {host}:{port}."))

    for label, dirname in (("Directorio de datos", "data"), ("Directorio workspace", "workspace")):
        target = root / dirname
        present = target.is_dir()
        writable = os.access(target if present else root, os.W_OK)
        if present and writable:
            checks.append(_check(f"dir_{dirname}", label, "ok", f"{target} existe y es escribible."))
        elif not present and writable:
            checks.append(_check(f"dir_{dirname}", label, "warn",
                                 f"{target} no existe; se creará en el primer arranque."))
        else:
            checks.append(_check(f"dir_{dirname}", label, "error",
                                 f"{target} no es escribible; el servicio fallará al persistir."))

    checks.append(_check_databases(root / "data"))

    try:
        free = shutil.disk_usage(root).free
        status = "ok" if free >= _MIN_FREE_BYTES else "warn"
        checks.append(_check("disk_space", "Espacio en disco", status,
                             f"{free / (1024 * 1024):.0f} MB libres (mínimo recomendado 256 MB)."))
    except OSError as exc:
        checks.append(_check("disk_space", "Espacio en disco", "warn",
                             f"No se pudo medir ({type(exc).__name__})."))

    version_file = root / "VERSION"
    file_version = version_file.read_text(encoding="utf-8").strip() if version_file.exists() else ""
    config_version = str((cfg.get("app", {}) or {}).get("version", "")).strip() if isinstance(cfg.get("app", {}), dict) else ""
    if file_version and config_version and file_version == config_version:
        checks.append(_check("version_match", "Versión declarada", "ok",
                             f"VERSION y config.yaml coinciden ({file_version})."))
    elif file_version and config_version:
        checks.append(_check("version_match", "Versión declarada", "warn",
                             f"VERSION={file_version} pero config.yaml dice {config_version}; unifica antes de desplegar."))
    else:
        checks.append(_check("version_match", "Versión declarada", "warn",
                             "Falta VERSION o app.version en config.yaml."))

    checks.append(_check("environment", "Modo de despliegue",
                         "ok" if environment == "production" else "warn",
                         "Producción activa: sin preview, docs cerradas salvo JARVIS_ENABLE_DOCS=1."
                         if environment == "production" else
                         "Desarrollo (JARVIS_ENV no es production): loopback por defecto; "
                         "para un despliegue real usa JARVIS_ENV=production."))

    # Voz Mr. Puzzles (RVC): opcional; solo preocupa si está activada a medias.
    try:
        from voice.rvc_config import mr_puzzles_status
        voice_status = mr_puzzles_status(cfg, env, root)
    except Exception as exc:  # el doctor nunca muere por un chequeo opcional
        voice_status = {"enabled": False, "ready": False, "missing": [type(exc).__name__]}
    if not voice_status.get("enabled"):
        checks.append(_check("mr_puzzles_voice", "Voz Mr. Puzzles (RVC)", "skip",
                             "Desactivada; habilítala con voice.mr_puzzles.enabled "
                             "o MR_PUZZLES_VOICE_ENABLED=1 (docs/V27_MR_PUZZLES_VOICE.md)."))
    elif voice_status.get("ready"):
        checks.append(_check("mr_puzzles_voice", "Voz Mr. Puzzles (RVC)", "ok",
                             "Motor, modelo y TTS local presentes: puede sintetizar."))
    else:
        checks.append(_check("mr_puzzles_voice", "Voz Mr. Puzzles (RVC)", "warn",
                             "Activada pero incompleta. Falta: "
                             + "; ".join(voice_status.get("missing") or ["piezas por determinar"])
                             + "."))

    if check_llm:
        checks.append(_check_llm(cfg, llm_timeout))
    else:
        checks.append(_check("llm_endpoint", "Proveedor LLM", "skip",
                             "No comprobado; ejecuta con --llm para sondar el endpoint."))

    if check_bind:
        host, port = resolve_bind(cfg, env)
        probe_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
        sock = socket.socket(socket.AF_INET6 if ":" in probe_host and not probe_host.startswith("[") else socket.AF_INET,
                             socket.SOCK_STREAM)
        try:
            sock.bind((probe_host.strip("[]"), port))
            checks.append(_check("bind_port", "Puerto libre", "ok", f"{host}:{port} disponible."))
        except OSError as exc:
            checks.append(_check("bind_port", "Puerto libre", "error",
                                 f"No se puede enlazar {host}:{port} ({type(exc).__name__})."))
        finally:
            sock.close()
    else:
        checks.append(_check("bind_port", "Puerto libre", "skip",
                             "No comprobado; ejecuta con --bind para probar el enlace."))

    summary = {"ok": 0, "warn": 0, "error": 0, "skip": 0}
    for item in checks:
        summary[item["status"]] = summary.get(item["status"], 0) + 1
    return {
        "ok": summary["error"] == 0,
        "environment": environment,
        "version": file_version or config_version or "unknown",
        "checks": checks,
        "summary": summary,
    }
