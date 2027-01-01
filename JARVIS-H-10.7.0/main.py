"""Punto de entrada operativo de JARVIS-H (edición producción).

Uso:
    python main.py                 Arranca el servidor (uvicorn).
    python main.py --doctor        Preflight de despliegue sin arrancar:
                                   configuración, dependencias, directorios,
                                   integridad SQLite y (con --llm) el LLM.
    python main.py --doctor --json Informe del doctor en JSON (para CI/scripts).
    python main.py --version       Versión y edición.

El arranque valida la configuración antes de abrir el puerto: en
producción (JARVIS_ENV=production) se rechazan los hosts de preview y el
enlace fuera de loopback sin JARVIS_API_TOKEN. Sin variables, el
comportamiento histórico se conserva: loopback 127.0.0.1:8000.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import uvicorn

# Consola en Windows (cp1252 por defecto): fuerza UTF-8 para que el doctor,
# --version y los mensajes en español no revienten con UnicodeEncodeError
# ni salgan con mojibake. En Linux/macOS no cambia nada (ya es UTF-8).
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError, ValueError):
        pass

from core.settings import (
    APP_EDITION,
    environment_name,
    get_config,
    resolve_bind,
    validate_runtime_config,
)


def _run_doctor(argv: list[str]) -> int:
    from core.ops.doctor import run_doctor

    report = run_doctor(
        check_llm="--llm" in argv,
        check_bind="--bind" in argv,
    )
    strict = "--strict" in argv
    failed = report["summary"]["error"] > 0 or (
        strict and report["summary"]["warn"] > 0)
    if "--json" in argv:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        marks = {"ok": "OK  ", "warn": "AVISO", "error": "ERROR", "skip": "OMITIDO"}
        print(f"JARVIS-H v{report['version']} · edición {APP_EDITION} · "
              f"entorno {report['environment']}")
        for item in report["checks"]:
            print(f"[{marks.get(item['status'], '?'):7}] {item['label']}: {item['detail']}")
        s = report["summary"]
        print(f"Resumen: {s['ok']} ok · {s['warn']} avisos · "
              f"{s['error']} errores · {s['skip']} omitidos")
        print("Resultado: " + ("NO APTO para arrancar" if report["summary"]["error"]
                                else "apto (revisa los avisos)" if s["warn"] else "apto sin avisos"))
    return 1 if failed else 0


if __name__ == "__main__":
    _argv = sys.argv[1:]

    # El doctor se ejecuta antes de cargar config.yaml desde el entrypoint:
    # así puede informar sobre YAML roto en lugar de morir durante el import.
    if "--doctor" in _argv or "--check" in _argv:
        raise SystemExit(_run_doctor(_argv))

    if "--version" in _argv:
        try:
            config = get_config("config/config.yaml")
            app_cfg = config.get("app", {}) if isinstance(config, dict) else {}
            version = str(app_cfg.get("version") or "unknown") if isinstance(app_cfg, dict) else "unknown"
        except Exception:
            version_path = Path(__file__).resolve().parent / "VERSION"
            version = version_path.read_text(encoding="utf-8").strip() if version_path.is_file() else "unknown"
        print(f"JARVIS-H {version} (edición {APP_EDITION})")
        raise SystemExit(0)

    try:
        config = get_config("config/config.yaml")
    except Exception as exc:
        print(f"No se pudo cargar config/config.yaml ({type(exc).__name__}): {exc}", file=sys.stderr)
        print("Ejecuta «python main.py --doctor» para ver el diagnóstico completo.", file=sys.stderr)
        raise SystemExit(2)

    app_cfg = config.get("app", {}) if isinstance(config, dict) else {}
    if not isinstance(app_cfg, dict):
        app_cfg = {}

    issues = validate_runtime_config(config)
    if issues:
        print("Configuración no válida; el servicio no arranca:", file=sys.stderr)
        for issue in issues:
            print(f"  - {issue}", file=sys.stderr)
        print("Ejecuta «python main.py --doctor» para ver el diagnóstico completo.",
              file=sys.stderr)
        raise SystemExit(2)

    host, port = resolve_bind(config)
    log_level = str(
        os.environ.get("JARVIS_LOG_LEVEL") or app_cfg.get("log_level", "info")
    ).lower()
    print(f"JARVIS-H {app_cfg.get('version', 'unknown')} · {APP_EDITION} · "
          f"{environment_name()} · http://{host}:{port}")
    uvicorn.run(
        "backend.main:app",
        host=host,
        port=port,
        reload=False,
        log_level=log_level,
        timeout_graceful_shutdown=30,
    )
