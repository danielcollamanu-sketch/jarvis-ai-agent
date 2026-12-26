"""Deterministic evidence, decision and assurance helpers.

These tools structure user-supplied information. They do not prove that a source is
truthful, replace specialist judgement, or execute projects/tests.
"""
from __future__ import annotations

import math
import re
from typing import Any


def _items(value: Any, field: str, maximum: int = 100) -> list[dict[str, Any]]:
    if not isinstance(value, list) or not value or len(value) > maximum:
        raise ValueError(f"{field} debe ser una lista no vacía de hasta {maximum} elementos.")
    if any(not isinstance(item, dict) for item in value):
        raise ValueError(f"Cada elemento de {field} debe ser un objeto.")
    return value


def _identifier(value: Any, field: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,47}", value):
        raise ValueError(f"{field} debe ser un identificador alfanumérico de hasta 48 caracteres.")
    return value


def _number(value: Any, field: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} debe ser numérico.")
    result = float(value)
    if not math.isfinite(result) or result < low or result > high:
        raise ValueError(f"{field} debe estar entre {low:g} y {high:g}.")
    return result


def evidence_ledger_builder(args: dict[str, Any]) -> dict[str, Any]:
    claims = _items(args.get("claims"), "claims", 60)
    evidence = _items(args.get("evidence"), "evidence", 120)
    links = args.get("links", [])
    if not isinstance(links, list) or len(links) > 240:
        raise ValueError("links debe ser una lista de hasta 240 relaciones.")
    claim_map: dict[str, dict[str, Any]] = {}
    evidence_map: dict[str, dict[str, Any]] = {}
    for row in claims:
        key = _identifier(row.get("id"), "claim.id")
        statement = row.get("statement")
        if not isinstance(statement, str) or not statement.strip() or len(statement) > 1200:
            raise ValueError(f"La afirmación {key} debe contener un texto de hasta 1200 caracteres.")
        if key in claim_map:
            raise ValueError(f"ID de afirmación duplicado: {key}.")
        claim_map[key] = {"id": key, "statement": statement.strip(), "links": []}
    for row in evidence:
        key = _identifier(row.get("id"), "evidence.id")
        summary = row.get("summary")
        source = row.get("source", "")
        if not isinstance(summary, str) or not summary.strip() or len(summary) > 1600:
            raise ValueError(f"La evidencia {key} debe tener un resumen de hasta 1600 caracteres.")
        if not isinstance(source, str) or len(source) > 500:
            raise ValueError(f"La fuente de {key} debe ser texto de hasta 500 caracteres.")
        if key in evidence_map:
            raise ValueError(f"ID de evidencia duplicado: {key}.")
        evidence_map[key] = {"id": key, "summary": summary.strip(), "source": source.strip()}
    for index, row in enumerate(links, 1):
        if not isinstance(row, dict):
            raise ValueError(f"La relación {index} debe ser un objeto.")
        claim_id = _identifier(row.get("claim_id"), "link.claim_id")
        evidence_id = _identifier(row.get("evidence_id"), "link.evidence_id")
        relation = row.get("relation")
        if claim_id not in claim_map or evidence_id not in evidence_map:
            raise ValueError(f"La relación {index} apunta a un ID inexistente.")
        if relation not in {"supports", "contradicts", "context"}:
            raise ValueError("relation debe ser supports, contradicts o context.")
        claim_map[claim_id]["links"].append({"evidence_id": evidence_id, "relation": relation})
    result = []
    counts = {"supported": 0, "contradicted": 0, "mixed": 0, "unverified": 0}
    for claim in claim_map.values():
        relations = {item["relation"] for item in claim["links"]}
        has_support, has_contradiction = "supports" in relations, "contradicts" in relations
        status = "mixed" if has_support and has_contradiction else "supported" if has_support else "contradicted" if has_contradiction else "unverified"
        counts[status] += 1
        result.append({**claim, "status": status,
                       "evidence": [evidence_map[item["evidence_id"]] | {"relation": item["relation"]}
                                    for item in claim["links"]]})
    return {"claims": result, "evidence_count": len(evidence_map), "link_count": len(links),
            "status_counts": counts,
            "coverage": round((len(claim_map) - counts["unverified"]) / max(1, len(claim_map)), 3),
            "interpretation": "Mapa estructural de relaciones declaradas por el usuario; no verifica autenticidad, actualidad ni veracidad de las fuentes."}


def decision_sensitivity_audit(args: dict[str, Any]) -> dict[str, Any]:
    criteria = _items(args.get("criteria"), "criteria", 30)
    options = _items(args.get("options"), "options", 20)
    delta = _number(args.get("perturbation", 0.2), "perturbation", 0.01, 0.5)
    weights: dict[str, float] = {}
    for row in criteria:
        cid = _identifier(row.get("id"), "criteria.id")
        if cid in weights:
            raise ValueError(f"Criterio duplicado: {cid}.")
        weights[cid] = _number(row.get("weight"), f"weight[{cid}]", 0.0001, 1.0)
    total_weight = sum(weights.values())
    normalized = {key: value / total_weight for key, value in weights.items()}
    scores: dict[str, dict[str, float]] = {}
    names: dict[str, str] = {}
    for row in options:
        oid = _identifier(row.get("id"), "options.id")
        name = row.get("name", oid)
        values = row.get("scores")
        if oid in scores or not isinstance(name, str) or not name.strip() or len(name) > 120:
            raise ValueError(f"Opción duplicada o nombre inválido: {oid}.")
        if not isinstance(values, dict) or set(values) != set(weights):
            raise ValueError(f"La opción {oid} debe tener puntuación para cada criterio exactamente una vez.")
        scores[oid] = {key: _number(values[key], f"scores.{oid}.{key}", 0, 10) for key in weights}
        names[oid] = name.strip()
    totals = {oid: sum(normalized[key] * value for key, value in ratings.items())
              for oid, ratings in scores.items()}
    ordered = sorted(totals, key=lambda oid: (-totals[oid], oid))
    winner = ordered[0]
    sensitivity = []
    flips = 0
    for changed in weights:
        for direction in (-1, 1):
            perturbed = dict(normalized)
            perturbed[changed] = max(0.000001, min(1.0, perturbed[changed] * (1 + direction * delta)))
            normalizer = sum(perturbed.values())
            perturbed = {key: value / normalizer for key, value in perturbed.items()}
            recalculated = {oid: sum(perturbed[key] * rating for key, rating in row.items())
                            for oid, row in scores.items()}
            new_winner = sorted(recalculated, key=lambda oid: (-recalculated[oid], oid))[0]
            changed_winner = new_winner != winner
            flips += int(changed_winner)
            sensitivity.append({"criterion": changed, "change": "increase" if direction > 0 else "decrease",
                                "winner": new_winner, "winner_changed": changed_winner})
    return {"ranking": [{"id": oid, "name": names[oid], "score_0_10": round(totals[oid], 4)} for oid in ordered],
            "normalized_weights": {key: round(value, 4) for key, value in normalized.items()},
            "baseline_winner": winner, "sensitivity_cases": sensitivity,
            "winner_changes": flips, "robustness": "sensitive" if flips else "stable_under_tested_weight_changes",
            "method": f"Suma ponderada; variación individual de ±{delta:.0%}; los resultados dependen de las puntuaciones introducidas."}


def assumption_register_builder(args: dict[str, Any]) -> dict[str, Any]:
    assumptions = _items(args.get("assumptions"), "assumptions", 80)
    seen: set[str] = set()
    normalized = []
    for row in assumptions:
        aid = _identifier(row.get("id"), "assumptions.id")
        statement = row.get("statement")
        if aid in seen:
            raise ValueError(f"Supuesto duplicado: {aid}.")
        seen.add(aid)
        if not isinstance(statement, str) or not statement.strip() or len(statement) > 1000:
            raise ValueError(f"El supuesto {aid} necesita una descripción de hasta 1000 caracteres.")
        probability = _number(row.get("probability", 0.5), f"probability[{aid}]", 0, 1)
        impact = _number(row.get("impact", 3), f"impact[{aid}]", 1, 5)
        validation = row.get("validation", "")
        if not isinstance(validation, str) or len(validation) > 700:
            raise ValueError(f"validation[{aid}] debe ser texto de hasta 700 caracteres.")
        exposure = probability * impact
        normalized.append({"id": aid, "statement": statement.strip(), "probability": probability,
                           "impact": impact, "exposure_score": round(exposure, 3),
                           "priority": "critical" if exposure >= 3.5 else "high" if exposure >= 2.0 else "moderate" if exposure >= 0.8 else "low",
                           "validation": validation.strip(), "validation_missing": not bool(validation.strip())})
    normalized.sort(key=lambda row: (-row["exposure_score"], row["id"]))
    return {"assumptions": normalized, "count": len(normalized),
            "validation_missing": [row["id"] for row in normalized if row["validation_missing"]],
            "highest_exposure": normalized[0]["id"] if normalized else None,
            "method": "Exposición estimada = probabilidad (0..1) × impacto (1..5); es una priorización, no una predicción estadística."}


def test_strategy_builder(args: dict[str, Any]) -> dict[str, Any]:
    components = _items(args.get("components"), "components", 80)
    target = str(args.get("target", "software")).strip().lower()
    if target not in {"software", "game", "api", "data", "media"}:
        raise ValueError("target debe ser software, game, api, data o media.")
    risks = args.get("risk_factors", [])
    if not isinstance(risks, list) or len(risks) > 40 or any(not isinstance(item, str) or len(item) > 120 for item in risks):
        raise ValueError("risk_factors debe ser una lista de hasta 40 etiquetas cortas.")
    result = []
    seen: set[str] = set()
    for row in components:
        cid = _identifier(row.get("id"), "components.id")
        if cid in seen:
            raise ValueError(f"Componente duplicado: {cid}.")
        seen.add(cid)
        kind = str(row.get("type", "module")).strip().lower()
        criticality = row.get("criticality", "medium")
        if criticality not in {"low", "medium", "high", "critical"}:
            raise ValueError(f"Criticidad inválida en {cid}.")
        layers = ["unit", "integration"]
        if criticality in {"high", "critical"}:
            layers.extend(["end_to_end", "regression"])
        if target in {"software", "api"} and any(token in " ".join(risks).lower() for token in ("auth", "security", "secret", "permission")):
            layers.append("security")
        if target in {"game", "media"}:
            layers.append("performance")
        if target == "data":
            layers.extend(["schema", "data_quality"])
        if kind in {"payment", "auth", "permission", "storage", "import", "export"}:
            layers.extend(["failure_recovery", "abuse_case"])
        result.append({"component_id": cid, "component_type": kind, "criticality": criticality,
                       "recommended_layers": list(dict.fromkeys(layers))})
    layers = sorted({layer for item in result for layer in item["recommended_layers"]})
    return {"target": target, "component_count": len(result), "components": result,
            "suite_layers": layers, "risk_factors": risks,
            "limitations": "Estrategia propuesta automáticamente; no representa pruebas ejecutadas ni cobertura medida."}



def dependency_graph_audit(args: dict[str, Any]) -> dict[str, Any]:
    """Validate a dependency graph and compute stable layers and critical path."""
    nodes = _items(args.get("nodes"), "nodes", 100)
    edges = args.get("edges", [])
    if not isinstance(edges, list) or len(edges) > 400:
        raise ValueError("edges debe ser una lista de hasta 400 relaciones.")
    durations: dict[str, float] = {}
    labels: dict[str, str] = {}
    for row in nodes:
        node_id = _identifier(row.get("id"), "node.id")
        if node_id in durations:
            raise ValueError(f"Nodo duplicado: {node_id}.")
        label = row.get("label", node_id)
        if not isinstance(label, str) or not label.strip() or len(label) > 160:
            raise ValueError(f"Etiqueta inválida en {node_id}.")
        durations[node_id] = _number(row.get("duration_minutes", 1), f"duration[{node_id}]", 0.01, 100_000)
        labels[node_id] = label.strip()
    outgoing = {node_id: [] for node_id in durations}
    incoming = {node_id: 0 for node_id in durations}
    edge_set: set[tuple[str, str]] = set()
    for index, row in enumerate(edges, 1):
        if not isinstance(row, dict):
            raise ValueError(f"La relación {index} debe ser un objeto.")
        source = _identifier(row.get("from"), "edge.from")
        target = _identifier(row.get("to"), "edge.to")
        if source not in durations or target not in durations:
            raise ValueError(f"La relación {index} apunta a un nodo inexistente.")
        if source == target:
            raise ValueError(f"La relación {index} contiene un ciclo propio.")
        if (source, target) in edge_set:
            raise ValueError(f"Relación duplicada: {source} -> {target}.")
        edge_set.add((source, target))
        outgoing[source].append(target)
        incoming[target] += 1
    indegree = dict(incoming)
    ready = sorted(node_id for node_id, degree in indegree.items() if degree == 0)
    order: list[str] = []
    layers: list[list[str]] = []
    earliest_finish = {node_id: durations[node_id] for node_id in durations}
    predecessor: dict[str, str | None] = {node_id: None for node_id in durations}
    while ready:
        current_layer = list(ready)
        layers.append(current_layer)
        ready = []
        for current in current_layer:
            order.append(current)
            for child in sorted(outgoing[current]):
                candidate_finish = earliest_finish[current] + durations[child]
                if candidate_finish > earliest_finish[child]:
                    earliest_finish[child] = candidate_finish
                    predecessor[child] = current
                indegree[child] -= 1
                if indegree[child] == 0:
                    ready.append(child)
        ready.sort()
    cyclic = sorted(node_id for node_id, degree in indegree.items() if degree > 0)
    if cyclic:
        return {"valid_dag": False, "cycle_detected": True, "cyclic_or_blocked_nodes": cyclic,
                "topological_order": order, "layers": layers, "critical_path_minutes_estimate": None,
                "error": "Se detectó un ciclo o un conjunto de dependencias bloqueado; no se calcula una ruta crítica."}
    if not durations:
        raise ValueError("nodes no puede estar vacío.")
    endpoint = max(earliest_finish, key=lambda node_id: (earliest_finish[node_id], node_id))
    critical_path: list[str] = []
    cursor: str | None = endpoint
    while cursor is not None:
        critical_path.append(cursor)
        cursor = predecessor[cursor]
    critical_path.reverse()
    return {"valid_dag": True, "cycle_detected": False, "topological_order": order,
            "layers": layers, "critical_path": critical_path,
            "critical_path_minutes_estimate": round(earliest_finish[endpoint], 2),
            "node_count": len(durations), "edge_count": len(edge_set),
            "parallel_layers": [layer for layer in layers if len(layer) > 1],
            "labels": labels,
            "limitations": "La ruta crítica usa duraciones estimadas y dependencias declaradas; no mide capacidad real ni disponibilidad de recursos."}


def requirements_conflict_audit(args: dict[str, Any]) -> dict[str, Any]:
    """Find explicit contradictions in a structured, normalized requirement set."""
    rules = _items(args.get("requirements"), "requirements", 120)
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    by_subject: dict[str, list[dict[str, Any]]] = {}
    for row in rules:
        rid = _identifier(row.get("id"), "requirement.id")
        subject = row.get("subject")
        operator = row.get("operator")
        value = row.get("value")
        if rid in seen:
            raise ValueError(f"Requisito duplicado: {rid}.")
        seen.add(rid)
        if not isinstance(subject, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,80}", subject.strip()):
            raise ValueError(f"subject inválido en {rid}.")
        if operator not in {"equals", "not_equals", "minimum", "maximum", "requires", "forbids"}:
            raise ValueError(f"Operador no admitido en {rid}.")
        if operator in {"minimum", "maximum"}:
            value = _number(value, f"value[{rid}]", -1_000_000, 1_000_000)
        elif operator in {"requires", "forbids"}:
            if not isinstance(value, bool):
                raise ValueError(f"value[{rid}] debe ser booleano para {operator}.")
        elif not isinstance(value, (str, int, float, bool)) or value is None:
            raise ValueError(f"value[{rid}] debe ser escalar y no nulo.")
        item = {"id": rid, "subject": subject.strip(), "operator": operator, "value": value}
        normalized.append(item)
        by_subject.setdefault(subject.strip(), []).append(item)
    conflicts: list[dict[str, Any]] = []
    for subject, group in by_subject.items():
        for i, left in enumerate(group):
            for right in group[i + 1:]:
                reason = None
                operators = {left["operator"], right["operator"]}
                if left["operator"] == right["operator"] == "equals" and left["value"] != right["value"]:
                    reason = "incompatible_equal_values"
                elif operators == {"equals", "not_equals"} and left["value"] == right["value"]:
                    reason = "same_value_required_and_forbidden"
                elif operators == {"requires", "forbids"} and left["value"] is True and right["value"] is True:
                    reason = "feature_required_and_forbidden"
                if reason:
                    conflicts.append({"requirements": [left["id"], right["id"]], "subject": subject, "reason": reason})
        minima = [row for row in group if row["operator"] == "minimum"]
        maxima = [row for row in group if row["operator"] == "maximum"]
        if minima and maxima:
            strongest_min = max(minima, key=lambda item: item["value"])
            strongest_max = min(maxima, key=lambda item: item["value"])
            if strongest_min["value"] > strongest_max["value"]:
                conflicts.append({"requirements": [strongest_min["id"], strongest_max["id"]],
                                  "subject": subject, "reason": "minimum_exceeds_maximum",
                                  "minimum": strongest_min["value"], "maximum": strongest_max["value"]})
        exact_values = [row for row in group if row["operator"] == "equals" and isinstance(row["value"], (int, float)) and not isinstance(row["value"], bool)]
        for exact in exact_values:
            if any(exact["value"] < row["value"] for row in minima):
                boundary = max((row for row in minima if exact["value"] < row["value"]), key=lambda row: row["value"])
                conflicts.append({"requirements": [exact["id"], boundary["id"]], "subject": subject,
                                  "reason": "exact_value_below_minimum", "value": exact["value"], "minimum": boundary["value"]})
            if any(exact["value"] > row["value"] for row in maxima):
                boundary = min((row for row in maxima if exact["value"] > row["value"]), key=lambda row: row["value"])
                conflicts.append({"requirements": [exact["id"], boundary["id"]], "subject": subject,
                                  "reason": "exact_value_above_maximum", "value": exact["value"], "maximum": boundary["value"]})
    return {"requirement_count": len(normalized), "conflict_count": len(conflicts),
            "conflicts": conflicts, "consistent": not conflicts,
            "limitations": "Detecta contradicciones explícitas en atributos normalizados; no sustituye la interpretación semántica de requisitos en lenguaje natural."}


def confidence_calibration_report(args: dict[str, Any]) -> dict[str, Any]:
    """Measure supplied probabilistic forecasts against known outcomes."""
    rows = _items(args.get("observations"), "observations", 1000)
    bins = args.get("bins", 5)
    if isinstance(bins, bool) or not isinstance(bins, int) or not 2 <= bins <= 20:
        raise ValueError("bins debe ser un entero entre 2 y 20.")
    normalized = []
    brier_sum = 0.0
    log_loss_sum = 0.0
    correct = 0
    bucket_data = [{"count": 0, "confidence_sum": 0.0, "outcome_sum": 0.0} for _ in range(bins)]
    seen_ids: set[str] = set()
    for index, row in enumerate(rows, 1):
        oid = _identifier(row.get("id", f"obs{index}"), "observation.id")
        if oid in seen_ids:
            raise ValueError(f"Observación duplicada: {oid}.")
        seen_ids.add(oid)
        probability = _number(row.get("probability"), f"probability[{oid}]", 0.0, 1.0)
        outcome = row.get("outcome")
        if type(outcome) not in (bool, int) or outcome not in (0, 1, False, True):
            raise ValueError(f"outcome[{oid}] debe ser booleano o 0/1.")
        result = int(bool(outcome))
        brier_sum += (probability - result) ** 2
        clipped = min(1 - 1e-12, max(1e-12, probability))
        log_loss_sum += -(result * math.log(clipped) + (1 - result) * math.log(1 - clipped))
        forecast = probability >= 0.5
        correct += int(forecast == bool(result))
        bucket = min(bins - 1, int(probability * bins))
        bucket_data[bucket]["count"] += 1
        bucket_data[bucket]["confidence_sum"] += probability
        bucket_data[bucket]["outcome_sum"] += result
        normalized.append({"id": oid, "probability": probability, "outcome": result})
    calibration_bins = []
    ece = 0.0
    for index, bucket in enumerate(bucket_data):
        count = bucket["count"]
        if not count:
            continue
        mean_confidence = bucket["confidence_sum"] / count
        observed_rate = bucket["outcome_sum"] / count
        ece += count / len(normalized) * abs(mean_confidence - observed_rate)
        calibration_bins.append({"range": [round(index / bins, 3), round((index + 1) / bins, 3)],
                                 "count": count, "mean_confidence": round(mean_confidence, 4),
                                 "observed_rate": round(observed_rate, 4)})
    return {"sample_count": len(normalized), "accuracy_at_0_5": round(correct / len(normalized), 4),
            "brier_score": round(brier_sum / len(normalized), 5),
            "log_loss": round(log_loss_sum / len(normalized), 5),
            "expected_calibration_error": round(ece, 5), "bins": calibration_bins,
            "sample_warning": "La calibración es inestable con muestras pequeñas; no debe extrapolarse fuera de la población observada." if len(normalized) < 30 else None,
            "limitations": "Mide probabilidades y resultados proporcionados por el usuario; no entrena ni calibra automáticamente el modelo."}

def build_reasoning_skills(skill_type: type) -> list[Any]:
    return [
        skill_type("evidence_ledger_builder", "Constructor de matriz de evidencia", "Razonamiento",
                   "Relaciona afirmaciones con evidencias que el usuario proporciona; distingue apoyo, contradicción y ausencia de respaldo sin verificar la verdad de las fuentes.",
                   '{"claims":[{"id":"C1","statement":"La función reduce el tiempo"}],"evidence":[{"id":"E1","summary":"La prueba reporta 20% menos tiempo","source":"benchmark.csv"}],"links":[{"claim_id":"C1","evidence_id":"E1","relation":"supports"}]}', evidence_ledger_builder),
        skill_type("decision_sensitivity_audit", "Auditor de sensibilidad de decisiones", "Estrategia",
                   "Compara opciones con pesos normalizados y mide si pequeñas variaciones de los criterios cambian al ganador.",
                   '{"criteria":[{"id":"cost","weight":0.4},{"id":"quality","weight":0.6}],"options":[{"id":"A","name":"Opción A","scores":{"cost":8,"quality":7}},{"id":"B","name":"Opción B","scores":{"cost":6,"quality":9}}],"perturbation":0.2}', decision_sensitivity_audit),
        skill_type("assumption_register_builder", "Registro de supuestos verificables", "Razonamiento",
                   "Ordena supuestos por exposición estimada, señala validaciones faltantes y propone trazabilidad para riesgos inciertos.",
                   '{"assumptions":[{"id":"A1","statement":"El servidor soportará 100 usuarios","probability":0.6,"impact":4,"validation":"Prueba de carga"}]}', assumption_register_builder),
        skill_type("test_strategy_builder", "Diseñador de estrategia de pruebas", "Calidad",
                   "Sugiere capas de pruebas por componente, criticidad y tipo de proyecto; no ejecuta tests ni afirma cobertura.",
                   '{"target":"game","components":[{"id":"save","type":"storage","criticality":"critical"}],"risk_factors":["data loss"]}', test_strategy_builder),
        skill_type("dependency_graph_audit", "Auditor de dependencias y ruta crítica", "Planificación",
                   "Comprueba ciclos, orden topológico, capas paralelizables y duración estimada de la ruta crítica.",
                   '{"nodes":[{"id":"design","label":"Diseño","duration_minutes":60},{"id":"code","label":"Código","duration_minutes":120},{"id":"tests","label":"Pruebas","duration_minutes":30}],"edges":[{"from":"design","to":"code"},{"from":"code","to":"tests"}]}', dependency_graph_audit),
        skill_type("requirements_conflict_audit", "Detector de conflictos de requisitos", "Análisis",
                   "Detecta contradicciones explícitas entre valores, límites mínimos/máximos y requisitos incompatibles normalizados.",
                   '{"requirements":[{"id":"R1","subject":"offline_mode","operator":"equals","value":true},{"id":"R2","subject":"offline_mode","operator":"not_equals","value":true}]}', requirements_conflict_audit),
        skill_type("confidence_calibration_report", "Evaluador de calibración de confianza", "Razonamiento",
                   "Compara probabilidades declaradas con resultados observados mediante Brier, log-loss y error de calibración; no entrena el modelo.",
                   '{"observations":[{"id":"F1","probability":0.8,"outcome":true},{"id":"F2","probability":0.3,"outcome":false}],"bins":5}', confidence_calibration_report),
    ]
