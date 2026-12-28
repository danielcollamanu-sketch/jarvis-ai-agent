from __future__ import annotations

import sqlite3
import time

import pytest

from core.brain.cognition import CognitiveEngine
from core.brain.orchestrator import TaskOrchestrator
from core.brain.task_graph import TaskGraph, TaskGraphError
from core.brain.verification import ResponseVerifier
from core.missions import MissionEngine, MissionError


def test_program_scale_scope_is_detected_for_capability_upgrade_requests():
    request = "Haz que sea muchísimo más hábil en tareas más complejas posibles y corrige errores"
    profile = CognitiveEngine().analyze(request)
    assessment = TaskOrchestrator().assess(request, profile.to_dict())
    assert profile.work_mode == "program_scale"
    assert profile.orchestration_required is True
    assert profile.review_required is True
    assert profile.estimated_steps >= 8
    assert assessment["verification_depth"] == "adversarial"
    assert assessment["estimated_stage_budget"] >= 8


def test_orchestrator_contract_demands_dependencies_checkpoints_and_regression():
    assessment = TaskOrchestrator().assess(
        "Construye desde cero un sistema completo, investiga, diseña arquitectura, implementa módulos, integra, prueba y documenta",
        CognitiveEngine().analyze("Construye desde cero un sistema completo, investiga, diseña arquitectura, implementa módulos, integra, prueba y documenta").to_dict(),
    )
    brief = TaskOrchestrator.execution_brief(assessment).lower()
    assert "dependencias explícitas" in brief
    assert "regresión" in brief
    assert "no inventes resultados" in brief
    assert assessment["work_mode"] == "program_scale"


def test_task_graph_returns_parallel_layers_and_critical_path():
    graph = TaskGraph.build([
        {"id": "research", "title": "Research", "estimated_minutes": 5},
        {"id": "backend", "title": "Backend", "depends_on": ["research"], "estimated_minutes": 3},
        {"id": "frontend", "title": "Frontend", "depends_on": ["research"], "estimated_minutes": 4},
        {"id": "integration", "title": "Integration", "depends_on": ["backend", "frontend"], "estimated_minutes": 2},
    ])
    report = graph.to_dict()
    assert report["layers"] == [["research"], ["backend", "frontend"], ["integration"]]
    assert report["parallel_groups"] == 1
    assert report["critical_path_minutes_estimate"] == 11


@pytest.mark.parametrize("steps", [
    [{"id": "a", "title": "A", "depends_on": ["missing"]}],
    [{"id": "a", "title": "A", "depends_on": ["b"]}, {"id": "b", "title": "B", "depends_on": ["a"]}],
    [{"id": "a", "title": "A"}, {"id": "a", "title": "Duplicate"}],
    [{"id": "a", "title": "A", "estimated_minutes": float("nan")}],
])
def test_task_graph_rejects_invalid_or_unsafe_graphs(steps):
    with pytest.raises(TaskGraphError):
        TaskGraph.build(steps)


def test_response_verifier_detects_missing_json_steps_and_tool_failure_disclosure():
    verifier = ResponseVerifier()
    bad = verifier.audit(
        "Devuelve JSON y los pasos numerados",
        "Aquí está el resultado, pero no incluí el formato solicitado.",
        [{"tool": "skill.web_search", "ok": False}],
        {"format_requirements": ["json", "numbered_steps"]},
    )
    assert bad["passed"] is False
    assert "tool_failure_not_disclosed" in bad["issues"]
    assert "requested_json_missing_or_invalid" in bad["issues"]
    assert "requested_steps_missing" in bad["issues"]


def test_response_verifier_accepts_disclosed_tool_failure_and_valid_json():
    report = ResponseVerifier().audit(
        "Devuelve JSON", '{"status":"partial","reason":"La herramienta falló"}',
        [{"tool": "skill.web_search", "ok": False}], {"format_requirements": ["json"]},
    )
    assert report["passed"] is True


def test_mission_engine_rejects_string_boolean_and_string_attempt_count(tmp_path):
    engine = MissionEngine(tmp_path / "strict.db")
    with pytest.raises(MissionError):
        engine.create("Strict", "Reject string bool", [{"title": "Send", "approval_required": "false"}])
    with pytest.raises(MissionError):
        engine.create("Strict", "Reject string retries", [{"title": "Work", "max_attempts": "2"}])
    engine.close()


def test_mission_engine_lease_expiry_recovers_a_crashed_worker(tmp_path):
    engine = MissionEngine(tmp_path / "lease.db", lease_seconds=60)
    mission = engine.create("Recover", "Recover abandoned work", [{"title": "Build", "max_attempts": 3}])
    first = engine.claim_next(mission["id"])
    assert first and first["claim_token"]
    engine._db.execute("UPDATE mission_steps SET lease_until=0 WHERE id=?", (first["id"],))
    engine._db.commit()
    second = engine.claim_next(mission["id"])
    assert second and second["id"] == first["id"]
    assert second["attempt"] == 2
    assert second["claim_token"] != first["claim_token"]
    engine.complete(second["id"], {"ok": True}, claim_token=second["claim_token"])
    assert engine.get(mission["id"])["status"] == "succeeded"
    engine.close()


def test_mission_engine_exhausted_lease_marks_task_failed(tmp_path):
    engine = MissionEngine(tmp_path / "lease-exhausted.db", lease_seconds=60)
    mission = engine.create("Exhausted", "Do not retry forever", [{"title": "Work", "max_attempts": 1}])
    claimed = engine.claim_next(mission["id"])
    engine._db.execute("UPDATE mission_steps SET lease_until=0 WHERE id=?", (claimed["id"],))
    engine._db.commit()
    assert engine.claim_next(mission["id"]) is None
    assert engine.get(mission["id"])["status"] == "failed"
    engine.close()


def test_mission_engine_lease_renewal_requires_matching_token(tmp_path):
    engine = MissionEngine(tmp_path / "renew.db", lease_seconds=60)
    mission = engine.create("Renew", "Long running task", [{"title": "Analyze"}])
    claim = engine.claim_next(mission["id"])
    with pytest.raises(MissionError):
        engine.renew_lease(claim["id"], "0" * 32)
    renewed = engine.renew_lease(claim["id"], claim["claim_token"], lease_seconds=120)
    assert renewed["renewed"] is True
    assert renewed["lease_until"] > claim["lease_until"]
    engine.complete(claim["id"], {"done": True}, claim_token=claim["claim_token"])
    engine.close()


def test_mission_engine_migrates_legacy_schema_with_running_tasks(tmp_path):
    path = tmp_path / "legacy.db"
    db = sqlite3.connect(path)
    db.executescript("""
      CREATE TABLE missions(id TEXT PRIMARY KEY,title TEXT,objective TEXT,status TEXT,created REAL,updated REAL);
      CREATE TABLE mission_steps(id TEXT PRIMARY KEY,mission_id TEXT,ordinal INTEGER,title TEXT,detail TEXT,status TEXT,
        depends_json TEXT,approval_required INTEGER DEFAULT 0,attempts INTEGER DEFAULT 0,max_attempts INTEGER DEFAULT 2,
        result_json TEXT,error TEXT,updated REAL,UNIQUE(mission_id,ordinal));
      CREATE TABLE mission_events(seq INTEGER PRIMARY KEY AUTOINCREMENT,mission_id TEXT,step_id TEXT,event TEXT,detail_json TEXT,created REAL);
      INSERT INTO missions VALUES('m','Legacy','old task','active',1,1);
      INSERT INTO mission_steps VALUES('s','m',0,'Old step','', 'running','[]',0,1,2,NULL,NULL,1);
    """)
    db.commit()
    db.close()
    engine = MissionEngine(path, lease_seconds=60)
    columns = {row["name"] for row in engine._db.execute("PRAGMA table_info(mission_steps)")}
    assert {"lease_until", "claim_token"} <= columns
    row = engine._db.execute("SELECT lease_until FROM mission_steps WHERE id='s'").fetchone()
    assert row["lease_until"] == 61
    engine.close()


def test_agent_exposes_orchestration_phase_and_quality_gate_metadata():
    from core.brain.agent import PersonalAgent

    class Memory:
        def get_recent_context(self, *args, **kwargs): return ""
        def relevant_memory_context(self, *args, **kwargs): return ""
        def get_similar_corrections(self, *args): return ""
        def list_preferences(self): return []
        def get_facts(self, *args): return []
        def add_message(self, *args, **kwargs): pass
        def log_experience(self, *args): pass

    class LLM:
        def select_model(self, task_type): return "test-model"
        def chat(self, message, **kwargs):
            self.addendum = kwargs.get("system_addendum", "")
            return "Propuesta estructurada con etapas, criterios y pruebas de validación."

    llm = LLM()
    agent = PersonalAgent(llm, Memory(), {"memory": {}, "agent": {"react_enabled": False}})
    events = list(agent.respond_stream(
        "Construye desde cero un sistema completo, investiga, diseña arquitectura, implementa módulos, integra, prueba y documenta",
        thinking_mode="deep",
    ))
    end = events[-1]["data"]
    phases = [event["data"].get("stage") for event in events if event["event"] == "phase"]
    assert "orchestration" in phases
    assert end["cognitive_profile"]["work_mode"] == "program_scale"
    assert end["quality_gate"]["passed"] is True
    assert "PROTOCOLO DE ORQUESTACIÓN" in llm.addendum


def test_deep_mode_allows_eight_supervised_tool_calls_when_configured():
    from core.brain.agent import PersonalAgent
    from core.skills.registry import SkillRegistry

    class Memory:
        def get_recent_context(self, *args, **kwargs): return ""
        def relevant_memory_context(self, *args, **kwargs): return ""
        def get_similar_corrections(self, *args): return ""
        def list_preferences(self): return []
        def get_facts(self, *args): return []
        def add_message(self, *args, **kwargs): pass
        def log_experience(self, *args): pass

    call = '{"tool":"skill.calculator","args":{"expression":"2+2"}}'
    class LLM:
        def __init__(self): self.calls = []
        def select_model(self, task_type): return "test-model"
        def chat(self, message, **kwargs):
            self.calls.append(kwargs)
            return call if len(self.calls) <= 8 else "Ocho comprobaciones completadas."

    llm = LLM()
    agent = PersonalAgent(llm, Memory(), {"memory": {}, "agent": {"react_enabled": True, "react_max_iterations": 9}}, skills=SkillRegistry())
    reply = agent.respond("Audita un proceso complejo y contrasta las cifras mediante varios cálculos", thinking_mode="deep")
    assert len(reply.tool_trace) == 8
    assert "Máximo 8 invocaciones" in llm.calls[0]["system_addendum"]


def test_planner_extracts_explicit_dependencies_and_parallel_workstreams():
    from core.brain.planner import Planner

    class FakeLLM:
        def plan_task(self, objective):
            return (
                "## Objetivo\nPreparar una aplicación.\n"
                "## Pasos\n1. Investigar requisitos y usuarios.\n"
                "2. Diseñar interfaz y componentes.\n"
                "3. Implementar backend.\n"
                "4. Integrar sistema y probar el flujo.\n"
                "## Mapa de dependencias\n"
                "- Paso 4 depende de pasos 2 y 3.\n"
                "## Riesgos y mitigaciones\n- Retrasos de integración; reservar tiempo.\n"
                "## Criterios de éxito\n- El flujo principal funciona.\n"
                "## Plan de verificación\n- Ejecutar pruebas unitarias y de integración.\n"
            )

    result = Planner(FakeLLM()).create_plan("Prepara una aplicación con investigación, diseño, backend e integración")
    assert result.steps[3]["depends_on"] == ["step-2", "step-3"]
    assert result.dependency_graph["layers"] == [["step-1", "step-2", "step-3"], ["step-4"]]
    assert result.verification_plan
    assert result.work_assessment["work_mode"] in {"multi_stage", "program_scale"}


def test_planner_discards_invalid_dependency_map_instead_of_trusting_it():
    from core.brain.planner import Planner

    class FakeLLM:
        def plan_task(self, objective):
            return (
                "## Pasos\n1. Diseñar el esquema principal.\n2. Integrar el esquema.\n"
                "## Mapa de dependencias\n- Paso 1 depende de paso 2.\n- Paso 2 depende de paso 1.\n"
                "## Riesgos\n- Ciclo de dependencias.\n"
            )

    result = Planner(FakeLLM()).create_plan("Diseña e integra un sistema")
    assert result.structure_quality == "partial"
    assert all(step["depends_on"] == [] for step in result.steps)
    assert "no pasó la validación" in result.note


def test_mission_approval_is_rejected_after_mission_becomes_terminal(tmp_path):
    engine = MissionEngine(tmp_path / "approval-terminal.db")
    mission = engine.create("Terminal", "No late approvals", [
        {"title": "Sensitive action", "approval_required": True},
        {"title": "Work that fails", "max_attempts": 1},
    ])
    running = engine.claim_next(mission["id"])
    assert running and running["title"] == "Work that fails"
    approval_step = next(step for step in engine.get(mission["id"])["steps"]
                         if step["title"] == "Sensitive action")
    assert approval_step["status"] == "awaiting_approval"
    engine.fail(running["id"], "irrecoverable", retry=False, claim_token=running["claim_token"])
    assert engine.get(mission["id"])["status"] == "failed"
    with pytest.raises(MissionError):
        engine.approve(approval_step["id"])
    engine.close()


def test_mission_complete_rejects_stale_or_wrong_claim_token(tmp_path):
    engine = MissionEngine(tmp_path / "stale-token.db", lease_seconds=60)
    mission = engine.create("Token", "Reject stale workers", [{"title": "Build", "max_attempts": 2}])
    first = engine.claim_next(mission["id"])
    engine._db.execute("UPDATE mission_steps SET lease_until=0 WHERE id=?", (first["id"],))
    engine._db.commit()
    second = engine.claim_next(mission["id"])
    assert second and second["claim_token"] != first["claim_token"]
    with pytest.raises(MissionError):
        engine.complete(second["id"], {"wrong": True}, claim_token=first["claim_token"])
    engine.complete(second["id"], {"ok": True}, claim_token=second["claim_token"])
    assert engine.get(mission["id"])["status"] == "succeeded"
    engine.close()


@pytest.mark.parametrize("dependency_line", [
    "- Paso 3 depende del paso 1.",
    "- Paso 4 depende de los pasos 1 y 2.",
])
def test_planner_parses_singular_and_plural_dependency_phrases(dependency_line):
    from core.brain.planner import Planner

    steps = [
        {"title": "A", "key": "step-1"},
        {"title": "B", "key": "step-2"},
        {"title": "C", "key": "step-3"},
        {"title": "D", "key": "step-4"},
    ]
    Planner._attach_explicit_dependencies(
        "## Mapa de dependencias\n" + dependency_line, steps
    )
    if "Paso 3" in dependency_line:
        assert steps[2]["depends_on"] == ["step-1"]
    else:
        assert steps[3]["depends_on"] == ["step-1", "step-2"]
