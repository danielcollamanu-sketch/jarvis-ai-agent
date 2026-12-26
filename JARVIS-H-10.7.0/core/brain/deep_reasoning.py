"""Deep-reasoning scaffolding: decompose -> verify -> self-critique.

A harness (not model weights) that approaches frontier-model behavior on
complex requests: the prompt craft already classifies effort; for the
``deep`` tier this module builds a stricter reasoning brief (plan with
dependencies, check each claim against sources/tools, self-critique and
revise) and a focused verification pass. Everything stays advisory: no
code runs beyond the existing allowlisted tools.
"""
from __future__ import annotations

from typing import Any

DEEP_REASONING_VERSION = "1.0.0"


def deep_reasoning_brief(craft: dict[str, Any]) -> dict[str, Any]:
    """Reasoning contract for the ``deep`` tier: plan, verify, self-critique."""
    plan = craft.get("plan") if isinstance(craft.get("plan"), list) else []
    return {
        "enabled": True,
        "version": DEEP_REASONING_VERSION,
        "method": "decompose_verify_critique",
        "steps": [
            "1) Descompón la petición en subproblemas ordenados; cada paso depende solo de anteriores o es independiente.",
            "2) Resuelve cada paso con la herramienta determinista más simple que lo verifique (no inventes resultados).",
            "3) Verifica cada afirmación clave: si hay fuente o herramienta, compruébala; si no, márcala como suposición explícita.",
            "4) Autocrítica: revisa la respuesta buscando errores, saltos lógicos y afirmaciones sin respaldo; corrige lo que falle antes de responder.",
            "5) Responde con la estructura del plan: conclusión breve, evidencia por paso y límites conocidos.",
        ],
        "plan": plan,
        "token_budget_hint": "asigna la mayor parte al paso más incierto; no repitas texto ya verificado",
        "stop_rule": "si un paso no puede verificarse, dilo y detente en él en lugar de inventar el resto",
    }


def verification_pass(draft: str, sources: list[str] | None = None) -> dict[str, Any]:
    """Cheap self-check of a draft answer: length, hedges, unchecked claims."""
    text = str(draft or "")
    hedges = sum(text.lower().count(word) for word in
                 ("quizás", "tal vez", "probablemente", "puede que", "creo que"))
    claims = max(1, text.count(". ") + text.count(".\n"))
    verified_ratio = min(1.0, (len(sources or []) * 2) / claims) if claims else 1.0
    flags: list[str] = []
    if hedges >= 3:
        flags.append(f"incertidumbre alta ({hedges} atenuantes): verifica o reformula")
    if verified_ratio < 0.34 and len(text) > 400:
        flags.append("afirmaciones largas sin fuentes suficientes: añade herramientas o marca suposiciones")
    if not text.strip():
        flags.append("respuesta vacía")
    return {"version": DEEP_REASONING_VERSION, "checked_chars": len(text),
            "hedge_count": hedges, "verified_ratio": round(verified_ratio, 2),
            "flags": flags, "needs_revision": bool(flags)}


def apply_deep_reasoning(craft: dict[str, Any]) -> dict[str, Any]:
    """Attach the deep-reasoning contract when the craft tier is ``deep``."""
    if craft.get("effort_tier") != "deep":
        return {"enabled": False, "version": DEEP_REASONING_VERSION}
    return deep_reasoning_brief(craft)
