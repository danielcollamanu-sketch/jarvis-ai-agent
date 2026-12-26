from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

import pytest

import core.skills.registry as registry_module
from core.skills.registry import SkillError, SkillRegistry
from core.brain.tools import SAFE_AGENT_SKILLS, build_catalog, render_catalog


def make_registry(tmp_path, monkeypatch) -> SkillRegistry:
    monkeypatch.setattr(registry_module, "PROJECT_ROOT", tmp_path)
    return SkillRegistry()


def score_for(registry: SkillRegistry, skill_id: str, query: str) -> float:
    return next(row["score"] for row in registry.rank_skills(query, allowed_ids=SAFE_AGENT_SKILLS)
                if row["skill_id"] == skill_id)


def test_skill_success_history_changes_adaptive_ranking(tmp_path, monkeypatch):
    registry = make_registry(tmp_path, monkeypatch)
    before = score_for(registry, "readability_score", "evaluar legibilidad y readability de texto")
    for _ in range(12):
        registry.run("readability_score", {"text": "Una frase clara. Otra frase sencilla.", "language": "es"})
    after = score_for(registry, "readability_score", "evaluar legibilidad y readability de texto")
    assert after > before
    profile = registry.skill_profile("readability_score")
    assert profile["uses"] == 12
    assert profile["success_rate"] == 1.0
    assert profile["adaptation"] == "perfil de uso observado"


def test_explicit_user_feedback_changes_usefulness_signal(tmp_path, monkeypatch):
    registry = make_registry(tmp_path, monkeypatch)
    registry._record_usage("decision_matrix", True, 0.01)
    registry.record_feedback(["decision_matrix"], helpful=True)
    registry.record_feedback(["decision_matrix"], helpful=True)
    profile = registry.skill_profile("decision_matrix")
    assert profile["helpful"] == 2
    assert profile["unhelpful"] == 0
    assert profile["feedback_count"] == 2


def test_user_feedback_changes_ranking_without_waiting_for_many_tool_uses(tmp_path, monkeypatch):
    registry = make_registry(tmp_path, monkeypatch)
    query = "evaluar legibilidad de un documento"
    before = score_for(registry, "readability_score", query)
    for _ in range(4):
        registry.record_feedback(["readability_score"], helpful=True)
    after = score_for(registry, "readability_score", query)
    assert after > before
    assert registry.skill_profile("readability_score")["uses"] == 0
    assert registry.skill_profile("readability_score")["feedback_count"] == 4


def test_feedback_ignores_unknown_and_malformed_skill_ids(tmp_path, monkeypatch):
    registry = make_registry(tmp_path, monkeypatch)
    result = registry.record_feedback(["not_a_skill", "calculator", 4, ""], helpful=False)
    assert result["updated"] == ["calculator"]
    assert registry.skill_profile("calculator")["unhelpful"] == 1
    with pytest.raises(SkillError):
        registry.record_feedback(["calculator"] * 9, helpful=True)


def test_telemetry_is_written_with_versioned_schema_and_atomic_replace(tmp_path, monkeypatch):
    registry = make_registry(tmp_path, monkeypatch)
    registry.run("calculator", {"expression": "6 * 7"})
    saved = json.loads(registry._usage_path.read_text(encoding="utf-8"))
    assert saved["schema_version"] == 2
    assert saved["skills"]["calculator"]["uses"] == 1
    assert not registry._usage_path.with_name(registry._usage_path.name + ".tmp").exists()


def test_legacy_telemetry_is_migrated_in_memory(tmp_path, monkeypatch):
    monkeypatch.setattr(registry_module, "PROJECT_ROOT", tmp_path)
    path = tmp_path / "data" / "skill_evolution.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"calculator": {"uses": 3, "successes": 2, "failures": 1, "avg_ms": 4}}), encoding="utf-8")
    registry = SkillRegistry()
    profile = registry.skill_profile("calculator")
    assert profile["uses"] == 3
    assert profile["success_rate"] == pytest.approx(2 / 3, abs=0.0001)
    assert profile["helpful"] == 0


def test_corrupt_telemetry_does_not_prevent_registry_startup(tmp_path, monkeypatch):
    monkeypatch.setattr(registry_module, "PROJECT_ROOT", tmp_path)
    path = tmp_path / "data" / "skill_evolution.json"
    path.parent.mkdir(parents=True)
    path.write_text("{this is not json", encoding="utf-8")
    registry = SkillRegistry()
    assert registry.run("calculator", {"expression": "2+2"})["result"]["value"] == 4


def test_concurrent_skill_runs_keep_consistent_use_count(tmp_path, monkeypatch):
    registry = make_registry(tmp_path, monkeypatch)
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(lambda _: registry.run("calculator", {"expression": "9*9"}), range(48)))
    profile = registry.skill_profile("calculator")
    assert profile["uses"] == 48
    assert profile["successes"] == 48
    saved = json.loads(registry._usage_path.read_text(encoding="utf-8"))
    assert saved["skills"]["calculator"]["uses"] == 48


def test_tool_catalog_only_exposes_reviewed_tools_and_ranks_for_task(tmp_path, monkeypatch):
    registry = make_registry(tmp_path, monkeypatch)
    catalog = build_catalog(registry, query="auditar riesgos de instrucciones maliciosas", limit=18)
    names = [item.name for item in catalog]
    assert names
    assert len(names) <= 18
    assert all(name.removeprefix("skill.") in SAFE_AGENT_SKILLS for name in names)
    assert "skill.prompt_injection_audit" in names
    assert "skill.task_create" not in names
    assert "prompt_injection_audit" in render_catalog(catalog)


def test_all_tool_examples_parse_and_catalog_exposes_typed_argument_schemas(tmp_path, monkeypatch):
    registry = make_registry(tmp_path, monkeypatch)
    for skill in registry.list_skills():
        assert isinstance(json.loads(skill["input_hint"]), dict), skill["id"]
    catalog = build_catalog(registry, query="calcula una operación matemática", limit=30)
    specs = {item.name: item for item in catalog}
    calculator = specs["skill.calculator"]
    assert calculator.parameters["properties"]["expression"]["type"] == "string"
    converter_specs = {item.name: item for item in build_catalog(registry, query="convierte centímetros a pulgadas", limit=30)}
    converter = converter_specs["skill.unit_converter"]
    assert converter.parameters["properties"]["value"]["type"] == "integer"
    assert converter.parameters["additionalProperties"] is True


def test_newly_approved_deterministic_skills_are_exposed_but_mutating_skills_are_not(tmp_path, monkeypatch):
    registry = make_registry(tmp_path, monkeypatch)
    catalog = build_catalog(registry, query="matriz de decisión ponderada", limit=30)
    names = {item.name for item in catalog}
    assert "skill.decision_matrix" in names
    sentiment_catalog = build_catalog(registry, query="analiza sentimiento y polaridad del texto", limit=30)
    assert "skill.sentiment_analysis" in {item.name for item in sentiment_catalog}
    code_catalog = build_catalog(registry, query="analiza la complejidad del código Python", limit=30)
    assert "skill.python_complexity_audit" in {item.name for item in code_catalog}
    assert "skill.task_create" not in names


def test_adaptation_summary_is_transparent_about_limits(tmp_path, monkeypatch):
    registry = make_registry(tmp_path, monkeypatch)
    registry.run("calculator", {"expression": "1+1"})
    summary = registry.evolution_summary()
    assert summary["registered_skills"] == 166
    assert summary["uses"] == 1
    assert summary["code_mutation"] is False
    assert summary["permissions_mutation"] is False
    assert "ranking contextual" in summary["learning_mode"]


def test_bad_tool_input_counts_as_failure_not_success(tmp_path, monkeypatch):
    registry = make_registry(tmp_path, monkeypatch)
    with pytest.raises(SkillError):
        registry.run("calculator", {"expression": "__import__('os')"})
    profile = registry.skill_profile("calculator")
    assert profile["uses"] == 1
    assert profile["success_rate"] == 0.0
    assert profile["unhelpful"] == 0


def test_interface_keeps_original_three_rail_order_and_shows_tool_evolution():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    html = (root / "frontend" / "templates" / "index.html").read_text(encoding="utf-8")
    css = (root / "frontend" / "static" / "style.css").read_text(encoding="utf-8")
    assert html.index('<aside class="left-rail">') < html.index('<section class="main-stage">') < html.index('<aside class="right-rail">')
    assert 'id="skill-evolution-list"' in html
    assert 'order:0!important' in css and 'order:1!important' in css and 'order:2!important' in css
    assert "BUILD 10.7.0" in html
    # The right rail remains visible after the main stage at tablet/mobile widths.
    assert "@media(max-width:760px)" in css
    assert ".right-rail{order:2!important;display:grid!important" in css
    assert "grid-template-columns:205px minmax(0,1fr) 198px!important" in css


def test_failed_executions_reduce_reliability_score(tmp_path, monkeypatch):
    registry = make_registry(tmp_path, monkeypatch)
    before = score_for(registry, "calculator", "calculadora científica matemática")
    for _ in range(8):
        with pytest.raises(SkillError):
            registry.run("calculator", {"expression": "__import__('pathlib')"})
    after = score_for(registry, "calculator", "calculadora científica matemática")
    assert after < before
    assert registry.skill_profile("calculator")["failures"] == 8


def test_telemetry_does_not_store_user_text_or_arguments(tmp_path, monkeypatch):
    registry = make_registry(tmp_path, monkeypatch)
    private_sample = "frase de prueba que no debe aparecer en telemetría"
    registry.run("text_analyzer", {"text": private_sample, "mode": "stats"})
    saved = registry._usage_path.read_text(encoding="utf-8")
    assert private_sample not in saved
    assert "argument" not in saved.casefold()


def test_learning_feedback_request_accepts_tool_ids_with_existing_contract():
    from backend.main import LearningFeedbackRequest
    request = LearningFeedbackRequest(
        session_id="test-session", user_input="calcula 2+2", assistant_output="4",
        rating=5, skill_ids=["calculator"],
    )
    assert request.skill_ids == ["calculator"]


def test_final_review_uses_task_specific_quality_rubric(monkeypatch):
    from core.brain.llm_manager import LLMManager
    manager = object.__new__(LLMManager)
    captured = {}
    manager.select_model = lambda _task: "local-test-model"
    def fake_chat(prompt, **kwargs):
        captured["prompt"] = prompt
        captured["kwargs"] = kwargs
        return "Respuesta revisada."
    manager.chat = fake_chat
    result = manager.review_answer(
        "Crea una función Python", "def calculate():\n    return 2 + 2",
        task_type="coding", model="local-test-model",
    )
    assert result["reviewed"] is True
    assert "imports/nombres" in captured["prompt"]
    assert "no se afirma que fue ejecutado o probado" in captured["prompt"]
    assert "No reveles razonamiento privado" in captured["prompt"]


def test_spanish_research_query_promotes_web_search(tmp_path, monkeypatch):
    registry = make_registry(tmp_path, monkeypatch)
    ranking = registry.rank_skills("investiga las novedades actuales de Japón", allowed_ids=SAFE_AGENT_SKILLS)
    assert ranking[0]["skill_id"] == "web_search"


def test_spanish_math_query_promotes_calculator(tmp_path, monkeypatch):
    registry = make_registry(tmp_path, monkeypatch)
    ranking = registry.rank_skills("calcula el área y suma estos números", allowed_ids=SAFE_AGENT_SKILLS)
    assert ranking[0]["skill_id"] == "calculator"
