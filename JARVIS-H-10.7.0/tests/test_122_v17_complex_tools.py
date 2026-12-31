"""Tests for the v17 complex/composite toolset."""
from __future__ import annotations

import json

import pytest

from core.brain.tools import SAFE_AGENT_SKILLS
from core.skills.registry import SkillRegistry

V17_IDS = ("json_schema_generate", "table_pivot", "text_redact", "log_analyze",
           "markdown_report_builder", "regex_explain")


def _run(registry, skill_id, args):
    return registry.run(skill_id, args)["result"]


def test_v17_skills_registered_safe_and_hints_run() -> None:
    registry = SkillRegistry()
    by_id = {s["id"]: s for s in registry.list_skills()}
    assert len(by_id) == 268
    for skill_id in V17_IDS:
        assert skill_id in by_id and skill_id in SAFE_AGENT_SKILLS
        result = _run(registry, skill_id, json.loads(by_id[skill_id]["input_hint"]))
        assert isinstance(result, dict)


def test_json_schema_generate_infers_structure() -> None:
    registry = SkillRegistry()
    out = _run(registry, "json_schema_generate", {"samples": [
        {"name": "Ana", "age": 30, "tags": ["a"]},
        {"name": "Luis", "age": 25},
        {"name": "Eva", "age": 41, "tags": []},
    ]})
    schema = out["schema"]
    assert schema["type"] == "object"
    assert schema["properties"]["name"]["type"] == "string"
    assert schema["properties"]["age"]["type"] == "integer"
    assert schema["properties"]["age"]["minimum"] == 25
    assert set(schema["required"]) == {"name", "age"}  # tags falta en una muestra
    colors = _run(registry, "json_schema_generate", {"samples": [
        {"color": "rojo"}, {"color": "azul"}, {"color": "rojo"}]})
    assert set(colors["schema"]["properties"]["color"]["enum"]) == {"rojo", "azul"}


def test_table_pivot_aggregates() -> None:
    registry = SkillRegistry()
    rows = [{"region": "norte", "amount": 10}, {"region": "norte", "amount": 5},
            {"region": "sur", "amount": 7}]
    summed = _run(registry, "table_pivot", {"rows": rows, "group_by": "region",
                                            "aggregate": "sum", "value_field": "amount"})
    by_group = {g["group"]: g for g in summed["groups"]}
    assert by_group["norte"]["value"] == 15.0 and by_group["norte"]["count"] == 2
    assert by_group["sur"]["value"] == 7.0
    assert "| region | sum | filas |" in summed["markdown"]
    counted = _run(registry, "table_pivot", {"rows": rows, "group_by": "region"})
    assert {g["group"]: g["value"] for g in counted["groups"]} == {"norte": 2, "sur": 1}
    with pytest.raises(ValueError):
        _run(registry, "table_pivot", {"rows": rows, "group_by": "region", "aggregate": "sum"})


def test_text_redact_masks_validated_and_counts() -> None:
    registry = SkillRegistry()
    text = ("Escríbeme a ana@example.com, llama al +34 612 345 678, entra en "
            "https://ejemplo.com/panel desde 192.168.1.10. IBAN ES91 2100 0418 4502 0005 1332 "
            "y tarjeta 4539 1488 0343 6467.")
    out = _run(registry, "text_redact", {"text": text})
    redacted = out["redacted"]
    assert "ana@example.com" not in redacted and "[REDACTED_EMAIL]" in redacted
    assert "[REDACTED_CARD]" in redacted and "[REDACTED_IBAN]" in redacted
    assert "[REDACTED_IP]" in redacted and "[REDACTED_URL]" in redacted
    assert "[REDACTED_PHONE]" in redacted
    assert out["total_redacted"] >= 6
    only_email = _run(registry, "text_redact", {"text": text, "types": ["email"]})
    assert "4539 1488 0343 6467" in only_email["redacted"]


def test_log_analyze_groups_signatures() -> None:
    registry = SkillRegistry()
    log = ("2026-12-26T10:00:00 ERROR fallo de conexión 12\n"
           "2026-12-26T10:01:00 ERROR fallo de conexión 99\n"
           "2026-12-26T10:02:00 INFO arranque correcto")
    out = _run(registry, "log_analyze", {"log_text": log})
    assert out["total_lines"] == 3
    assert out["counts_by_level"] == {"ERROR": 2, "INFO": 1}
    top = out["top_signatures"][0]
    assert top["count"] == 2 and "<n>" in top["signature"] and "<ts>" in top["signature"]
    assert out["first_timestamp"] == "2026-12-26T10:00:00"
    assert out["last_timestamp"] == "2026-12-26T10:02:00"


def test_markdown_report_builder_assembles_document() -> None:
    registry = SkillRegistry()
    out = _run(registry, "markdown_report_builder", {
        "title": "Informe semanal",
        "sections": [
            {"heading": "Resumen", "body": "Semana tranquila.", "bullets": ["Sin incidencias"]},
            {"heading": "Cifras", "table": {"headers": ["Zona", "Ventas"],
                                             "rows": [["Norte", 10], ["Sur", 7]]}},
        ]})
    doc = out["markdown"]
    assert doc.startswith("# Informe semanal")
    assert "](#resumen)" in doc and "](#cifras)" in doc
    assert "| Norte | 10 |" in doc
    assert out["sections"] == 2 and out["words"] > 5


def test_regex_explain_tokens_and_sample() -> None:
    registry = SkillRegistry()
    out = _run(registry, "regex_explain", {"pattern": r"^\d+$"})
    tokens = {p["token"]: p["meaning"] for p in out["explanations"]}
    assert "dígito" in tokens["\\d"]
    assert "inicio" in tokens["^"]
    digits = _run(registry, "regex_explain", {"pattern": r"\d+", "sample": "abc123def456"})
    assert digits["sample_matches"] == ["123", "456"]
    plus = _run(registry, "regex_explain", {"pattern": r"[a-z]+"})
    meanings = " ".join(p["meaning"] for p in plus["explanations"])
    assert "una o más veces" in meanings and "clase" in meanings
    with pytest.raises(ValueError):
        _run(registry, "regex_explain", {"pattern": "["})
