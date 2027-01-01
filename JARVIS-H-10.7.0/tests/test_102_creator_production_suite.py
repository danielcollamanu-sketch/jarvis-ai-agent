from __future__ import annotations

import json

import pytest

from core.brain.tools import SAFE_AGENT_SKILLS, build_catalog
from core.skills.registry import SkillError, SkillRegistry

NEW_CREATOR_SKILLS = {
    "game_progression_curve_audit", "game_achievement_audit", "game_dialogue_localization_audit",
    "api_route_security_matrix", "environment_config_audit", "json_schema_diff_audit",
    "test_case_matrix_builder", "video_timeline_audit", "audio_mix_loudness_audit",
    "media_delivery_audit", "creative_rights_manifest_audit", "data_quality_audit",
}


def make_registry(tmp_path, monkeypatch):
    import core.skills.registry as module
    monkeypatch.setattr(module, "PROJECT_ROOT", tmp_path)
    return SkillRegistry()


def run(registry, skill, args):
    return registry.run(skill, args)["result"]


def test_catalog_has_172_skills_and_all_examples_are_strict_json(tmp_path, monkeypatch):
    registry = make_registry(tmp_path, monkeypatch)
    items = registry.list_skills()
    assert len(items) == 272
    ids = {item["id"] for item in items}
    assert NEW_CREATOR_SKILLS <= ids
    assert NEW_CREATOR_SKILLS <= SAFE_AGENT_SKILLS
    for item in items:
        assert isinstance(json.loads(item["input_hint"]), dict), item["id"]


def test_new_creator_skills_are_exposed_in_their_studio_catalogues(tmp_path, monkeypatch):
    registry = make_registry(tmp_path, monkeypatch)
    game = {x.name for x in build_catalog(registry, "crea videojuego con logros y progresión", 30)}
    app = {x.name for x in build_catalog(registry, "construye API y compara esquemas JSON", 30)}
    creative = {x.name for x in build_catalog(registry, "edita video mezcla audio y revisa licencias", 30)}
    assert "skill.game_progression_curve_audit" in game
    assert "skill.game_achievement_audit" in game
    assert "skill.api_route_security_matrix" in app
    assert "skill.json_schema_diff_audit" in app
    assert "skill.video_timeline_audit" in creative
    assert "skill.creative_rights_manifest_audit" in creative


def test_game_progression_detects_spikes_and_rejects_bool_numeric(tmp_path, monkeypatch):
    r = make_registry(tmp_path, monkeypatch)
    result = run(r, "game_progression_curve_audit", {"levels": [
        {"level": 1, "xp_required": 0, "reward": 10},
        {"level": 2, "xp_required": 100, "reward": 20},
        {"level": 3, "xp_required": 800, "reward": 25},
    ]})
    assert any(x["code"] == "xp_spike" for x in result["findings"])
    with pytest.raises(SkillError):
        r.run("game_progression_curve_audit", {"levels": [{"level": 1, "xp_required": True, "reward": 1}]})


def test_game_achievement_audit_detects_missing_edges_and_cycles(tmp_path, monkeypatch):
    r = make_registry(tmp_path, monkeypatch)
    result = run(r, "game_achievement_audit", {"achievements": [
        {"id": "a", "requires": ["b"]}, {"id": "b", "requires": ["a", "missing"]}
    ]})
    codes = {x["code"] for x in result["findings"]}
    assert {"prerequisite_cycle", "missing_prerequisite"} <= codes


def test_game_localization_checks_missing_keys_and_placeholders(tmp_path, monkeypatch):
    r = make_registry(tmp_path, monkeypatch)
    result = run(r, "game_dialogue_localization_audit", {"base_locale": "es", "locales": {
        "es": {"intro": "Hola {player}", "bye": "Adiós"},
        "en": {"intro": "Hello {name}"},
    }})
    codes = {x["code"] for x in result["findings"]}
    assert {"missing_keys", "placeholder_mismatch"} <= codes


def test_api_security_matrix_detects_auth_csrf_and_rate_limit(tmp_path, monkeypatch):
    r = make_registry(tmp_path, monkeypatch)
    result = run(r, "api_route_security_matrix", {"routes": [
        {"path": "/admin/delete", "method": "DELETE", "auth": False, "csrf": False, "rate_limit": False}
    ]})
    codes = {x["code"] for x in result["findings"]}
    assert {"sensitive_route_without_auth", "csrf_not_declared", "rate_limit_not_declared"} <= codes


def test_environment_audit_never_echoes_secret_values(tmp_path, monkeypatch):
    r = make_registry(tmp_path, monkeypatch)
    secret = "definitely-not-for-logs-987654321"
    result = run(r, "environment_config_audit", {"required_keys": ["APP_SECRET", "DATABASE_URL"],
        "provided_keys": ["APP_SECRET"], "env_text": f"APP_SECRET={secret}\nDATABASE_URL=CHANGE_ME"})
    serialized = json.dumps(result)
    assert secret not in serialized
    assert result["values_disclosed"] is False
    assert "DATABASE_URL" not in result["missing_keys"]
    assert result["placeholder_findings"]


def test_json_schema_diff_marks_removed_and_type_changed_fields(tmp_path, monkeypatch):
    r = make_registry(tmp_path, monkeypatch)
    result = run(r, "json_schema_diff_audit", {"old_schema": {"id": "integer", "name": "string"},
                                                 "new_schema": {"id": "string", "active": {"type": "boolean", "optional": True}}})
    codes = {x["code"] for x in result["findings"]}
    assert {"field_removed", "field_type_changed", "field_added"} <= codes


def test_test_case_matrix_contains_positive_negative_boundary_recovery_and_auth(tmp_path, monkeypatch):
    r = make_registry(tmp_path, monkeypatch)
    result = run(r, "test_case_matrix_builder", {"features": [{"name": "login", "rules": ["rate limit"]}]})
    assert result["test_case_count"] == 5
    assert {x["id"].split("-")[-1] for x in result["cases"]} == {"happy_path", "invalid_input", "boundary", "recovery", "permission"}


def test_video_timeline_audit_detects_overlaps_and_bad_durations(tmp_path, monkeypatch):
    r = make_registry(tmp_path, monkeypatch)
    result = run(r, "video_timeline_audit", {"clips": [
        {"id": "a", "track": "V1", "start": 0, "duration": 5},
        {"id": "b", "track": "V1", "start": 4, "duration": 3},
    ]})
    assert any(x["code"] == "clip_overlap" for x in result["findings"])
    with pytest.raises(SkillError):
        r.run("video_timeline_audit", {"clips": [{"id": "x", "track": "V1", "start": 0, "duration": 0}]})


def test_audio_mix_and_delivery_checks_are_bounded_and_descriptive(tmp_path, monkeypatch):
    r = make_registry(tmp_path, monkeypatch)
    mix = run(r, "audio_mix_loudness_audit", {"integrated_lufs": -8, "true_peak_dbtp": 0, "target_lufs": -16, "max_true_peak_dbtp": -1})
    assert mix["suggested_gain_db"] == -8
    assert {x["code"] for x in mix["findings"]} >= {"true_peak_exceeded", "large_loudness_correction"}
    delivery = run(r, "media_delivery_audit", {"target": {"width": 1920, "height": 1080, "fps": 30, "container": "mp4"},
                                                  "actual": {"width": 1280, "height": 720, "fps": 24, "container": "mov"}})
    assert delivery["ready"] is False


def test_rights_manifest_does_not_claim_legal_verification(tmp_path, monkeypatch):
    r = make_registry(tmp_path, monkeypatch)
    result = run(r, "creative_rights_manifest_audit", {"assets": [{"name": "theme.wav", "source": "download", "license": "unknown"}]})
    assert result["verified_legal_status"] is False
    assert result["findings"]


def test_data_quality_audit_detects_missing_values_and_duplicate_keys(tmp_path, monkeypatch):
    r = make_registry(tmp_path, monkeypatch)
    result = run(r, "data_quality_audit", {"key": "id", "required_fields": ["id", "name"], "rows": [
        {"id": 1, "name": "Ana"}, {"id": 1, "name": ""}, {"name": "Luis"}
    ]})
    codes = {x["code"] for x in result["findings"]}
    assert {"duplicate_key", "primary_key_missing", "required_values_missing"} <= codes


def test_environment_config_score_penalizes_detected_secret_patterns(tmp_path, monkeypatch):
    r = make_registry(tmp_path, monkeypatch)
    result = run(r, "environment_config_audit", {
        "required_keys": ["SERVICE_TOKEN"], "provided_keys": ["SERVICE_TOKEN"],
        "env_text": "SERVICE_TOKEN=EXAMPLE_TOKEN_VALUE_123456789"
    })
    assert result["secret_findings"]
    assert result["score"] < 100


def test_api_route_matrix_rejects_string_booleans(tmp_path, monkeypatch):
    r = make_registry(tmp_path, monkeypatch)
    with pytest.raises(SkillError):
        r.run("api_route_security_matrix", {"routes": [{"path": "/safe", "method": "GET", "auth": "false"}]})


def test_achievement_audit_handles_duplicate_ids_and_bounded_graphs(tmp_path, monkeypatch):
    r = make_registry(tmp_path, monkeypatch)
    result = run(r, "game_achievement_audit", {"achievements": [
        {"id": "same", "requires": []}, {"id": "same", "requires": []}
    ]})
    assert any(x["code"] == "duplicate_id" for x in result["findings"])


def test_json_schema_diff_identifies_required_field_addition(tmp_path, monkeypatch):
    r = make_registry(tmp_path, monkeypatch)
    result = run(r, "json_schema_diff_audit", {"old_schema": {"id": "string"},
        "new_schema": {"id": "string", "mode": "integer"}})
    assert any(x["field"] == "mode" and x["severity"] == "medium" for x in result["findings"])


def test_adaptive_tool_budget_scales_but_never_exceeds_configured_ceiling():
    from core.brain.agent import adaptive_tool_budget
    assert adaptive_tool_budget(0.05, False, 12) == 5
    assert adaptive_tool_budget(0.9, True, 12) == 12
    assert adaptive_tool_budget(1.0, True, 7) == 7
    assert adaptive_tool_budget(float("nan"), False, 12) == 5
    assert adaptive_tool_budget(1.0, True, 1) == 1


def test_skill_directory_displays_input_fields_and_example_details():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    html = (root / "frontend" / "templates" / "index.html").read_text(encoding="utf-8")
    js = (root / "frontend" / "static" / "app.js").read_text(encoding="utf-8")
    assert "272 SKILLS" in html
    assert "DATOS QUE NECESITA" in js
    assert "VER EJEMPLO DE USO" in js
    assert "CONTINUAR EN CHAT" not in js or "Preparar" in js


def test_complexity_engine_uses_expanded_but_bounded_processing_budgets():
    import yaml
    from core.brain.cognition import CognitiveEngine
    config = yaml.safe_load((__import__("pathlib").Path(__file__).resolve().parents[1] / "config/config.yaml").read_text(encoding="utf-8"))
    engine = CognitiveEngine(config)
    simple = engine.analyze("Hola, ¿qué tal?", thinking_mode="auto")
    complex_task = engine.analyze("Desarrolla un videojuego completo desde cero, con varios sistemas, dependencias, pruebas, integración, exportación y recuperación de errores", thinking_mode="deep")
    assert simple.context_budget_chars < complex_task.context_budget_chars
    assert complex_task.context_budget_chars <= 24000
    assert complex_task.output_token_budget == 5600
    assert complex_task.verification_depth in {"rigorous", "adversarial"}
