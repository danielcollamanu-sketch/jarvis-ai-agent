from __future__ import annotations

"""Bounded data-flow composition for reviewed, read-only JARVIS skills.

The workflow runner is intentionally not a general automation engine: it cannot
execute shell commands, write files, mutate permissions, recurse into itself, or
call skills outside an explicit allowlist. Each step receives JSON arguments;
outputs can be passed forward with a small, typed-by-structure $ref expression.
"""

import json
import re
from typing import Any

from core.brain.task_graph import TaskGraph, TaskGraphError


class WorkflowError(ValueError):
    pass


_STEP_ID = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,31}$")
_REF = re.compile(r"^([A-Za-z][A-Za-z0-9_-]{0,31})\.result(?:\.(.+))?$")


def _encoded_size(value: Any) -> int:
    try:
        return len(json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8"))
    except (TypeError, ValueError, RecursionError) as exc:
        raise WorkflowError("El flujo contiene datos que no son JSON válido.") from exc


def _find_refs(value: Any, refs: set[str], depth: int = 0) -> None:
    if depth > 10:
        raise WorkflowError("Los argumentos del flujo son demasiado profundos.")
    if isinstance(value, dict):
        if set(value) == {"$ref"}:
            ref = value["$ref"]
            if not isinstance(ref, str):
                raise WorkflowError("Cada $ref debe ser texto.")
            match = _REF.fullmatch(ref)
            if not match:
                raise WorkflowError("Referencia inválida. Usa step_id.result.campo.")
            refs.add(match.group(1))
            return
        for child in value.values():
            _find_refs(child, refs, depth + 1)
    elif isinstance(value, list):
        for child in value:
            _find_refs(child, refs, depth + 1)
    elif isinstance(value, (str, int, float, bool)) or value is None:
        return
    else:
        raise WorkflowError("Los argumentos deben contener únicamente datos JSON.")


def _resolve(value: Any, outputs: dict[str, dict[str, Any]], depth: int = 0) -> Any:
    if depth > 10:
        raise WorkflowError("La resolución de referencias superó la profundidad permitida.")
    if isinstance(value, dict):
        if set(value) == {"$ref"}:
            ref = value["$ref"]
            match = _REF.fullmatch(ref) if isinstance(ref, str) else None
            if not match:
                raise WorkflowError("Referencia inválida.")
            step_id, path = match.groups()
            if step_id not in outputs:
                raise WorkflowError(f"La salida del paso '{step_id}' todavía no está disponible.")
            current: Any = outputs[step_id]
            if path:
                for part in path.split("."):
                    if isinstance(current, dict) and part in current:
                        current = current[part]
                    elif isinstance(current, list) and part.isdigit() and int(part) < len(current):
                        current = current[int(part)]
                    else:
                        raise WorkflowError(f"La ruta de referencia '{ref}' no existe.")
            # Copy through JSON to prevent accidental shared mutable structures.
            return json.loads(json.dumps(current, ensure_ascii=False, allow_nan=False))
        return {key: _resolve(child, outputs, depth + 1) for key, child in value.items()}
    if isinstance(value, list):
        return [_resolve(child, outputs, depth + 1) for child in value]
    return value


def run_skill_workflow(registry: Any, args: dict[str, Any], *, allowed_skill_ids: set[str] | frozenset[str],
                       max_steps: int = 8, max_total_output_bytes: int = 48_000) -> dict[str, Any]:
    if not isinstance(args, dict):
        raise WorkflowError("Los argumentos del flujo deben ser un objeto JSON.")
    if isinstance(max_steps, bool) or not isinstance(max_steps, int) or not 1 <= max_steps <= 12:
        raise WorkflowError("max_steps debe estar entre 1 y 12.")
    if (isinstance(max_total_output_bytes, bool) or not isinstance(max_total_output_bytes, int)
            or not 1024 <= max_total_output_bytes <= 1_000_000):
        raise WorkflowError("max_total_output_bytes debe estar entre 1024 y 1000000.")
    if not isinstance(allowed_skill_ids, (set, frozenset)):
        raise WorkflowError("La lista de habilidades permitidas no es válida.")
    raw_steps = args.get("steps")
    if not isinstance(raw_steps, list) or not 1 <= len(raw_steps) <= max_steps:
        raise WorkflowError(f"steps debe contener entre 1 y {max_steps} pasos.")
    if args.get("stop_on_error", True) is not True:
        raise WorkflowError("Por seguridad, stop_on_error debe permanecer en true.")

    seen: set[str] = set()
    clean: list[dict[str, Any]] = []
    for index, raw in enumerate(raw_steps, 1):
        if not isinstance(raw, dict):
            raise WorkflowError(f"El paso {index} debe ser un objeto.")
        step_id = raw.get("id", f"step{index}")
        skill_id = raw.get("skill_id", raw.get("skill"))
        arguments = raw.get("arguments", {})
        if not isinstance(step_id, str) or not _STEP_ID.fullmatch(step_id) or step_id in seen:
            raise WorkflowError(f"Identificador de paso inválido o duplicado: {step_id!r}.")
        seen.add(step_id)
        if not isinstance(skill_id, str) or skill_id not in allowed_skill_ids:
            raise WorkflowError(f"La habilidad '{skill_id}' no está permitida en flujos compuestos.")
        if skill_id in {"workflow_compose", "task_create", "web_search", "secure_token"}:
            raise WorkflowError(f"La habilidad '{skill_id}' no puede anidarse en un flujo.")
        if not isinstance(arguments, dict):
            raise WorkflowError(f"Los argumentos del paso '{step_id}' deben ser un objeto.")
        dependencies = raw.get("depends_on", [])
        if not isinstance(dependencies, list) or any(not isinstance(item, str) for item in dependencies):
            raise WorkflowError(f"depends_on de '{step_id}' debe ser una lista de IDs.")
        refs: set[str] = set()
        _find_refs(arguments, refs)
        optional_raw = raw.get("optional", False)
        if not isinstance(optional_raw, bool):
            raise WorkflowError(f"«optional» de '{step_id}' debe ser booleano.")
        when_raw = raw.get("when")
        if when_raw is not None:
            if not isinstance(when_raw, dict):
                raise WorkflowError(f"«when» de '{step_id}' debe ser un objeto con $ref.")
            when_ref = when_raw.get("$ref")
            when_match = _REF.fullmatch(when_ref) if isinstance(when_ref, str) else None
            if when_match is None:
                raise WorkflowError(f"«when» de '{step_id}' necesita un $ref válido (paso.result.campo).")
            refs.add(when_match.group(1))
        merged_dependencies = sorted(set(dependencies) | refs)
        clean.append({"id": step_id, "title": str(raw.get("title", skill_id))[:160],
                      "skill_id": skill_id, "arguments": arguments,
                      "depends_on": merged_dependencies,
                      "optional": optional_raw, "when": when_raw,
                      "estimated_minutes": 1})

    graph_tasks = [{key: item[key] for key in ("id", "title", "depends_on", "estimated_minutes")} for item in clean]
    try:
        graph = TaskGraph.build(graph_tasks, maximum=max_steps)
    except TaskGraphError as exc:
        raise WorkflowError(str(exc)) from exc

    by_id = {item["id"]: item for item in clean}
    outputs: dict[str, dict[str, Any]] = {}
    trace: list[dict[str, Any]] = []
    total_output = 0
    failed: set[str] = set()
    condition_skipped: set[str] = set()
    hard_failed: set[str] = set()
    for layer in graph.layers():
        # Parallel layers are reported as eligible, but deliberately executed in a
        # stable sequential order: no thread pool or race over shared application state.
        for step_id in layer:
            step = by_id[step_id]
            failed_blockers = sorted(set(step["depends_on"]) & failed)
            skipped_blockers = sorted(set(step["depends_on"]) & condition_skipped)
            if failed_blockers:
                failed.add(step_id)
                trace.append({"step_id": step_id, "skill_id": step["skill_id"],
                              "status": "skipped_dependency_failed", "blocked_by": failed_blockers})
                continue
            if skipped_blockers:
                condition_skipped.add(step_id)
                trace.append({"step_id": step_id, "skill_id": step["skill_id"],
                              "status": "skipped_dependency_skipped", "blocked_by": skipped_blockers})
                continue
            when = step.get("when")
            if isinstance(when, dict):
                try:
                    ref_value = _resolve({"$ref": when.get("$ref")}, outputs)
                except WorkflowError:
                    condition_ok = False
                else:
                    condition_ok = (ref_value == when.get("equals")) if "equals" in when else bool(ref_value)
                if not condition_ok:
                    condition_skipped.add(step_id)
                    trace.append({"step_id": step_id, "skill_id": step["skill_id"],
                                  "status": "skipped_condition"})
                    continue
            resolved_args = _resolve(step["arguments"], outputs)
            if _encoded_size(resolved_args) > 12_000:
                raise WorkflowError(f"Los argumentos resueltos de '{step_id}' superan 12 KB.")
            try:
                executed = registry.run(step["skill_id"], resolved_args)
                result = executed.get("result") if isinstance(executed, dict) else None
                if not isinstance(result, dict):
                    raise WorkflowError(f"La habilidad '{step['skill_id']}' devolvió un resultado no válido.")
                size = _encoded_size(result)
                total_output += size
                if total_output > max_total_output_bytes:
                    raise WorkflowError("El flujo superó el límite agregado de resultados (48 KB).")
                outputs[step_id] = result
                trace.append({"step_id": step_id, "skill_id": step["skill_id"],
                              "status": "completed", "output_bytes": size, "result": result})
            except Exception as exc:
                failed.add(step_id)
                trace.append({"step_id": step_id, "skill_id": step["skill_id"],
                              "status": "failed", "error": f"{type(exc).__name__}: {str(exc)[:160]}"})
                if not step.get("optional"):
                    hard_failed.add(step_id)
                    break
        if hard_failed:
            completed_or_traced = {item["step_id"] for item in trace}
            for pending_id in [task_id for layer_ids in graph.layers() for task_id in layer_ids if task_id not in completed_or_traced]:
                trace.append({"step_id": pending_id, "skill_id": by_id[pending_id]["skill_id"],
                              "status": "skipped_workflow_stopped", "blocked_by": sorted(failed)})
            break

    completed = [item["step_id"] for item in trace if item["status"] == "completed"]
    condition_done = [item["step_id"] for item in trace if item["status"] == "skipped_condition"]
    errors = [item for item in trace if item["status"] in {"failed", "skipped_dependency_failed", "skipped_workflow_stopped"}]
    return {
        "status": "completed" if not errors and len(completed) + len(condition_done) == len(clean) else "partial_or_failed",
        "step_count": len(clean),
        "completed_count": len(completed),
        "failed_count": sum(1 for item in trace if item["status"] == "failed"),
        "skipped_count": sum(1 for item in trace if item["status"].startswith("skipped_")),
        "condition_skipped_count": len(condition_skipped),
        "execution_order": [item["step_id"] for item in trace],
        "eligible_layers": graph.layers(),
        "critical_path_steps_estimate": len(graph.layers()),
        "outputs": outputs,
        "trace": trace,
        "parallelism_note": "Las capas muestran pasos elegibles en paralelo; esta ejecución los procesa secuencialmente y no promete concurrencia.",
        "side_effects": "read_only_allowlisted_skills_only",
    }
