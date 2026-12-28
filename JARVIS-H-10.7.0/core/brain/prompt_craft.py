"""Prompt crafting + effort tiering (pure computation, no extra model call).

Inspired by the Claude mastery guide (Andres Garza): choose the right
"model tier" for the task (fast Haiku-like for simple asks, balanced
Sonnet-like for daily work, deep Opus-like reasoning for hard problems),
give structured context instead of a bare instruction, research with
verifiable sources, and never let the model invent data — ask instead.

JARVIS-H applies those ideas *inside* its own pipeline: this module scores
the request deterministically from the cognitive profile + lexical cues,
picks an effort tier, and emits a compact brief that is appended to the
interaction brief. It does not switch providers or models by itself; the
directives shape how the already-selected model should work.
"""
from __future__ import annotations

import re
from typing import Any

from core.brain.model_profile import estimate_tokens

GOLDEN_RULES: tuple[str, ...] = (
    "Si falta informacion necesaria para responder bien, pidela en vez de inventar; "
    "declara los supuestos en lugar de presentarlos como hechos.",
    "Aplica siempre los criterios del MANUAL DEL AGENTE y de la memoria; si el "
    "usuario enuncia un criterio nuevo («siempre…», «nunca…»), reconócelo y aplícalo.",
)

_TIER_LABEL = {"fast": "RAPIDO", "balanced": "EQUILIBRADO", "deep": "PROFUNDO"}
_MODEL_HINT = {
    "fast": "Haiku (rapido y ligero)",
    "balanced": "Sonnet (equilibrado de uso diario)",
    "deep": "Opus/Fable (maxima capacidad de razonamiento disponible)",
}

_REASONING = re.compile(
    r"\b(analiz\w+|compar\w+|diseñ\w+|arquitectura|estrategia|razon\w+|justific\w+|"
    r"pros y contras|ventajas y desventajas|causas?|consecuencias?|demuestra|optimiz\w+|"
    r"planific\w+|descomp\w+|paso a paso|exhaustiv\w+|en profundidad)\b", re.I)
_CODE = re.compile(
    r"\b(c[oó]digo|programa\w*|funci[oó]n|script|bug|algoritmo|python|javascript|"
    r"typescript|sql|regex|framework|backend|frontend)\b", re.I)
_DELIVERABLE = re.compile(
    r"\b(excel|powerpoint|presentaci[oó]n|pdf|informe|documento|plantilla|tabla|"
    r"propuesta|presupuesto|cotizaci[oó]n)\b", re.I)
# Stack lesson (Paco Vida): live facts belong to the real-time specialists.
_LIVE_INFO = re.compile(
    r"\b(hoy|ahora mismo|actualmente|noticias? de hoy|últimas noticias|ultimas noticias|"
    r"precio actual|clima hoy|tiempo hoy|esta semana|recién|en vivo|actualidad|"
    r"qué está pasando|que esta pasando)\b", re.I)
# User correcting/adjusting a previous answer: revise in place, don't restart.
_CORRECTION = re.compile(
    r"\b(corrige|correcci[oó]n|en realidad no|mejor hazlo|hazlo mejor|hazlo m[aá]s|"
    r"está mal|esta mal|equivocado|rectifica|modifica|aj[uú]stalo|ampl[ií]alo|"
    r"ac[oó]rtalo|ponlo|qu[ií]talo|eso no es así|eso no es asi)\b", re.I)
# Explicit multi-part requests: sequence markers or a numbered list of steps.
_MULTIPART = re.compile(
    r"\b(?:primero|segundo|tercero|y adem[aá]s|por otro lado|en primer lugar|"
    r"a continuaci[oó]n|despu[eé]s)\b", re.I)

_DOMAIN_BY_BESTOF = {
    "investigacion": "research", "codigo": "code", "apps_web": "code",
    "estudio": "study", "escritura": "writing", "negocios": "business",
    "documentos": "research",
}
_DOMAIN_BY_CATEGORY = {
    "research": "research", "coding": "code", "game_dev": "code",
    "study": "study", "creative": "writing", "summary": "writing",
    "translation": "writing", "decision": "business", "data": "research",
    "planning": "business",
}

_TIER_DIRECTIVES = {
    "fast": "Responde directo y breve, sin rodeos; no abras herramientas salvo que sea imprescindible.",
    "balanced": "Respuesta completa y bien estructurada: desarrolla lo necesario, con ejemplos cuando aclaren.",
    "deep": "Razonamiento profundo: descompon el problema en subproblemas, considera alternativas y "
            "contraejemplos, verifica la consistencia antes de concluir y separa hechos de inferencias.",
}
_DOMAIN_DIRECTIVES = {
    "research": "Investigacion con fuentes verificables: cita la fuente de cada afirmacion importante "
                "(URL o documento local); si no encuentras una fuente verificable, dilo explicitamente "
                "en vez de inventarla.",
    "code": "Entrega codigo ejecutable y coherente; declara que probaste realmente y que quedo sin verificar.",
    "study": "Enseña paso a paso: idea sencilla primero, definiciones, un ejemplo resuelto y una "
             "comprobacion breve de comprension.",
    "writing": "Entrega el texto listo para usar, fiel al tono y formato pedidos; sin explicaciones extra "
               "salvo que se pidan.",
    "business": "Compara opciones con criterios, costes e incertidumbres; recomienda con condiciones claras "
                "y sin garantias de ingresos.",
}


def _score(message: str, data: dict[str, Any]) -> tuple[float, list[str]]:
    score = 0.0
    reasons: list[str] = []

    def add(value: float, label: str) -> None:
        nonlocal score
        if value >= 0.03:
            reasons.append(label)
        score += value

    def num(key: str, default: float = 0.0) -> float:
        try:
            return max(0.0, min(1.0, float(data.get(key, default))))
        except (TypeError, ValueError):
            return default

    add(num("complexity") * 0.45, "alta complejidad detectada")
    add(num("verification_need") * 0.20, "requiere verificacion")
    add(num("evidence_need") * 0.15, "necesita evidencia/fuentes")
    try:
        secondary = int(data.get("secondary_count") or len(data.get("secondary_categories") or []))
    except (TypeError, ValueError):
        secondary = 0
    if secondary >= 2:
        add(0.08, "combina varias categorias")
    risk = str(data.get("risk_level") or data.get("risk") or "").lower()
    if risk == "alto":
        add(0.20, "riesgo alto: mas cuidado y revision")
    elif risk == "medio":
        add(0.08, "riesgo medio")

    text = str(message or "")
    reasoning_hits = len(_REASONING.findall(text))
    if reasoning_hits:
        add(min(0.18, 0.05 * reasoning_hits), "peticion de analisis/razonamiento")
    if _CODE.search(text):
        add(0.08, "tarea de codigo")
    words = len(text.split())
    if words >= 120:
        add(0.08, "peticion extensa")
    if text.count("?") >= 3:
        add(0.06, "varias preguntas: descomponer")
    elif 0 < words <= 5:
        score = max(0.0, score - 0.10)
    if _CORRECTION.search(text):
        add(0.05, "corrección del usuario: revisar lo anterior")
    numbered = len(re.findall(r"(?m)^\s*\d{1,2}[.)]\s", text))
    if numbered >= 3 or len(_MULTIPART.findall(text)) >= 2:
        add(0.07, "tarea multiparte: descomponer en pasos")
    return max(0.0, min(1.0, score)), reasons[:4]


def assess_effort(message: str, cognitive_data: dict[str, Any] | None = None,
                  thinking_mode: str = "auto") -> dict[str, Any]:
    """Pick fast/balanced/deep effort from the profile + the user's own mode.

    The user's explicit UI choice (fast/deep) always wins over the score.
    """
    data = cognitive_data if isinstance(cognitive_data, dict) else {}
    score, reasons = _score(str(message or ""), data)
    mode = thinking_mode if thinking_mode in {"fast", "deep"} else "auto"
    if mode == "fast":
        tier = "fast"
        score = min(score, 0.33)
        reasons = (["el usuario eligio el modo rapido"] + reasons)[:4]
    elif mode == "deep":
        tier = "deep"
        score = max(score, 0.66)
        reasons = (["el usuario eligio analisis profundo"] + reasons)[:4]
    elif score >= 0.62:
        tier = "deep"
    elif score >= 0.34:
        tier = "balanced"
    else:
        tier = "fast"
    return {"tier": tier, "label": _TIER_LABEL[tier], "score": round(score, 3),
            "reasons": reasons, "model_hint": _MODEL_HINT[tier]}


def _domain(cognitive_data: dict[str, Any], best_of_id: str) -> str:
    if best_of_id in _DOMAIN_BY_BESTOF:
        return _DOMAIN_BY_BESTOF[best_of_id]
    category = str(cognitive_data.get("category") or "")
    return _DOMAIN_BY_CATEGORY.get(category, "")


def craft_prompt_profile(message: str, cognitive_data: dict[str, Any] | None = None,
                         best_of_id: str = "", thinking_mode: str = "auto",
                         connectivity: dict[str, Any] | None = None) -> dict[str, Any]:
    """Effort tier + compact brief (golden rules + tier/domain directives)."""
    data = cognitive_data if isinstance(cognitive_data, dict) else {}
    effort = assess_effort(message, data, thinking_mode)
    domain = _domain(data, str(best_of_id or ""))
    directives: list[str] = [_TIER_DIRECTIVES[effort["tier"]]]
    if domain in _DOMAIN_DIRECTIVES:
        directives.append(_DOMAIN_DIRECTIVES[domain])
    if domain == "research":
        directives.append(
            "Cierra con 2-3 preguntas sugeridas para profundizar la búsqueda, "
            "solo si la investigación lo amerita (estilo Perplexity).")
    _conn_mode = str((connectivity or {}).get("mode") or "").strip().lower()
    if _conn_mode == "offline":
        directives.append(
            "MODO OFFLINE (sin búsqueda web): responde solo con herramientas locales y "
            "conocimiento general; declara explícitamente que no tienes datos actuales en vivo.")
    elif _LIVE_INFO.search(str(message or "")):
        directives.append(
            "Si la respuesta depende de datos actuales o en vivo: busca primero con la "
            "herramienta de búsqueda disponible, cita las fuentes con su fecha y di "
            "explícitamente si no hay datos actuales en vez de responder de memoria.")
    if _CORRECTION.search(str(message or "")):
        directives.append(
            "El usuario corrige o ajusta algo anterior: reconoce la corrección, corrige solo lo afectado "
            "y confirma qué cambió; no reinicies desde cero ni repitas lo que ya estaba bien. "
            "Itera sobre tu propio resultado: mira tu borrador, corrige lo que falle y vuelve a mostrarlo.")
    _numbered_steps = len(re.findall(r"(?m)^\s*\d{1,2}[.)]\s", str(message or "")))
    _multipart = _numbered_steps >= 3 or len(_MULTIPART.findall(str(message or ""))) >= 2
    if _multipart:
        directives.append(
            "Es una tarea de varios pasos: enumera los pasos, ejecútalos en orden con la herramienta "
            "adecuada para cada uno y verifica el resultado de cada paso antes de seguir; no mezcles "
            "resultados de pasos distintos.")
        directives.append(
            "Declara criterios de aceptación observables antes de ejecutar y etiqueta cada "
            "afirmación clave como evidencia, inferencia o dato faltante; al revisar tu "
            "borrador, corrige solo lo que el objetivo o las fuentes respalden.")
    if _DELIVERABLE.search(str(message or "")):
        directives.append(
            "Esto es un entregable listo para usar: estructura el contenido como documento "
            "(titulo, secciones y tablas si aplican) y nombra el formato de salida.")
    estimated_tokens = estimate_tokens(str(message or ""))
    if estimated_tokens >= 2000:
        directives.append(
            f"Contexto extenso (~{estimated_tokens} tokens): trabaja por secciones con text_sections, "
            "resume cada parte con summarize_text, sintetiza al final cruzando secciones y cita la "
            "sección de cada afirmación; no pierdas el hilo entre fragmentos.")
    lines = [
        f"ESFUERZO ASIGNADO — Nivel {effort['label']} (modelo de referencia tipo "
        f"{effort['model_hint']}; esta guia se aplica dentro del modelo ya seleccionado, "
        f"sin cambiar de proveedor). Puntuacion {effort['score']:.2f}"
        + (f"; motivos: {', '.join(effort['reasons'])}." if effort["reasons"] else "."),
        *[f"- {d}" for d in directives],
        "REGLAS DE ORO DEL AGENTE:",
        *[f"- {rule}" for rule in GOLDEN_RULES],
    ]
    return {**effort, "domain": domain, "live_info": bool(_LIVE_INFO.search(str(message or ""))), "correction": bool(_CORRECTION.search(str(message or ""))), "multipart": _multipart, "connectivity_mode": _conn_mode, "directives": directives,
            "estimated_tokens": estimated_tokens,
            "golden_rules": list(GOLDEN_RULES), "brief": "\n".join(lines)}
