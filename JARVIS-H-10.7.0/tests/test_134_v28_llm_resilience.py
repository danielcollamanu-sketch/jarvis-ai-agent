"""v28: resiliencia del enlace LLM y modo local ampliado.

El mensaje «No pude conectar con el motor lingüístico» se arregla en
origen, no solo en el texto:
- Cortocircuito de 60 s tras agotar los intentos: durante el
  enfriamiento no se vuelve a golpear el proveedor (lo simple se
  responde en local y el resto recibe la guía al instante); un éxito
  limpia el cortocircuito.
- Bypass de proxy para loopback: con HTTP_PROXY en el entorno, httpx
  mandaba 127.0.0.1 al proxy (causa real de APIConnectionError con
  Ollama abierto); el cliente local usa trust_env=False.
- Modo local más capaz: conversiones de unidades, transformaciones de
  texto, fechas (mañana/ayer/Navidad/fin de año), conocimiento de sí
  mismo y chistes, todo determinista y sin red.
"""
import time
from pathlib import Path
from types import SimpleNamespace

from core.brain.llm_manager import LLMManager, _loopback_http_client
from core.brain.offline_fallback import _JOKES, offline_response


class APIConnectionError(Exception):
    """Nombre a propósito: _retryable_provider_error lo trata como transitorio."""


def _failing_client(counter: list) -> SimpleNamespace:
    def create(**_kwargs):
        counter.append(1)
        raise APIConnectionError("refused")
    return SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


def _ok_client() -> SimpleNamespace:
    def create(**_kwargs):
        return SimpleNamespace(
            choices=[SimpleNamespace(
                message=SimpleNamespace(content="Respuesta simulada."))],
            usage=None,
        )
    return SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


def _manager(client) -> LLMManager:
    manager = LLMManager()
    manager.client = client
    manager.last_health_status = "unknown"
    manager.last_health_error = None
    manager._record_usage = lambda *args, **kwargs: None
    return manager


# ------------------------------------------------------------------- loopback

def test_loopback_http_client_bypasses_proxy_env():
    client = _loopback_http_client("http://127.0.0.1:11434/v1", 5.0)
    assert client is not None
    assert getattr(client, "_trust_env", None) is False


def test_loopback_http_client_covers_localhost_and_ipv6():
    assert _loopback_http_client("http://localhost:11434/v1", 5.0) is not None
    assert _loopback_http_client("http://[::1]:11434/v1", 5.0) is not None


def test_loopback_http_client_ignores_remote_and_invalid_urls():
    assert _loopback_http_client("https://api.example.com/v1", 5.0) is None
    assert _loopback_http_client("http://192.168.1.20:11434/v1", 5.0) is None
    assert _loopback_http_client("no-es-una-url", 5.0) is None
    assert _loopback_http_client("", 5.0) is None


def test_manager_starts_without_cooldown():
    manager = _manager(_ok_client())
    assert manager._provider_down_until == 0.0


# ------------------------------------------------------------------ cortocircuito

def test_failure_sets_cooldown_and_next_calls_skip_provider():
    counter: list[int] = []
    manager = _manager(_failing_client(counter))
    guide = manager.chat("escribe un tratado sobre volcanes submarinos")
    assert guide.startswith("No pude conectar con el motor lingüístico")
    assert counter, "el primer mensaje sí debe intentar el proveedor"
    assert manager._provider_down_until > time.monotonic()
    calls = len(counter)

    again = manager.chat("resume la guerra del pacifico en detalle")
    assert again.startswith("No pude conectar con el motor lingüístico")
    assert len(counter) == calls, "durante el enfriamiento no se toca la red"

    local = manager.chat("hola")
    assert "Soy JARVIS-H" in local
    assert len(counter) == calls


def test_cooldown_expiry_retries_provider():
    counter: list[int] = []
    manager = _manager(_failing_client(counter))
    manager.chat("pregunta compleja uno")
    calls = len(counter)
    assert calls >= 1
    manager._provider_down_until = time.monotonic() - 1.0
    manager.chat("pregunta compleja dos")
    assert len(counter) > calls


def test_success_clears_cooldown():
    counter: list[int] = []
    manager = _manager(_failing_client(counter))
    manager.chat("pregunta compleja")
    assert manager._provider_down_until > time.monotonic()
    manager._provider_down_until = 0.0
    manager.client = _ok_client()
    result = manager.chat("pregunta compleja")
    assert result == "Respuesta simulada."
    assert manager.last_health_status == "online"
    assert manager._provider_down_until == 0.0


def test_stream_chat_during_cooldown_yields_guide_without_network():
    counter: list[int] = []
    manager = _manager(_failing_client(counter))
    manager._provider_down_until = time.monotonic() + 60.0
    pieces = list(manager.chat_stream("pregunta compleja para el modelo"))
    assert counter == []
    assert pieces and pieces[0].startswith(
        "No pude conectar con el motor lingüístico")


# ------------------------------------------------------------------ modo local v28

def test_offline_unit_conversions():
    assert offline_response("5 km a metros") == "5 km = 5000 metros."
    assert offline_response("cuantos minutos son 2 horas") == "2 horas = 120 minutos."
    assert offline_response("2 kg a gramos") == "2 kg = 2000 gramos."
    assert offline_response("3 litros a ml") == "3 litros = 3000 ml."


def test_offline_units_reject_incompatible_dimensions():
    assert offline_response("5 km a gramos") is None


def test_offline_text_transforms():
    assert offline_response("escribe al reves: hola") == "aloh"
    assert offline_response("todo en mayusculas: hola jarvis") == "HOLA JARVIS"
    assert offline_response("todo en minusculas: HOLA") == "hola"
    counted = offline_response("cuenta las palabras de: hola mundo cruel")
    assert counted is not None and "3 palabra(s)" in counted and "16 caracteres" in counted
    chars = offline_response("cuenta los caracteres de: hola")
    assert chars is not None and "4 caracteres" in chars


def test_offline_text_transforms_without_remainder_return_none():
    assert offline_response("todo en mayusculas") is None
    assert offline_response("cuenta las palabras de") is None


def test_offline_date_math():
    tomorrow = offline_response("que dia es manana")
    assert tomorrow is not None and tomorrow.startswith("Mañana es")
    yesterday = offline_response("que dia fue ayer")
    assert yesterday is not None and yesterday.startswith("Ayer fue")
    christmas = offline_response("cuantos dias faltan para navidad")
    assert christmas is not None and "Navidad" in christmas
    year_end = offline_response("cuantos dias faltan para fin de ano")
    assert year_end is not None and "termine el año" in year_end


def test_offline_self_knowledge():
    version = offline_response("que version eres")
    assert version is not None and "10.7.0" in version
    tools = offline_response("cuantas herramientas tienes")
    assert tools is not None and "272" in tools and "270 seguras" in tools  # v41: conteo real (antes 186/v28)
    ollama = offline_response("que es ollama")
    assert ollama is not None and "motor local" in ollama
    model = offline_response("que modelo usas", model_name="modelo-x:1b")
    assert model is not None and "modelo-x:1b" in model
    status = offline_response("que pasa")
    assert status is not None and "modo local" in status


def test_offline_joke_and_buen_dia_are_local():
    joke = offline_response("cuentame un chiste")
    assert joke in _JOKES
    greeting = offline_response("buen dia")
    assert greeting is not None and "Soy JARVIS-H" in greeting


def test_offline_regressions_still_hold():
    assert "42" in (offline_response("cuanto es 6 × 7") or "")
    greeting = offline_response("hola")
    assert greeting is not None and "Soy JARVIS-H" in greeting


# ------------------------------------------------------------------ limpieza v28

def test_unused_import_cleanup_pinned():
    root = Path(__file__).resolve().parents[1]
    listener = (root / "voice" / "background_listener.py").read_text(encoding="utf-8")
    assert "import time\n" not in listener
    assert "find_spec" in listener
    v17 = (root / "core" / "skills" / "v17_tools.py").read_text(encoding="utf-8")
    assert "import urllib.parse" not in v17
