"""v49 — pulido estético sin cambiar el orden: mismo DOM (487 ids), mismos
fragmentos order:N del layout v38 y bloque v49 exclusivamente cosmético
(sin propiedades de layout, sin backdrop-filter ni transition:all)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")
CSS = (ROOT / "frontend/static/style.css").read_text(encoding="utf-8")
V49_MARKER = "v49 — pulido estetico SOLO visual"
V50_MARKER = "v50 — segunda capa de acabado visual"


def test_dom_and_visual_order_unchanged():
    ids = re.findall(r'id="([^"]+)"', HTML)
    assert len(ids) == 487 and len(ids) == len(set(ids))
    assert len(re.findall(r"data-objective=", HTML)) == 12
    assert HTML.index('<aside class="left-rail">') < \
        HTML.index('<section class="main-stage">') < \
        HTML.index('<aside class="right-rail">')
    for fragment in (
        "#chat-view .arrival-stage{order:1}", "#chat-view .executive-deck{order:2}",
        "#chat-view .tool-launcher{order:3}", "#chat-view .cognition-console{order:4}",
        "#chat-view .quick-guide{order:5}", "#chat-view .composer-wrap{order:7}",
        ".left-rail .historial-panel{order:1}", ".right-rail .showrunner-face-panel{order:1}",
        ".right-rail .evolution-mini-panel{order:5}",
    ):
        assert fragment in CSS, fragment


def test_antiglitch_forbidden_techniques_still_absent():
    assert "backdrop-filter" not in CSS
    assert "transition:all" not in CSS and "transition: all" not in CSS


def test_polish_block_present():
    assert V49_MARKER in CSS
    for token in ("--ease-out", "--panel-shadow", "--violet-glow",
                  "::-webkit-scrollbar-thumb", ".message.user .message-bubble",
                  ".message.assistant .message-bubble", ".skip-link"):
        assert token in CSS, token
    assert CSS.count("background-clip:text") >= 2  # marca y titulares en degradado


def test_polish_block_does_not_touch_layout():
    block = CSS[CSS.index(V49_MARKER):CSS.index(V50_MARKER)]  # v52: corte antes de la reconstruccion
    # propiedades de reparto al inicio de una declaracion (no dentro de
    # nombres como border-color:): precededidas por ; { o salto de linea.
    layout = re.search(r"(?:^|[;{\n])\s*(order|grid-template[a-z-]*|grid-area|position|display)\s*:", block)
    assert layout is None, layout.group(0) if layout else None
    assert "backdrop-filter" not in block
    assert "transition:all" not in block and "transition: all" not in block


def test_required_tokens_intact():
    for token in ("--talk", ".face-voice-row", "prefers-reduced-motion",
                  "aspect-ratio:16/9"):
        assert token in CSS, token
