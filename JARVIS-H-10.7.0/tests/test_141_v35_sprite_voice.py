"""v35: solo el sprite de Mr. Puzzles, voz integrada y anti-glitch 2.

- La cara CSS (cejas/ojos/nariz/boca/mejillas) se elimina del HTML y
  del CSS: detras del sprite ya no hay una segunda cara de IA.
- La voz mueve el sprite: JHFace.startTalkMeter analiza el audio
  real (WebAudio) y alimenta la variable --talk; con sintesis del
  navegador un pulso suave hace el mismo trabajo. Botones
  PROBAR VOZ / DETENER en el panel de la cara.
- Anti-glitch profundo: sin backdrop-filter, sin transition:all,
  anillos orbitales y orbe estaticos, sin destello de panel, reloj
  con cifras tabulares, pollers que duermen con la pestana oculta
  y apertura de labs sin desplazamiento animado.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend" / "templates" / "index.html").read_text(encoding="utf-8")
CSS = (ROOT / "frontend" / "static" / "style.css").read_text(encoding="utf-8")
APPJS = (ROOT / "frontend" / "static" / "app.js").read_text(encoding="utf-8")
FACEJS = (ROOT / "frontend" / "static" / "face_expressions.js").read_text(encoding="utf-8")


def test_css_face_removed():
    for frag in ("face-brows", "face-eyes", "face-nose", "face-mouth", "face-cheek"):
        assert frag not in HTML, frag
        assert frag not in CSS, frag
    assert 'id="showrunner-original-face"' in HTML
    assert 'id="showrunner-bundled-face"' in HTML


def test_voice_in_sprite():
    assert "function startTalkMeter" in FACEJS
    assert "createMediaElementSource" in FACEJS
    assert "setProperty('--talk'" in FACEJS
    assert "startTalkPulse" in FACEJS
    assert "--talk" in CSS and ".face-voice-row" in CSS
    assert "JHFace.startTalkMeter(audio)" in APPJS


def test_voice_buttons():
    assert 'id="face-voice-test"' in HTML
    assert 'id="face-voice-stop"' in HTML
    assert "getElementById('face-voice-test')" in APPJS
    assert "stopSpeech()" in APPJS


def test_antiglitch_deep():
    assert "backdrop-filter" not in CSS
    assert "transition:all" not in CSS
    assert ".ring-one,.ring-two{animation:none}" in CSS
    assert ".panel-flash{animation:none}" in CSS
    assert "font-variant-numeric:tabular-nums" in CSS
    assert APPJS.count("if (document.hidden) return;") >= 3
    assert "panel.scrollIntoView({ behavior: 'auto', block: 'nearest' })" in APPJS
