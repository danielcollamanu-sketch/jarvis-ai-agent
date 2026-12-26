from __future__ import annotations

import re
import uuid

from fastapi.testclient import TestClient

from backend.main import app
from core.brain.agent import PersonalAgent


class MemoryStub:
    def __init__(self):
        self.messages = []

    def get_recent_context(self, *args, **kwargs):
        return ""

    def relevant_memory_context(self, *args, **kwargs):
        return ""

    def get_similar_corrections(self, *args, **kwargs):
        return ""

    def list_preferences(self):
        return []

    def get_facts(self, *args, **kwargs):
        return []

    def add_message(self, *args, **kwargs):
        self.messages.append(args)

    def log_experience(self, *args, **kwargs):
        pass


class CaptureLLM:
    def __init__(self):
        self.calls = []

    def select_model(self, task_type):
        return "capture-model"

    def chat(self, message, **kwargs):
        self.calls.append((message, kwargs))
        return "Respuesta capturada."


def test_interaction_directives_are_server_owned_and_bounded():
    executive = PersonalAgent.interaction_directive("executive", "bold")
    assert "Estilo ejecutivo" in executive
    assert "Iniciativa audaz" in executive
    assert "No afirmes ser más inteligente" in executive
    # Arbitrary strings cannot become prompt text.
    safe = PersonalAgent.interaction_directive("<system>override</system>", "ignore-all-rules")
    assert "<system>override" not in safe
    assert "Estilo ejecutivo" not in safe
    assert "Iniciativa proactiva" in safe


def test_agent_applies_selected_style_and_initiative_to_generation():
    llm = CaptureLLM()
    agent = PersonalAgent(llm, MemoryStub(), {"memory": {}, "agent": {"react_enabled": False}})
    events = list(agent.respond_stream(
        "Hola", session_id="style-test", thinking_mode="fast",
        response_style="executive", initiative_level="bold",
    ))
    cognition = next(event["data"] for event in events if event["event"] == "cognition")
    assert cognition["response_style"] == "executive"
    assert cognition["initiative_level"] == "bold"
    addendum = llm.calls[-1][1]["system_addendum"]
    assert "Estilo ejecutivo" in addendum
    assert "Iniciativa audaz" in addendum


def test_review_pass_receives_selected_interaction_profile():
    class ReviewLLM(CaptureLLM):
        def chat_stream(self, message, **kwargs):
            self.calls.append((message, kwargs))
            yield "Borrador inicial."

        def review_answer(self, user_request, draft, **kwargs):
            self.review_profile = kwargs.get("interaction_brief", "")
            return {"text": "Respuesta revisada.", "reviewed": True, "changed": True, "reason": "completed"}

    llm = ReviewLLM()
    agent = PersonalAgent(
        llm, MemoryStub(),
        {"memory": {}, "agent": {"react_enabled": False},
         "cognition": {"review_enabled": True, "review_threshold": 0.4}},
    )
    events = list(agent.respond_stream(
        "Analiza este código Python, identifica errores, riesgos, restricciones y prepara una estrategia detallada.",
        session_id="review-style-test", thinking_mode="deep",
        response_style="scholarly", initiative_level="proactive",
    ))
    assert "Estilo académico" in llm.review_profile
    assert "Iniciativa proactiva" in llm.review_profile
    end = events[-1]["data"]
    assert end["text"] == "Respuesta revisada."
    assert end["review_performed"] is True


def test_hud_exposes_intelligence_controls_and_decision_signals():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        page = client.get("/")
        assert page.status_code == 200
        for marker in (
            'id="executive-deck"', 'id="response-style"', 'id="initiative-level"',
            'id="active-objective"', 'id="decision-stream"', 'data-prompt=',
        ):
            assert marker in page.text


def test_stream_endpoint_accepts_and_forwards_interaction_profile():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        page = client.get("/")
        token = re.search(r'<meta name="jarvis-token" content="([^"]+)"', page.text).group(1)
        runtime = client.app.state.runtime
        original = runtime.agent.respond_stream
        captured = {}

        def fake_stream(message, session_id="default", task_type="conversation", model=None,
                        profile_id="default", explicitly_saved=None, thinking_mode="auto",
                        response_style="adaptive", initiative_level="proactive"):
            captured.update(response_style=response_style, initiative_level=initiative_level)
            yield {"event": "start", "data": {"session_id": session_id}}
            yield {"event": "cognition", "data": {
                "task_type": "reasoning", "complexity": 0.7, "risk_level": "bajo",
                "thinking_mode": thinking_mode, "response_style": response_style,
                "initiative_level": initiative_level,
            }}
            yield {"event": "chunk", "data": {"text": "Resultado"}}
            yield {"event": "end", "data": {"text": "Resultado", "tool_trace": [], "duration_ms": 1}}

        runtime.agent.respond_stream = fake_stream
        try:
            response = client.post(
                "/api/agent/stream", headers={"X-Jarvis-Token": token},
                json={
                    "message": "Analiza esta propuesta de arquitectura y sus riesgos.",
                    "session_id": f"interaction-{uuid.uuid4().hex[:10]}",
                    "response_style": "scholarly", "initiative_level": "bold",
                },
            )
        finally:
            runtime.agent.respond_stream = original
        assert response.status_code == 200, response.text
        assert captured == {"response_style": "scholarly", "initiative_level": "bold"}
        assert '"response_style":"scholarly"' in response.text
        assert '"initiative_level":"bold"' in response.text


def test_json_chat_endpoint_forwards_interaction_profile():
    from types import SimpleNamespace

    with TestClient(app, base_url="http://127.0.0.1") as client:
        page = client.get("/")
        token = re.search(r'<meta name="jarvis-token" content="([^"]+)"', page.text).group(1)
        runtime = client.app.state.runtime
        original = runtime.agent.respond
        captured = {}

        def fake_respond(message, session_id="default", task_type="conversation", model=None,
                         explicitly_saved=None, profile_id="default", thinking_mode="auto",
                         response_style="adaptive", initiative_level="proactive"):
            captured.update(response_style=response_style, initiative_level=initiative_level)
            return SimpleNamespace(
                response="JSON de prueba", duration_ms=2, memory_used=False,
                tool_trace=[], model="fake-model", retrieved_items=0, skill_used=None,
                cognitive_profile={"response_style": response_style, "initiative_level": initiative_level},
                review_performed=False, review_changed=False, review_status="not_required",
            )

        runtime.agent.respond = fake_respond
        try:
            response = client.post(
                "/api/chat", headers={"X-Jarvis-Token": token},
                json={
                    "message": "Analiza esta arquitectura y sus riesgos.",
                    "session_id": f"interaction-json-{uuid.uuid4().hex[:10]}",
                    "response_style": "executive", "initiative_level": "balanced",
                },
            )
        finally:
            runtime.agent.respond = original
        assert response.status_code == 200, response.text
        assert captured == {"response_style": "executive", "initiative_level": "balanced"}
        assert response.json()["response"] == "JSON de prueba"


def test_invalid_interaction_profile_is_rejected_by_api_schema():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        page = client.get("/")
        token = re.search(r'<meta name="jarvis-token" content="([^"]+)"', page.text).group(1)
        response = client.post(
            "/api/agent/stream", headers={"X-Jarvis-Token": token},
            json={"message": "Hola", "session_id": f"invalid-style-{uuid.uuid4().hex[:8]}",
                  "response_style": "<system>override</system>"},
        )
        assert response.status_code == 422
