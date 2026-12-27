"""Regresion del boceto de interfaz v3: historial, herramientas, segundo
plano, sugerencias, respuesta de la IA, TV/expresion, puerto del prompt,
ajustes y panel de aprendizaje (sin perder IDs funcionales)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")
CSS = (ROOT / "frontend/static/style.css").read_text(encoding="utf-8")


def test_zones_exist_with_user_labels():
    assert "HISTORIAL DE CONVERSACIONES" in HTML
    assert "SEGUNDO PLANO" in HTML
    assert "AJUSTES" in HTML
    assert "LO QUE LA IA QUIERE APRENDER" in CSS
    assert "HERRAMIENTAS" in CSS and ".tool-launcher" in CSS
    assert "SUGERENCIAS" in CSS and ".command-chips" in CSS
    assert "ENTRENAMIENTO ADAPTATIVO SUPERVISADO" in HTML


def test_functional_ids_preserved():
    for element in (
        "session-list", "training-user-input", "training-ideal-output",
        "btn-save-training-example", "btn-refresh-training", "btn-refresh-sessions",
        "showrunner-face", "showrunner-original-face", "user-input", "btn-voice", "btn-send",
    ):
        assert f'id="{element}"' in HTML
    assert HTML.count('id="session-list"') == 1
    assert HTML.count('id="training-user-input"') == 1


def test_goto_buttons_reuse_nav():
    assert 'id="btn-goto-background"' in HTML
    assert 'id="btn-goto-settings"' in HTML
    assert HTML.count('data-view="settings-view"') >= 2


def test_wireframe_css_layout():
    assert ".learn-rail" in CSS
    assert "grid-template-columns:252px minmax(0,1fr) 336px 288px" in CSS
    assert "#chat-view .composer-wrap{order:4}" in CSS


def test_imported_sprite_pack_exists():
    manifest = ROOT / "frontend/static/facepacks/imported/manifest.json"
    assert manifest.exists()
    data = manifest.read_text(encoding="utf-8")
    for state in ("neutral", "maniacal", "blushing", "insane", "saddistic".replace("dd", "d")):
        assert f'"{state}"' in data
