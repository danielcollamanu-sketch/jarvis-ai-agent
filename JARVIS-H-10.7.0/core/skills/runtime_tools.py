"""v39 toolset: capacidades del entorno como skills seguras.

Cuatro ejecutores de solo lectura sobre ``core.ops.runtime_capabilities``:

- ``runtime_capability_audit``: informe del entorno (host, hardware,
  CUDA, navegador, voz, build) con checks ok/warn/error.
- ``voice_stack_preflight``: estado de la pila de voz Mr. Puzzles
  (RVC/XTTS/Piper) + CUDA + audio, sin generar nada.
- ``local_llm_preflight``: sonda del LLM local acotada a loopback
  (``GET /api/tags``; nunca sale a la red ni envía prompts).
- ``project_integrity_audit``: sintaxis Python/YAML del proyecto
  analizada con ``ast`` (el código nunca se ejecuta).

Revisadas para ``SAFE_AGENT_SKILLS``: ningún ejecutor escribe en disco,
descarga modelos o ejecuta código del proyecto.
"""
from __future__ import annotations

import shutil
from typing import Any

from core.ops.runtime_capabilities import (
    build_environment_report,
    build_project_integrity_report,
    build_voice_preflight,
    probe_local_llm,
)
from core.settings import PROJECT_ROOT


def _voice_status() -> dict[str, Any]:
    """Estado real de Mr. Puzzles si se puede consultar; {} si no."""
    try:
        from voice.rvc_config import mr_puzzles_status

        status = mr_puzzles_status(project_root=PROJECT_ROOT)
        return status if isinstance(status, dict) else {}
    except Exception:
        return {}


def runtime_capability_audit(args: dict[str, Any]) -> dict[str, Any]:
    return build_environment_report(PROJECT_ROOT, voice_status=_voice_status())


def voice_stack_preflight(args: dict[str, Any]) -> dict[str, Any]:
    return build_voice_preflight(PROJECT_ROOT, voice_status=_voice_status())


def local_llm_preflight(args: dict[str, Any]) -> dict[str, Any]:
    config = args.get("config") if isinstance(args.get("config"), dict) else None
    if config is None:
        base_url = str(args.get("base_url") or "http://127.0.0.1:11434/v1")
        model = str(args.get("model") or "llama3:8b")
        config = {"ollama": {"base_url": base_url}, "models": {"primary": model}}
    return probe_local_llm(config)


def project_integrity_audit(args: dict[str, Any]) -> dict[str, Any]:
    report = build_project_integrity_report(PROJECT_ROOT)
    if args.get("node_check"):
        report["node"] = shutil.which("node")
    return report


RUNTIME_SKILL_SPECS = (
    ("runtime_capability_audit", "Auditoría de capacidades del entorno", "Sistema",
     "Informe de solo lectura del equipo: host, hardware, CUDA, navegador, "
     "pila de voz y build, con checks ok/warn/error y su detalle.",
     {}, runtime_capability_audit),
    ("voice_stack_preflight", "Preflight de la pila de voz", "Sistema",
     "Comprueba la voz Mr. Puzzles (RVC, XTTS, Piper), la GPU/CUDA y el "
     "audio disponible, sin descargar modelos ni generar audio.",
     {}, voice_stack_preflight),
    ("local_llm_preflight", "Preflight del LLM local", "Sistema",
     "Sonda Ollama acotada a loopback (127.0.0.1/localhost): GET /api/tags "
     "con timeout corto; nunca sale a la red ni envía prompts.",
     {"model": "llama3:8b"}, local_llm_preflight),
    ("project_integrity_audit", "Auditoría de integridad del proyecto", "Sistema",
     "Analiza la sintaxis de los archivos Python (ast) y YAML del proyecto "
     "sin ejecutarlos; cuenta archivos y errores con su detalle.",
     {"node_check": False}, project_integrity_audit),
)
