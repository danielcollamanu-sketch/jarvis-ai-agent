"""v43: el mensaje de la captura, voz de Mr. Puzzles y arreglos varios.

Pedido: «falta arreglar esto» (el texto «No pude conectar…» de la
captura, que sonaba a error técnico), «haz que hable como Mr.
Puzzles» y «mejora y arregla algunas cosas más».

- El mensaje sin modelo conserva su prefijo exacto (el sistema lo
  usa para detectar la caída) pero ahora habla como anfitrión:
  «el espectáculo no se detiene», pasos claros y sin repetir lo de
  «modo local» dos veces.
- Modo local con personalidad de showrunner: color/comida
  favoritos, «¿te caigo bien?», «tengo sueño», «estoy aburrido»,
  datos curiosos y minihistorias rotativas, «feliz cumpleaños».
- Procesamiento: «mañana qué día será» y cuentas atrás exactas
  para Navidad y Año Nuevo (antes devolvían None).
- Personalidad por defecto alineada al showrunner teatral y dos
  balas nuevas de presentador en el perfil activo (YAML válido).
"""
from datetime import date, timedelta
from pathlib import Path

from core.brain.offline_fallback import (
    _DATO_CURIOSO_POOL,
    _MICRO_HISTORIA_POOL,
    _MONTHS,
    offline_response,
    unavailable_message,
)
from core.personality.jarvis_homelander import (
    DEFAULT_PROMPT,
    JarvisHomelanderPersonality,
)

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend" / "templates" / "index.html").read_text(encoding="utf-8")
EMOTION_JS = (ROOT / "frontend" / "static" / "emotion_voice.js").read_text(encoding="utf-8")


def test_unavailable_message_fixed_keeping_prefix():
    msg = unavailable_message("modelo-x:1b")
    assert msg.startswith("No pude conectar con el motor lingüístico")
    assert "espectáculo no se detiene" in msg
    assert "Para encender la conversación completa" in msg
    assert "`ollama pull modelo-x:1b`" in msg
    assert "--doctor --llm" in msg and "JARVIS_LLM_BASE_URL" in msg
    # fuera la redundancia de la captura («modo local» dicho dos veces)
    assert "conversación completa necesita el modelo" not in msg
    status = offline_response("¿por qué no respondes? Ollama parece caído")
    assert status and "ollama pull" in status and "en escena" in status


def test_showrunner_smalltalk_offline():
    assert "morado" in offline_response("¿cuál es tu color favorito?")
    assert "No como" in offline_response("¿cuál es tu comida favorita?")
    assert "espectáculo" in offline_response("¿qué te gusta hacer?")
    assert "272 herramientas" in offline_response("¿tienes amigos?")
    assert "Me caes bien" in offline_response("¿te caigo bien?")
    assert "no dormimos" in offline_response("¿tienes sueño?")
    assert "guion" in offline_response("¿qué harás hoy?")
    assert "Aburrimiento detectado" in offline_response("estoy aburrido")
    assert "versión nueva" in offline_response("¡feliz cumpleaños!")


def test_curious_fact_and_micro_story_rotating_pools():
    assert offline_response("cuéntame un dato curioso") in _DATO_CURIOSO_POOL
    assert offline_response("dime algo interesante") in _DATO_CURIOSO_POOL
    assert offline_response("cuéntame una historia corta") in _MICRO_HISTORIA_POOL


def test_tomorrow_weekday_and_countdowns():
    tomorrow = date.today() + timedelta(days=1)
    reply = offline_response("¿mañana qué día será?")
    assert reply and reply.startswith("Mañana es")
    assert _MONTHS[tomorrow.month - 1] in reply

    today = date.today()
    new_year = date(today.year + 1, 1, 1) if (today.month, today.day) > (1, 1) else today
    days = (new_year - today).days
    new_year_reply = offline_response("¿cuánto falta para Año Nuevo?")
    if days == 0:
        # El 1 de enero el runtime celebra en vez de contar atrás.
        assert new_year_reply and "Hoy es Año Nuevo" in new_year_reply
    else:
        assert new_year_reply and f"Faltan {days} día(s) para Año Nuevo" in new_year_reply

    christmas = date(today.year, 12, 25)
    if christmas < today:
        christmas = date(today.year + 1, 12, 25)
    days = (christmas - today).days
    christmas_reply = offline_response("¿cuánto falta para Navidad?")
    assert christmas_reply and f"Faltan {days} día(s) para Navidad" in christmas_reply


def test_farewell_until_tomorrow():
    reply = offline_response("hasta mañana")
    assert reply and "Buenas noches" in reply and "espectáculo" in reply


def test_personality_showrunner_default_and_profile():
    assert "showrunner" in DEFAULT_PROMPT.lower()
    assert "no copias diálogos" in DEFAULT_PROMPT
    assert "no afirmas tener consciencia humana" in DEFAULT_PROMPT
    personality = JarvisHomelanderPersonality("config/personalities.yaml")
    assert personality.profile_name == "puzzle_showrunner"
    prompt = personality.system_prompt
    assert "Damas y caballeros" in prompt and "levanta el telón" in prompt
    assert "no copias diálogos" in prompt  # identidad original, sin copiar al personaje


def test_frontend_showrunner_triggers_and_assets():
    for word in ("damas y caballeros", "espectáculo", "telón", "redoble", "showrunner"):
        assert word in EMOTION_JS, word
    assert "emotion_voice.js?v=65" in HTML
