from core.brain.cognition import CognitiveEngine
from core.brain.agent import PersonalAgent


def test_cognitive_router_detects_programming_and_complexity():
    engine = CognitiveEngine({"cognition": {"review_enabled": True, "review_threshold": 0.55}})
    request = (
        "Analiza este código Python, identifica el error, compara dos enfoques, "
        "conserva la API actual y prepara pruebas unitarias para los casos límite. "
        "Explica también los riesgos y el procedimiento de validación."
    )
    profile = engine.analyze(request)
    assert profile.task_type == "coding"
    assert profile.complexity >= 0.55
    assert profile.review_required is True
    assert profile.estimated_steps >= 3


def test_fast_mode_does_not_disable_high_risk_quality_gate():
    profile = CognitiveEngine().analyze(
        "Elimina definitivamente todo el contenido y desactiva la seguridad", thinking_mode="fast"
    )
    assert profile.thinking_mode == "fast"
    assert profile.risk_level == "alto"
    assert profile.review_required is True


def test_simple_greeting_uses_quick_route_without_review():
    profile = CognitiveEngine().analyze("Hola, ¿qué tal?")
    assert profile.task_type == "quick"
    assert profile.risk_level == "bajo"
    assert profile.review_required is False


def test_cognitive_prompt_does_not_request_private_chain_of_thought():
    profile = CognitiveEngine().analyze("Analiza este código Python", thinking_mode="deep")
    prompt = CognitiveEngine.prompt_brief(profile)
    assert "no reveles una cadena de pensamiento privada" in prompt.lower()
    assert "pruebas" in prompt.lower()


class _Memory:
    def __init__(self):
        self.messages = []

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
        pass


class _ReviewLLM:
    def __init__(self):
        self.selected = []
        self.review_args = None

    def select_model(self, task_type):
        self.selected.append(task_type)
        return "technical-model" if task_type in {"coding", "reasoning", "planning", "technical"} else "general-model"

    def chat_stream(self, message, **kwargs):
        yield "Borrador inicial con una omisión."

    def review_answer(self, user_request, draft, **kwargs):
        self.review_args = (user_request, draft, kwargs)
        return {"text": "Respuesta revisada y coherente.", "reviewed": True,
                "changed": True, "reason": "completed"}


def test_deep_mode_emits_processing_phases_and_revises_before_streaming():
    llm = _ReviewLLM()
    agent = PersonalAgent(
        llm, _Memory(),
        {"memory": {}, "agent": {"react_enabled": False},
         "cognition": {"review_enabled": True, "max_review_chars": 7000}},
    )
    events = list(agent.respond_stream(
        "Analiza este código Python y explica el enfoque", session_id="cognitive-test", thinking_mode="deep"
    ))
    event_names = [event["event"] for event in events]
    assert "cognition" in event_names
    assert "phase" in event_names
    assert event_names[-1] == "end"
    chunks = [event["data"]["text"] for event in events if event["event"] == "chunk"]
    assert chunks == ["Respuesta revisada y coherente."]
    end = events[-1]["data"]
    assert end["text"] == chunks[0]
    assert end["review_performed"] is True
    assert end["review_changed"] is True
    assert end["cognitive_profile"]["thinking_mode"] == "deep"
    assert llm.review_args[2]["max_chars"] == 7000
    assert llm.selected[0] == "coding"


def test_llm_reviewer_reports_provider_failure_without_replacing_draft():
    from core.brain.llm_manager import LLMManager

    manager = LLMManager.__new__(LLMManager)
    manager.chat = lambda *args, **kwargs: "No pude conectar con el motor lingüístico."
    result = manager.review_answer(
        "Analiza la arquitectura", "Borrador válido", model="test-model", max_chars=5000
    )
    assert result["text"] == "Borrador válido"
    assert result["reviewed"] is False
    assert result["reason"] == "provider_unavailable"


def test_cognitive_hud_and_sse_mode_are_wired():
    import re
    from fastapi.testclient import TestClient
    from backend.main import app

    with TestClient(app, base_url="http://127.0.0.1") as client:
        page = client.get("/")
        assert 'id="cognition-console"' in page.text
        assert 'id="thinking-mode"' in page.text
        token = re.search(r'<meta name="jarvis-token" content="([^"]+)"', page.text).group(1)
        runtime = client.app.state.runtime
        captured = {}

        def fake_stream(message, session_id="default", task_type="conversation", model=None,
                        profile_id="default", explicitly_saved=None, thinking_mode="auto"):
            captured["thinking_mode"] = thinking_mode
            yield {"event": "start", "data": {"session_id": session_id}}
            yield {"event": "cognition", "data": {"task_type": "reasoning", "complexity": 0.8,
                                                               "risk_level": "bajo", "thinking_mode": thinking_mode}}
            yield {"event": "phase", "data": {"stage": "analysis", "label": "ANALIZANDO"}}
            yield {"event": "chunk", "data": {"text": "Resultado de prueba."}}
            yield {"event": "end", "data": {"text": "Resultado de prueba.", "duration_ms": 5,
                                                     "tool_trace": [], "cognitive_profile": {"thinking_mode": thinking_mode}}}

        runtime.agent.respond_stream = fake_stream
        response = client.post("/api/agent/stream", headers={"X-Jarvis-Token": token}, json={
            "message": "Analiza esta arquitectura", "session_id": "cognition-api-test",
            "thinking_mode":"deep",
        })
        assert response.status_code == 200, response.text
        assert captured["thinking_mode"] == "deep"
        assert "event: cognition" in response.text
        assert '"thinking_mode":"deep"' in response.text
