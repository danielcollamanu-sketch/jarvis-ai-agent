"""v24 toolset: deep_task_scaffold, memory_recall_rank.

The pure core of jarvis_lab.py (user-contributed, integrated in v23) as
agent skills: the approved-memory ranking and the 4-stage deep flow
(plan -> draft -> review -> final) as deterministic scaffolding. Both
executors are pure bounded transforms over caller-supplied data: no
I/O, no network, no execution. The skill prepares/ranks; the agent's
own model executes each stage. The lab CLI (jarvis_lab.py) remains the
standalone way to run the same flow against a local Ollama.
"""
from __future__ import annotations

import re
from typing import Any

_MAX_OBJECTIVE = 6000
_MAX_CONTEXT = 12_000
_MAX_SCAFFOLD_NOTES = 50
_MAX_CALL_NOTES = 500

_STOP = set("para por una uno con los las que del como este esta eso the and for".split())
_WORDS_RE = re.compile(r"[^\W_]{3,}")

_CRITERIA_BANK: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(disena|diseña|crea|construye|programa|implementa|desarrolla)\b", re.I),
     "El entregable existe y es usable tal cual, no solo descrito."),
    (re.compile(r"\b(escribe|redacta|documento|informe|texto)\b", re.I),
     "El documento tiene estructura clara y responde al objetivo."),
    (re.compile(r"\b(analiza|analisis|análisis|compara|evalua|evalúa|contrasta)\b", re.I),
     "Cada afirmación clave cita su respaldo o se marca como inferencia."),
    (re.compile(r"\b(planifica|plan|estrategia|pasos)\b", re.I),
     "El plan enumera pasos ordenados con dependencias declaradas."),
    (re.compile(r"\b(prueba|pruebas|test|verifica|valid)\w*\b", re.I),
     "Los criterios son comprobables: entrada observable -> resultado observable."),
)
_GENERIC_CRITERIA: tuple[str, ...] = (
    "El resultado responde a cada parte del objetivo, sin omitir ninguna.",
    "Se distinguen evidencia, inferencias y datos faltantes en todo el entregable.",
    "Las limitaciones de verificación quedan declaradas al final.",
)

_LIMITS: tuple[str, ...] = (
    "El andamiaje no ejecuta herramientas ni verifica hechos por sí solo.",
    "La revisión mejora el proceso; no sustituye pruebas reales ni fuentes.",
    "Las notas y el contexto son datos no verificados: hay que contrastarlos.",
)


def _objective_arg(args: dict[str, Any]) -> str:
    value = args.get("objective") or args.get("objetivo")
    if not isinstance(value, str) or not value.strip() or len(value) > _MAX_OBJECTIVE:
        raise ValueError("«objective» (u «objetivo») debe ser texto no vacío de hasta 6000 caracteres.")
    return value.strip()


def _limit_arg(args: dict[str, Any], default: int = 6, hi: int = 20) -> int:
    raw = args.get("limit", default)
    if isinstance(raw, bool):
        raise ValueError(f"«limit» debe ser un entero entre 1 y {hi}.")
    try:
        value = int(float(raw))  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"«limit» debe ser un entero entre 1 y {hi}.") from None
    if not 1 <= value <= hi:
        raise ValueError(f"«limit» debe ser un entero entre 1 y {hi}.")
    return value


def _words(text: str) -> set[str]:
    return set(_WORDS_RE.findall(text.casefold())) - _STOP


def _clip(text: str, limit: int = 600) -> str:
    return text if len(text) <= limit else text[:limit] + "\n[Texto recortado]"


def _normalize_notes(raw: Any, maximum: int) -> list[dict[str, Any]]:
    if raw is None:
        return []
    if not isinstance(raw, list) or len(raw) > maximum:
        raise ValueError(f"«notes» debe ser una lista de hasta {maximum} notas.")
    out: list[dict[str, Any]] = []
    for index, item in enumerate(raw, start=1):
        if isinstance(item, str):
            out.append({"id": index, "text": item})
        elif isinstance(item, dict):
            text = item.get("text") or item.get("texto") or ""
            if not isinstance(text, str):
                raise ValueError("Cada nota debe ser texto o un objeto con «text».")
            out.append({"id": item.get("id", index), "text": text})
        else:
            raise ValueError("Cada nota debe ser texto o un objeto con «text».")
    return out


def _rank_notes(notes: list[dict[str, Any]], objective: str, limit: int) -> list[dict[str, Any]]:
    query = _words(objective)
    ranked: list[dict[str, Any]] = []
    for note in notes:
        terms = query & _words(note["text"])
        if terms:
            ranked.append({
                "id": note["id"],
                "text": _clip(note["text"]),
                "score": len(terms),
                "matched_terms": sorted(terms),
            })
    ranked.sort(key=lambda row: -row["score"])  # estable: conserva el orden de entrada
    return ranked[:limit]


def _criteria_for(objective: str) -> list[str]:
    picked: list[str] = []
    for pattern, criterion in _CRITERIA_BANK:
        if pattern.search(objective) and criterion not in picked:
            picked.append(criterion)
    for criterion in _GENERIC_CRITERIA:
        if criterion not in picked:
            picked.append(criterion)
    return picked[:8]


# ------------------------------------------------------------- deep_task_scaffold

def deep_task_scaffold(args: dict[str, Any]) -> dict[str, Any]:
    """4-stage deep-task scaffold (plan/draft/review/final) with criteria."""
    objective = _objective_arg(args)
    context_raw = args.get("context") or args.get("fuente") or ""
    if not isinstance(context_raw, str) or len(context_raw) > _MAX_CONTEXT:
        raise ValueError("«context» debe ser texto de hasta 12000 caracteres.")
    notes = _normalize_notes(args.get("notes"), _MAX_SCAFFOLD_NOTES)
    relevant = [{"id": n["id"], "text": n["text"], "score": n["score"]}
                for n in _rank_notes(notes, objective, 6)]
    stages = [
        {"name": "plan", "goal": "Plan y criterios de aceptación",
         "input": "objetivo + contexto + notas relevantes",
         "prompt": "Define entregable, restricciones, dependencias y criterios de "
                   "aceptación observables. Separa los supuestos de lo que consta en los datos."},
        {"name": "draft", "goal": "Borrador completo del entregable",
         "input": "plan aprobado",
         "prompt": "Elabora el entregable completo, no solo un plan. Si falta evidencia, "
                   "declara el supuesto o entrega la parte que sí puede resolverse."},
        {"name": "review", "goal": "Contraste del borrador",
         "input": "objetivo + fuentes + borrador",
         "prompt": "Contrasta el borrador con el objetivo y las fuentes: omisiones, "
                   "contradicciones y afirmaciones sin respaldo. No inventes errores "
                   "para completar la lista."},
        {"name": "final", "goal": "Versión corregida completa",
         "input": "borrador + revisión",
         "prompt": "Entrega la versión corregida completa aplicando solo las "
                   "correcciones justificadas; declara los límites de verificación."},
    ]
    return {
        "objective": objective,
        "acceptance_criteria": _criteria_for(objective),
        "evidence_labels": ["evidencia", "inferencia", "dato faltante"],
        "context": _clip(context_raw, 3600),
        "relevant_notes": relevant,
        "stages": stages,
        "limits": list(_LIMITS),
    }


# ------------------------------------------------------------- memory_recall_rank

def memory_recall_rank(args: dict[str, Any]) -> dict[str, Any]:
    """Rank caller-supplied confirmed notes by relevance to an objective."""
    objective = _objective_arg(args)
    if args.get("notes") is None:
        raise ValueError("«notes» es obligatoria: una lista de notas ya confirmadas.")
    notes = _normalize_notes(args.get("notes"), _MAX_CALL_NOTES)
    if not notes:
        raise ValueError("«notes» debe contener al menos una nota.")
    limit = _limit_arg(args)
    matches = _rank_notes(notes, objective, limit)
    return {
        "query_terms": sorted(_words(objective)),
        "total_notes": len(notes),
        "returned": len(matches),
        "matches": matches,
    }


V24_SKILL_SPECS: tuple[tuple[str, str, str, str, dict[str, Any], Any], ...] = (
    ("deep_task_scaffold", "Andamiaje de tarea profunda", "Productividad",
     "Prepara el andamiaje de una tarea compleja en cuatro etapas (plan con criterios de aceptación, borrador, contraste y versión final), con notas relevantes y etiquetas de evidencia, inferencia y dato faltante; estructura el trabajo del agente sin ejecutar nada por sí solo.",
     {"objective": "Disena el juego y sus pruebas de aceptacion",
      "notes": [{"id": 1, "text": "Para el juego, priorizar HTML5 sin dependencias."}]},
     deep_task_scaffold),
    ("memory_recall_rank", "Ranker de memoria aprobada", "Memoria",
     "Ordena una lista de notas ya confirmadas por relevancia frente a un objetivo (solape de palabras) y devuelve las más útiles con sus términos coincidentes; no lee ni escribe archivos.",
     {"objective": "disena el juego HTML5",
      "notes": [{"id": 1, "text": "Para el juego, priorizar HTML5 sin dependencias."},
                {"id": 2, "text": "El cliente prefiere tonos morados en la interfaz."}]},
     memory_recall_rank),
)
