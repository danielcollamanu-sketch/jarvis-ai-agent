"""v34: arreglos anti-glitch, sprites de calidad y mas juego.

- CSS: animaciones suavizadas (anillos lentos, destello unico, cara
  que habla casi estatica), marco del juego 16/9 y bloque
  prefers-reduced-motion que apaga el movimiento.
- Sprites del Showrunner e importados a 640x640 con realce.
- face_expressions precarga los sprites (sin parpadeo al cambiar).
- app.js carga el iframe del juego solo al abrir el laboratorio
  (data-src + ensureGameFrameLoaded) y boton RECARGAR JUEGO.
- Juego: 3 niveles, dash (Shift/tactil) con cooldown, sonido
  sintetizado con toggle, record en localStorage, controles
  tactiles y pausa al ocultar la pestana.
"""
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend" / "templates" / "index.html").read_text(encoding="utf-8")
CSS = (ROOT / "frontend" / "static" / "style.css").read_text(encoding="utf-8")
APPJS = (ROOT / "frontend" / "static" / "app.js").read_text(encoding="utf-8")
FACEJS = (ROOT / "frontend" / "static" / "face_expressions.js").read_text(encoding="utf-8")
GAME = ROOT / "frontend" / "static" / "game"
GAME_HTML = (GAME / "index.html").read_text(encoding="utf-8")
GAME_JS = (GAME / "game.js").read_text(encoding="utf-8")
GAME_CSS = (GAME / "style.css").read_text(encoding="utf-8")


def test_css_antiglitch():
    assert "@media (prefers-reduced-motion: reduce)" in CSS
    assert "jh-face-speak" in CSS
    assert "animation:panelFlash .55s ease-out 1" in CSS
    assert "aspect-ratio:16/9" in CSS


def test_sprites_hd():
    for pack in ("showrunner", "imported"):
        for png in (ROOT / "frontend" / "static" / "facepacks" / pack).glob("*.png"):
            assert Image.open(png).size == (640, 640), png.name


def test_face_preload():
    assert "function preloadSprite" in FACEJS
    assert "new global.Image()" in FACEJS
    assert "preloadSprite(`${asset.url}" in FACEJS


def test_game_iframe_lazy():
    assert 'data-src="/static/game/index.html"' in HTML
    assert '<iframe id="lab-game-frame" class="lab-game-frame" data-src=' in HTML  # v48: el id que ensureGameFrameLoaded busca
    assert 'lab-game-frame" src=' not in HTML
    assert 'id="lab-game-reload"' in HTML
    assert "ensureGameFrameLoaded" in APPJS
    assert "frame.dataset.loaded" in APPJS


def test_game_more_features():
    for marker in ("hud-level", "hud-record", "hud-dash", "sound-toggle", "data-touch-dir", "data-touch-dash"):
        assert marker in GAME_HTML, marker
    for marker in ("dashCd", "SoundFX", "jh2d-record", "jh2d-sound", "visibilitychange", "buildLevel", "LEVELS"):
        assert marker in GAME_JS, marker
    assert "touch-pad" in GAME_CSS
    assert "pointer:coarse" in GAME_CSS
