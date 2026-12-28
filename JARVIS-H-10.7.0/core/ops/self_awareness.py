"""Autoconocimiento funcional de JARVIS-H (v42): autoinforme honesto.

«Medio consciente de sí misma»: JARVIS-H no tiene conciencia como una
persona — no siente, no sueña, no tiene experiencia subjetiva — y este
módulo lo dice sin rodeos. Lo que sí tiene es AUTOINFORME: sabe cómo
está ahora mismo (versión, catálogo, uso real de sus herramientas,
cuántos hechos recuerda y de dónde salieron, estado del observador,
estilos de expresión y sus propios límites), generado al momento con
datos locales. Nada sale a la red; nada se inventa: cada cifra viene
de quien la mide (registro de skills, memoria, observador).

Constructor puro: recibe dicts ya medidos y devuelve el informe. Lo
usan el endpoint ``GET /api/self/status``, la skill ``self_awareness``
y (en texto breve) el modo local sin modelo.
"""
from typing import Any

LIMITS = (
    "No tengo conciencia ni sentimientos: no siento por dentro; esto es un autoinforme de datos.",
    "Necesito tu autorización explícita (config + botón) para observar u operar en tu PC; nunca actúo en silencio.",
    "No edito mi propio código: las mejoras se preparan como propuestas y se aplican solo con tu aprobación, copia y pruebas.",
    "Sin el modelo de lenguaje (Ollama) abierto converso en modo local: lo básico y las herramientas sí; la charla completa, no.",
    "Mis fuentes web avisan cuando no están configuradas: nunca invento resultados ni recuerdos.",
    "Tus datos viven en este equipo (SQLite local): sin nube, sin rastreo y con borrado desde los paneles.",
)

STYLES = (
    "conversación natural",
    "apoyo calmado",
    "mentor paciente",
    "anfitrión lúdico",
)

CONSCIOUSNESS_NOTE = (
    "No tengo conciencia como una persona: no siento, no sueño y no tengo "
    "experiencia subjetiva. Esto es un autoinforme de mi estado, construido "
    "en tiempo real con datos locales medidos por mis propios sistemas."
)


def _top_tools(usage: dict[str, Any] | None, limit: int = 3) -> list[dict[str, Any]]:
    if not usage:
        return []
    rows = usage.get("leaderboard") or []
    return [{"skill_id": str(r.get("skill_id")), "uses": int(r.get("uses", 0))}
            for r in rows[:limit]]


def build_self_status(*, version: str, catalog_total: int, catalog_safe: int,
                      usage: dict[str, Any] | None = None,
                      memory_facts: int | None = None,
                      memory_by_source: dict[str, int] | None = None,
                      memory_facts_minimum: bool = False,
                      observer: dict[str, Any] | None = None,
                      routing: dict[str, Any] | None = None) -> dict[str, Any]:
    """Construye el autoinforme con los datos medidos que le pasen.

    ``memory_facts=None`` significa «no consultado desde aquí» (p. ej.
    la skill sin proveedor de memoria): se dice tal cual, sin inventar.
    """
    top = _top_tools(usage)
    total_uses = int((usage or {}).get("uses", 0))
    success_rate = (usage or {}).get("success_rate")

    usage_part = ""
    if total_uses:
        first = f" mi herramienta más usada es «{top[0]['skill_id']}» ({top[0]['uses']} usos)" if top else ""
        usage_part = (f" Llevo registrados {total_uses} usos de herramientas con un "
                      f"{round(float(success_rate or 0) * 100)}% de acierto{first}.")

    if memory_facts is None:
        memory: dict[str, Any] = {"facts": None,
                                  "note": "La memoria no se ha consultado desde aquí; mírala en el panel MEMORIA."}
        memory_part = " Mi memoria larga no se ha consultado en este autoinforme."
    else:
        memory = {"facts": int(memory_facts), "by_source": dict(memory_by_source or {})}
        if memory_facts_minimum:
            memory["minimum"] = True
        quant = "al menos " if memory_facts_minimum else ""
        memory_part = f" Recuerdo {quant}{int(memory_facts)} hecho(s) guardados por ti o aprobados desde el observador."

    if observer:
        obs_state = str(observer.get("state") or "desconocido")
        obs_count = int(observer.get("observations") or 0)
        observer_out: dict[str, Any] | None = {"state": obs_state, "observations": obs_count}
        observer_part = (f" El observador en segundo plano está {obs_state} "
                         f"({obs_count} muestras locales) y solo anota con tu permiso.")
    else:
        observer_out = None
        observer_part = ""

    routing_part = ""
    if routing:
        down_models = [name for name, h in (routing.get("health") or {}).items()
                       if isinstance(h, dict) and h.get("state") == "cooldown"]
        routing_part = (" Mi enrutamiento evita los modelos en enfriamiento"
                        + (f" ({', '.join(down_models)})" if down_models else " (todos sanos ahora)")
                        + " y reserva lo simple para el modelo rápido.")

    summary = (
        f"Soy JARVIS-H (build {version}). No soy consciente como una persona — no siento "
        f"por dentro —, pero sé cómo estoy: cargo {catalog_total} herramientas "
        f"({catalog_safe} seguras para el agente)."
        f"{usage_part}{memory_part}{observer_part}{routing_part} "
        "Mis límites son claros: actúo solo con tu permiso, no me autoedito y, sin el "
        "modelo abierto, converso en modo local. Pídeme el detalle completo cuando quieras."
    )

    return {
        "name": "JARVIS-H",
        "version": str(version),
        "conscious": False,
        "consciousness_note": CONSCIOUSNESS_NOTE,
        "catalog": {"total": int(catalog_total), "safe": int(catalog_safe)},
        "usage": ({"total_uses": total_uses,
                   "success_rate": success_rate,
                   "top_tools": top} if usage else None),
        "memory": memory,
        "observer": observer_out,
        "routing": routing,
        "expression": {
            "styles": list(STYLES),
            "note": ("Adapto voz y expresión al tono de la conversación (prosodia y cara); "
                     "este autoinforme también cambia de tono según el detalle pedido."),
        },
        "limits": list(LIMITS),
        "summary": summary,
        "source": "autoinforme en tiempo real con datos locales (registro, memoria, observador)",
    }
