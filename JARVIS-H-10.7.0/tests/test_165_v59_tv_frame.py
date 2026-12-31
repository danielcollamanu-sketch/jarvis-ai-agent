"""v59 — marco CRT de la TV como en la captura del estudio.

El usuario enseñó su captura y pidió el marco de la TV como el de la
imagen: monitor plano flotante, bisel oscuro con reborde claro,
pantalla con barrido de líneas y viñeta, e insignia «EN DIRECTO» con
punto rojo dentro de la pantalla (en el hero y en el panel del
Showrunner). Los adornos de personaje (sombrero, antenas, pajarita,
cuello, mandos) salen de escena por CSS — el markup y los ids se
conservan (los tests de la cara los exigen) — y la cara sigue siendo
los sprites reales (importado/original/bundled) con su --talk.
También el reloj pasa a rojo ember, como en la captura.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")
CSS = (ROOT / "frontend/static/style.css").read_text(encoding="utf-8")


def test_tv_frame_crt_badges():
    assert 'class="studio-tv-live-badge"' in HTML
    assert 'class="face-live-badge"' in HTML
    assert HTML.count("EN DIRECTO") == 2
    # Capa CRT v59 en el CSS.
    assert ".studio-tv-live-badge" in CSS and ".face-live-badge" in CSS
    assert "@keyframes face-live-pulse" in CSS
    assert "repeating-linear-gradient(0deg" in CSS  # barrido de líneas
    assert "aspect-ratio:4/3" in CSS  # monitor 4:3 del panel Showrunner
    # Calma y movimiento reducido apagan el pulso, como el resto del estudio.
    assert 'html[data-calm="1"] .face-live-badge i{animation:none}' in CSS


def test_character_decorations_offstage_but_markup_stays():
    assert ".face-top-hat,.face-antenna,.face-bowtie,.face-suit-collar,.face-tv-side{display:none}" in CSS
    # El markup se conserva (test_91 lo exige) y las fuentes de cara no cambian.
    assert "face-top-hat" in HTML and "face-test-pattern" in HTML
    assert 'id="showrunner-original-face"' in HTML
    assert 'id="showrunner-bundled-face"' in HTML
    assert "--talk" in CSS


def test_dom_ids_and_assets_unchanged():
    assert HTML.count('id="') == 500  # las insignias son solo clases
    assert HTML.count("?v=60") == 4
    assert "#clock{color:#ff7159}" in CSS  # reloj rojo ember, como la captura
    # Prohibiciones de siempre intactas en todo el CSS.
    assert "backdrop-filter" not in CSS
    assert "transition:all" not in CSS
