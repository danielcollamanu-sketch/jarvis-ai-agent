from __future__ import annotations

"""Additional deterministic project, API, data and game-design tools."""

import json
import math
import re
from collections import Counter, deque
from typing import Any

from core.brain.task_graph import TaskGraph, TaskGraphError


def _text(value: Any, name: str, *, limit: int = 12000) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"{name} debe ser texto no vacío de hasta {limit} caracteres.")
    return value.strip()


def _list(value: Any, name: str, *, minimum: int = 1, maximum: int = 200) -> list[Any]:
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        raise ValueError(f"{name} debe contener entre {minimum} y {maximum} elementos.")
    return value


def game_state_machine_audit(args: dict[str, Any]) -> dict[str, Any]:
    states = _list(args.get("states"), "states", maximum=120)
    transitions = _list(args.get("transitions", []), "transitions", minimum=0, maximum=500)
    initial = _text(args.get("initial_state"), "initial_state", limit=80)
    terminals_raw = args.get("terminal_states", [])
    if not isinstance(terminals_raw, list) or len(terminals_raw) > 120 or any(not isinstance(x, str) for x in terminals_raw):
        raise ValueError("terminal_states debe ser una lista de nombres de estado.")
    normalized: list[str] = []
    for state in states:
        value = _text(state, "state", limit=80)
        if value in normalized:
            raise ValueError(f"Estado duplicado: {value}.")
        normalized.append(value)
    known = set(normalized)
    if initial not in known:
        raise ValueError("initial_state debe existir en states.")
    terminals = set(terminals_raw)
    unknown_terminals = sorted(terminals - known)
    adjacency: dict[str, set[str]] = {state: set() for state in normalized}
    reverse: dict[str, set[str]] = {state: set() for state in normalized}
    findings: list[dict[str, str]] = []
    clean_transitions = []
    for index, transition in enumerate(transitions, 1):
        if not isinstance(transition, dict):
            raise ValueError(f"La transición {index} debe ser un objeto.")
        source, target = transition.get("from"), transition.get("to")
        event = str(transition.get("event", ""))[:100]
        if not isinstance(source, str) or not isinstance(target, str):
            raise ValueError(f"La transición {index} requiere from y to.")
        if source not in known or target not in known:
            findings.append({"severity": "high", "code": "unknown_state_reference", "transition": str(index),
                             "message": f"Transición {source!r} → {target!r} referencia un estado inexistente."})
            continue
        adjacency[source].add(target)
        reverse[target].add(source)
        clean_transitions.append({"from": source, "to": target, "event": event})
    reachable = set()
    queue = deque([initial])
    while queue:
        current = queue.popleft()
        if current in reachable:
            continue
        reachable.add(current)
        queue.extend(sorted(adjacency[current] - reachable))
    unreachable = sorted(known - reachable)
    can_reach_terminal = set(terminals & known)
    queue = deque(can_reach_terminal)
    while queue:
        current = queue.popleft()
        for parent in reverse[current] - can_reach_terminal:
            can_reach_terminal.add(parent)
            queue.append(parent)
    cannot_finish = sorted(reachable - can_reach_terminal) if terminals else []
    for state in unreachable:
        findings.append({"severity": "medium", "code": "unreachable_state", "state": state,
                         "message": f"El estado '{state}' no es alcanzable desde '{initial}'."})
    for state in sorted(reachable - terminals):
        if not adjacency[state]:
            findings.append({"severity": "high", "code": "nonterminal_dead_end", "state": state,
                             "message": f"El estado '{state}' no tiene salidas y no es terminal."})
    for state in cannot_finish:
        findings.append({"severity": "medium", "code": "no_path_to_terminal", "state": state,
                         "message": f"No se encontró ruta desde '{state}' hacia un estado terminal declarado."})
    if unknown_terminals:
        findings.append({"severity": "high", "code": "unknown_terminal_state", "message": "Hay estados terminales no declarados: " + ", ".join(unknown_terminals)})
    return {"initial_state": initial, "state_count": len(normalized), "transition_count": len(clean_transitions),
            "reachable_states": sorted(reachable), "unreachable_states": unreachable,
            "terminal_states": sorted(terminals & known), "states_without_terminal_path": cannot_finish,
            "transitions": clean_transitions, "findings": findings,
            "score": max(0, 100 - 18 * sum(x["severity"] == "high" for x in findings)
                         - 8 * sum(x["severity"] == "medium" for x in findings)),
            "executed": False, "limitations": ["Auditoría del grafo lógico; no inspecciona transiciones implementadas fuera de los datos proporcionados."]}


def requirements_traceability_audit(args: dict[str, Any]) -> dict[str, Any]:
    requirements = _list(args.get("requirements"), "requirements", maximum=200)
    implementation = args.get("implementation", [])
    tests = args.get("tests", [])
    if not isinstance(implementation, list) or len(implementation) > 500:
        raise ValueError("implementation debe ser una lista de hasta 500 elementos.")
    if not isinstance(tests, list) or len(tests) > 1000:
        raise ValueError("tests debe ser una lista de hasta 1000 elementos.")
    by_id: dict[str, dict[str, Any]] = {}
    for item in requirements:
        if not isinstance(item, dict):
            raise ValueError("Cada requisito debe ser un objeto.")
        rid = _text(item.get("id"), "requirement.id", limit=48)
        if rid in by_id:
            raise ValueError(f"ID de requisito duplicado: {rid}.")
        by_id[rid] = {"id": rid, "description": _text(item.get("description", rid), "description", limit=500),
                      "priority": str(item.get("priority", "normal"))[:20]}
    implemented: Counter[str] = Counter()
    tested: Counter[str] = Counter()
    unknown: list[dict[str, str]] = []
    for kind, entries, counter in (("implementation", implementation, implemented), ("test", tests, tested)):
        for index, entry in enumerate(entries, 1):
            if not isinstance(entry, dict):
                raise ValueError(f"Cada elemento de {kind} debe ser un objeto.")
            rid = entry.get("requirement_id")
            if not isinstance(rid, str) or not rid:
                raise ValueError(f"{kind}[{index}] necesita requirement_id.")
            if rid not in by_id:
                unknown.append({"kind": kind, "reference": rid})
            else:
                counter[rid] += 1
    rows = []
    for rid, item in by_id.items():
        rows.append({**item, "implementation_links": implemented[rid], "test_links": tested[rid],
                     "implemented": implemented[rid] > 0, "tested": tested[rid] > 0,
                     "covered": implemented[rid] > 0 and tested[rid] > 0})
    missing_impl = [x["id"] for x in rows if not x["implemented"]]
    missing_tests = [x["id"] for x in rows if not x["tested"]]
    covered = sum(x["covered"] for x in rows)
    findings = ([{"severity": "high", "code": "implementation_missing", "requirement_id": rid} for rid in missing_impl]
                + [{"severity": "medium", "code": "test_missing", "requirement_id": rid} for rid in missing_tests]
                + [{"severity": "medium", "code": "unknown_trace_reference", **item} for item in unknown])
    total = len(rows)
    return {"requirement_count": total, "implemented_count": total - len(missing_impl),
            "tested_count": total - len(missing_tests), "fully_covered_count": covered,
            "coverage": round(covered / max(1, total), 3), "requirements": rows,
            "missing_implementation": missing_impl, "missing_tests": missing_tests,
            "unknown_references": unknown, "findings": findings,
            "executed": False, "note": "La matriz comprueba vínculos declarados; no demuestra que el código o los tests sean correctos."}


def project_timeline_audit(args: dict[str, Any]) -> dict[str, Any]:
    tasks = _list(args.get("tasks"), "tasks", maximum=50)
    clean = []
    for index, task in enumerate(tasks, 1):
        if not isinstance(task, dict):
            raise ValueError(f"tasks[{index}] debe ser un objeto.")
        task_id = _text(task.get("id", f"T{index}"), "task.id", limit=64)
        title = _text(task.get("title", task.get("name", task_id)), "task.title", limit=160)
        if "duration_hours" in task:
            duration = task.get("duration_hours")
            if type(duration) not in (int, float) or not math.isfinite(float(duration)) or duration <= 0 or duration > 10000:
                raise ValueError(f"duration_hours inválido en {task_id}.")
            duration_minutes = float(duration) * 60.0
        else:
            duration = task.get("estimated_minutes", 60)
            if type(duration) not in (int, float) or not math.isfinite(float(duration)) or duration <= 0 or duration > 100000:
                raise ValueError(f"estimated_minutes inválido en {task_id}.")
            duration_minutes = float(duration)
        deps = task.get("depends_on", [])
        if not isinstance(deps, list) or any(not isinstance(dep, str) for dep in deps):
            raise ValueError(f"depends_on inválido en {task_id}.")
        clean.append({"id": task_id, "title": title, "depends_on": deps, "estimated_minutes": duration_minutes})
    try:
        graph = TaskGraph.build(clean, maximum=50)
    except TaskGraphError as exc:
        raise ValueError(str(exc)) from exc
    by_id = {item["id"]: item for item in clean}
    earliest_start: dict[str, float] = {}
    earliest_finish: dict[str, float] = {}
    predecessor: dict[str, str | None] = {}
    for layer in graph.layers():
        for task_id in layer:
            parents = by_id[task_id]["depends_on"]
            best_parent = max(parents, key=lambda parent: earliest_finish[parent]) if parents else None
            start = earliest_finish.get(best_parent, 0.0) if best_parent else 0.0
            earliest_start[task_id] = start
            earliest_finish[task_id] = start + by_id[task_id]["estimated_minutes"]
            predecessor[task_id] = best_parent
    terminal = max(earliest_finish, key=earliest_finish.get)
    critical: list[str] = []
    cursor: str | None = terminal
    while cursor:
        critical.append(cursor)
        cursor = predecessor[cursor]
    critical.reverse()
    rows = [{"id": item["id"], "title": item["title"], "depends_on": item["depends_on"],
             "duration_minutes": item["estimated_minutes"], "earliest_start_minute": round(earliest_start[item["id"]], 2),
             "earliest_finish_minute": round(earliest_finish[item["id"]], 2),
             "on_critical_path": item["id"] in critical} for item in clean]
    return {"task_count": len(clean), "layers": graph.layers(), "critical_path": critical,
            "critical_path_minutes_estimate": round(max(earliest_finish.values(), default=0.0), 2),
            "total_effort_minutes": round(sum(x["estimated_minutes"] for x in clean), 2),
            "tasks": rows, "executed": False,
            "note": "Las duraciones y dependencias son estimaciones declaradas; las capas no implican ejecución paralela real."}


def openapi_quality_audit(args: dict[str, Any]) -> dict[str, Any]:
    spec = args.get("spec")
    if isinstance(spec, str):
        if len(spec) > 150_000:
            raise ValueError("La especificación supera 150 KB.")
        try:
            spec = json.loads(spec)
        except json.JSONDecodeError as exc:
            raise ValueError(f"JSON OpenAPI inválido en línea {exc.lineno}, columna {exc.colno}.") from exc
    if not isinstance(spec, dict) or len(spec) > 500:
        raise ValueError("spec debe ser un objeto JSON OpenAPI.")
    version = spec.get("openapi")
    if not isinstance(version, str) or not version.startswith("3."):
        raise ValueError("Se requiere una especificación OpenAPI 3.x.")
    paths = spec.get("paths")
    if not isinstance(paths, dict) or len(paths) > 500:
        raise ValueError("paths debe ser un objeto con hasta 500 rutas.")
    methods = {"get", "post", "put", "patch", "delete", "options", "head", "trace"}
    operation_ids: dict[str, str] = {}
    operations = 0
    findings: list[dict[str, str]] = []
    for path, path_item in paths.items():
        if not isinstance(path, str) or not path.startswith("/") or not isinstance(path_item, dict):
            findings.append({"severity": "high", "code": "invalid_path_item", "path": str(path)[:180]})
            continue
        templates = set(re.findall(r"\{([^{}]+)\}", path))
        for method, operation in path_item.items():
            if method.lower() not in methods:
                if method in {"parameters", "$ref", "summary", "description", "servers"}:
                    continue
                findings.append({"severity": "low", "code": "unknown_path_field", "path": path, "field": str(method)[:40]})
                continue
            operations += 1
            if not isinstance(operation, dict):
                findings.append({"severity": "high", "code": "invalid_operation", "path": path, "method": method})
                continue
            operation_id = operation.get("operationId")
            if not isinstance(operation_id, str) or not operation_id.strip():
                findings.append({"severity": "medium", "code": "operation_id_missing", "path": path, "method": method})
            elif operation_id in operation_ids:
                findings.append({"severity": "high", "code": "duplicate_operation_id", "path": path, "method": method})
            else:
                operation_ids[operation_id] = path
            responses = operation.get("responses")
            if not isinstance(responses, dict) or not responses:
                findings.append({"severity": "high", "code": "responses_missing", "path": path, "method": method})
            path_parameters = path_item.get("parameters", [])
            operation_parameters = operation.get("parameters", [])
            if path_parameters is None:
                path_parameters = []
            if operation_parameters is None:
                operation_parameters = []
            if not isinstance(path_parameters, list) or not isinstance(operation_parameters, list):
                findings.append({"severity": "high", "code": "invalid_parameter_list", "path": path, "method": method})
                path_parameters = path_parameters if isinstance(path_parameters, list) else []
                operation_parameters = operation_parameters if isinstance(operation_parameters, list) else []
            parameters = path_parameters + operation_parameters
            declared_path_params = {p.get("name") for p in parameters if isinstance(p, dict) and p.get("in") == "path" and p.get("required") is True}
            for name in sorted(templates - declared_path_params):
                findings.append({"severity": "medium", "code": "path_parameter_not_declared_required", "path": path, "parameter": name})
            if method.lower() in {"post", "put", "patch"} and "requestBody" not in operation:
                findings.append({"severity": "info", "code": "request_body_not_declared", "path": path, "method": method})
    if operations == 0:
        findings.append({"severity": "high", "code": "no_operations", "path": ""})
    severity_points = {"critical": 25, "high": 14, "medium": 7, "low": 3, "info": 0}
    score = max(0, 100 - sum(severity_points.get(item["severity"], 0) for item in findings))
    return {"openapi_version": version, "path_count": len(paths), "operation_count": operations,
            "unique_operation_ids": len(operation_ids), "findings": findings, "score": score,
            "executed": False,
            "limitations": ["Revisión estática parcial; no resuelve todos los $ref ni valida cada JSON Schema ni prueba el servidor."]}


def data_dictionary_builder(args: dict[str, Any]) -> dict[str, Any]:
    rows = _list(args.get("rows"), "rows", maximum=500)
    if any(not isinstance(row, dict) or len(row) > 100 for row in rows):
        raise ValueError("Cada fila debe ser un objeto con hasta 100 columnas.")
    columns = sorted({key for row in rows for key in row if isinstance(key, str)})
    if len(columns) > 100:
        raise ValueError("Se detectaron más de 100 columnas.")
    report = []
    for name in columns:
        values = [row.get(name) for row in rows]
        present = [value for value in values if value is not None]
        kinds = Counter("boolean" if type(v) is bool else "number" if type(v) in (int, float) else "string" if isinstance(v, str) else "array" if isinstance(v, list) else "object" if isinstance(v, dict) else type(v).__name__ for v in present)
        inferred = kinds.most_common(1)[0][0] if kinds else "unknown"
        if len(kinds) > 1:
            inferred = "mixed"
        numeric = [float(v) for v in present if type(v) in (int, float) and math.isfinite(float(v))]
        distinct = {json.dumps(v, ensure_ascii=False, sort_keys=True, allow_nan=False, default=str) for v in present}
        report.append({"name": name, "inferred_type": inferred, "type_distribution": dict(kinds),
                       "null_count": len(values) - len(present), "null_ratio": round((len(values)-len(present))/max(1,len(values)), 3),
                       "distinct_count_in_sample": len(distinct),
                       "numeric_min": min(numeric) if numeric else None, "numeric_max": max(numeric) if numeric else None,
                       "numeric_mean": round(sum(numeric)/len(numeric), 4) if numeric else None,
                       "sample_values": present[:3]})
    findings = [{"severity": "medium", "code": "mixed_column_types", "column": col["name"]} for col in report if col["inferred_type"] == "mixed"]
    findings.extend({"severity": "low", "code": "high_null_ratio", "column": col["name"]} for col in report if col["null_ratio"] >= 0.5)
    return {"row_count": len(rows), "column_count": len(columns), "columns": report,
            "findings": findings, "executed": False,
            "note": "Los tipos y métricas se infieren únicamente de la muestra recibida; no son un esquema garantizado."}



def game_economy_loop_audit(args: dict[str, Any]) -> dict[str, Any]:
    """Detect positive conversion loops in a bounded in-game currency graph."""
    currencies = _list(args.get("currencies"), "currencies", maximum=20)
    names = [_text(item, "currency", limit=48) for item in currencies]
    if len(set(names)) != len(names):
        raise ValueError("currencies no puede contener nombres duplicados.")
    known = set(names)
    flows = _list(args.get("flows"), "flows", minimum=0, maximum=120)
    edges: list[tuple[str, str, float]] = []
    findings: list[dict[str, str]] = []
    incoming = Counter()
    outgoing = Counter()
    for index, flow in enumerate(flows, 1):
        if not isinstance(flow, dict):
            raise ValueError(f"flows[{index}] debe ser un objeto.")
        source = _text(flow.get("from"), "flow.from", limit=48)
        target = _text(flow.get("to"), "flow.to", limit=48)
        rate = flow.get("rate")
        if source not in known or target not in known:
            raise ValueError(f"El flujo {index} referencia una moneda no declarada.")
        if type(rate) not in (int, float) or not math.isfinite(float(rate)) or not 1e-6 <= float(rate) <= 1e6:
            raise ValueError(f"flow.rate de {index} debe ser un número finito entre 0.000001 y 1000000.")
        edges.append((source, target, -math.log(float(rate))))
        outgoing[source] += 1
        incoming[target] += 1
    # A negative cycle in -log(rate) means the compounded conversion rate exceeds 1.
    distance = {name: 0.0 for name in names}
    parent: dict[str, str] = {}
    changed: str | None = None
    for _ in range(len(names)):
        changed = None
        for source, target, weight in edges:
            candidate = distance[source] + weight
            if candidate < distance[target] - 1e-12:
                distance[target] = candidate
                parent[target] = source
                changed = target
        if changed is None:
            break
    loop: list[str] = []
    if changed is not None:
        cursor = changed
        for _ in range(len(names)):
            cursor = parent.get(cursor, cursor)
        start = cursor
        loop = [start]
        cursor = parent.get(start, start)
        while cursor != start and len(loop) <= len(names):
            loop.append(cursor)
            cursor = parent.get(cursor, start)
        loop.append(start)
        loop.reverse()
        findings.append({"severity": "high", "code": "positive_conversion_cycle",
                         "message": "Existe un ciclo cuyo producto de tasas declaradas puede generar moneda sin pérdida."})
    for currency in names:
        if not incoming[currency]:
            findings.append({"severity": "info", "code": "currency_without_inflow", "currency": currency,
                             "message": "No se declararon flujos de entrada para esta moneda."})
        if not outgoing[currency]:
            findings.append({"severity": "info", "code": "currency_without_outflow", "currency": currency,
                             "message": "No se declararon flujos de salida para esta moneda."})
    return {"currency_count": len(names), "flow_count": len(edges),
            "positive_conversion_cycle": bool(loop), "cycle_path": loop, "findings": findings,
            "executed": False, "limitations": [
                "Analiza únicamente tasas y flujos declarados; no modela comisiones, topes, azar, inflación, comportamiento de jugadores ni reglas omitidas."
            ]}


def test_fixture_builder(args: dict[str, Any]) -> dict[str, Any]:
    """Build a deterministic valid fixture and bounded negative cases from field specs."""
    fields = _list(args.get("fields"), "fields", maximum=40)
    allowed_types = {"string", "integer", "number", "boolean", "array", "object"}
    fixture: dict[str, Any] = {}
    negative_cases: list[dict[str, Any]] = []
    seen: set[str] = set()

    def default_for(kind: str) -> Any:
        return {"string": "example", "integer": 1, "number": 1.5, "boolean": True,
                "array": [], "object": {}}[kind]

    for index, field in enumerate(fields, 1):
        if not isinstance(field, dict):
            raise ValueError(f"fields[{index}] debe ser un objeto.")
        name = _text(field.get("name"), "field.name", limit=64)
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]{0,63}", name) or name in seen:
            raise ValueError(f"Nombre de campo inválido o duplicado: {name}.")
        seen.add(name)
        kind = field.get("type", "string")
        if kind not in allowed_types:
            raise ValueError(f"Tipo no permitido en {name}: {kind}.")
        required = field.get("required", True)
        if type(required) is not bool:
            raise ValueError(f"required de {name} debe ser booleano.")
        enum = field.get("enum")
        if enum is not None and (not isinstance(enum, list) or not 1 <= len(enum) <= 30):
            raise ValueError(f"enum de {name} debe ser una lista de 1 a 30 valores.")
        value = field.get("example", enum[0] if enum else default_for(kind))
        valid_type = ((kind == "string" and isinstance(value, str)) or
                      (kind == "integer" and type(value) is int) or
                      (kind == "number" and type(value) in (int, float) and math.isfinite(float(value))) or
                      (kind == "boolean" and type(value) is bool) or
                      (kind == "array" and isinstance(value, list)) or
                      (kind == "object" and isinstance(value, dict)))
        if not valid_type:
            raise ValueError(f"example de {name} no coincide con el tipo {kind}.")
        if enum is not None and value not in enum:
            raise ValueError(f"example de {name} no pertenece a enum.")
        minimum, maximum = field.get("minimum"), field.get("maximum")
        if kind in {"integer", "number"}:
            for key, bound in (("minimum", minimum), ("maximum", maximum)):
                if bound is not None and (type(bound) not in (int, float) or not math.isfinite(float(bound))):
                    raise ValueError(f"{key} de {name} debe ser numérico y finito.")
            if minimum is not None and maximum is not None and minimum > maximum:
                raise ValueError(f"minimum es mayor que maximum para {name}.")
            if minimum is not None and value < minimum or maximum is not None and value > maximum:
                raise ValueError(f"example de {name} está fuera de sus límites.")
        if required or "example" in field or enum is not None:
            fixture[name] = value
        if required:
            missing = dict(fixture)
            missing.pop(name, None)
            negative_cases.append({"field": name, "case": "required_missing", "fixture": missing})
        wrong = {"string": 7, "integer": "not-an-integer", "number": "not-a-number",
                 "boolean": "true", "array": {}, "object": []}[kind]
        wrong_fixture = dict(fixture)
        wrong_fixture[name] = wrong
        negative_cases.append({"field": name, "case": "wrong_type", "fixture": wrong_fixture})
        if enum:
            outside = "__invalid_enum_value__"
            enum_fixture = dict(fixture)
            enum_fixture[name] = outside
            negative_cases.append({"field": name, "case": "enum_violation", "fixture": enum_fixture})
    if len(json.dumps(fixture, ensure_ascii=False).encode("utf-8")) > 12000:
        raise ValueError("El fixture generado supera 12 KB.")
    return {"field_count": len(fields), "valid_fixture": fixture, "negative_case_count": len(negative_cases),
            "negative_cases": negative_cases[:100], "executed": False,
            "note": "Casos generados a partir de los tipos y restricciones declarados; deben adaptarse a las reglas reales del sistema."}


def project_risk_register(args: dict[str, Any]) -> dict[str, Any]:
    risks = _list(args.get("risks"), "risks", maximum=120)
    seen: set[str] = set()
    rows: list[dict[str, Any]] = []
    findings: list[dict[str, str]] = []
    for index, risk in enumerate(risks, 1):
        if not isinstance(risk, dict):
            raise ValueError(f"risks[{index}] debe ser un objeto.")
        rid = _text(risk.get("id", f"R{index}"), "risk.id", limit=48)
        if rid in seen:
            raise ValueError(f"ID de riesgo duplicado: {rid}.")
        seen.add(rid)
        title = _text(risk.get("title"), "risk.title", limit=180)
        probability, impact = risk.get("probability"), risk.get("impact")
        if type(probability) is not int or not 1 <= probability <= 5:
            raise ValueError(f"probability de {rid} debe ser entero entre 1 y 5.")
        if type(impact) is not int or not 1 <= impact <= 5:
            raise ValueError(f"impact de {rid} debe ser entero entre 1 y 5.")
        score = probability * impact
        priority = "critical" if score >= 20 else "high" if score >= 15 else "medium" if score >= 8 else "low"
        mitigation = str(risk.get("mitigation", "")).strip()[:600]
        owner = str(risk.get("owner", "")).strip()[:80]
        trigger = str(risk.get("trigger", "")).strip()[:300]
        row = {"id": rid, "title": title, "probability": probability, "impact": impact,
               "score": score, "priority": priority, "mitigation": mitigation, "owner": owner, "trigger": trigger}
        rows.append(row)
        if not mitigation:
            findings.append({"severity": "high", "code": "mitigation_missing", "risk_id": rid})
        if not owner:
            findings.append({"severity": "medium", "code": "owner_missing", "risk_id": rid})
        if not trigger:
            findings.append({"severity": "low", "code": "trigger_missing", "risk_id": rid})
    priority_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    rows.sort(key=lambda row: (priority_order[row["priority"]], -row["score"], row["id"]))
    counts = {level: sum(row["priority"] == level for row in rows) for level in priority_order}
    return {"risk_count": len(rows), "priority_counts": counts, "highest_score": max((row["score"] for row in rows), default=0),
            "risks": rows, "findings": findings, "executed": False,
            "note": "Matriz cualitativa P×I; no sustituye análisis cuantitativo, expertos del dominio ni revisiones periódicas."}

def build_advanced_skills(skill_type: type) -> list[Any]:
    return [
        skill_type("workflow_compose", "Compositor de flujos de herramientas", "Orquestación",
                   "Encadena hasta 8 habilidades seguras de solo lectura, pasa resultados con referencias $ref, admite pasos condicionales (when) y opcionales que no detienen el flujo, y detiene dependencias cuando un paso falla.",
                   '{"steps":[{"id":"format","skill_id":"json_formatter","arguments":{"text":"{\\"name\\":\\"Ada\\",\\"age\\":36}"}},{"id":"read_name","skill_id":"json_path_query","depends_on":["format"],"arguments":{"text":{"$ref":"format.result.formatted"},"path":"name"}}]}',
                   None),
        skill_type("game_state_machine_audit", "Auditor de máquinas de estado", "GAME STUDIO",
                   "Comprueba estados alcanzables, estados muertos, transiciones rotas y rutas a finales en la lógica de un videojuego.",
                   '{"initial_state":"menu","states":["menu","playing","paused","game_over"],"terminal_states":["game_over"],"transitions":[{"from":"menu","to":"playing","event":"start"},{"from":"playing","to":"paused","event":"pause"},{"from":"paused","to":"playing","event":"resume"},{"from":"playing","to":"game_over","event":"lose"}]}', game_state_machine_audit),
        skill_type("requirements_traceability_audit", "Auditor de trazabilidad", "PROJECT COMMAND",
                   "Conecta requisitos con evidencias de implementación y pruebas, detectando requisitos sin código o sin validación.",
                   '{"requirements":[{"id":"REQ-1","description":"Guardar partida","priority":"high"}],"implementation":[{"requirement_id":"REQ-1","evidence":"save_game()"}],"tests":[{"requirement_id":"REQ-1","test":"test_save_game"}]}', requirements_traceability_audit),
        skill_type("project_timeline_audit", "Planificador de ruta crítica", "PROJECT COMMAND",
                   "Valida dependencias y calcula capas, fechas relativas tempranas y ruta crítica de tareas con duraciones estimadas.",
                   '{"tasks":[{"id":"A","title":"Diseño","duration_hours":4,"depends_on":[]},{"id":"B","title":"Prototipo","duration_hours":8,"depends_on":["A"]},{"id":"C","title":"Arte","duration_hours":6,"depends_on":["A"]},{"id":"D","title":"Integración","duration_hours":3,"depends_on":["B","C"]}]}', project_timeline_audit),
        skill_type("openapi_quality_audit", "Auditor avanzado OpenAPI", "APP & WEB STUDIO",
                   "Revisa rutas, métodos, operationId, respuestas y parámetros de path en especificaciones OpenAPI 3.x.",
                   '{"spec":{"openapi":"3.0.3","paths":{"/health":{"get":{"operationId":"health","responses":{"200":{"description":"OK"}}}}}}}', openapi_quality_audit),
        skill_type("data_dictionary_builder", "Constructor de diccionario de datos", "DATOS",
                   "Infiere tipos, valores nulos, diversidad y estadísticas básicas de columnas a partir de una muestra tabular JSON.",
                   '{"rows":[{"name":"Ana","score":18},{"name":"Luis","score":16},{"name":"Eva","score":null}]}', data_dictionary_builder),
        skill_type("game_economy_loop_audit", "Auditor de economía y ciclos", "GAME STUDIO",
                   "Detecta ciclos de conversión de monedas que podrían producir recursos sin pérdida en una economía de videojuego.",
                   '{"currencies":["coins","gems"],"flows":[{"from":"coins","to":"gems","rate":0.1},{"from":"gems","to":"coins","rate":12}]}', game_economy_loop_audit),
        skill_type("test_fixture_builder", "Generador de fixtures y casos límite", "QA & TESTING",
                   "Genera un fixture JSON válido y casos negativos por tipo, obligatoriedad y enumeraciones para preparar pruebas.",
                   '{"fields":[{"name":"email","type":"string","required":true,"example":"ana@example.com"},{"name":"age","type":"integer","minimum":13,"maximum":120,"example":25}]}', test_fixture_builder),
        skill_type("project_risk_register", "Registro y priorizador de riesgos", "PROJECT COMMAND",
                   "Ordena riesgos por probabilidad×impacto y señala mitigación, responsable o disparador que falten.",
                   '{"risks":[{"id":"R1","title":"Retraso de integración","probability":4,"impact":5,"mitigation":"Prototipo temprano","owner":"Backend","trigger":"API no lista al hito 2"}]}', project_risk_register),
    ]
