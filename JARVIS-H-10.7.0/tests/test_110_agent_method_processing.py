"""Agent folder-method + effort/preference processing layer (additive).

Covers the two video methods without touching the base pipeline:
- folder agent (contexto/habilidades/memoria/proyectos + AGENTS.md manual,
  criteria mining and skill consolidation), and
- prompt crafting: effort tier per task, golden rules (ask, don't invent),
  plus the advisory grounding audit for sources/certainty.
"""
import re
from pathlib import Path

import pytest

from core.brain import agent_method as am
from core.brain.agent import PersonalAgent
from core.brain.grounding import grounding_audit
from core.brain.prompt_craft import assess_effort, craft_prompt_profile

ROOT = Path(__file__).resolve().parents[1]


# ------------------------------------------------------------- prompt craft

def test_effort_fast_for_greeting_and_deep_for_complex_analysis():
    assert assess_effort("hola")["tier"] == "fast"
    complex_data = {"complexity": 0.85, "verification_need": 0.9,
                    "evidence_need": 0.8, "risk_level": "medio"}
    deep = assess_effort(
        "Analiza en profundidad la arquitectura, compara alternativas y verifica cada riesgo",
        complex_data)
    assert deep["tier"] == "deep"
    assert deep["reasons"]


def test_user_thinking_mode_always_wins_over_score():
    complex_data = {"complexity": 0.95, "verification_need": 0.95, "evidence_need": 0.9}
    assert assess_effort("analiza y compara todo con detalle", complex_data,
                         thinking_mode="fast")["tier"] == "fast"
    assert assess_effort("hola", {}, thinking_mode="deep")["tier"] == "deep"


def test_brief_carries_golden_rules_and_domain_directives():
    research = craft_prompt_profile(
        "Investiga con fuentes recientes la energía solar", {"category": "research"},
        best_of_id="investigacion")
    assert research["domain"] == "research"
    assert "en vez de inventar" in research["brief"]
    assert "REGLAS DE ORO DEL AGENTE" in research["brief"]
    assert "cita la fuente" in research["brief"]
    deliverable = craft_prompt_profile("Hazme un Excel con el presupuesto", {})
    assert "entregable listo para usar" in deliverable["brief"]


# ---------------------------------------------------------------- grounding

def test_grounding_flags_unsourced_numbers_in_research_answers():
    audit = grounding_audit(
        "dame cifras con fuentes",
        "La inflación fue del 3,2% en 2024 y del 2,8% en 2025, sin duda alguna.",
        domain="investigacion")
    assert audit["verdict"] == "review"
    assert "afirmaciones_con_datos_sin_fuentes" in audit["issues"]
    assert audit["certainty_flags"]
    assert audit["fact_checking"] is False


def test_grounding_ok_with_sources_or_qualified_answer():
    cited = grounding_audit(
        "dame cifras", "Según el informe https://example.org/datos, fue del 3,2% en 2024.",
        domain="investigacion")
    assert cited["verdict"] == "ok" and cited["citation_count"] >= 1
    qualified = grounding_audit(
        "dame cifras", "No pude verificar la cifra del 3,2% de 2024 con una fuente fiable.",
        domain="investigacion")
    assert qualified["verdict"] == "ok" and qualified["qualified"] is True
    chat = grounding_audit("hola", "¡Hola! ¿En qué te ayudo hoy?", domain="general")
    assert chat["verdict"] == "ok"


# ------------------------------------------------------------ agent method

def test_ensure_workspace_creates_method_folders_and_manual(tmp_path):
    summary = am.ensure_workspace("mi-negocio", tmp_path)
    assert summary["manual_created"] is True
    assert all(summary["folders"].values())
    manual = am.read_manual("mi-negocio", tmp_path)
    assert "AGENTS.md" in manual
    assert "pregunta en vez de inventar" in manual
    assert "contexto/" in manual and "habilidades/" in manual


def test_ensure_workspace_never_overwrites_user_manual(tmp_path):
    am.ensure_workspace("general", tmp_path)
    am.save_manual("general", "MI MANUAL PERSONALIZADO", tmp_path)
    again = am.ensure_workspace("general", tmp_path)
    assert again["manual_created"] is False
    assert am.read_manual("general", tmp_path) == "MI MANUAL PERSONALIZADO"
    with pytest.raises(ValueError):
        am.save_manual("general", "x" * 20001, tmp_path)


def test_criteria_mining_and_dedupe(tmp_path):
    found = am.extract_criteria(
        "Quedó mal el presupuesto. Siempre separa el presupuesto por oficios. "
        "Ayer comimos bien y luego paseamos. No incluyas la puerta de la cocina. "
        "Recuerda que material e instalación van en una sola línea.")
    assert found == [
        "Siempre separa el presupuesto por oficios",
        "No incluyas la puerta de la cocina",
        "Recuerda que material e instalación van en una sola línea",
    ]
    first = am.append_criteria("_global", found, tmp_path)
    second = am.append_criteria("_global", found, tmp_path)
    assert first["added"] == 3 and second["added"] == 0
    assert "Siempre separa el presupuesto por oficios" in am.load_criteria(base=tmp_path)


def test_skill_consolidation_writes_ordered_recipe_and_revisions(tmp_path):
    skill = am.consolidate_skill(
        "_global", "Crear presupuestos", objective="Generar presupuestos por oficios",
        criteria=["Siempre separa por oficios", "Material e instalación en una sola línea"],
        base=tmp_path)
    assert skill["created"] is True and skill["criteria_applied"] == 2
    text = Path(skill["path"]).read_text(encoding="utf-8")
    assert "## Criterios obligatorios" in text
    assert "1. Siempre separa por oficios" in text
    assert "## Procedimiento" in text
    revised = am.consolidate_skill(
        "_global", "Crear presupuestos",
        criteria=["Siempre separa por oficios", "Nunca mezcles demolición con albañilería"],
        base=tmp_path)
    assert revised["created"] is False and revised["revised"] is True
    assert "Revisión" in Path(skill["path"]).read_text(encoding="utf-8")


def test_project_context_discovered_by_name(tmp_path):
    am.ensure_workspace("atico-ferre", tmp_path)
    (tmp_path / "atico-ferre" / "contexto" / "notas.md").write_text(
        "Medidas del ático: 90 m², cocina abierta.", encoding="utf-8")
    slug, context = am.load_project_context("Prepara la propuesta del Ático Ferré", tmp_path)
    assert slug == "atico-ferre"
    assert "cocina abierta" in context


def test_learn_correction_end_to_end(tmp_path):
    result = am.learn_correction(
        "_global", "Siempre separa por oficios. La reunión fue larga y tediosa.",
        skill_name="Crear presupuestos", base=tmp_path)
    assert result["criteria_extracted"] == 1
    assert result["criteria_added"] == 1
    assert result["skill"] and result["skill"]["created"] is True


# --------------------------------------------------------------- integration

class _FakeMemory:
    def get_recent_context(self, session_id, limit, profile_id=None):
        return ""

    def relevant_memory_context(self, message, limit, profile_id=None):
        return ""

    def list_preferences(self):
        return []

    def get_facts(self, query, limit):
        return []

    def add_message(self, session, role, content):
        pass

    def log_experience(self, *args):
        pass


class _FakeLLM:
    def __init__(self):
        self.chat_calls = []

    def select_model(self, task_type):
        return "fake-model"

    def chat(self, message, **kwargs):
        self.chat_calls.append(kwargs)
        return "Respuesta de prueba"


def test_agent_stream_exposes_prompt_craft_and_grounding(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_AGENT_WORKSPACES_DIR", str(tmp_path))
    am.ensure_workspace("_global", tmp_path)
    am.append_criteria("_global", ["Siempre separa por oficios"], tmp_path)
    llm = _FakeLLM()
    agent = PersonalAgent(llm, _FakeMemory(), {"memory": {}})
    events = list(agent.respond_stream(
        "Investiga la actualidad y busca fuentes recientes sobre robots", "craft-session"))
    cognition = next(e["data"] for e in events if e["event"] == "cognition")
    assert cognition["prompt_craft"]["domain"] == "research"
    assert cognition["prompt_craft"]["tier"] in {"fast", "balanced", "deep"}
    addendums = " ".join(str(c.get("system_addendum", "")) for c in llm.chat_calls)
    assert "ESFUERZO ASIGNADO" in addendums
    assert "REGLAS DE ORO DEL AGENTE" in addendums
    end = next(e["data"] for e in events if e["event"] == "end")
    assert end["grounding_audit"]["verdict"] == "ok"
    assert end["grounding_audit"]["audit_type"] == "deterministic_grounding_audit"

    context, _blocks = agent._memory_context("hola", "craft-session", "default", "conversation")
    assert "MANUAL DEL AGENTE" in context
    assert "Siempre separa por oficios" in context


# ---------------------------------------------------------------------- API

def test_agent_workspace_api_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_AGENT_WORKSPACES_DIR", str(tmp_path))
    from fastapi.testclient import TestClient
    from backend.main import app
    with TestClient(app, base_url="http://127.0.0.1") as client:
        listing = client.get("/api/agent-workspaces")
        assert listing.status_code == 200, listing.text
        assert any(ws["slug"] == "_global" for ws in listing.json()["workspaces"])

        denied = client.post("/api/agent-workspaces/ensure", json={"slug": "taller"})
        assert denied.status_code == 403
        page = client.get("/")
        token = re.search(r'<meta name="jarvis-token" content="([^"]+)"', page.text).group(1)
        headers = {"X-Jarvis-Token": token}

        created = client.post("/api/agent-workspaces/ensure", json={"slug": "taller"}, headers=headers)
        assert created.status_code == 201, created.text
        assert created.json()["workspace"]["slug"] == "taller"

        manual = client.get("/api/agent-workspaces/_global/manual")
        assert manual.status_code == 200 and manual.json()["exists"] is True

        learned = client.post(
            "/api/agent-workspaces/_global/learn",
            json={"correction": "Siempre separa por oficios. Nunca mezcles capítulos.",
                  "skill_name": "Presupuestos"},
            headers=headers)
        assert learned.status_code == 200, learned.text
        assert learned.json()["learning"]["criteria_added"] >= 1

        skill = client.post(
            "/api/agent-workspaces/_global/skills",
            json={"name": "Informes", "criteria": ["Siempre con fuentes citadas"]},
            headers=headers)
        assert skill.status_code == 201, skill.text
        assert skill.json()["skill"]["slug"] == "informes"


def test_frontend_agent_manual_panel_wiring():
    html = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")
    js = (ROOT / "frontend/static/app.js").read_text(encoding="utf-8")
    for element in ("agent-manual-text", "btn-save-agent-manual", "btn-agent-learn",
                    "agent-learn-text", "agent-method-status"):
        assert f'id="{element}"' in html
    assert "/api/agent-workspaces/_global/manual" in js
    assert "/api/agent-workspaces/_global/learn" in js
    assert "grounding_audit" in js
