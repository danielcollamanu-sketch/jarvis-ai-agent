"""Capacidades del entorno en tiempo de ejecución (v39).

Informes de **solo lectura** sobre el equipo donde corre JARVIS-H:
host/hardware, GPU (CUDA vía torch si está), navegador (Playwright si
está), pila de voz (RVC/XTTS/Piper de Mr. Puzzles), integridad del
proyecto (sintaxis Python/YAML analizada con ``ast``, nunca ejecutada)
y sonda del LLM local acotada a *loopback* (``GET /api/tags``, sin
prompts y sin seguir redirecciones).

Nada de esto descarga modelos ni modifica el proyecto: los informes
no crean carpetas ni escriben archivos. Si falta una pieza opcional,
el informe lo dice en ``warn`` con su detalle; nunca se inventa un
resultado. Lo prueban ``tests/test_145_v39_runtime_capabilities.py``
(adoptado de la tanda recibida, que describía este módulo).
"""
from __future__ import annotations

import ast
import importlib.util
import json
import os
import platform
import shutil
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
_SKIP_DIRS = {".venv", "__pycache__", ".git", "node_modules", "dist",
              "build", ".pytest_cache", "workspace", "data", "runtime"}
_MAX_DETAIL = 220


def _short(text: object) -> str:
    return str(text)[:_MAX_DETAIL]


def _summary(checks: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "check_count": len(checks),
        "ok": sum(1 for c in checks if c.get("status") == "ok"),
        "warn": sum(1 for c in checks if c.get("status") == "warn"),
        "error": sum(1 for c in checks if c.get("status") == "error"),
    }


def _is_file_under(root: Path, raw: object) -> bool:
    if not raw:
        return False
    candidate = Path(str(raw)).expanduser()
    if not candidate.is_absolute():
        candidate = root / candidate
    return candidate.is_file()


# --------------------------------------------------------------- GPU / CUDA

def probe_cuda() -> dict[str, Any]:
    """¿Hay torch y CUDA utilizables? Nunca lanza."""
    spec = importlib.util.find_spec("torch")
    if spec is None:
        return {
            "available": False, "torch_installed": False, "torch_version": None,
            "devices": [], "detail": "PyTorch no está instalado; CUDA no disponible.",
        }
    try:
        import torch  # type: ignore[import-not-found]

        devices: list[str] = []
        if torch.cuda.is_available():
            devices = [str(torch.cuda.get_device_name(i))
                       for i in range(torch.cuda.device_count())]
        available = bool(devices)
        return {
            "available": available, "torch_installed": True,
            "torch_version": str(getattr(torch, "__version__", "") or None),
            "devices": devices,
            "detail": (f"CUDA disponible con {len(devices)} dispositivo(s)."
                       if available else "Torch instalado, pero CUDA no responde."),
        }
    except Exception as exc:  # torch roto a mitad de import: se informa, no se cae
        return {
            "available": False, "torch_installed": True, "torch_version": None,
            "devices": [], "detail": _short(exc),
        }


# --------------------------------------------------------------- navegador

def probe_browser(run_smoke_test: bool = False) -> dict[str, Any]:
    """¿Está Playwright? La prueba de humo (abrir Chromium) es opcional."""
    installed = importlib.util.find_spec("playwright") is not None
    smoke = {"attempted": False, "passed": False, "detail": "No solicitado."}
    if run_smoke_test:
        if not installed:
            smoke = {"attempted": True, "passed": False,
                     "detail": "Playwright no está instalado."}
        else:
            smoke = _browser_smoke_test()
    return {
        "playwright_installed": installed,
        "installed": installed,
        "smoke_test": smoke,
    }


def _browser_smoke_test() -> dict[str, Any]:
    try:
        from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                page.goto("about:blank", timeout=10_000)
            finally:
                browser.close()
        return {"attempted": True, "passed": True, "detail": "Chromium abrió about:blank."}
    except Exception as exc:
        return {"attempted": True, "passed": False, "detail": _short(exc)}


# ------------------------------------------------------------------- voz

def _voice_report(project_root: Path, voice_status: Any) -> dict[str, Any]:
    status = voice_status if isinstance(voice_status, dict) else {}
    paths = status.get("paths") if isinstance(status.get("paths"), dict) else {}

    def present(*keys: str) -> bool:
        for key in keys:
            if key in status:
                return bool(status[key])
        return False

    model_ok = present("model_present") if "model_present" in status else _is_file_under(project_root, paths.get("model"))
    index_ok = present("index_present") if "index_present" in status else _is_file_under(project_root, paths.get("index"))
    xtts_model_ok = (present("xtts_model_present") if "xtts_model_present" in status
                     else _is_file_under(project_root, paths.get("xtts_model")))
    xtts_config_ok = (present("xtts_config_present") if "xtts_config_present" in status
                      else _is_file_under(project_root, paths.get("xtts_config")))
    piper_model_ok = (present("piper_model_present") if "piper_model_present" in status
                      else _is_file_under(project_root, paths.get("piper_model")))
    piper_ready = bool(status.get("piper_ready", piper_model_ok))
    report: dict[str, Any] = {
        "enabled": bool(status.get("enabled", False)),
        "mr_puzzles_enabled": bool(status.get("enabled", status.get("mr_puzzles_enabled", False))),
        "mr_puzzles_ready": bool(status.get("ready", status.get("mr_puzzles_ready", False))),
        "ready": bool(status.get("ready", False)),
        "device": status.get("device"),
        "rvc": {"ready": bool(model_ok and index_ok),
                "model_present": model_ok, "index_present": index_ok},
        "xtts": {"ready": bool(xtts_model_ok and xtts_config_ok),
                 "model_present": xtts_model_ok, "config_present": xtts_config_ok},
        "piper": {"ready": piper_ready, "model_present": piper_model_ok},
    }
    if isinstance(status.get("missing"), list):
        report["missing"] = [_short(item) for item in status["missing"][:12]]
    return report


def _voice_checks(voice: dict[str, Any]) -> list[dict[str, Any]]:
    labels = {"rvc": "Motor RVC (modelo .pth + índice .index)",
              "xtts": "XTTS local (modelo + config.json)",
              "piper": "Piper local (ejecutable + modelo ONNX)"}
    # v44: el aviso nombra la pieza exacta que falta (y qué queda desactivado).
    missing_pieces = {
        "rvc": (("el modelo .pth", "model_present"), ("el índice .index", "index_present")),
        "xtts": (("los pesos de XTTS", "model_present"), ("el config.json de XTTS", "config_present")),
        "piper": (("el modelo ONNX de Piper", "model_present"),),
    }
    checks = []
    for key, label in labels.items():
        sub = voice.get(key) or {}
        ready = bool(sub.get("ready"))
        if ready:
            detail = f"{label}: presente."
        else:
            missing = [name for name, flag in missing_pieces[key] if not sub.get(flag)]
            if missing:
                verb = "faltan" if len(missing) > 1 else "falta"
                detail = (f"{label}: {verb} {' y '.join(missing)}; "
                          "este motor queda desactivado (el resto de la voz sigue).")
            else:
                detail = f"{label}: no configurado; este motor queda desactivado."
        checks.append({
            "id": key,
            "status": "ok" if ready else "warn",
            "detail": detail,
        })
    return checks


def build_voice_preflight(project_root: Any, voice_status: Any = None) -> dict[str, Any]:
    """Preflight de voz: voz + CUDA + audio. Solo lectura, sin generar audio."""
    root = Path(project_root)
    voice = _voice_report(root, voice_status)
    cuda = probe_cuda()
    audio_ok = shutil.which("ffmpeg") is not None or shutil.which("ffprobe") is not None
    checks = [{
        "id": "cuda",
        "status": "ok" if cuda["available"] else "warn",
        "detail": cuda["detail"],
    }]
    checks.extend(_voice_checks(voice))
    checks.append({
        "id": "audio",
        "status": "ok" if audio_ok else "warn",
        "detail": "FFmpeg/ffprobe presente." if audio_ok else "FFmpeg no encontrado en el PATH.",
    })
    return {
        "voice": voice,
        "cuda": cuda,
        "checks": checks,
        "summary": _summary(checks),
        "notes": ["Preflight de solo lectura: no descarga modelos ni genera audio."],
    }


# ------------------------------------------------------------ LLM local

class _NoRedirectHandler(HTTPRedirectHandler):
    """Una redirección 3xx se trata como fallo, nunca se sigue."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102
        return None


def probe_local_llm(config: Any = None) -> dict[str, Any]:
    """Sonda Ollama acotada a loopback: GET /api/tags, sin prompts.

    Si la URL configurada no es loopback (127.0.0.1/localhost/::1) ni
    siquiera se abre la conexión: ``checked`` queda en False.
    """
    cfg = config if isinstance(config, dict) else {}
    ollama = cfg.get("ollama") if isinstance(cfg.get("ollama"), dict) else {}
    base_url = str(ollama.get("base_url") or "http://127.0.0.1:11434/v1")
    host = (urlparse(base_url).hostname or "").lower()
    if host not in _LOOPBACK_HOSTS:
        return {
            "checked": False, "reachable": False, "model_available": False,
            "models": [], "http_status": None, "base_url": base_url,
            "detail": "URL no-loopback rechazada sin tocar la red: la sonda solo "
                      "acepta hosts loopback (127.0.0.1, localhost, ::1).",
        }
    tags_url = base_url.rstrip("/")
    if tags_url.endswith("/v1"):
        tags_url = tags_url[: -len("/v1")]
    tags_url = tags_url + "/api/tags"
    primary = ""
    models_cfg = cfg.get("models") if isinstance(cfg.get("models"), dict) else {}
    if isinstance(models_cfg.get("primary"), str):
        primary = models_cfg["primary"]
    opener = build_opener(_NoRedirectHandler())
    request = Request(tags_url, method="GET", headers={"Accept": "application/json"})
    try:
        with opener.open(request, timeout=1.5) as response:
            http_status = int(getattr(response, "status", 200) or 200)
            payload = json.loads(response.read(262_144))
    except HTTPError as exc:
        return {
            "checked": True, "reachable": False, "model_available": False,
            "models": [], "http_status": int(exc.code), "base_url": base_url,
            "detail": f"El servidor local respondió HTTP {exc.code}; no se siguen redirecciones.",
        }
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        return {
            "checked": True, "reachable": False, "model_available": False,
            "models": [], "http_status": None, "base_url": base_url,
            "detail": _short(exc) or "Sin respuesta del LLM local.",
        }
    models = [str(m.get("name")) for m in (payload.get("models") or [])
              if isinstance(m, dict) and m.get("name")]
    return {
        "checked": True, "reachable": True,
        "model_available": bool(primary and primary in models) or bool(models),
        "models": models, "http_status": http_status, "base_url": base_url,
        "detail": f"Ollama local responde con {len(models)} modelo(s).",
    }


# -------------------------------------------------- integridad del proyecto

def _iter_project_files(root: Path, suffixes: set[str]) -> list[Path]:
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS and not d.startswith(".")]
        for name in filenames:
            if Path(name).suffix.lower() in suffixes:
                found.append(Path(dirpath) / name)
    return sorted(found)


def build_project_integrity_report(project_root: Any) -> dict[str, Any]:
    """Sintaxis Python/YAML del proyecto sin ejecutar código (ast.parse).

    ``ast.parse`` sobre los bytes no escribe ``__pycache__`` ni importa
    los módulos: el código se lee, nunca se ejecuta.
    """
    root = Path(project_root)
    py_errors: list[dict[str, Any]] = []
    py_files = _iter_project_files(root, {".py"}) if root.is_dir() else []
    for path in py_files:
        try:
            ast.parse(path.read_bytes())
        except (SyntaxError, ValueError) as exc:
            py_errors.append({"file": str(path.relative_to(root)), "detail": _short(exc)})

    yaml_files = _iter_project_files(root, {".yml", ".yaml"}) if root.is_dir() else []
    yaml_errors: list[dict[str, Any]] = []
    yaml_available = importlib.util.find_spec("yaml") is not None
    if yaml_available:
        import yaml  # noqa: PLC0415  (opcional: solo para validar sintaxis)

        for path in yaml_files:
            try:
                yaml.safe_load(path.read_text(encoding="utf-8", errors="replace"))
            except Exception as exc:  # yaml.YAMLError y afines
                yaml_errors.append({"file": str(path.relative_to(root)), "detail": _short(exc)})

    checks = [{
        "id": "python_syntax",
        "status": "error" if py_errors else "ok",
        "detail": f"{len(py_files)} archivos Python, {len(py_errors)} con errores de sintaxis.",
    }, {
        "id": "yaml_syntax",
        "status": "error" if yaml_errors else ("ok" if yaml_available else "warn"),
        "detail": (f"{len(yaml_files)} archivos YAML, {len(yaml_errors)} con errores."
                   if yaml_available else "PyYAML no disponible; YAML sin comprobar."),
    }]
    return {
        "root": str(root),
        "python_files": len(py_files),
        "python_errors": len(py_errors),
        "yaml_files": len(yaml_files),
        "yaml_errors": len(yaml_errors),
        "errors": (py_errors + yaml_errors)[:40],
        "checks": checks,
        "summary": _summary(checks),
        "notes": ["Análisis estático (ast.parse / yaml.safe_load): el código del proyecto "
                  "nunca se ejecuta y no se escribe bytecode."],
    }


# ----------------------------------------------------------- informe completo

def _read_version() -> str:
    version_file = Path(__file__).resolve().parents[2] / "VERSION"
    try:
        return version_file.read_text(encoding="utf-8").strip() or "unknown"
    except OSError:
        return "unknown"


def build_environment_report(
    project_root: Any,
    voice_status: Any = None,
    config: Any = None,
    probe_llm: bool = False,
    project_audit: bool = False,
) -> dict[str, Any]:
    """Informe del entorno (solo lectura) con checks ok/warn/error."""
    root = Path(project_root)
    voice = _voice_report(root, voice_status)
    cuda = probe_cuda()
    browser = probe_browser()

    memory_gb = None
    try:
        import psutil  # type: ignore[import-not-found]

        memory_gb = round(psutil.virtual_memory().total / (1024 ** 3), 1)
    except Exception:
        memory_gb = None

    checks: list[dict[str, Any]] = [{
        "id": "cuda",
        "status": "ok" if cuda["available"] else "warn",
        "detail": cuda["detail"],
    }, {
        "id": "browser",
        "status": "ok" if browser["installed"] else "warn",
        "detail": "Playwright instalado." if browser["installed"] else "Playwright no instalado.",
    }]
    checks.extend(_voice_checks(voice))

    report: dict[str, Any] = {
        "host": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "hostname": platform.node(),
            "python_version": platform.python_version(),
        },
        "hardware": {
            "cpu_count": os.cpu_count() or 0,
            "processor": platform.processor() or platform.machine(),
            "memory_gb": memory_gb,
            "cuda": cuda,
        },
        "voice": voice,
        "browser": browser,
        "build": {"version": _read_version()},
        "checks": checks,
        "summary": _summary(checks),
        "notes": ["Informe de solo lectura: no crea carpetas (data/, runtime/) ni modifica el proyecto."],
    }

    if probe_llm:
        llm = probe_local_llm(config)
        report["local_llm"] = llm
        checks.append({
            "id": "local_llm",
            "status": "ok" if llm.get("reachable") else "warn",
            "detail": llm.get("detail", ""),
        })
    if project_audit:
        integrity = build_project_integrity_report(root)
        report["project_integrity"] = integrity
        checks.append({
            "id": "project_python_syntax",
            "status": "error" if integrity["python_errors"] else "ok",
            "detail": (f"{integrity['python_files']} archivos Python, "
                       f"{integrity['python_errors']} errores de sintaxis."),
        })

    report["summary"] = _summary(checks)
    return report
