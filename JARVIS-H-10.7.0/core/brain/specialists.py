from __future__ import annotations

import re
from typing import Any

SPECIALISTS: dict[str, dict[str, str]] = {
    "architect": {"label": "Arquitectura", "purpose": "estructura técnica, dependencias y diseño de sistemas"},
    "engineer": {"label": "Ingeniería", "purpose": "implementación, código, pruebas y depuración"},
    "game_designer": {"label": "Diseño de videojuegos", "purpose": "mecánicas, bucle jugable, niveles, balance, accesibilidad y pruebas de jugabilidad"},
    "researcher": {"label": "Investigación", "purpose": "fuentes, evidencia, actualidad e incertidumbre"},
    "strategist": {"label": "Estrategia", "purpose": "objetivos, prioridades, riesgos y decisiones"},
    "designer": {"label": "Diseño", "purpose": "experiencia de usuario, contenido y coherencia visual"},
    "analyst": {"label": "Análisis", "purpose": "datos, comparaciones, causas y validación"},
    "tutor": {"label": "Tutor", "purpose": "enseñanza progresiva, ejemplos y evaluación"},
    "producer": {"label": "Producción", "purpose": "documentos, audio, video y entregables"},
}


def route_specialists(request: str) -> dict[str, Any]:
    """Return an explainable team proposal. This routes work; it does not fabricate agent calls."""
    text = str(request or "").strip().lower()
    patterns = {
        "architect": r"arquitectura|sistema|plataforma|estructura|integraci[oó]n|aplicaci[oó]n|app",
        "game_designer": r"videojuego|videojuegos|game studio|godot|pygame|unity|unreal|mec[aá]nicas de juego|nivel del juego|sprites",
        "engineer": r"c[oó]digo|programa|bug|depura|api|software|script|desarroll|implement",
        "researcher": r"investiga|fuentes|actualidad|art[ií]culos|compara estudios|documentaci[oó]n",
        "strategist": r"planifica|estrategia|proyecto|prioridad|roadmap|decisi[oó]n|objetivo",
        "designer": r"interfaz|dise[ñn]o|ux|ui|visual|estilo|marca|presentaci[oó]n",
        "analyst": r"analiza|datos|estad[ií]stica|m[eé]tricas|riesgos|viabilidad|auditor[ií]a",
        "tutor": r"aprende|ens[eé]ñame|estudia|explica|curso|practica|ejercicio",
        "producer": r"documento|word|excel|ppt|pdf|audio|video|juego|exporta|presentaci[oó]n",
    }
    scores = {key: len(re.findall(pattern, text, re.I)) for key, pattern in patterns.items()}
    ranked = sorted(((score, key) for key, score in scores.items() if score), reverse=True)
    if not ranked: ranked = [(1, "analyst"), (1, "strategist")]
    team = [key for _, key in ranked[:4]]
    if len(team) == 1 and team[0] not in {"strategist", "analyst"}: team.append("analyst")
    return {"team": [{"id": key, **SPECIALISTS[key]} for key in team],
            "lead": team[0], "coordination": "El coordinador conserva el objetivo original, reúne entregables y verifica consistencia.",
            "note": "Asignación heurística de especialidades; no representa llamadas independientes a varios modelos."}
