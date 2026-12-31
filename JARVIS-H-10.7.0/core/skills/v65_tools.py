"""v65: la IA aprende — análisis del uso real de herramientas.

Única skill nueva de la tanda: `usage_insights` lee el registro de
uso que el propio sistema acumula (usos, éxitos, resultados
recientes, feedback explícito y latencias) y devuelve qué se usa,
qué falla y dónde debería prestar atención el operador. Es el
retrato honesto del bucle de aprendizaje; no modifica nada.
"""
from __future__ import annotations

import math
from typing import Any


def _opt_int(args: dict[str, Any], key: str, default: int, lo: int, hi: int) -> int:
    raw = args.get(key)
    if raw is None:
        return default
    try:
        value = int(float(str(raw).replace(",", ".")))
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, value))


def usage_insights(args: dict[str, Any]) -> dict[str, Any]:
    """Lee el almacén de uso del registro (import perezoso: sin ciclo)."""
    from core.skills.registry import SkillRegistry

    registry = SkillRegistry()
    usage = getattr(registry, "_usage", {}) or {}
    limit = _opt_int(args, "limit", 10, 1, 50)
    rows = []
    total_uses = 0
    total_feedback = 0
    for skill_id, row in usage.items():
        if not isinstance(row, dict):
            continue
        uses = int(row.get("uses", 0) or 0)
        successes = int(row.get("successes", 0) or 0)
        failures = int(row.get("failures", 0) or 0)
        feedback_count = int(row.get("feedback_count", 0) or 0)
        helpful = int(row.get("helpful", 0) or 0)
        if uses <= 0 and feedback_count <= 0:
            continue
        total_uses += uses
        total_feedback += feedback_count
        recent = [bool(v) for v in (row.get("recent_outcomes") or [])][-20:]
        rows.append({
            "skill_id": str(skill_id),
            "uses": uses,
            "success_rate": round(successes / uses, 3) if uses else None,
            "recent_success_rate": round(sum(recent) / len(recent), 3) if recent else None,
            "failures": failures,
            "feedback_count": feedback_count,
            "helpful_rate": round(helpful / feedback_count, 3) if feedback_count else None,
            "avg_ms": round(float(row.get("avg_ms", 0.0) or 0.0), 1),
            "last_used": row.get("last_used"),
        })
    rows.sort(key=lambda r: (-r["uses"], r["skill_id"]))
    attention = [r for r in rows
                 if r["uses"] >= 3 and r["success_rate"] is not None and r["success_rate"] < 0.6]
    attention.sort(key=lambda r: (r["success_rate"], -r["uses"]))
    suggestions = []
    if attention:
        names = ", ".join(r["skill_id"] for r in attention[:3])
        suggestions.append(f"Revisar primero: {names} (éxito < 60% con uso repetido).")
    if rows and rows[0]["uses"] >= 5:
        suggestions.append(f"Herramienta estrella: {rows[0]['skill_id']} ({rows[0]['uses']} usos).")
    if total_feedback == 0:
        suggestions.append("Sin feedback explícito todavía: puntúa respuestas (👍/👎) para enseñar al ranking.")
    if not suggestions:
        suggestions.append("Sin alertas: el uso registrado no muestra problemas repetidos.")
    return {
        "skills_tracked": len(rows),
        "total_uses": total_uses,
        "total_feedback": total_feedback,
        "top_used": rows[:limit],
        "needs_attention": attention[:limit],
        "suggestions": suggestions,
        "note": "Datos locales de uso (éxitos, recientes, feedback y latencia); el ranking pondera lo reciente al elegir herramientas.",
    }


V65_SKILL_SPECS = [
    ("usage_insights", "Qué he aprendido de mi uso", "Sistema",
     "Analiza el registro local de uso de herramientas (usos, éxitos, feedback y tiempos) y señala qué falla y qué funciona mejor.",
     {"limit": 10}, usage_insights),
]
