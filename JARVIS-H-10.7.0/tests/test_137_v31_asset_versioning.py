"""v31: assets versionados — el navegador no puede quedarse con JS viejo.

Síntoma real reportado por el usuario: las tarjetas de lab
(data-lab) no respondían al clic. La lógica se verificó correcta
reproduciendo los clics en un DOM real (jsdom, fuera de esta suite:
los 11 labs, el ejecutor, las pestañas y el hero funcionan). La
causa en el navegador era la caché: el HTML nuevo llegaba con
botones data-lab pero el app.js cacheado era anterior a v29 y solo
cableaba data-prompt; sin `?v=` en las URLs, el navegador sirve
JS/CSS viejos de forma indefinida tras cada actualización.

Fijado aquí: las 4 URLs de assets llevan ?v=59, la página raíz se
sirve con Cache-Control: no-cache, y el cableado data-lab/data-tool
permanece en app.js.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend" / "templates" / "index.html").read_text(encoding="utf-8")
JS = (ROOT / "frontend" / "static" / "app.js").read_text(encoding="utf-8")
MAIN = (ROOT / "backend" / "main.py").read_text(encoding="utf-8")


def test_assets_are_versioned():
    for asset in ("style.css", "emotion_voice.js", "face_expressions.js", "app.js"):
        assert f"/static/{asset}?v=59" in HTML, asset


def test_root_page_is_not_cached():
    assert '"Cache-Control": "no-cache"' in MAIN


def test_lab_and_tool_wiring_present():
    assert "document.querySelectorAll('[data-lab]')" in JS
    assert "document.querySelectorAll('[data-tool]')" in JS
    assert "function openLab" in JS
    assert "function openTool" in JS


def test_every_data_lab_has_view_and_info():
    labs = set(re.findall(r'data-lab="([a-z_]+)"', HTML))
    assert len(labs) == 11
    for lab in labs:
        assert f'id="lab-view-{lab}"' in HTML, lab
        assert f"{lab}:" in JS, lab
