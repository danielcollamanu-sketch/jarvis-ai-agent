"""v52 — reconstruccion total de la interfaz estilo terminal (orden expresa
del usuario, que sustituye la congelacion de orden de v49/v50): el icono
de los archivos (jarvis_h_icon.png) es la marca visible, mismo DOM (487
ids, nada borrado, modal de atajos solo por clases), orden visual del
chat reconvertido a transcript + prompt anclado (fijado en test_144),
e interacciones nuevas: copiar codigo/mensajes, trazas clicables,
ayuda de atajos (Ctrl+/) y '/' abre la paleta sin escribir."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")
CSS = (ROOT / "frontend/static/style.css").read_text(encoding="utf-8")
JS = (ROOT / "frontend/static/app.js").read_text(encoding="utf-8")
V52_MARKER = "v52 — reconstruccion total estilo terminal"


def test_icon_from_files_is_the_visible_brand():
    assert '<img class="brand-icon" src="/static/jarvis_h_icon.png"' in HTML
    assert 'href="/static/jarvis_h_icon.png"' in HTML  # favicon intacto
    assert (ROOT / "frontend/static/jarvis_h_icon.png").is_file()
    assert (ROOT / "assets/jarvis_h_icon.png").is_file()
    assert ".brand-icon{" in CSS


def test_dom_inventory_unchanged_no_new_ids():
    ids = re.findall(r'id="([^"]+)"', HTML)
    assert len(ids) == 487 and len(ids) == len(set(ids))
    assert len(re.findall(r"data-objective=", HTML)) == 12
    assert HTML.index('<aside class="left-rail">') < \
        HTML.index('<section class="main-stage">') < \
        HTML.index('<aside class="right-rail">')
    # la ayuda de atajos va solo por clases: cero ids nuevos
    assert 'class="shortcuts-overlay" hidden' in HTML
    assert 'shortcuts-overlay" id=' not in HTML


def test_terminal_rebuild_block_present_and_antiglitch_intact():
    assert V52_MARKER in CSS
    assert "--violet:#d97757" in CSS          # acento terracota tipo Claude Code
    assert '"JetBrains Mono"' in CSS           # tipografia mono primero
    assert ".streaming-bubble::after" in CSS    # cursor de streaming estilo terminal
    assert "backdrop-filter" not in CSS
    assert "transition:all" not in CSS and "transition: all" not in CSS


def test_new_chat_order_fragments():
    for fragment in (
        "#chat-view .arrival-stage{order:1}",
        "#chat-view .chat-window{order:2}",
        "#chat-view .composer-wrap{order:3}",
        "#chat-view .executive-deck{order:4}",
        "#chat-view .cognition-console{order:5}",
        "#chat-view .tool-launcher{order:6}",
        "#chat-view .quick-guide{order:7}",
    ):
        assert fragment in CSS, fragment


def test_new_interactions_wired():
    for token in ("decorateBubble", "copyBubbleText", "bubblePlainText",
                  "code-copy-btn", "msg-copy-btn", "setShortcutsOpen",
                  "shortcuts-open-btn", "'collapsed'"):
        assert token in JS, token
    assert "event.key === '/'" in JS          # '/' abre la paleta sin escribir
    assert "event.key === '/'" in JS and "openCommandPalette()" in JS
    assert ".shortcuts-overlay{" in CSS and ".inline-tool-trace.collapsed" in CSS


def test_required_tokens_intact_v52():
    for token in ("--talk", ".face-voice-row", "prefers-reduced-motion",
                  "aspect-ratio:16/9", "jh-face-speak", ".skip-link"):
        assert token in CSS, token


def test_rotating_pools_satisfy_contracts_every_day():
    # v52: bombas de calendario preexistentes (detectadas al fallar test_148
    # un 30-dic): _pick elige por dia del ano; TODA variante debe cumplir.
    from core.brain.offline_fallback import (
        _CONSCIENCE_POOL, _GRACIAS_POOL, _greeting_reply,
    )
    assert all("gracias" in e.lower() for e in _GRACIAS_POOL)
    assert all("No tengo conciencia" in e for e in _CONSCIENCE_POOL)
    for hour in range(24):
        for seed in (0, 1, 2, 3):
            saludo = _greeting_reply(hour, seed)
            assert "¡Buenas" in saludo and "modo local" in saludo, (hour, seed, saludo)
