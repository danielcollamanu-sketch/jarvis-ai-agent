"""v61 — pack del estudio ampliado con las 30 caras de Mr. Puzzles (D-H).

El pack del estudio pasa de 16 a 46 sprites: los 16 originales de tinta
más los 30 recortes de la lámina «Mr. Puzzles Custom Face Packs (D-H)»
(mp_*.webp), que se muestran por los mapeos de texto de
estudioFaceFromText (mp_hm, mp_goku, mp_glassescool…). La lista
STUDIO_SPRITES de app.js y los ficheros deben coincidir 1:1.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "frontend/static/app.js").read_text(encoding="utf-8")
HTML = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")


def _sprites():
    m = re.search(r"const STUDIO_SPRITES = \[(.*?)\];", APP, re.S)
    assert m
    return re.findall(r"'([a-z0-9_]+)'", m.group(1))


def test_studio_pack_46_sprites_coincide():
    sprites = _sprites()
    assert len(sprites) == 46
    files = {p.stem for p in (ROOT / "frontend/static/faces/studio").glob("*.webp")}
    assert set(sprites) == files
    assert len([x for x in sprites if x.startswith("mp_")]) == 30


def test_marquesina_y_contador_46():
    assert "46 SPRITES" in HTML
    assert "41/46" in HTML  # «normal» es el sprite 41 de 46 en la lista
    # Los mapeos de texto nuevos apuntan a caras que existen en el pack.
    assert "sprite = 'mp_glassescool'" in APP
    assert "sprite = 'mp_goku'" in APP
    assert "sprite = 'mp_gasp'" in APP
