"""User sprite sheet replaces the bundled portraits + autonomous TV face.

The bundled pack files must now be tiles from the user's own sheet
(same pixels as the imported pack), and the face must react on its own
while Jarfix-H streams/speaks — no preview button required.
"""
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SHOWRUNNER = ROOT / "frontend/static/facepacks/showrunner"
IMPORTED = ROOT / "frontend/static/facepacks/imported"

ASSET_TO_STATE = {
    "annoyed": "irritated", "blushing": "blushing", "clenched": "clenched",
    "confused": "thinking", "curious": "curious", "evil_smile": "scheming",
    "happy_normal": "happy", "laughing": "laughing", "maniacal": "maniacal",
    "narcissistic": "narcissistic", "normal": "neutral", "sad": "disappointed",
    "shocked": "shocked", "what": "surprised", "wink": "wink", "worried": "concerned",
}


def test_imported_sheet_pack_covers_every_expression_state():
    imported = json.loads((IMPORTED / "manifest.json").read_text(encoding="utf-8"))
    bundled = json.loads((SHOWRUNNER / "manifest.json").read_text(encoding="utf-8"))
    assert set(bundled["state_map"]) <= set(imported["assets"])
    assert len(imported["assets"]) == 24


def test_bundled_portraits_replaced_by_user_sheet_tiles():
    manifest = json.loads((SHOWRUNNER / "manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["assets"]) == 16
    assert "not official" in manifest["origin"]
    assert "user-provided" in manifest["origin"]
    for asset, state in ASSET_TO_STATE.items():
        with Image.open(SHOWRUNNER / f"{asset}.png") as bundled_img, \
                Image.open(IMPORTED / f"{state}.png") as tile:
            assert bundled_img.format == "PNG" and bundled_img.size == (320, 320)
            assert bundled_img.mode == "RGBA"
            assert bundled_img.convert("RGBA").tobytes() == tile.convert("RGBA").tobytes()
        assert manifest["assets"][asset]["source_state"] == state
        assert manifest["assets"][asset]["sha256"]  # cache-busting revision present


def test_face_autonomy_hooks_in_frontend():
    js = (ROOT / "frontend/static/face_expressions.js").read_text(encoding="utf-8")
    app = (ROOT / "frontend/static/app.js").read_text(encoding="utf-8")
    html = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")
    css = (ROOT / "frontend/static/style.css").read_text(encoding="utf-8")
    for symbol in ("speakingText", "setSpeaking", "idleTick", "MODO AUTÓNOMO"):
        assert symbol in js
    # el streaming alimenta la cara sin botones (desde v22 también siembra
    # la emoción del pedido del usuario) y el fin de turno apaga el "hablando"
    assert "speakingText(accumulated, message)" in app
    assert app.count("setSpeaking(false)") >= 3
    assert app.count("setSpeaking(true)") >= 2
    assert 'id="face-auto-badge"' in html
    assert '[data-speaking="true"]' in css and "@keyframes face-speak" in css
