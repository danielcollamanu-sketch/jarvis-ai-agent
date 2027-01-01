from __future__ import annotations

from dataclasses import asdict, dataclass, field
import inspect
import re
from typing import Any

from core.brain.llm_manager import LLMManager
from core.brain.orchestrator import TaskOrchestrator
from core.brain.task_graph import TaskGraph, TaskGraphError


@dataclass
class PlanResult:
    objective: str
    plan: str
    executed: bool = False
    available: bool = True
    note: str = "El plan es una propuesta. No se ejecutó ninguna acción."
    steps: list[dict[str, Any]] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    success_criteria: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    structure_quality: str = "unparsed"
    dependency_graph: dict[str, Any] = field(default_factory=dict)
    verification_plan: list[str] = field(default_factory=list)
    work_assessment: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class Planner:
    """Hierarchical, consultative planner. Produces a preview, never executes actions."""

    STEP = re.compile(r"^\s*(?:#{1,6}\s*)?(?:\d{1,2}[.)]|[-*•])\s+(.+?)\s*$")

    def __init__(self, llm: LLMManager) -> None:
        self.llm = llm
        self.orchestrator = TaskOrchestrator()

    @staticmethod
    def _clean_item(value: str) -> str:
        value = re.sub(r"\*\*(.*?)\*\*", r"\1", value)
        value = re.sub(r"`([^`]*)`", r"\1", value)
        return re.sub(r"\s+", " ", value).strip(" \t-:;.")[:420]

    @classmethod
    def _extract_list(cls, plan: str, heading_names: tuple[str, ...], limit: int = 12,
                      with_lines: bool = False):
        """Extrae ítems de una sección; con with_lines devuelve (ítem, línea cruda).

        v70: las líneas crudas permiten alinear cada paso aceptado con su
        texto original (para leer dependencias declaradas en la propia línea).
        """
        lines = str(plan or "").splitlines()
        active = False
        found_heading = False
        output: list[str] = []
        output_lines: list[tuple[str, str]] = []
        heading_pattern = re.compile(r"^\s{0,3}#{1,6}\s*(.*?)\s*$|^\s*([A-ZÁÉÍÓÚÜÑ][A-ZÁÉÍÓÚÜÑ /_-]{2,})\s*:?\s*$", re.I)
        for line in lines:
            heading = heading_pattern.match(line)
            if heading:
                name = (heading.group(1) or heading.group(2) or "").strip().lower()
                normalized = re.sub(r"[^a-záéíóúüñ]+", " ", name)
                active = any(term in normalized for term in heading_names)
                found_heading = True
                continue
            match = cls.STEP.match(line)
            if match and (active or not found_heading):
                item = cls._clean_item(match.group(1))
                if len(item) >= 5 and item not in output:
                    output.append(item)
                    output_lines.append((item, line))
                    if len(output) >= limit:
                        break
        return output_lines if with_lines else output

    @classmethod
    def _prose_step_sentences(cls, plan: str) -> list[str]:
        """v70: planes en prosa («Primero… Luego… Después…») sin ninguna lista."""
        text = re.sub(r"\s+", " ", str(plan or "")).strip()
        markers = ("primero", "luego", "después", "despues", "finalmente",
                   "por último", "por ultimo", "a continuación", "a continuacion",
                   "en primer lugar", "en segundo lugar", "en tercer lugar",
                   "para empezar", "al principio")
        picked: list[str] = []
        # v70: «…y finalmente se vende» encadena dos etapas en una frase.
        fragments = re.split(
            r"\s+y\s+(?=(?:finalmente|luego|despu[eé]s|por\s+[uú]ltimo)\b)", text, flags=re.I)
        sentences = [s for frag in fragments for s in re.split(r"(?<=[.!?])\s+", frag)]
        for sentence in sentences:
            lowered = sentence.strip().lower().lstrip("¿¡#-*•> ")
            if not any(lowered.startswith(marker) for marker in markers):
                continue
            title = cls._clean_item(sentence.strip().rstrip(".!?"))
            if len(title) >= 12 and title not in picked:
                picked.append(title)
            if len(picked) >= 20:
                break
        return picked

    @classmethod
    def _extract_steps(cls, plan: str) -> list[dict[str, Any]]:
        items = cls._extract_list(plan, ("pasos", "etapas", "plan de accion", "plan de acción", "ejecucion", "ejecución", "steps", "milestones"), 20)
        if not items:
            # Fallback: parse a numbered list in any section, still preview-only.
            items = []
            for line in str(plan or "").splitlines():
                match = cls.STEP.match(line)
                if match:
                    item = cls._clean_item(match.group(1))
                    if len(item) >= 5 and item not in items:
                        items.append(item)
                if len(items) >= 20:
                    break
        if not items:
            items = cls._prose_step_sentences(plan)  # v70: prosa secuencial
        return [
            {"id": index + 1, "title": title, "status": "proposed", "dependencies": [],
             "requires_approval": True}
            for index, title in enumerate(items)
        ]

    @staticmethod
    def _attach_explicit_dependencies(plan: str, steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Attach only dependencies explicitly stated in the model's dependency section."""
        if not steps:
            return steps
        lines = str(plan or "").splitlines()
        in_dependency_section = False
        relations: dict[int, set[int]] = {}
        heading = re.compile(r"^\s{0,3}#{1,6}\s*(.*?)\s*$", re.I)
        relation = re.compile(
            r"(?:paso|step)\s*(\d{1,2})\s*"
            r"(?:depende\s+(?:del|de)|requiere|va\s+despu[eé]s\s+(?:del|de)|despu[eé]s\s+(?:del|de)|tras)\s*"
            r"(?:(?:los|las)\s+)?(?:(?:pasos?|steps?)\s*)?"
            r"((?:\d{1,2})(?:[\s,;y]+\d{1,2})*)", re.I,
        )
        for line in lines:
            head = heading.match(line)
            if head:
                name = re.sub(r"[^a-záéíóúüñ]+", " ", head.group(1).lower()).strip()
                in_dependency_section = any(term in name for term in (
                    # v70: un encabezado pelado «## Dependencias» no activaba
                    # (exigía «mapa de dependencias» literal).
                    "dependencias", "dependency map", "dependencies",
                ))
                continue
            if not in_dependency_section:
                continue
            match = relation.search(line)
            if not match:
                continue
            target = int(match.group(1))
            parents = [int(value) for value in re.findall(r"\d+", match.group(2))]
            if target < 1 or target > len(steps):
                continue
            for parent in parents:
                if 1 <= parent <= len(steps) and parent != target:
                    relations.setdefault(target, set()).add(parent)
        # v70: dependencia declarada en la propia línea del paso
        # («2. Crear la API (depende del paso 1)»): el paso es el portador.
        inline = re.compile(
            r"(?:depende\s+(?:del|de\s+la|de)|despu[eé]s\s+(?:del|de)|"
            r"luego\s+(?:del|de)|tras\s+el|requiere\s+(?:el\s+)?)\s*paso\s*(\d{1,2})", re.I)
        step_lines = Planner._extract_list(
            plan, ("pasos", "etapas", "plan de accion", "plan de acción",
                   "ejecucion", "ejecución", "steps", "milestones"), 20, with_lines=True)
        if len(step_lines) == len(steps):
            for index, (_title, raw_line) in enumerate(step_lines, start=1):
                for parent_s in inline.findall(raw_line):
                    parent = int(parent_s)
                    if 1 <= parent <= len(steps) and parent != index:
                        relations.setdefault(index, set()).add(parent)
        for index, step in enumerate(steps, start=1):
            step["key"] = f"step-{index}"
            step["depends_on"] = [f"step-{parent}" for parent in sorted(relations.get(index, set()))]
            step["dependency_confidence"] = "explicit" if step["depends_on"] else "not_specified"
        return steps

    def create_plan(self, objective: str) -> PlanResult:
        if not isinstance(objective, str):
            raise ValueError("El objetivo debe ser texto.")
        objective = objective.strip()
        if not objective:
            raise ValueError("El objetivo no puede estar vacío.")
        if len(objective) > 4000:
            raise ValueError("El objetivo supera los 4000 caracteres.")
        assessment = self.orchestrator.assess(objective)
        execution_brief = self.orchestrator.execution_brief(assessment)
        planner_method = self.llm.plan_task
        try:
            parameters = inspect.signature(planner_method).parameters
            accepts_brief = "execution_brief" in parameters or any(
                item.kind == inspect.Parameter.VAR_KEYWORD for item in parameters.values()
            )
        except (TypeError, ValueError):
            accepts_brief = False
        plan = (planner_method(objective, execution_brief=execution_brief)
                if accepts_brief else planner_method(objective))
        plan = str(plan or "")
        failed = plan.startswith((
            "No está instalada la biblioteca del motor lingüístico",
            "No pude conectar con el motor lingüístico",
            "No se obtuvo respuesta del motor lingüístico",
        ))
        if failed:
            return PlanResult(
                objective=objective, plan=plan, available=False,
                note="No se pudo generar el plan porque el motor lingüístico no está disponible.",
                work_assessment=assessment,
            )
        steps = self._extract_steps(plan)
        self._attach_explicit_dependencies(plan, steps)
        risks = self._extract_list(plan, ("riesgos", "risk", "mitigaciones"), 10)
        criteria = self._extract_list(plan, ("criterios de exito", "criterios de éxito", "exito", "éxito", "validacion", "validación", "success criteria", "acceptance criteria", "verification"), 10)
        assumptions = self._extract_list(plan, ("supuestos", "asunciones", "dependencias", "precondiciones", "assumptions", "dependencies"), 10)
        verification = self._extract_list(plan, ("plan de verificacion", "plan de verificación", "verificacion tecnica", "verificación técnica", "pruebas", "testing"), 12)
        graph_report: dict[str, Any] = {}
        graph_valid = True
        if steps:
            try:
                graph_report = TaskGraph.build([
                    {"id": step["key"], "title": step["title"], "depends_on": step["depends_on"]}
                    for step in steps
                ]).to_dict()
            except TaskGraphError:
                graph_valid = False
                for step in steps:
                    step["depends_on"] = []
                    step["dependency_confidence"] = "invalid_map_removed"
        quality = "structured" if steps and (risks or criteria) and graph_valid else "partial" if steps else "text_only"
        note = "Plan estructurado como propuesta. No se ejecutó ninguna acción ni se crearon tareas."
        if not steps:
            note += " No se pudieron extraer pasos fiables; revisa el texto completo antes de convertirlo en tareas."
        if not graph_valid:
            note += " El mapa de dependencias no pasó la validación y se dejó sin dependencias para evitar un orden falso."
        if assessment.get("orchestration_required"):
            note += " Incluye evaluación de alcance para trabajo multi-etapa; las duraciones y paralelismos siguen siendo estimaciones."
        return PlanResult(
            objective=objective, plan=plan, available=True, note=note,
            steps=steps, risks=risks, success_criteria=criteria,
            assumptions=assumptions, structure_quality=quality,
            dependency_graph=graph_report, verification_plan=verification,
            work_assessment=assessment,
        )

