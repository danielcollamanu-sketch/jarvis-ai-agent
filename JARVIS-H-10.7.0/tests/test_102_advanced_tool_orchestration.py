from __future__ import annotations

import json
from pathlib import Path

import pytest

from core.brain.tools import SAFE_AGENT_SKILLS, build_catalog
from core.skills.registry import SkillRegistry, SkillError


@pytest.fixture()
def registry(tmp_path, monkeypatch):
    import core.skills.registry as registry_module
    monkeypatch.setattr(registry_module, "PROJECT_ROOT", tmp_path)
    return SkillRegistry()


def test_registry_exposes_new_advanced_skills_with_json_examples(registry):
    items = registry.list_skills()
    ids = {item["id"] for item in items}
    expected = {
        "workflow_compose", "tool_discover", "game_state_machine_audit",
        "requirements_traceability_audit", "project_timeline_audit",
        "openapi_quality_audit", "data_dictionary_builder",
    }
    assert expected <= ids
    assert SAFE_AGENT_SKILLS <= ids
    assert len(ids) == 137
    for item in items:
        assert isinstance(json.loads(item["input_hint"]), dict), item["id"]


def test_workflow_composer_passes_results_between_allowlisted_skills(registry):
    result = registry.run("workflow_compose", {
        "steps": [
            {"id": "format", "skill_id": "json_formatter",
             "arguments": {"text": '{"name":"Ada","age":36}'}},
            {"id": "read_name", "skill_id": "json_path_query", "depends_on": ["format"],
             "arguments": {"text": {"$ref": "format.result.formatted"}, "path": "name"}},
        ]
    })["result"]
    assert result["status"] == "completed"
    assert result["completed_count"] == 2
    assert result["outputs"]["read_name"]["value"] == "Ada"
    assert result["side_effects"] == "read_only_allowlisted_skills_only"


def test_workflow_composer_rejects_cycles_unknown_refs_and_mutating_skills(registry):
    with pytest.raises(SkillError):
        registry.run("workflow_compose", {"steps": [
            {"id": "a", "skill_id": "json_formatter", "depends_on": ["b"], "arguments": {"text": "{}"}},
            {"id": "b", "skill_id": "json_formatter", "depends_on": ["a"], "arguments": {"text": "{}"}},
        ]})
    with pytest.raises(SkillError):
        registry.run("workflow_compose", {"steps": [
            {"id": "a", "skill_id": "json_path_query", "arguments": {"text": {"$ref": "missing.result.value"}, "path": "x"}},
        ]})
    with pytest.raises(SkillError):
        registry.run("workflow_compose", {"steps": [
            {"id": "a", "skill_id": "task_create", "arguments": {"title": "No se permite"}},
        ]})


def test_workflow_composer_rejects_deep_or_oversized_pipelines(registry):
    steps = [{"id": f"s{i}", "skill_id": "json_formatter", "arguments": {"text": "{}"}} for i in range(9)]
    with pytest.raises(SkillError):
        registry.run("workflow_compose", {"steps": steps})
    with pytest.raises(SkillError):
        registry.run("workflow_compose", {"steps": [{"id": "s1", "skill_id": "json_formatter", "arguments": {"text": "{}"}}], "stop_on_error": False})


def test_workflow_failure_is_not_reported_as_success(registry):
    payload = {"steps": [
        {"id": "bad", "skill_id": "calculator", "arguments": {"expression": "1/0"}},
        {"id": "dependent", "skill_id": "json_formatter", "depends_on": ["bad"], "arguments": {"text": "{}"}},
    ]}
    result = registry.run("workflow_compose", payload)["result"]
    assert result["status"] == "partial_or_failed"
    assert result["failed_count"] == 1
    assert result["skipped_count"] == 1


def test_tool_discovery_returns_useful_explanations_and_examples(registry):
    result = registry.run("tool_discover", {"query": "auditar los estados y transiciones de un videojuego", "limit": 5})["result"]
    ids = [item["skill_id"] for item in result["suggestions"]]
    assert "game_state_machine_audit" in ids
    assert all(item["description"] and isinstance(json.loads(item["input_hint"]), dict) for item in result["suggestions"])


def test_game_state_machine_audit_detects_unreachable_and_dead_end_states(registry):
    result = registry.run("game_state_machine_audit", {
        "initial_state": "menu", "states": ["menu", "playing", "lost", "unused"],
        "terminal_states": ["lost"],
        "transitions": [{"from": "menu", "to": "playing", "event": "start"}],
    })["result"]
    codes = {item["code"] for item in result["findings"]}
    assert "unreachable_state" in codes
    assert "nonterminal_dead_end" in codes
    assert "no_path_to_terminal" in codes


def test_requirements_traceability_finds_missing_build_and_test_links(registry):
    result = registry.run("requirements_traceability_audit", {
        "requirements": [{"id": "A", "description": "Login"}, {"id": "B", "description": "Guardar partida"}],
        "implementation": [{"requirement_id": "A", "evidence": "auth()"}],
        "tests": [{"requirement_id": "A", "test": "test_auth"}],
    })["result"]
    assert result["coverage"] == 0.5
    assert result["missing_implementation"] == ["B"]
    assert result["missing_tests"] == ["B"]


def test_project_timeline_calculates_a_valid_critical_path(registry):
    result = registry.run("project_timeline_audit", {"tasks": [
        {"id": "A", "title": "Design", "duration_hours": 4},
        {"id": "B", "title": "Build", "duration_hours": 8, "depends_on": ["A"]},
        {"id": "C", "title": "Art", "duration_hours": 6, "depends_on": ["A"]},
        {"id": "D", "title": "Integrate", "duration_hours": 3, "depends_on": ["B", "C"]},
    ]})["result"]
    assert result["critical_path"] == ["A", "B", "D"]
    assert result["critical_path_minutes_estimate"] == 900
    assert result["layers"] == [["A"], ["B", "C"], ["D"]]


def test_openapi_quality_audit_finds_missing_responses_and_duplicate_operation_ids(registry):
    result = registry.run("openapi_quality_audit", {"spec": {
        "openapi": "3.0.3", "paths": {
            "/a": {"get": {"operationId": "same", "responses": {"200": {"description": "OK"}}}},
            "/b": {"post": {"operationId": "same"}},
        }
    }})["result"]
    codes = {item["code"] for item in result["findings"]}
    assert "duplicate_operation_id" in codes
    assert "responses_missing" in codes


def test_data_dictionary_builder_handles_nulls_and_mixed_types(registry):
    result = registry.run("data_dictionary_builder", {"rows": [
        {"name": "Ana", "score": 18}, {"name": None, "score": "bad"}, {"name": "Luis", "score": None}
    ]})["result"]
    columns = {item["name"]: item for item in result["columns"]}
    assert columns["name"]["null_count"] == 1
    assert columns["score"]["inferred_type"] == "mixed"
    assert any(item["code"] == "mixed_column_types" for item in result["findings"])


def test_specialist_catalog_includes_workflow_and_domain_tools(registry):
    game = [item.name for item in build_catalog(registry, "Crea un videojuego Godot y audita estados, tareas y pruebas", 30)]
    app = [item.name for item in build_catalog(registry, "Audita OpenAPI y seguridad de una aplicación web", 30)]
    assert "skill.workflow_compose" in game
    assert "skill.game_state_machine_audit" in game
    assert "skill.project_timeline_audit" in game
    assert "skill.openapi_quality_audit" in app
    assert "skill.requirements_traceability_audit" in app


def test_tool_budget_can_reach_fourteen_for_program_scale_but_respects_runtime_cap():
    from core.brain.agent import adaptive_tool_budget
    assert adaptive_tool_budget(1.0, True, 14) == 14
    assert adaptive_tool_budget(1.0, True, 9) == 9
    assert adaptive_tool_budget(float("nan"), False, 14) == 5


def test_cognitive_profile_exposes_bounded_workflow_and_review_budgets():
    from core.brain.cognition import CognitiveEngine
    profile = CognitiveEngine({}).analyze(
        "Mejora el proyecto completo, analiza arquitectura, implementa módulos, integra, prueba, verifica y documenta todas las fases con dependencias y seguridad.",
        thinking_mode="deep",
    )
    data = profile.to_dict()
    assert 10 <= data["tool_budget"] <= 14
    assert data["verification_passes"] == 3
    assert data["recovery_budget"] >= 1
    assert data["context_strategy"] == "multi_source_priority"


def test_catalog_ranking_prioritizes_domain_specific_tools_over_lexical_coincidences(registry):
    ranked = registry.rank_skills("audita los estados y transiciones de un videojuego", limit=10)
    ids = [item["skill_id"] for item in ranked]
    assert ids.index("game_state_machine_audit") < ids.index("audio_mix_loudness_audit") if "audio_mix_loudness_audit" in ids else "game_state_machine_audit" in ids


def test_ui_preserves_layout_and_explains_composable_tool_workflows():
    root = Path(__file__).resolve().parents[1]
    html = (root / "frontend/templates/index.html").read_text(encoding="utf-8")
    assert html.index('<aside class="left-rail">') < html.index('<section class="main-stage">') < html.index('<aside class="right-rail">')
    assert "workflow_compose" in html or "FLUJOS DE HERRAMIENTAS" in html


def test_game_economy_audit_detects_positive_conversion_cycle(registry):
    result = registry.run("game_economy_loop_audit", {
        "currencies": ["coins", "gems"],
        "flows": [{"from": "coins", "to": "gems", "rate": 0.1},
                  {"from": "gems", "to": "coins", "rate": 12}],
    })["result"]
    assert result["positive_conversion_cycle"] is True
    assert "positive_conversion_cycle" in {item["code"] for item in result["findings"]}


def test_game_economy_audit_rejects_invalid_rates_and_unknown_currencies(registry):
    with pytest.raises(SkillError):
        registry.run("game_economy_loop_audit", {"currencies": ["coins"],
            "flows": [{"from": "coins", "to": "gems", "rate": 1.2}]})
    with pytest.raises(SkillError):
        registry.run("game_economy_loop_audit", {"currencies": ["coins"],
            "flows": [{"from": "coins", "to": "coins", "rate": float("nan")}]})


def test_fixture_builder_creates_valid_and_negative_cases(registry):
    result = registry.run("test_fixture_builder", {"fields": [
        {"name": "email", "type": "string", "required": True, "example": "ana@example.com"},
        {"name": "age", "type": "integer", "minimum": 13, "maximum": 120, "example": 25},
        {"name": "role", "type": "string", "enum": ["user", "admin"], "example": "user"},
    ]})["result"]
    assert result["valid_fixture"] == {"email": "ana@example.com", "age": 25, "role": "user"}
    assert any(item["case"] == "required_missing" for item in result["negative_cases"])
    assert any(item["case"] == "enum_violation" for item in result["negative_cases"])


def test_fixture_builder_rejects_duplicate_fields_and_wrong_example_types(registry):
    with pytest.raises(SkillError):
        registry.run("test_fixture_builder", {"fields": [{"name": "x"}, {"name": "x"}]})
    with pytest.raises(SkillError):
        registry.run("test_fixture_builder", {"fields": [{"name": "age", "type": "integer", "example": "old"}]})


def test_project_risk_register_scores_and_flags_missing_controls(registry):
    result = registry.run("project_risk_register", {"risks": [
        {"id": "R-low", "title": "Minor visual defect", "probability": 1, "impact": 2},
        {"id": "R-high", "title": "Integration failure", "probability": 5, "impact": 5,
         "mitigation": "Integrate continuously", "owner": "Technical lead", "trigger": "Build fails"},
    ]})["result"]
    assert result["risks"][0]["id"] == "R-high"
    assert result["priority_counts"]["critical"] == 1
    assert any(item["code"] == "mitigation_missing" for item in result["findings"])


def test_project_risk_register_rejects_invalid_scores(registry):
    with pytest.raises(SkillError):
        registry.run("project_risk_register", {"risks": [{"title": "bad", "probability": 6, "impact": 1}]})


def test_cognitive_prompt_brief_passes_bounded_budgets_to_model():
    from core.brain.cognition import CognitiveEngine
    profile = CognitiveEngine({}).analyze("Desarrolla un videojuego completo con niveles, guardado, pruebas e integración", thinking_mode="deep")
    brief = CognitiveEngine.prompt_brief(profile)
    assert "presupuesto de herramientas" in brief
    assert "recuperaciones permitidas" in brief
    assert "pasadas de verificación" in brief


def test_react_protocol_formats_reference_examples_without_key_errors(registry):
    from core.brain.tools import REACT_INSTRUCTIONS, build_catalog, render_catalog
    prompt = REACT_INSTRUCTIONS.format(catalog=render_catalog(build_catalog(registry, "videojuego", 10)), max_tool_calls=8)
    assert '"$ref"' in prompt
    assert "workflow_compose" in prompt


def test_openapi_audit_reports_malformed_parameter_lists_without_crashing(registry):
    result = registry.run("openapi_quality_audit", {"spec": {
        "openapi": "3.0.3", "paths": {"/users/{id}": {
            "parameters": "not-a-list",
            "get": {"operationId": "getUser", "parameters": {"bad": True},
                   "responses": {"200": {"description": "OK"}}},
        }}
    }})["result"]
    codes = {item["code"] for item in result["findings"]}
    assert "invalid_parameter_list" in codes
    assert "path_parameter_not_declared_required" in codes


def test_effective_react_budget_uses_cognitive_profile_in_every_mode():
    from core.brain.agent import effective_tool_budget
    assert effective_tool_budget(7, "deep", 1.0, True, 14) == 7
    assert effective_tool_budget(13, "auto", 1.0, True, 14) == 13
    assert effective_tool_budget(9, "fast", 1.0, True, 14) == 1
    assert effective_tool_budget(99, "deep", 1.0, True, 12) == 12


def test_fast_cognitive_profile_matches_single_call_runtime_cap():
    from core.brain.cognition import CognitiveEngine
    profile = CognitiveEngine({}).analyze("Comprueba rápidamente el dato", thinking_mode="fast")
    assert profile.tool_budget == 1
