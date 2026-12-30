"""v48 — corrección de errores («mejoralo y corrige errores»): el iframe del
juego nunca cargaba por un id ausente, el verificador ignoraba los fences
inline sin salto de línea y la edad con nacimiento futuro callaba.
Incluye la red de regresión JS↔DOM y un fuzz sin crashes del offline."""
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")
APP_JS = (ROOT / "frontend/static/app.js").read_text(encoding="utf-8")


def test_every_static_dom_id_used_by_app_js_exists_in_html():
    html_ids = set(re.findall(r'id="([^"]+)"', HTML))
    used = set(re.findall(r"\$\('([^']+)'\)", APP_JS))
    used |= set(re.findall(r"getElementById\(['\"]([^'\"]+)['\"]\)", APP_JS))
    missing = sorted(u for u in used if u not in html_ids)
    assert missing == [], missing


def test_game_frame_iframe_has_the_id_the_loader_looks_for():
    assert 'id="lab-game-frame"' in HTML
    assert "getElementById('lab-game-frame')" in APP_JS


def test_verifier_checks_inline_fences_without_newline():
    from core.brain.verification import ResponseVerifier
    verifier = ResponseVerifier()
    assert "generated_json_invalid" in verifier.audit("d", '```json{"a": 1,}```')["issues"]
    assert "generated_json_invalid" not in verifier.audit("d", '```json{"a": 1}```')["issues"]
    assert "generated_python_syntax_error" in verifier.audit("d", "```python x = = 1```")["issues"]
    assert "generated_python_syntax_error" not in verifier.audit("d", "```python x = 1```")["issues"]
    # Las formas clásicas con salto de línea siguen detectándose (sin regresión).
    assert "generated_python_syntax_error" in verifier.audit("d", "```python\ndef f(:\n```")["issues"]
    assert "generated_json_invalid" in verifier.audit("d", '```json\n{"a": 1,}\n```')["issues"]


def test_offline_age_with_future_birthdate_is_explained():
    from core.brain.offline_fallback import offline_response
    future = offline_response("cuantos anos tengo si naci el 2099-01-01")
    assert future and "aún no ha llegado" in future
    now = datetime.now()
    years = now.year - 2000 - ((now.month, now.day) < (6, 15))
    normal = offline_response("cuantos anos tengo si naci el 15 de junio de 2000")
    assert normal and f"Tienes {years} años" in normal


def test_offline_fuzz_never_crashes():
    from core.brain.offline_fallback import offline_response
    hostile = [
        "", "   ", "cuanto es 999999999999999999+1", "cuanto es 10^10^10",
        "cuanto es " + "(" * 60 + "1+2" + ")" * 60,
        "que dia sera el 99999-01-01", "dentro de 999999999 dias que dia es",
        "31 de febrero de 2024 que dia es", "que porcentaje es 50 de 0",
        "area de un circulo de radio -3", "cuanto es ٦×٧",
        "invierte", "escribe al reves", "que hora es en",
        "el 0% de 100", "2 elevado a -2", "la mitad de -10",
    ]
    for text in hostile:
        result = offline_response(text)  # nunca debe lanzar
        assert result is None or isinstance(result, str)
