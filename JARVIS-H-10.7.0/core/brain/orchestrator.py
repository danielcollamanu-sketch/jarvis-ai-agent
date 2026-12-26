from __future__ import annotations

from math import ceil, isfinite
import re
from typing import Any

from core.brain.specialists import route_specialists
from core.brain.task_graph import TaskGraph, TaskGraphError


class TaskOrchestrator:
    """Deterministic work-scope analyzer and execution-contract builder.

    It does not pretend to be a second LLM or a team of independent agents. It prepares
    an explicit work contract for the configured model and validates task graphs before
    they are handed to the durable mission system.
    """

    LARGE_SCOPE = re.compile(
        r"\b(sistema completo|proyecto completo|desde cero|de principio a fin|end.to.end|"
        r"aplicaci[oó]n completa|plataforma completa|arquitectura integral|todo el proyecto|"
        r"producci[oó]n|escala|m[aá]xima complejidad|muchas tareas|todas las herramientas|"
        r"much[ií]simo m[aá]s h[aá]bil|tareas m[aá]s complejas|mucho m[aá]s avanzado|"
        r"potencia la ia|perfecciona la ia|evoluciona las herramientas|corrige errores)\b", re.I,
    )
    STAGE_MARKERS = re.compile(
        r"\b(etapas|fases|m[oó]dulos|componentes|dependencias|integraci[oó]n|despliegue|"
        r"validaci[oó]n|pruebas|mantenimiento|investigaci[oó]n|implementaci[oó]n|auditor[ií]a)\b", re.I,
    )
    ACTION_MARKERS = re.compile(
        r"\b(analiza|investiga|dise[nñ]a|planifica|construye|implementa|integra|optimiza|"
        r"corrige|depura|prueba|verifica|documenta|compara|automatiza|desarrolla|"
        r"migra|despliega|refactoriza|audita|monitoriza|coordina)\w*\b", re.I,
    )

    def assess(self, request: str, cognitive: dict[str, Any] | None = None) -> dict[str, Any]:
        text = str(request or "").strip()
        cognitive = cognitive if isinstance(cognitive, dict) else {}
        words = re.findall(r"\w+", text, flags=re.UNICODE)
        actions = list(dict.fromkeys(match.group(0).lower() for match in self.ACTION_MARKERS.finditer(text)))
        stages = len(self.STAGE_MARKERS.findall(text))
        large_scope = bool(self.LARGE_SCOPE.search(text))
        try:
            complexity = float(cognitive.get("complexity", 0.0) or 0.0)
        except (TypeError, ValueError, OverflowError):
            complexity = 0.0
        if not isfinite(complexity):
            complexity = 0.0
        complexity = max(0.0, min(1.0, complexity))
        secondary = cognitive.get("secondary_categories", [])
        if not isinstance(secondary, (list, tuple, set)):
            secondary = []
        category_count = 1 + min(len(secondary), 10)
        scope_score = min(1.0, complexity * 0.68 + min(len(actions), 8) * 0.035
                          + min(stages, 8) * 0.025 + (0.16 if large_scope else 0.0)
                          + min(max(0, category_count - 1), 3) * 0.045)
        if large_scope or scope_score >= 0.72 or (len(actions) >= 5 and stages >= 3):
            level = "program_scale"
            stage_budget = max(8, min(16, ceil(max(scope_score, 0.72) * 16)))
            verification = "adversarial"
        elif scope_score >= 0.43 or stages >= 2 or len(actions) >= 3:
            level = "multi_stage"
            stage_budget = max(4, min(10, ceil(max(scope_score, 0.43) * 12)))
            verification = "rigorous"
        else:
            level = "focused"
            stage_budget = max(1, min(4, int(cognitive.get("estimated_steps", 2) or 2)))
            verification = "standard" if complexity >= 0.3 else "basic"
        specialist_plan = route_specialists(text)
        role_ids = [entry["id"] for entry in specialist_plan.get("team", [])]
        return {
            "work_mode": level,
            "orchestration_required": level != "focused",
            "scope_score": round(scope_score, 2),
            "estimated_stage_budget": stage_budget,
            "verification_depth": verification,
            "action_signals": actions[:8],
            "stage_signals": stages,
            "large_scope_signal": large_scope,
            "word_count": len(words),
            "specialist_roles": role_ids,
            "specialist_routing_note": specialist_plan.get("note", "Asignación heurística"),
            "parallelizable": level != "focused" and len(role_ids) > 1,
            "checkpoint_policy": "por_hito" if level == "program_scale" else "por_etapa" if level == "multi_stage" else "al_final",
        }

    @staticmethod
    def execution_brief(assessment: dict[str, Any]) -> str:
        mode = assessment.get("work_mode", "focused")
        if mode == "focused":
            return (
                "CONTRATO DE TRABAJO: resuelve el objetivo de forma directa. Comprueba las restricciones, "
                "los datos y el formato antes de responder."
            )
        return (
            "PROTOCOLO DE ORQUESTACIÓN PARA TRABAJO COMPLEJO:\n"
            f"- Escala estimada: {mode}; presupuesto orientativo de etapas: {assessment.get('estimated_stage_budget', 4)}.\n"
            f"- Profundidad de verificación: {assessment.get('verification_depth', 'rigorous')}; "
            f"política de puntos de control: {assessment.get('checkpoint_policy', 'por_etapa')}.\n"
            f"- Especialidades sugeridas (enrutamiento heurístico, no agentes independientes): "
            f"{', '.join(assessment.get('specialist_roles', [])) or 'analyst, strategist'}.\n"
            "- Convierte el objetivo en entregables verificables; separa investigación, diseño, implementación, "
            "integración, pruebas y documentación cuando correspondan.\n"
            "- Define dependencias explícitas y distingue trabajo paralelo de trabajo secuencial. No declares "
            "paralelismo real si no dispones de ejecutores concurrentes.\n"
            "- Antes de cerrar cada etapa, contrasta su salida con criterios de aceptación concretos. "
            "Si algo falla, identifica la causa probable, conserva lo que sí funciona y vuelve a probar.\n"
            "- Haz una revisión final adversarial: casos límite, datos inválidos, seguridad, regresión y pruebas de regresiones, "
            "consistencia entre módulos y requisitos omitidos.\n"
            "- Mantén una lista explícita de supuestos, riesgos, elementos no verificados y bloqueos. "
            "No inventes resultados, pruebas, archivos, fuentes ni acciones ejecutadas.\n"
            "- Si el trabajo es demasiado grande para una sola respuesta, entrega una parte funcional y "
            "un estado preciso del trabajo restante; no simules completitud.\n"
            "- Conserva el objetivo original y todas sus restricciones durante toda la ejecución."
        )

    @staticmethod
    def validate_task_graph(steps: Any) -> dict[str, Any]:
        try:
            return TaskGraph.build(steps).to_dict()
        except TaskGraphError as exc:
            raise ValueError(str(exc)) from exc
