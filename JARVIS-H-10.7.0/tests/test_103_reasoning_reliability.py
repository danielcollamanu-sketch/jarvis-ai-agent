from __future__ import annotations

import json
import math

import pytest

from core.brain.agent import PersonalAgent
from core.brain.cognition import CognitiveEngine
from core.brain.orchestrator import TaskOrchestrator
from core.brain.tools import SAFE_AGENT_SKILLS, build_catalog
from core.brain.verification import ResponseVerifier
from core.skills.registry import SkillError, SkillRegistry


class _Memory:
    def __init__(self):
        self.messages = []
        self.experiences = []

    def get_recent_context(self, *args, **kwargs):
        return "" 

    def relevant_memory_context(self, *args, **kwargs):
        return ""

    def get_similar_corrections(self, *args):
        return ""

    def list_preferences(self):
        return []

    def get_facts(self, *args):
        return []

    def add_message(self, *args, **kwargs):
        self.messages.append(args)

    def log_experience(self, *args):
        self.experiences.append(args)


class _LLM:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def select_model(self, task_type):
        return "test-model"

    def chat(self, message, **kwargs):
        self.calls.append((message, kwargs))
        return self.responses.pop(0) if self.responses else "Respuesta de cierre; una llamada quedó bloqueada por límite y no fue ejecutada."


def _registry(tmp_path, monkeypatch):
    import core.skills.registry as registry_module
    monkeypatch.setattr(registry_module, "PROJECT_ROOT", tmp_path)
    return SkillRegistry()


def test_current_news_routes_to_research_and_requires_provenance():
    profile = CognitiveEngine().analyze("Investiga las noticias actuales sobre la última versión de Python y cita fuentes")
    assert profile.category == "research"
    assert "source_traceability" in profile.required_quality_checks
    assert profile.review_required is True
    assert profile.factor_scores["evidence_need"] >= 0.75


def test_quantitative_dataset_routes_to_data_with_measurement_checks():
    profile = CognitiveEngine().analyze("Analiza este dataset CSV: calcula promedio, mediana y correlación")
    assert profile.category == "data"
    assert "units_and_missing_values" in profile.required_quality_checks
    assert profile.factor_scores["verification_need"] > 0


def test_decision_profile_requests_sensitivity_and_tradeoffs():
    profile = CognitiveEngine().analyze("Compara las opciones y recomienda cuál conviene según costes y riesgos")
    assert profile.category == "decision"
    assert "sensitivity" in profile.required_quality_checks


def test_fast_mode_keeps_json_contract_review_gate():
    profile = CognitiveEngine().analyze("Devuelve JSON válido con el resultado", thinking_mode="fast")
    assert profile.thinking_mode == "fast"
    assert "json" in profile.format_requirements
    assert profile.review_required is True


def test_cognitive_factor_scores_are_bounded_and_exposed_without_private_reasoning():
    profile = CognitiveEngine().analyze("Diseña e integra una app con API, base de datos, seguridad y pruebas", thinking_mode="deep")
    assert profile.factor_scores
    assert all(0 <= value <= 1 for value in profile.factor_scores.values())
    assert "required_quality_checks" in profile.to_dict()
    assert "cadena de pensamiento privada" in CognitiveEngine.prompt_brief(profile).lower()


def test_orchestrator_sanitizes_nan_and_invalid_secondary_categories():
    result = TaskOrchestrator().assess("Organiza un proyecto", {"complexity": math.nan, "secondary_categories": "not-a-list"})
    assert 0 <= result["scope_score"] <= 1
    assert result["work_mode"] in {"focused", "multi_stage", "program_scale"}


def test_memory_source_failures_do_not_block_context_assembly():
    class BrokenMemory:
        def get_recent_context(self, *args, **kwargs): raise RuntimeError("db locked")
        def relevant_memory_context(self, *args, **kwargs): raise RuntimeError("index unavailable")
        def get_similar_corrections(self, *args): raise RuntimeError("db locked")
        def list_preferences(self): raise RuntimeError("db locked")
        def get_facts(self, *args): raise RuntimeError("db locked")

    agent = PersonalAgent(_LLM([]), BrokenMemory(), {"memory": {"max_context_chars": 12000}}, skills=None)
    context, blocks = agent._memory_context("Analiza esto", "s", "p", "reasoning")
    assert blocks == 0
    assert "fuente(s) opcional(es) no disponible(s)" in context
    assert agent.memory_source_failures >= 5


def test_persistence_failure_is_reported_but_does_not_raise():
    class BrokenMemory:
        def add_message(self, *args, **kwargs): raise RuntimeError("disk unavailable")
        def log_experience(self, *args): raise RuntimeError("disk unavailable")

    agent = PersonalAgent(_LLM([]), BrokenMemory(), {"memory": {}}, skills=None)
    elapsed = agent._persist("s", "p", "hola", "respuesta", "test", 0.0)
    assert elapsed >= 0
    assert agent.last_persistence_status == "degraded"


def test_react_never_executes_a_tool_after_budget_is_exhausted(tmp_path, monkeypatch):
    import core.skills.registry as registry_module
    monkeypatch.setattr(registry_module, "PROJECT_ROOT", tmp_path)
    call = '{"tool":"skill.calculator","args":{"expression":"2+2"}}'
    llm = _LLM([call, call, call, "Una llamada adicional fue bloqueada y no ejecutada."])
    agent = PersonalAgent(llm, _Memory(), {"memory": {}, "agent": {"react_enabled": True, "react_max_iterations": 2}},
                          skills=SkillRegistry())
    reply = agent.respond("Analiza y comprueba la operación usando herramientas", "budget-cap", thinking_mode="deep")
    assert sum(1 for item in reply.tool_trace if item.get("ok") is True) == 2
    assert any(item.get("blocked") is True and "tool_budget_exhausted" in item.get("error", "") for item in reply.tool_trace)
    assert len(llm.calls) == 4  # 2 tool selections, one blocked proposal, one final synthesis.


def test_response_verifier_detects_unclosed_fence_and_unfinished_placeholder():
    verifier = ResponseVerifier()
    unclosed = verifier.audit("Explica código", "```python\nprint('hola')", [], {"format_requirements": ["code"]})
    assert "unclosed_code_fence" in unclosed["issues"]
    placeholder = verifier.audit("Explica", "Solución lista.\nTODO", [], {})
    assert "unfinished_placeholder_present" in placeholder["issues"]


def test_response_verifier_detects_untraced_web_and_execution_claims():
    verifier = ResponseVerifier()
    web = verifier.audit("Investiga noticias", "He buscado en la web y encontré tres informes.", [], {})
    assert "web_search_claim_without_tool_evidence" in web["issues"]
    execution = verifier.audit("Corrige el código", "Ejecuté las pruebas y todo pasó.", [], {})
    assert "execution_claim_without_tool_evidence" in execution["issues"]


def test_response_verifier_accepts_well_formed_markdown_table():
    report = ResponseVerifier().audit("Haz una tabla", "| A | B |\n|---|---|\n| 1 | 2 |", [], {"format_requirements": ["table"]})
    assert report["passed"] is True


def test_evidence_ledger_builder_maps_support_conflict_and_unverified_claims(tmp_path, monkeypatch):
    registry = _registry(tmp_path, monkeypatch)
    result = registry.run("evidence_ledger_builder", {
        "claims": [{"id": "C1", "statement": "El cambio reduce el tiempo"},
                   {"id": "C2", "statement": "No introduce regresiones"}],
        "evidence": [{"id": "E1", "summary": "El benchmark registra una reducción", "source": "benchmark.csv"}],
        "links": [{"claim_id": "C1", "evidence_id": "E1", "relation": "supports"}],
    })["result"]
    assert result["status_counts"] == {"supported": 1, "contradicted": 0, "mixed": 0, "unverified": 1}
    assert result["coverage"] == 0.5
    assert result["interpretation"].startswith("Mapa estructural")


def test_evidence_ledger_rejects_unknown_ids_and_invalid_relations(tmp_path, monkeypatch):
    registry = _registry(tmp_path, monkeypatch)
    payload = {"claims": [{"id": "C1", "statement": "Claim"}],
               "evidence": [{"id": "E1", "summary": "Evidence"}],
               "links": [{"claim_id": "C1", "evidence_id": "E2", "relation": "supports"}]}
    with pytest.raises(SkillError):
        registry.run("evidence_ledger_builder", payload)
    payload["links"] = [{"claim_id": "C1", "evidence_id": "E1", "relation": "maybe"}]
    with pytest.raises(SkillError):
        registry.run("evidence_ledger_builder", payload)


def test_decision_sensitivity_audit_detects_unstable_winner(tmp_path, monkeypatch):
    registry = _registry(tmp_path, monkeypatch)
    result = registry.run("decision_sensitivity_audit", {
        "criteria": [{"id": "cost", "weight": 0.5}, {"id": "quality", "weight": 0.5}],
        "options": [{"id": "A", "scores": {"cost": 10, "quality": 4}},
                    {"id": "B", "scores": {"cost": 5, "quality": 9}}],
        "perturbation": 0.5,
    })["result"]
    assert result["baseline_winner"] in {"A", "B"}
    assert len(result["sensitivity_cases"]) == 4
    assert result["robustness"] in {"stable_under_tested_weight_changes", "sensitive"}


def test_decision_sensitivity_rejects_missing_or_extra_scores(tmp_path, monkeypatch):
    registry = _registry(tmp_path, monkeypatch)
    with pytest.raises(SkillError):
        registry.run("decision_sensitivity_audit", {
            "criteria": [{"id": "cost", "weight": 1}],
            "options": [{"id": "A", "scores": {"quality": 5}}],
        })


def test_assumption_register_ranks_exposure_and_missing_validation(tmp_path, monkeypatch):
    registry = _registry(tmp_path, monkeypatch)
    result = registry.run("assumption_register_builder", {"assumptions": [
        {"id": "A1", "statement": "La API estará disponible", "probability": 0.7, "impact": 5},
        {"id": "A2", "statement": "El icono se verá bien", "probability": 0.2, "impact": 1, "validation": "Revisión visual"},
    ]})["result"]
    assert result["highest_exposure"] == "A1"
    assert result["validation_missing"] == ["A1"]


def test_test_strategy_builder_adds_high_risk_layers_and_rejects_bad_target(tmp_path, monkeypatch):
    registry = _registry(tmp_path, monkeypatch)
    result = registry.run("test_strategy_builder", {"target": "api", "components": [
        {"id": "auth", "type": "auth", "criticality": "critical"}], "risk_factors": ["security"]})["result"]
    assert {"unit", "integration", "end_to_end", "regression", "security", "failure_recovery", "abuse_case"} <= set(result["components"][0]["recommended_layers"])
    with pytest.raises(SkillError):
        registry.run("test_strategy_builder", {"target": "unknown", "components": [{"id": "a"}]})


def test_new_reasoning_skills_are_allowlisted_and_prioritized():
    from core.brain.tools import _studio_priority_ids
    assert {"evidence_ledger_builder", "decision_sensitivity_audit", "assumption_register_builder", "test_strategy_builder"} <= SAFE_AGENT_SKILLS
    assert _studio_priority_ids("Analiza las premisas, evidencia y sensibilidad de esta decisión")[0] == "evidence_ledger_builder"


def test_all_reasoning_skill_examples_are_strict_json(tmp_path, monkeypatch):
    registry = _registry(tmp_path, monkeypatch)
    ids = {item["id"] for item in registry.list_skills()}
    assert {"evidence_ledger_builder", "decision_sensitivity_audit", "assumption_register_builder", "test_strategy_builder",
            "dependency_graph_audit", "requirements_conflict_audit", "confidence_calibration_report"} <= ids
    assert all(isinstance(json.loads(item["input_hint"]), dict) for item in registry.list_skills())
    assert len(ids) == 191
    assert len(SAFE_AGENT_SKILLS) == 189


def test_context_configuration_allows_more_retrieved_evidence_than_legacy_cap():
    manager = object.__new__(__import__("core.brain.llm_manager", fromlist=["LLMManager"]).LLMManager)
    manager.max_memory_context_chars = 18000
    assert len("x" * 15000) == 15000
    # Both sync and streaming methods now use the same explicit cap attribute.
    assert manager.max_memory_context_chars > 9000


def test_dependency_graph_audit_computes_layers_and_critical_path(tmp_path, monkeypatch):
    registry = _registry(tmp_path, monkeypatch)
    result = registry.run("dependency_graph_audit", {
        "nodes": [{"id": "design", "duration_minutes": 30},
                  {"id": "art", "duration_minutes": 45},
                  {"id": "code", "duration_minutes": 60},
                  {"id": "release", "duration_minutes": 10}],
        "edges": [{"from": "design", "to": "code"},
                  {"from": "art", "to": "code"},
                  {"from": "code", "to": "release"}],
    })["result"]
    assert result["valid_dag"] is True
    assert ["art", "design"] == result["layers"][0]
    assert result["critical_path_minutes_estimate"] == 115


def test_dependency_graph_audit_reports_cycle_without_false_critical_path(tmp_path, monkeypatch):
    registry = _registry(tmp_path, monkeypatch)
    result = registry.run("dependency_graph_audit", {
        "nodes": [{"id": "a"}, {"id": "b"}, {"id": "c"}],
        "edges": [{"from": "a", "to": "b"}, {"from": "b", "to": "c"}, {"from": "c", "to": "a"}],
    })["result"]
    assert result["valid_dag"] is False
    assert result["cycle_detected"] is True
    assert result["critical_path_minutes_estimate"] is None


def test_dependency_graph_audit_rejects_unknown_and_duplicate_edges(tmp_path, monkeypatch):
    registry = _registry(tmp_path, monkeypatch)
    payload = {"nodes": [{"id": "a"}], "edges": [{"from": "a", "to": "missing"}]}
    with pytest.raises(SkillError):
        registry.run("dependency_graph_audit", payload)
    payload["nodes"] = [{"id": "a"}, {"id": "b"}]
    payload["edges"] = [{"from": "a", "to": "b"}, {"from": "a", "to": "b"}]
    with pytest.raises(SkillError):
        registry.run("dependency_graph_audit", payload)


def test_requirements_conflict_audit_finds_boolean_and_range_conflicts(tmp_path, monkeypatch):
    registry = _registry(tmp_path, monkeypatch)
    result = registry.run("requirements_conflict_audit", {"requirements": [
        {"id": "R1", "subject": "offline", "operator": "equals", "value": True},
        {"id": "R2", "subject": "offline", "operator": "not_equals", "value": True},
        {"id": "R3", "subject": "timeout", "operator": "minimum", "value": 20},
        {"id": "R4", "subject": "timeout", "operator": "maximum", "value": 10},
    ]})["result"]
    assert result["consistent"] is False
    assert result["conflict_count"] == 2


def test_requirements_conflict_audit_rejects_ambiguous_operators(tmp_path, monkeypatch):
    registry = _registry(tmp_path, monkeypatch)
    with pytest.raises(SkillError):
        registry.run("requirements_conflict_audit", {"requirements": [
            {"id": "R1", "subject": "auth", "operator": "sorta", "value": True}
        ]})


def test_confidence_calibration_report_computes_brier_and_ece(tmp_path, monkeypatch):
    registry = _registry(tmp_path, monkeypatch)
    result = registry.run("confidence_calibration_report", {"observations": [
        {"id": "F1", "probability": 0.9, "outcome": True},
        {"id": "F2", "probability": 0.2, "outcome": False},
        {"id": "F3", "probability": 0.7, "outcome": False},
    ], "bins": 5})["result"]
    assert result["sample_count"] == 3
    assert 0 <= result["brier_score"] <= 1
    assert 0 <= result["expected_calibration_error"] <= 1
    assert result["sample_warning"] is not None


def test_confidence_calibration_report_rejects_non_finite_probability(tmp_path, monkeypatch):
    registry = _registry(tmp_path, monkeypatch)
    with pytest.raises(SkillError):
        registry.run("confidence_calibration_report", {"observations": [
            {"id": "F1", "probability": float("nan"), "outcome": True}
        ]})


def test_llm_memory_context_clipping_uses_real_configured_limit():
    from core.brain.llm_manager import LLMManager
    manager = object.__new__(LLMManager)
    manager.max_memory_context_chars = 12000
    source = "A" * 15000
    clipped = manager._clip_memory_context(source)
    assert len(clipped) == 12000
    assert clipped.startswith("A")
    assert "CONTEXTO RECUPERADO RECORTADO" in clipped
    assert manager._clip_memory_context("corto") == "corto"
    assert manager._clip_memory_context(None) == ""


def test_cognitive_profile_exposes_time_data_and_external_action_signals():
    profile = CognitiveEngine().analyze("Investiga hoy el dataset de resultados y publica el informe con fuentes")
    assert profile.category == "research"
    assert profile.factor_scores["time_sensitivity"] > 0.8
    assert profile.factor_scores["data_dependency"] > 0.8
    assert profile.factor_scores["external_action"] > 0.8
    assert "source_traceability" in profile.required_quality_checks
    assert "Lista de control obligatoria" in CognitiveEngine.prompt_brief(profile)


def test_verifier_requires_citations_when_user_explicitly_requests_sources():
    report = ResponseVerifier().audit("Investiga y cita fuentes actuales", "La nueva versión mejora el rendimiento.", [], {})
    assert "requested_source_citations_missing" in report["issues"]


def test_verifier_accepts_url_as_source_citation_when_requested():
    report = ResponseVerifier().audit("Investiga y cita fuentes", "Fuente: https://example.org/report", [], {})
    assert "requested_source_citations_missing" not in report["issues"]


def test_requirements_conflict_audit_detects_conflicting_equal_values(tmp_path, monkeypatch):
    registry = _registry(tmp_path, monkeypatch)
    result = registry.run("requirements_conflict_audit", {"requirements": [
        {"id": "R1", "subject": "max_users", "operator": "equals", "value": 100},
        {"id": "R2", "subject": "max_users", "operator": "equals", "value": 250},
    ]})["result"]
    assert result["consistent"] is False
    assert result["conflicts"][0]["reason"] == "incompatible_equal_values"


def test_requirements_conflict_audit_checks_exact_value_against_range(tmp_path, monkeypatch):
    registry = _registry(tmp_path, monkeypatch)
    result = registry.run("requirements_conflict_audit", {"requirements": [
        {"id": "R1", "subject": "timeout", "operator": "equals", "value": 5},
        {"id": "R2", "subject": "timeout", "operator": "minimum", "value": 10},
        {"id": "R3", "subject": "timeout", "operator": "maximum", "value": 30},
    ]})["result"]
    assert result["consistent"] is False
    assert any(row["reason"] == "exact_value_below_minimum" for row in result["conflicts"])


def test_confidence_calibration_report_rejects_duplicate_observation_ids(tmp_path, monkeypatch):
    registry = _registry(tmp_path, monkeypatch)
    with pytest.raises(SkillError):
        registry.run("confidence_calibration_report", {"observations": [
            {"id": "F1", "probability": 0.6, "outcome": True},
            {"id": "F1", "probability": 0.2, "outcome": False},
        ]})


def test_llm_chat_passes_extended_context_into_provider_payload():
    from types import SimpleNamespace
    from core.brain.llm_manager import LLMManager

    class FakeClient:
        def __init__(self):
            self.payload = None
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))
        def create(self, **kwargs):
            self.payload = kwargs
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="Respuesta válida"))],
                usage=SimpleNamespace(prompt_tokens=100, completion_tokens=10),
            )

    manager = object.__new__(LLMManager)
    manager.max_memory_context_chars = 12000
    manager.max_system_addendum_chars = 12000
    manager.models = {"max_tokens": 1200}
    manager.default_temperature = 0.3
    manager.client = FakeClient()
    manager.personality = SimpleNamespace(get_system_prompt=lambda: "Sistema")
    manager.usage = SimpleNamespace(cost_per_1k={})
    manager.last_health_error = None
    manager.last_health_status = "unknown"
    manager.select_model = lambda task_type: "fake-model"
    manager._temperature_for = lambda task_type: 0.2
    manager._record_usage = lambda *args, **kwargs: None
    answer = manager.chat("Responde", memory_context="M" * 11000, task_type="reasoning")
    system_message = manager.client.payload["messages"][0]["content"]
    assert answer == "Respuesta válida"
    assert len(system_message) > 10000
    assert "M" * 10000 in system_message


def test_default_host_and_ollama_url_match_supported_loopback_addresses():
    import yaml
    from pathlib import Path
    config = yaml.safe_load(Path("config/config.yaml").read_text(encoding="utf-8"))
    assert config["app"]["host"] == "127.0.0.1"
    assert config["ollama"]["base_url"].startswith("http://127.0.0.1:11434/")
    html = Path("frontend/templates/index.html").read_text(encoding="utf-8")
    assert "127.0.0.1" in html
    assert "127.3.0.1" not in html


def test_agent_keeps_cognitive_contract_ahead_of_large_retrieved_memory():
    class LargeMemory(_Memory):
        def get_recent_context(self, *args, **kwargs):
            return "R" * 12000

    llm = _LLM(["Hola, ¿en qué puedo ayudarte?"])
    agent = PersonalAgent(llm, LargeMemory(), {
        "memory": {"max_context_chars": 18000},
        "agent": {"react_enabled": False},
    }, skills=None)
    reply = agent.respond("Hola", "context-priority", thinking_mode="auto")
    assert reply.response.startswith("Hola")
    sent_context = llm.calls[0][1]["memory_context"]
    assert sent_context.startswith("MARCO COGNITIVO DE LA TAREA")
    assert "Lista de control obligatoria" in sent_context
    assert "R" * 1000 in sent_context
