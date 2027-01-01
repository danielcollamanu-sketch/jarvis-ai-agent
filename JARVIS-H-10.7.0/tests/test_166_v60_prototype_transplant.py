"""v60: trasplante completo del prototipo amado sobre el motor real.

La interfaz adopta el sistema visual del prototipo `refine-jarvis-ai-agent`
(que el usuario mandó en su ZIP): escenario con viñeta global, cabecera con
nav píldora centrada y lámpara «En directo», bienvenida con cinta/papel/
tarjeta roja, TVs CRT con contador y EQ de voz. Todo lo nuestro se conserva:
238 habilidades reales, bolsillo, labs, memoria/tareas, cara de 3 fuentes,
los 500 ids y el DOM de la cara (decorado oculto por CSS).
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")
CSS = (ROOT / "frontend/static/style.css").read_text(encoding="utf-8")
APP = (ROOT / "frontend/static/app.js").read_text(encoding="utf-8")
FACE = (ROOT / "frontend/static/face_expressions.js").read_text(encoding="utf-8")


def test_v60_assets_60():
    assert HTML.count("?v=65") == 4
    assert "?v=59" not in HTML


def test_v60_pill_nav_in_header_with_secondary_views():
    topbar = HTML.split("</header>")[0]
    assert HTML.count('data-view="chat-view"') == 1
    assert "MEMORIA" in topbar and "TAREAS" in topbar and "SISTEMA" in topbar
    assert 'class="nav-tab active" data-view="chat-view"' in HTML
    for small in ("WORKSPACE 10.5", "ACCIONES", "AUTOMATIZACIÓN",
                  "CONOCIMIENTO", "FLUJOS", "AUTOEVOLUCIÓN"):
        assert small in HTML, small
    assert 'class="nav-tab nav-tab-secondary"' in HTML
    assert ".topbar .nav-tab.active{background:#f5ecdd;color:#09070a}" in CSS


def test_v60_stage_and_onair():
    assert 'class="vignette-frame"' in HTML
    assert ".vignette-frame{position:fixed;inset:0;z-index:70" in CSS
    assert 'body::before{content:"";position:fixed;inset:0;z-index:-1' in CSS
    assert 'class="onair"' in HTML and ">En directo<" in HTML
    assert "@keyframes onair-lamp" in CSS
    assert "<span style=" not in HTML.split('class="onair"')[1].split(">")[0]


def test_v60_welcome_and_real_191():
    assert "El tablero está" in HTML and "<em>listo</em>" in HTML
    assert 'class="welcome-chip"' in HTML
    assert HTML.count("welcome-chip") >= 6
    assert "Quiero que recuerdes" not in HTML  # nuestros chips envían de verdad
    assert "Recuerda que me gusta el café solo" in HTML
    assert 'class="welcome-accent-count">272<' in HTML
    assert 'class="studio-tv hero-tv"' in HTML
    assert HTML.index('id="studio-face"') > HTML.index('class="session-toolbar"')
    # la TV vive en el hero; el panel del estudio conserva sus controles
    assert 'id="studio-face"' in HTML
    assert "accent-ember" in HTML
    assert "accent-gold" in HTML
    assert "accent-mint" in HTML
    assert 'id="toggle-calm"' in HTML and 'id="toggle-sound"' in HTML
    assert 'id="btn-pocket-memory"' in HTML and 'id="btn-pocket-tasks"' in HTML
    assert ".welcome-head h1{font-family:\"Anton\"" in CSS
    assert ".welcome-accent-count{font-family:\"Anton\"" in CSS


def test_v60_tvs_counter_eq_and_calm():
    assert 'class="studio-tv-count"' in HTML
    assert 'class="face-tv-count"' in HTML
    assert 'class="face-voice-eq"' in HTML
    assert 'class="face-tv-ch"' in HTML
    assert '[data-speaking="true"] .face-voice-eq' in CSS
    assert "dataset.speaking = 'true'" in FACE  # setSpeaking pinta el EQ por CSS
    assert "tv-sweep" in CSS and ".studio-tv::before" in CSS
    assert 'html[data-calm="1"] .studio-tv::before' in CSS
    assert "STUDIO_SPRITES" in APP
    assert "studio-tv-count" in APP
    assert "sendMessage(false)" in APP


def test_v60_type_and_tape_system():
    assert '--sans:"DM Sans"' in CSS
    assert '--serif:"Instrument Serif"' in CSS
    assert '--mono:"JetBrains Mono"' in CSS
    assert "class=\"tape tape--accent\">Temporada 54" in HTML or "tape--accent" in HTML
    assert 'class="welcome-paper tilt-l"' in HTML
    assert "CADA PROBLEMA ES UN TABLERO" in HTML


def test_v60_dom_500_ids_no_new():
    import re
    assert len(re.findall(r'id="[^"]+"', HTML)) == 500


def test_v60_bans_respected():
    assert "backdrop-filter" not in CSS
    assert "transition:all" not in CSS
    assert "--talk" in CSS and "startTalkMeter" in APP
    assert "face-top-hat" in HTML  # decorado presente en el markup, oculto por CSS
