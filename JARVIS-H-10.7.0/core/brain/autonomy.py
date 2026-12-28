"""Semi-autonomy: safe-step work plans for open-ended goals.

When the user hands JARVIS-H an open goal ("ve preparando X", "encárgate
de Y", "sigue trabajando en Z"), this module turns it into an ordered plan
of SAFE, allowlisted tool steps the reactive loop can execute one by one.
Autonomy stays supervised: irreversible or non-allowlisted actions always
require the explicit-permission flow, and the plan stops with a question
when a step cannot be verified.
"""
from __future__ import annotations

import re
from typing import Any

AUTONOMY_VERSION = "1.0.0"

_INTENT_PATTERNS = (
    r"\b(ve preparando|prepara (?:el|la|un|una)|deja(?:me)? listo|enc[aá]rgate de|"
    r"sigue trabajando en|trabaja en (?:esto|segundo plano)|oc[aú]pate de|"
    r"hazte cargo de|ll[aé]valo adelante|adelanta (?:el|la|eso)|contin[aú]a con|"
    r"pon en marcha|manos a la obra|trabaja en ello|ded[ií]cate a|"
    r"prepara un (?:plan|borrador|informe) (?:para|sobre)|ll[eé]valo a cabo)\b",
)

_STEP_KEYWORDS: tuple[tuple[str, str, str], ...] = (
    (r"\b(investiga|busca|find|research)\b", "web_search", "Investigar y reunir fuentes verificables"),
    (r"\b(calcula|cu[aá]nto (?:es|cuesta)|suma|resta|multiplica|divide)\b", "calculator", "Calcular los importes con la calculadora"),
    (r"\b(compar\w+|diferencias?)\b", "text_diff", "Comparar versiones y marcar diferencias"),
    (r"\b(resume|resumen|sintetiza)\b", "text_analyzer", "Resumir y extraer lo esencial"),
    (r"\b(valida|c[oó]digo|javascript|js\b|python|sintaxis)\b", "python_syntax_check", "Validar el código sin ejecutarlo"),
    (r"\b(organiza|estructura|esquema)\b", "markdown_outline", "Estructurar el contenido en secciones"),
    (r"\b(decide|decisi[oó]n|elige|opciones)\b", "decision_matrix", "Evaluar opciones con matriz de decisión"),
    (r"\b(json|esquema|schema)\b.{0,40}\b(valida|verifica|comprueba)|\b(valida|verifica|comprueba)\b.{0,40}\b(json|esquema|schema)\b",
     "json_schema_validate", "Validar los datos contra el esquema JSON"),
    (r"\b(enlaces|links|urls)\b", "markdown_links", "Extraer enlaces e imágenes del contenido"),
    (r"\b(imports|dependencias del c[oó]digo)\b", "import_analyzer", "Analizar los imports del código"),
    (r"\b(docstrings?|documentaci[oó]n del c[oó]digo)\b", "python_docstring_audit", "Auditar los docstrings del código"),
    (r"\b(todos?|notas pendientes en el c[oó]digo)\b", "todo_scanner", "Buscar marcadores TODO/FIXME en el código"),
    (r"\b(contrase[ñn]a segura|fortaleza de)\b", "password_strength", "Evaluar la fortaleza de la contraseña"),
    (r"\b(pr[oó]ximas ejecuciones|cu[aá]ndo se ejecuta|programaci[oó]n cron)\b", "cron_next", "Calcular las próximas ejecuciones cron"),
    (r"\b(distancia entre)\b", "haversine_distance", "Calcular la distancia entre coordenadas"),
    (r"\b(cr[eé]dito|pr[eé]stamo|hipoteca|cuota mensual)\b", "loan_schedule", "Simular el préstamo y su cuota mensual"),
    (r"\b(idioma|lengua) del texto\b", "text_language_detect", "Detectar el idioma del texto"),
    (r"\b(cronograma|calendario) de\b", "date_range_info", "Medir el rango de fechas (días laborables, semanas)"),
)


def detect_autonomy_intent(message: str) -> dict[str, Any] | None:
    """Return an autonomy plan dict when the message hands over an open goal."""
    text = str(message or "")
    match = re.search(_INTENT_PATTERNS[0], text, flags=re.IGNORECASE)
    if not match:
        return None
    goal = text[match.end():].strip(" :.,\n-") or text.strip()
    return build_autonomy_plan(goal)


def build_autonomy_plan(goal: str) -> dict[str, Any]:
    """Ordered safe steps for a goal; unknown areas fall back to discovery."""
    steps: list[dict[str, Any]] = []
    lowered = goal.lower()
    for pattern, skill_id, action in _STEP_KEYWORDS:
        if re.search(pattern, lowered):
            steps.append({"index": len(steps) + 1, "action": action,
                          "tool": f"skill.{skill_id}", "status": "pending",
                          "needs_permission": False})
    if not steps:
        steps.append({"index": 1,
                      "action": "Descubrir la herramienta adecuada con skill.tool_discover",
                      "tool": "skill.tool_discover", "status": "pending",
                      "needs_permission": False})
    steps.append({"index": len(steps) + 1,
                  "action": "Verificar el resultado y resumir el avance; detenerse y preguntar ante cualquier paso irreversible",
                  "tool": None, "status": "pending", "needs_permission": True})
    return {"version": AUTONOMY_VERSION, "enabled": True, "goal": goal[:240],
            "mode": "semi-autonomous supervised",
            "stop_rule": "Nunca ejecutes acciones irreversibles, escrituras ni comandos sin el flujo de permiso explícito del usuario.",
            "steps": steps}


def autonomy_brief(plan: dict[str, Any] | None) -> str:
    """Prompt fragment describing the semi-autonomous plan."""
    if not plan or not plan.get("enabled"):
        return ""
    lines = [f"- Paso {s['index']}: {s['action']}"
             + (f" (herramienta: {s['tool']})" if s.get("tool") else "")
             for s in plan.get("steps", [])]
    return ("AUTONOMÍA SUPERVISADA — objetivo abierto del usuario: "
            f"«{plan.get('goal', '')}». Plan de pasos seguros:\n"
            + "\n".join(lines)
            + f"\nRegla de parada: {plan.get('stop_rule', '')}")
