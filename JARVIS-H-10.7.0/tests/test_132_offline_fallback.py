"""v26: degradación elegante sin modelo.

Sin Ollama (vista previa, PC apagado, URL errónea) JARVIS-H ya no
devuelve el error técnico crudo: responde en local lo básico (saludos,
hora, aritmética, identidad, capacidades) y, para el resto, muestra la
guía de reconexión conservando el prefijo histórico que la
planificación/revisión usan para detectar el proveedor caído.
"""
import re
from types import SimpleNamespace

from core.brain.llm_manager import LLMManager
from core.brain.offline_fallback import offline_response, unavailable_message


class APIConnectionError(Exception):
    """Nombre a propósito: _retryable_provider_error lo trata como transitorio."""


def _failing_client(counter):
    def create(**_kwargs):
        counter.append(1)
        raise APIConnectionError("refused")
    return SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


def _manager_with_dead_provider():
    manager = LLMManager()
    counter: list[int] = []
    manager.client = _failing_client(counter)
    manager.last_health_status = "unknown"
    manager.last_health_error = None
    return manager, counter


# ------------------------------------------------------------------ local intents

def test_offline_greetings_including_screenshot_case():
    for question in ("hola", "¡Hola, JARVIS! ¿Cómo estás?", "buenos días", "hola jarvis"):
        reply = offline_response(question)
        assert reply is not None, question
        assert "JARVIS-H" in reply
        assert "modo local" in reply
    assert offline_response("hola, escríbeme un ensayo de quinientas palabras sobre Roma") is None


def test_offline_arithmetic_bounded_and_safe():
    assert offline_response("¿cuánto es 6 × 7?") == "6×7 = 42."
    assert offline_response("calcula sqrt(144) + 2") == "sqrt(144)+2 = 14."
    assert offline_response("cuanto es 3,5 * 2") == "3.5×2 = 7."
    assert "entre cero" in offline_response("10 / 0")  # v46: explica en vez de callar
    assert offline_response("__import__('os').system('echo x')") is None
    assert offline_response("eval(1+1)") is None


def test_offline_time_identity_capabilities_and_status():
    hour = offline_response("¿qué hora es?")
    assert hour is not None and re.search(r"Son las \d{2}:\d{2}", hour)
    identity = offline_response("¿quién eres?")
    assert identity is not None and "JARVIS-H" in identity and "No soy una persona" in identity
    caps = offline_response("¿qué puedes hacer?")
    assert caps is not None and "272" in caps and "herramientas locales" in caps.lower()
    tools = offline_response("¿cuántas herramientas tienes?")
    assert tools is not None and "272" in tools and "270 seguras" in tools  # v41: conteo real v39
    status = offline_response("¿por qué no respondes? Ollama parece caído")
    assert status is not None and "ollama pull" in status
    assert offline_response("gracias") is not None


def test_offline_unknown_returns_none_and_guidance_is_friendly():
    assert offline_response("Resume el capítulo 4 de un libro que no te doy") is None
    guide = unavailable_message("llama3:8b")
    # Prefijo histórico intacto (lo detectan planner/repair/review/backend)…
    assert guide.startswith("No pude conectar con el motor lingüístico")
    # …pero sin jerga de excepción y con pasos accionables.
    assert "APIConnectionError" not in guide
    assert "Detalle técnico" not in guide
    assert "ollama pull llama3:8b" in guide
    assert "--doctor --llm" in guide


# -------------------------------------------------------------- manager integration

def test_manager_dead_provider_greets_instead_of_erroring():
    manager, counter = _manager_with_dead_provider()
    reply = manager.chat("hola")
    assert reply.startswith("¡")
    assert "Soy JARVIS-H" in reply
    assert "APIConnectionError" not in reply
    assert manager.last_health_status == "offline"

    calls_after_first = len(counter)
    fast = manager.chat("¿cuánto es 6 × 7?")
    assert fast == "6×7 = 42."
    assert len(counter) == calls_after_first  # ruta rápida local, sin tocar la red


def test_manager_dead_provider_complex_request_gets_connection_guide():
    manager, _counter = _manager_with_dead_provider()
    reply = manager.chat("Escribe un ensayo sobre la historia de Roma")
    assert reply.startswith("No pude conectar con el motor lingüístico")
    assert "ollama pull" in reply
    assert "APIConnectionError" not in reply


def test_manager_stream_falls_back_without_technical_error():
    manager, _counter = _manager_with_dead_provider()
    text = "".join(manager.chat_stream("¿qué hora es?"))
    assert "Son las" in text
    assert "APIConnectionError" not in text


def test_calculator_skill_accepts_spanish_notation():
    from core.skills.registry import SkillRegistry
    registry = SkillRegistry()
    assert registry.run("calculator", {"expression": "6 × 7"})["result"]["value"] == 42
    assert registry.run("calculator", {"expression": "6 ÷ 2"})["result"]["value"] == 3
    assert registry.run("calculator", {"expression": "3,5 * 2"})["result"]["value"] == 7


def test_client_missing_also_answers_greeting_locally():
    manager = LLMManager()
    manager.client = None
    try:
        reply = manager.chat("hola")
        assert "Soy JARVIS-H" in reply
    finally:
        pass


# ---------------------------------------------------------------------- HTTP path

def test_http_chat_hola_without_ollama_is_not_an_technical_error():
    from fastapi.testclient import TestClient
    from backend.main import app

    with TestClient(app, base_url="http://127.0.0.1") as client:
        runtime = client.app.state.runtime
        counter: list[int] = []
        runtime.llm.client = _failing_client(counter)
        runtime.llm.last_health_status = "unknown"
        page = client.get("/")
        token = re.search(r'<meta name="jarvis-token" content="([^"]+)"', page.text).group(1)
        headers = {"X-Jarvis-Token": token}

        hello = client.post("/api/chat", headers=headers, json={
            "message": "hola", "session_id": "test132-hola"})
        assert hello.status_code == 200
        body = hello.json()
        assert "Soy JARVIS-H" in body["response"]
        assert "modo local" in body["response"]
        assert not body["response"].startswith("No pude conectar")

        complex_reply = client.post("/api/chat", headers=headers, json={
            "message": "Escribe un ensayo sobre la historia de Roma",
            "session_id": "test132-complejo"})
        assert complex_reply.status_code == 200
        text = complex_reply.json()["response"]
        assert text.startswith("No pude conectar con el motor lingüístico")
        assert "ollama pull" in text
        assert "APIConnectionError" not in text
