"""v33: integraciones del paquete devuelto por ChatGPT que sí aportan.

- Juego 2D Engine Lab (HTML5 Canvas) servido desde /static/game/ y
  embebido en el laboratorio de juegos con iframe + pantalla completa.
- Documentación de personalidad, voz adaptativa/clonación y modelo
  de seguridad en docs/ (describe funciones reales del proyecto).
- El icono jarvis_h_icon.png ya estaba integrado como favicon
  (el archivo subido era idéntico al existente).
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend" / "templates" / "index.html").read_text(encoding="utf-8")
CSS = (ROOT / "frontend" / "static" / "style.css").read_text(encoding="utf-8")
GAME = ROOT / "frontend" / "static" / "game"


def test_game_files_present():
    for name in ("index.html", "engine.js", "game.js", "style.css"):
        assert (GAME / name).is_file(), name
    game_html = (GAME / "index.html").read_text(encoding="utf-8")
    assert 'id="game"' in game_html
    assert 'src="engine.js"' in game_html and 'src="game.js"' in game_html
    engine = (GAME / "engine.js").read_text(encoding="utf-8")
    assert "JH2D" in engine and "class Engine" in engine
    game = (GAME / "game.js").read_text(encoding="utf-8")
    assert "TileMap" in game  # el juego usa el TileMap del motor


def test_game_embedded_in_lab():
    assert 'src="/static/game/index.html"' in HTML
    assert "lab-game-frame" in HTML
    assert "PANTALLA COMPLETA" in HTML
    assert 'id="lab-view-game"' in HTML


def test_game_frame_css():
    assert ".lab-game-frame" in CSS
    assert ".lab-game-play" in CSS


def test_docs_integrated():
    personality = (ROOT / "docs" / "PERSONALITY.md").read_text(encoding="utf-8")
    assert "Showrunner" in personality
    voice_clone = (ROOT / "docs" / "VOICE_CLONE_SETUP.md").read_text(encoding="utf-8")
    assert "voice_clone_enabled" in voice_clone
    assert (ROOT / "docs" / "VOICE_ADAPTIVE.md").is_file()
    security = (ROOT / "docs" / "SECURITY.md").read_text(encoding="utf-8")
    assert "RESTRICTED" in security


def test_icon_integrated_as_favicon():
    assert (ROOT / "frontend" / "static" / "jarvis_h_icon.png").is_file()
    assert 'rel="icon"' in HTML
    assert 'href="/static/jarvis_h_icon.png"' in HTML
