from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from collections import deque
import math
import re


class TaskGraphError(ValueError):
    """Invalid task dependency graph or task definition."""


@dataclass(frozen=True)
class TaskGraph:
    """Validated directed acyclic graph for multi-stage work.

    Dependencies point from a task to the tasks that must finish before it.
    The graph is descriptive only; it never executes tasks.
    """

    tasks: tuple[dict[str, Any], ...]

    @classmethod
    def build(cls, raw_tasks: Any, *, maximum: int = 50) -> "TaskGraph":
        if isinstance(maximum, bool) or not isinstance(maximum, int) or not 1 <= maximum <= 500:
            raise TaskGraphError("El límite máximo de tareas debe estar entre 1 y 500.")
        if not isinstance(raw_tasks, list) or not 1 <= len(raw_tasks) <= maximum:
            raise TaskGraphError(f"Se requieren entre 1 y {maximum} tareas.")
        clean: list[dict[str, Any]] = []
        identifiers: set[str] = set()
        for index, raw in enumerate(raw_tasks):
            if not isinstance(raw, dict):
                raise TaskGraphError(f"La tarea {index + 1} debe ser un objeto.")
            raw_id = raw.get("id", raw.get("key", f"task-{index + 1}"))
            if not isinstance(raw_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", raw_id):
                raise TaskGraphError(f"Identificador inválido en la tarea {index + 1}.")
            if raw_id in identifiers:
                raise TaskGraphError(f"Identificador duplicado: {raw_id}.")
            identifiers.add(raw_id)
            title = raw.get("title")
            if not isinstance(title, str) or not title.strip() or len(title.strip()) > 160:
                raise TaskGraphError(f"Título inválido en la tarea {index + 1}.")
            dependencies = raw.get("depends_on", raw.get("dependencies", []))
            if not isinstance(dependencies, list) or any(not isinstance(dep, str) for dep in dependencies):
                raise TaskGraphError(f"Dependencias inválidas en {raw_id}.")
            if len(set(dependencies)) != len(dependencies) or raw_id in dependencies:
                raise TaskGraphError(f"Dependencias repetidas o autorreferenciadas en {raw_id}.")
            duration = raw.get("estimated_minutes", 1)
            if isinstance(duration, bool) or not isinstance(duration, (int, float)):
                raise TaskGraphError(f"Duración estimada inválida en {raw_id}.")
            if not math.isfinite(float(duration)) or float(duration) <= 0 or float(duration) > 100_000:
                raise TaskGraphError(f"Duración estimada fuera de rango en {raw_id}.")
            clean.append({
                "id": raw_id,
                "title": title.strip(),
                "depends_on": list(dependencies),
                "estimated_minutes": float(duration),
                "acceptance_criteria": str(raw.get("acceptance_criteria", ""))[:1000],
            })

        by_id = {task["id"]: task for task in clean}
        for task in clean:
            missing = set(task["depends_on"]) - by_id.keys()
            if missing:
                raise TaskGraphError(f"Dependencias inexistentes en {task['id']}: {', '.join(sorted(missing))}.")

        # Kahn's algorithm gives a stable topological order and detects cycles.
        incoming = {task["id"]: len(task["depends_on"]) for task in clean}
        outgoing: dict[str, list[str]] = {task["id"]: [] for task in clean}
        for task in clean:
            for dependency in task["depends_on"]:
                outgoing[dependency].append(task["id"])
        ready = deque(task["id"] for task in clean if incoming[task["id"]] == 0)
        order: list[str] = []
        while ready:
            current = ready.popleft()
            order.append(current)
            for child in outgoing[current]:
                incoming[child] -= 1
                if incoming[child] == 0:
                    ready.append(child)
        if len(order) != len(clean):
            raise TaskGraphError("El plan contiene una dependencia circular.")
        return cls(tuple(clean))

    def layers(self) -> list[list[str]]:
        """Return dependency layers; tasks in each layer are concurrently eligible."""
        remaining = {task["id"]: set(task["depends_on"]) for task in self.tasks}
        completed: set[str] = set()
        layers: list[list[str]] = []
        while len(completed) < len(remaining):
            layer = [task["id"] for task in self.tasks
                     if task["id"] not in completed and remaining[task["id"]] <= completed]
            if not layer:  # Defensive: build() already rejects cycles.
                raise TaskGraphError("No se pudo resolver el orden de dependencias.")
            layers.append(layer)
            completed.update(layer)
        return layers

    def critical_path_minutes(self) -> float:
        """Compute an estimated critical path; it is a planning estimate, not a promise."""
        by_id = {task["id"]: task for task in self.tasks}
        longest: dict[str, float] = {}
        for layer in self.layers():
            for task_id in layer:
                task = by_id[task_id]
                parent = max((longest[dep] for dep in task["depends_on"]), default=0.0)
                longest[task_id] = parent + task["estimated_minutes"]
        return round(max(longest.values(), default=0.0), 2)

    def to_dict(self) -> dict[str, Any]:
        layers = self.layers()
        return {
            "tasks": [dict(task) for task in self.tasks],
            "layers": layers,
            "task_count": len(self.tasks),
            "parallel_groups": sum(1 for layer in layers if len(layer) > 1),
            "critical_path_minutes_estimate": self.critical_path_minutes(),
        }
