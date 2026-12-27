"""v20: complex-task capability — conditional/optional workflow steps,
csv_reconcile, schedule_conflicts, table_join, multipart processing signal,
structure flag in verification, DNI/JWT redaction, int-overflow guards."""
import pytest

from core.brain.deep_reasoning import verification_pass
from core.brain.prompt_craft import craft_prompt_profile
from core.skills.coder_tools import http_status_info
from core.skills.expansion_tools import _integer
from core.skills.registry import SkillRegistry


@pytest.fixture(scope="module")
def registry():
    return SkillRegistry()


# ------------------------------------------------------------ workflow when/optional

def test_workflow_conditional_step_skips_and_completes(registry):
    out = registry.run("workflow_compose", {"steps": [
        {"id": "s1", "skill_id": "calculator", "arguments": {"expression": "1+1"}},
        {"id": "s2", "skill_id": "slugify", "when": {"$ref": "s1.result.value", "equals": 3},
         "arguments": {"text": "Hola Mundo"}},
        {"id": "s3", "skill_id": "slugify", "arguments": {"text": "Hola Mundo"}},
    ]})["result"]
    assert out["status"] == "completed"
    statuses = {t["step_id"]: t["status"] for t in out["trace"]}
    assert statuses["s2"] == "skipped_condition"
    assert out["condition_skipped_count"] == 1


def test_workflow_optional_failure_keeps_independent_branches(registry):
    out = registry.run("workflow_compose", {"steps": [
        {"id": "bad", "skill_id": "calculator", "optional": True, "arguments": {"expression": "1/0"}},
        {"id": "ok", "skill_id": "slugify", "arguments": {"text": "Hola Mundo"}},
        {"id": "dep", "skill_id": "slugify", "depends_on": ["bad"], "arguments": {"text": "X Y"}},
    ]})["result"]
    statuses = {t["step_id"]: t["status"] for t in out["trace"]}
    assert statuses["ok"] == "completed"
    assert statuses["bad"] == "failed"
    assert statuses["dep"] == "skipped_dependency_failed"
    assert out["status"] == "partial_or_failed"


def test_workflow_hard_failure_still_stops_everything(registry):
    out = registry.run("workflow_compose", {"steps": [
        {"id": "bad", "skill_id": "calculator", "arguments": {"expression": "1/0"}},
        {"id": "ok", "skill_id": "slugify", "arguments": {"text": "Hola Mundo"}},
    ]})["result"]
    statuses = {t["step_id"]: t["status"] for t in out["trace"]}
    assert statuses["ok"] == "skipped_workflow_stopped"


# ------------------------------------------------------------------ csv_reconcile

def test_csv_reconcile_added_removed_changed(registry):
    out = registry.run("csv_reconcile", {
        "key": "id",
        "left_csv": "id,nombre,precio\n1,Pan,1.20\n2,Leche,0.95\n",
        "right_csv": "id,nombre,precio\n1,Pan,1.25\n3,Huevos,2.40\n",
    })["result"]
    assert out["added_keys"] == ["3"] and out["removed_keys"] == ["2"]
    assert out["changed_count"] == 1 and out["unchanged_count"] == 0
    assert out["changes"][0] == {"key": "1", "column": "precio", "left": "1.20", "right": "1.25"}


def test_csv_reconcile_columns_key_and_duplicates(registry):
    out = registry.run("csv_reconcile", {
        "key": "id", "columns": ["precio"],
        "left_csv": "id,nombre,precio\n1,Pan,1.20\n1,Pan,1.20\n",
        "right_csv": "id,nombre,precio\n1,Pan,1.20\n",
    })["result"]
    assert out["duplicate_keys"]["left"] == ["1"]
    assert out["unchanged_count"] == 1
    with pytest.raises(Exception):
        registry.run("csv_reconcile", {"key": "sku", "left_csv": "id,x\n1,2\n", "right_csv": "id,x\n1,2\n"})


# -------------------------------------------------------------- schedule_conflicts

def test_schedule_conflicts_overlap_groups_and_invalid(registry):
    out = registry.run("schedule_conflicts", {"events": [
        {"title": "Equipo", "start": "2026-12-26T10:00:00", "end": "2026-12-26T11:00:00", "group": "Ana"},
        {"title": "Cliente", "start": "2026-12-26T10:30:00", "end": "2026-12-26T11:30:00", "group": "Ana"},
        {"title": "Turno Luis", "start": "2026-12-26T10:15:00", "end": "2026-12-26T11:15:00", "group": "Luis"},
        {"title": "Comida", "start": "2026-12-26T11:30:00", "end": "2026-12-26T12:30:00", "group": "Ana"},
        {"title": "Roto", "start": "2026-12-26T12:00:00", "end": "2026-12-26T11:00:00", "group": "Ana"},
    ]})["result"]
    assert out["conflict_count"] == 1
    assert out["conflicts"][0]["overlap_minutes"] == 30
    assert out["conflicts"][0]["group"] == "Ana"
    assert out["invalid_indexes"] == [4]
    assert out["back_to_back_count"] == 1


# --------------------------------------------------------------------- table_join

def test_table_join_modes_and_suffix(registry):
    base = {"left_rows": [{"id": 1, "nombre": "Ana"}, {"id": 2, "nombre": "Luis"}],
            "right_rows": [{"id": 1, "nombre": "Ana María", "ciudad": "Madrid"},
                           {"id": 3, "ciudad": "Oviedo"}],
            "left_key": "id"}
    left = registry.run("table_join", {**base, "how": "left"})["result"]
    assert left["matched"] == 1 and left["unmatched_right"] == 1
    assert left["rows"][0]["nombre_right"] == "Ana María"
    assert left["rows"][1]["ciudad"] is None
    inner = registry.run("table_join", {**base, "how": "inner"})["result"]
    assert len(inner["rows"]) == 1
    full = registry.run("table_join", {**base, "how": "full"})["result"]
    assert len(full["rows"]) == 3
    assert full["rows"][2]["id"] == 3 and full["rows"][2]["nombre"] is None


# --------------------------------------------------------------------- processing

def test_multipart_signal_and_directive():
    prof = craft_prompt_profile("Primero resume el informe, y además calcula el total. Por otro lado, dime los riesgos.")
    assert prof["multipart"] is True
    assert any("varios pasos" in d for d in prof["directives"])
    assert craft_prompt_profile("Primero dime la hora.")["multipart"] is False
    numbered = craft_prompt_profile("Haz esto:\n1. Lee el archivo\n2. Extrae totales\n3. Escribe el cierre")
    assert numbered["multipart"] is True


def test_verification_long_unstructured_flag():
    bloated = verification_pass("palabra " * 300)
    assert any("sin estructura" in f for f in bloated["flags"])
    assert any("secciones" in a for a in bloated["self_review_actions"])
    structured = verification_pass("## Parte uno\n\n" + "contenido desarrollado aquí. " * 80)
    assert not any("sin estructura" in f for f in structured["flags"])


# ---------------------------------------------------------------- redaction upgrade

def test_text_redact_dni_checksum_and_jwt(registry):
    letters = "TRWAGMYFPDXBNJZSQVHLCKE"
    valid_dni = f"12345678{letters[12345678 % 23]}"
    jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
    out = registry.run("text_redact", {"text": f"DNI {valid_dni}, otro 87654321Z falso, token {jwt}"})["result"]
    assert out["counts"]["dni"] == 1 and out["counts"]["jwt"] == 1
    assert "[REDACTED_DNI]" in out["redacted"] and "[REDACTED_JWT]" in out["redacted"]
    assert "87654321Z" in out["redacted"]  # wrong control letter (valid is X): untouched
    only_dni = registry.run("text_redact", {"text": jwt, "types": ["dni"]})["result"]
    assert jwt in only_dni["redacted"]


# -----------------------------------------------------------------int overflow fix

def test_int_overflow_guards(registry):
    uuid_ex = registry._skills["uuid_generator"].executor
    with pytest.raises(ValueError):
        uuid_ex({"count": float("inf")})
    with pytest.raises(ValueError):
        _integer({"m": float("inf")}, "m")
    with pytest.raises(ValueError):
        http_status_info({"code": float("inf")})
