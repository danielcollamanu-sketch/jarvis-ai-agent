"""v50 — segunda capa de acabado estetico, orden intacto: mismo DOM (500
ids), mismos fragmentos order:N v38, bloque v49 conservado y bloque v50
exclusivamente de pintura (sin propiedades de reparto/posicion, sin
desenfoque de fondo ni animaciones genericas)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")
CSS = (ROOT / "frontend/static/style.css").read_text(encoding="utf-8")
V50_MARKER = "v50 — segunda capa de acabado visual"
V52_MARKER = "v52 — reconstruccion total estilo terminal"


def test_dom_and_visual_order_unchanged_v50():
    ids = re.findall(r'id="([^"]+)"', HTML)
    assert len(ids) == 500 and len(ids) == len(set(ids))
    assert len(re.findall(r"data-objective=", HTML)) == 12
    assert HTML.index('<aside class="left-rail">') < \
        HTML.index('<section class="main-stage">') < \
        HTML.index('<aside class="right-rail">')
    for fragment in (
        "#chat-view .arrival-stage{order:1}", "#chat-view .executive-deck{order:2}",
        "#chat-view .tool-launcher{order:3}", "#chat-view .cognition-console{order:4}",
        "#chat-view .quick-guide{order:5}", "#chat-view .composer-wrap{order:7}",
        ".right-rail .evolution-mini-panel{order:5}",
    ):
        assert fragment in CSS, fragment


def test_antiglitch_forbidden_techniques_still_absent_v50():
    assert "backdrop-filter" not in CSS
    assert "transition:all" not in CSS and "transition: all" not in CSS


def test_v50_block_present_and_v49_kept():
    assert V50_MARKER in CSS
    assert "v49 — pulido estetico SOLO visual" in CSS  # capa v49 intacta
    for token in ("::selection", ".app-shell{background-image:",
                  ".brand-name{filter:drop-shadow", ".panel:before{background:",
                  ".face-screen{box-shadow:", ".lab-game-frame{box-shadow:",
                  ".command-palette-box{box-shadow:", ".danger-button:hover",
                  ".primary-button{background:linear-gradient",
                  ".tools-bar .nav-tab.active{box-shadow:",
                  "--panel-shadow", "--violet-glow"):
        assert token in CSS, token
    # el borde en degradado de las tarjetas usa doble capa padding/border-box
    assert "padding-box" in CSS and "border-box" in CSS


def test_v50_block_does_not_touch_layout():
    block = CSS[CSS.index(V50_MARKER):CSS.index(V52_MARKER)]  # v52: corte antes de la reconstruccion
    layout = re.search(r"(?:^|[;{\n])\s*(order|grid-template[a-z-]*|grid-area|position|display)\s*:", block)
    assert layout is None, layout.group(0) if layout else None
    assert "backdrop-filter" not in block
    assert "transition:all" not in block and "transition: all" not in block


def test_required_tokens_intact_v50():
    for token in ("--talk", ".face-voice-row", "prefers-reduced-motion",
                  "aspect-ratio:16/9", ".skip-link"):
        assert token in CSS, token
