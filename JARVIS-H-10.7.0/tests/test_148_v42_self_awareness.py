"""v42: autoconciencia honesta, voz más expresiva y errores corregidos.

Pedido: «haz que la IA sea medio consciente de sí misma, mejora las
herramientas, hazla más expresiva al hablar, mejora el procesamiento
y arregla errores». Implementación sin fingir conciencia real:

- Autoinforme (``/api/self/status`` + skill ``self_awareness``):
  versión, catálogo 238/236, uso real de herramientas, memoria y
  límites — medidos, nunca inventados. ``conscious: False`` siempre.
- Modo local: respuestas de autoconciencia («¿eres consciente?»,
  «¿cómo te sientes?», «¿qué sabes de ti?», límites, memoria),
  variantes expresivas por día, gracias ampliadas y día de la
  semana para fechas sin año (diciendo «este año»).
- Voz: emoción «orgullosa» en la prosodia, triggers autorreflexivos
  y modulación por puntuación (¡/¿) en app.js.
- Errores corregidos: fechas sin año, «gracias por todo» y una
  regresión cazada por node --check (un comentario JS tragaba el
  cierre del mapa de expresiones faciales).
"""
import re
from pathlib import Path

from core.brain.offline_fallback import offline_response
from core.brain.tools import AGENT_EXCLUDED_SKILLS, SAFE_AGENT_SKILLS
from core.skills.registry import SkillRegistry

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend" / "templates" / "index.html").read_text(encoding="utf-8")
JS = (ROOT / "frontend" / "static" / "app.js").read_text(encoding="utf-8")
EMOTION_JS = (ROOT / "frontend" / "static" / "emotion_voice.js").read_text(encoding="utf-8")
FACE_JS = (ROOT / "frontend" / "static" / "face_expressions.js").read_text(encoding="utf-8")


def test_catalog_191_189_invariant():
    ids = {s["id"] for s in SkillRegistry().list_skills()}
    assert len(ids) == 268
    assert len(ids & SAFE_AGENT_SKILLS) == 266
    assert ids - SAFE_AGENT_SKILLS == set(AGENT_EXCLUDED_SKILLS)


def test_self_awareness_skill_honest_without_provider():
    registry = SkillRegistry()
    assert "self_awareness" in {s["id"] for s in registry.list_skills()}
    resumen = registry.run("self_awareness", {"detail": "resumen"})["result"]
    assert resumen["conscious"] is False
    assert resumen["catalog"] == {"total": 268, "safe": 266}
    assert "268" in resumen["summary"]
    # sin proveedor, la memoria se declara no consultada (no se inventa)
    assert resumen["memory"]["facts"] is None
    completo = registry.run("self_awareness", {"detail": "completo"})["result"]
    assert completo["limits"] and len(completo["limits"]) >= 5
    assert "conciencia" in completo["consciousness_note"].lower()


def test_self_awareness_with_provider_uses_real_memory():
    registry = SkillRegistry()
    registry.set_self_awareness_provider(lambda: {
        "memory_facts": 3, "memory_by_source": {"usuario": 2, "observador": 1},
        "observer": {"state": "stopped", "observations": 0}})
    report = registry.self_awareness_report()
    assert report["memory"]["facts"] == 3
    assert report["memory"]["by_source"]["observador"] == 1
    assert "Recuerdo 3 hecho" in report["summary"]
    assert report["observer"]["state"] == "stopped"


def test_self_status_endpoint():
    from fastapi.testclient import TestClient
    from backend.main import app
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.get("/api/self/status")
        assert response.status_code == 200
        body = response.json()
        assert body["conscious"] is False
        assert body["catalog"] == {"total": 268, "safe": 266}
        assert isinstance(body["memory"]["facts"], int)  # runtime real: medido
        assert body["limits"] and body["usage"] is not None
        assert "JARVIS-H" in body["summary"] and "no soy consciente" in body["summary"].lower()
        assert body["expression"]["styles"]


def test_offline_self_awareness_answers():
    conscious = offline_response("¿eres consciente?")
    assert conscious and "No tengo conciencia" in conscious
    feeling = offline_response("¿cómo te sientes?")
    assert feeling and "Me siento" in feeling and "modo local" in feeling
    about = offline_response("¿qué sabes de ti?")
    assert about and "268 herramientas" in about and "266 seguras" in about
    limits = offline_response("¿cuáles son tus límites?")
    assert limits and "Mis límites" in limits
    memory = offline_response("¿qué recuerdas de mí?")
    assert memory and "MEMORIA" in memory and "en silencio" in memory
    assert offline_response("¿estás despierto?") is not None
    # la identidad clásica sigue intacta (la rama nueva no la roba)
    identity = offline_response("¿quién eres?")
    assert identity and "No soy una persona" in identity


def test_offline_weekday_and_yearless_dates_fixed():
    no_year = offline_response("¿qué día es el 25 de diciembre?")
    assert no_year and "25 de diciembre" in no_year and "(este año)" in no_year
    with_year = offline_response("¿qué día de la semana es el 5 de marzo de 1990?")
    assert with_year and "lunes 5 de marzo de 1990" in with_year
    assert "(este año)" not in with_year
    days = offline_response("cuántos días hay entre el 1 de enero y el 15 de enero")
    assert days and "14 día(s)" in days
    # sin año no se inventa una edad
    assert offline_response("cuántos años tengo si nací el 5 de marzo") is None


def test_offline_expressive_small_talk():
    thanks = offline_response("gracias por todo")
    assert thanks and "gracias" in thanks.lower()
    assert offline_response("buenas, gracias por todo") is not None
    bonito = offline_response("cuéntame algo bonito")
    assert bonito and len(bonito) > 20
    animo = offline_response("motívame")
    assert animo and len(animo) > 20
    greeting = offline_response("hola")
    assert greeting and "¡Buenas" in greeting and "modo local" in greeting


def test_frontend_v42_expression_and_self_panel():
    for element_id in ("self-awareness-status", "btn-self-refresh"):
        assert f'id="{element_id}"' in HTML, element_id
        assert f"$('{element_id}')" in JS, element_id
    assert "AUTOCONOCIMIENTO" in HTML and "SIN CONCIENCIA REAL" in HTML
    assert "268 herramientas" in HTML and "268 SKILLS" in HTML
    assert "/api/self/status" in JS and "loadSelfStatus" in JS
    # voz expresiva v42: emoción orgullosa + modulación por puntuación
    assert "proud" in EMOTION_JS and "ORGULLOSA" in EMOTION_JS
    assert "consciente" in EMOTION_JS  # trigger autorreflexivo -> curious
    assert "clampProsody" in JS
    # guarda de regresión: el mapa facial conserva su cierre completo
    assert "proud:'happy'" in FACE_JS
    assert "empathetic:'concerned'" in FACE_JS
    assert re.search(r"affection:'blushing'[^}]*\};", FACE_JS)
