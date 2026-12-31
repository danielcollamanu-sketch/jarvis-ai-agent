"""v22: barra de escritura centrada, laterales más anchos, emoción según lo
que el usuario pide Y cómo lo dice (delivery), y tres herramientas nuevas
(emotion_analyze, tone_rewrite, speech_script)."""
import json
from pathlib import Path

import pytest

from core.brain.tools import SAFE_AGENT_SKILLS
from core.skills import v22_tools
from core.skills.registry import SkillRegistry

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")
CSS = (ROOT / "frontend/static/style.css").read_text(encoding="utf-8")
FACE_JS = (ROOT / "frontend/static/face_expressions.js").read_text(encoding="utf-8")
VOICE_JS = (ROOT / "frontend/static/emotion_voice.js").read_text(encoding="utf-8")
APP_JS = (ROOT / "frontend/static/app.js").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def registry():
    return SkillRegistry()


# ---------------------------------------------------------------- counts/tools

def test_counts_190_188(registry):
    assert len(registry.list_skills()) == 238
    assert len(SAFE_AGENT_SKILLS) == 236
    for skill_id in ("emotion_analyze", "tone_rewrite", "speech_script"):
        assert skill_id in SAFE_AGENT_SKILLS


def test_v22_skills_registered_with_hints(registry):
    by_id = {s["id"]: s for s in registry.list_skills()}
    for skill_id in ("emotion_analyze", "tone_rewrite", "speech_script"):
        assert skill_id in by_id
        hint = json.loads(by_id[skill_id]["input_hint"])
        assert isinstance(hint, dict) and hint
        # Synonym-safe descriptions (neither hijack calculator routing).
        assert "calcul" not in by_id[skill_id]["description"].lower()


# ---------------------------------------------------------------- emotion_analyze

def test_emotion_analyze_caps_anger_delivery():
    out = v22_tools.emotion_analyze({"text": "ESTOY MUY ENFADADO, ESTO NO FUNCIONA!!! 😡"})
    assert out["emotion"] == "clenched"
    assert out["intensity"] >= 80
    assert out["delivery"]["shouting"] is True
    assert out["delivery"]["emoji"]["angry"] is True
    assert "EN MAYÚSCULAS" in out["cues"]
    assert "EMOJI DE ENOJO" in out["cues"]
    assert out["suggested_face"] == "clenched"
    assert out["polarity"] < 0


def test_emotion_analyze_user_feeling_and_delivery():
    sad = v22_tools.emotion_analyze({"text": "Me siento mal, estoy triste y frustrado 😢"})
    assert sad["emotion"] == "concerned"
    assert sad["suggested_tone"] == "empática"
    happy = v22_tools.emotion_analyze({"text": "¡Estoy feliz, qué alegría! 😊"})
    assert happy["emotion"] == "happy"
    assert happy["polarity"] > 0
    assert happy["prosody"]["pitch"] > 1.0
    urgent = v22_tools.emotion_analyze({"text": "Necesito el informe ahora mismo, es urgente"})
    assert urgent["emotion"] == "concerned"
    assert "URGENCIA" in urgent["cues"]
    neutral = v22_tools.emotion_analyze({"text": "El resultado quedó registrado en la tabla mensual."})
    assert neutral["emotion"] == "neutral"
    assert neutral["intensity"] == 0


def test_emotion_analyze_negation_guard():
    out = v22_tools.emotion_analyze({"text": "No hay ningún error, todo va bien por aquí."})
    assert out["emotion"] != "concerned"


def test_emotion_analyze_invalid_input():
    with pytest.raises(ValueError):
        v22_tools.emotion_analyze({"text": 123})
    with pytest.raises(ValueError):
        v22_tools.emotion_analyze({})


# ------------------------------------------------------------------ tone_rewrite

def test_tone_rewrite_all_tones_smoke():
    for tone in ("formal", "friendly", "urgent", "empathetic", "confident", "playful", "concise"):
        out = v22_tools.tone_rewrite({"text": "Hola, revisa esto por favor", "tone": tone})
        assert out["tone"] == tone
        assert out["rewritten"].strip()
        assert isinstance(out["changes"], list)


def test_tone_rewrite_formal_and_confident_clean_marks():
    formal = v22_tools.tone_rewrite({"text": "HOLA, NECESITO ESTO YA!!!", "tone": "formal"})
    assert "!!!" not in formal["rewritten"]
    assert "MAYÚSCULAS" in " ".join(formal["changes"]).upper() or "capitalización" in " ".join(formal["changes"])
    confident = v22_tools.tone_rewrite({"text": "Quizás creo que mañana lo revisamos", "tone": "confident"})
    assert "quizás" not in confident["rewritten"].lower()
    assert "Mañana" in confident["rewritten"]
    concise = v22_tools.tone_rewrite({"text": "Básicamente, realmente esto es de hecho importante", "tone": "concise"})
    assert "básicamente" not in concise["rewritten"].lower()
    urgent = v22_tools.tone_rewrite({"text": "revisa el servidor", "tone": "urgent"})
    assert urgent["rewritten"].startswith("URGENTE:")


def test_tone_rewrite_invalid():
    with pytest.raises(ValueError):
        v22_tools.tone_rewrite({"text": "hola", "tone": "poético"})
    with pytest.raises(ValueError):
        v22_tools.tone_rewrite({"text": None, "tone": "formal"})


# ----------------------------------------------------------------- speech_script

def test_speech_script_sentences_emotion_and_timing():
    out = v22_tools.speech_script({
        "text": "¡Qué buena noticia! Esto es un análisis tranquilo y paso a paso. ¿Seguimos?",
        "words_per_minute": 150,
    })
    assert out["sentence_count"] == 3
    assert out["omitted_sentences"] == 0
    assert out["sentences"][0]["emotion"] == "happy"
    assert out["sentences"][0]["pause_after_ms"] == 650
    assert out["sentences"][1]["pause_after_ms"] == 450
    assert out["sentences"][2]["pause_after_ms"] == 550
    assert out["word_count"] == sum(s["words"] for s in out["sentences"])
    assert out["total_seconds"] > 0


def test_speech_script_wpm_validation_overflow_safe():
    for bad in (10, 301, "abc", None, float("inf"), float("nan"), True, [150]):
        with pytest.raises(ValueError):
            v22_tools.speech_script({"text": "Hola mundo.", "words_per_minute": bad})


# ------------------------------------------------------------------------ layout

def test_wider_rails_and_centered_writing_bar():
    assert "grid-template-columns:264px minmax(0,1fr) 344px 292px" in CSS
    assert "grid-template-columns:244px minmax(0,1fr) 232px!important" in CSS
    assert "205px" not in CSS  # ninguna rejilla quedó estrecha
    # Barra de escritura centrada en su columna (880px, márgenes automáticos).
    assert ".composer-wrap{\n  width:min(880px,100%);margin-inline:auto;" in CSS
    chat_rule = CSS.split("#chat-view .chat-window{", 1)[1].split("}", 1)[0]
    assert "width:min(880px,100%)" in chat_rule
    assert "margin-inline:auto" in chat_rule
    # El orden v38: el prompt cierra el chat (order:7).
    assert "#chat-view .composer-wrap{order:7}" in CSS


# ------------------------------------------------------------------ JS wiring

def test_face_reacts_to_request_and_delivery():
    for token in ("deliveryCues", "requestEmotion", "onRequest", "seedRequest",
                  "options.requestText", "EXPRESIÓN SEGÚN TU PEDIDO Y TU TONO"):
        assert token in FACE_JS
    assert "function detect(text, requestText)" in VOICE_JS
    assert "requestTone" in VOICE_JS


def test_app_wires_last_user_message_everywhere():
    assert "let lastUserMessage = '';" in APP_JS
    assert "lastUserMessage = message;" in APP_JS
    assert "JHFace.onRequest(message)" in APP_JS
    assert "speakingText(accumulated, message)" in APP_JS
    assert "getVoiceProsody(text, lastUserMessage)" in APP_JS
    assert "{ requestText: lastUserMessage }" in APP_JS


def test_html_v22_cards_and_counts():
    assert "238 SKILLS" in HTML
    assert "EMOCIÓN Y VOZ · V22" in HTML
    # v30: las tarjetas abren la herramienta (data-tool), no un prompt.
    assert 'data-tool="emotion_analyze"' in HTML
    assert 'data-tool="tone_rewrite"' in HTML
    assert 'data-tool="speech_script"' in HTML
