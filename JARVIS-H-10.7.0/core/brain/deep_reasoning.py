"""Deep-reasoning scaffolding: decompose -> verify -> self-critique.

A harness (not model weights) that approaches frontier-model behavior on
complex requests: the prompt craft already classifies effort; for the
``deep`` tier this module builds a stricter reasoning brief (plan with
dependencies, check each claim against sources/tools, self-critique and
revise) and a focused verification pass. Everything stays advisory: no
code runs beyond the existing allowlisted tools.
"""
from __future__ import annotations

import re
from typing import Any

DEEP_REASONING_VERSION = "1.5.0"

# Domain-specific verification checklists (v12): each entry is a concrete
# extra check the model/self-critique pass should run for that domain.
DOMAIN_CHECKLISTS: dict[str, list[str]] = {
    "coding": [
        "Ejecuta (o simula con herramientas) la validación de sintaxis del código antes de entregarlo.",
        "Comprueba casos borde: vacío, None, límites y errores de tipos.",
        "Si hay esquema de datos, valida una salida real con json_schema_validate.",
        "Revisa imports y dependencias con import_analyzer; marca TODOs con todo_scanner.",
        "Si aparece configuración, audita y enmascara los secretos con config_parse/env_file_audit; nunca los cites en claro.",
    ],
    "research": [
        "Cada afirmación factual lleva fuente o se marca explícitamente como inferencia.",
        "Contrasta al menos dos fuentes independientes en los puntos críticos.",
        "Separa evidencia, opinión e incertidumbre en la respuesta.",
    ],
    "planning": [
        "El plan tiene hitos, dependencias, responsables y criterios de éxito medibles.",
        "Mide los plazos con date_range_info en lugar de estimarlos a ojo.",
        "Incluye plan B y riesgos con probabilidad e impacto.",
    ],
    "data": [
        "Describe el tamaño y la forma de los datos antes de concluir (list_stats).",
        "Señala atípicos y sesgos de muestreo; no extrapoles sin avisar.",
        "Redondea solo al presentar: calcula con precisión completa.",
        "Valida zonas horarias y conteos de días laborables con timezone_convert/business_days antes de agregar por período.",
        "Datos sucios, conclusiones sucias: audita la calidad primero con data_quality_audit antes de analizar.",
    ],
    "writing": [
        "Relee buscando afirmaciones sin respaldo y atenuantes innecesarios.",
        "Verifica que la estructura responde exactamente a lo pedido (formato, longitud, tono).",
        "Detecta el idioma del texto entregado si el encargo lo exigía.",
    ],
    "math": [
        "Repite el cálculo clave con una herramienta determinista (percentage_calc, list_stats).",
        "Comprueba unidades y orden de magnitud del resultado.",
        "Si hay dinero o fechas, valida con loan_schedule/date_range_info según aplique.",
        "Grafica la serie con sparkline/list_stats para cazar valores fuera de rango antes de concluir.",
        "Todo número o fecha citado debe venir de una herramienta o de una fuente; si no, márcalo como estimación.",
    ],
}


# prompt_craft emits short domain names ("code", "business") while the
# checklists use long ones ("coding", "planning"); alias them so a checklist
# is never silently dropped (v15 perfection fix).
_DOMAIN_ALIASES = {"code": "coding", "business": "planning"}


def _domain_checklist(domain: str | None) -> list[str]:
    key = str(domain or "general").strip().lower()
    key = _DOMAIN_ALIASES.get(key, key)
    return list(DOMAIN_CHECKLISTS.get(key, []))


def deep_reasoning_brief(craft: dict[str, Any], domain: str | None = None) -> dict[str, Any]:
    """Reasoning contract for the ``deep`` tier: plan, verify, self-critique."""
    plan = craft.get("plan") if isinstance(craft.get("plan"), list) else []
    resolved_domain = str(domain or craft.get("task_type") or craft.get("domain") or "general")
    return {
        "enabled": True,
        "version": DEEP_REASONING_VERSION,
        "method": "decompose_verify_critique",
        "domain": resolved_domain,
        "domain_checklist": _domain_checklist(resolved_domain),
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
        "assumption_policy": "Declara cada suposición con la marca «Supuesto:» y qué la invalidaría; nunca la disfraces de hecho.",
        "cross_check": "Toda cifra clave se verifica por dos vías (herramienta determinista y estimación o fuente independiente); si discrepan, reporta la discrepancia.",
        "self_review": "Antes de entregar, mira tu borrador como quien mira una pantalla: léelo buscando afirmaciones sin respaldo, cifras sin fuente y huecos lógicos, y corrígelo en el acto (pide, mira, corrige).",
        "completeness": "No te quedes corto: si el tema pide más desarrollo o un ejemplo concreto para entenderse, amplía antes de cerrar; sé breve solo cuando la brevedad no oculte pasos necesarios.",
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
    links = text.count("http://") + text.count("https://")
    if links and not sources:
        flags.append(f"{links} enlace(s) sin lista de fuentes que los respalde")
    # Un modelo probabilístico "recuerda" cifras y fechas: sin fuente listada
    # deben nacer de una herramienta determinista o marcarse como estimación.
    numeric_claims = (len(re.findall(r"\d+(?:[.,]\d+)?", text))
                      + len(re.findall(r"\b\d{1,2} de (?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)\b", text.lower())))
    if numeric_claims and not sources and len(text) > 280:
        flags.append(f"{numeric_claims} cifra(s)/fecha(s) sin fuente listada: verifícalas con una herramienta determinista o márcalas como estimación")
    _markers = ("supongo que", "asumo que", "asumiendo", "doy por hecho", "en el supuesto de que", "dando por hecho")
    assumptions = [s.strip()[:160] for s in re.split(r"(?<=[.!?])\s+", text) if any(m in s.lower() for m in _markers)][:5]
    if assumptions:
        flags.append(f"{len(assumptions)} supuesto(s) explícito(s) detectado(s): decláralos o verifícalos antes de concluir")
    if len(text) > 1500 and "\n\n" not in text and not re.search(r"(?m)^\s*(#{1,6}\s|[-*•]\s|\d+[.)]\s)", text):
        flags.append(f"respuesta larga ({len(text)} caracteres) sin estructura: divide en secciones o lista los puntos")
    _over_markers = ("sin duda", "ciertamente", "seguramente", "obviamente", "evidentemente",
                     "definitivamente", "totalmente seguro", "100% seguro", "100 % seguro",
                     "certainly", "definitely", "obviously", "without a doubt")
    _lowered = text.lower()
    over_terms = [w for w in _over_markers if w in _lowered]
    over_count = sum(_lowered.count(w) for w in over_terms)
    if over_count >= 2:
        flags.append(f"{over_count} marca(s) de certeza absoluta ({', '.join(over_terms[:3])}): verifica esas afirmaciones o matiza")
    penalty = 0
    for _f in flags:
        if "respuesta vacía" in _f:
            penalty += 40
        elif "sin fuente listada" in _f or "enlace(s) sin lista" in _f:
            penalty += 15
        elif "certeza absoluta" in _f or "incertidumbre alta" in _f:
            penalty += 10
        elif "supuesto(s)" in _f or "fuentes suficientes" in _f:
            penalty += 5
        else:
            penalty += 8
    review_score = max(0, 100 - penalty)
    _action_map = (
        ("certeza absoluta", "matiza o verifica las afirmaciones enunciadas con certeza absoluta"),
        ("sin fuente listada", "verifica cada cifra/fecha con una herramienta determinista o márcala como estimación"),
        ("supuesto(s)", "verifica cada supuesto explícito o decláralo abiertamente"),
        ("enlace(s) sin lista", "añade la lista de fuentes que respalda los enlaces citados"),
        ("incertidumbre alta", "reduce los atenuantes verificando datos o reformulando"),
        ("sin fuentes suficientes", "apoya el texto largo con herramientas o fuentes listadas"),
        ("sin estructura", "divide la respuesta larga en secciones con títulos o en una lista de puntos"),
        ("respuesta vacía", "redacta una respuesta completa"),
    )
    self_review_actions = []
    for _f in flags:
        for _needle, _action in _action_map:
            if _needle in _f:
                self_review_actions.append(_action)
                break
        else:
            self_review_actions.append("revisa el borrador punto por punto antes de entregar")
    return {"version": DEEP_REASONING_VERSION, "checked_chars": len(text), "numeric_claims": numeric_claims, "assumptions": assumptions,
            "overconfidence_terms": over_terms, "overconfidence_count": over_count,
            "hedge_count": hedges, "verified_ratio": round(verified_ratio, 2),
            "links": links, "flags": flags, "needs_revision": bool(flags), "review_score": review_score, "self_review_actions": self_review_actions[:5]}


def apply_deep_reasoning(craft: dict[str, Any], domain: str | None = None) -> dict[str, Any]:
    """Attach the deep-reasoning contract when the craft tier is ``deep``.

    Accepts both the live craft shape (``tier`` from assess_effort, spread
    into the craft dict by craft_prompt_profile) and ``effort_tier``.
    """
    tier = craft.get("effort_tier") or craft.get("tier")
    if tier != "deep":
        return {"enabled": False, "version": DEEP_REASONING_VERSION}
    return deep_reasoning_brief(craft, domain=domain)
