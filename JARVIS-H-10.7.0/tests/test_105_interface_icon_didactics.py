from pathlib import Path

from PIL import Image

from core.brain.cognition import CognitiveEngine
from core.personality.face_assets import FaceAssetStore

ROOT = Path(__file__).resolve().parents[1]


def test_supplied_icon_assets_are_valid_multisize_windows_icon():
    png = ROOT / "assets" / "jarvis_h_icon.png"
    ico = ROOT / "assets" / "jarvis_h_icon.ico"
    assert png.is_file() and ico.is_file()
    with Image.open(png) as image:
        assert image.size == (512, 512)
    with Image.open(ico) as image:
        assert image.format == "ICO"
        assert {(16, 16), (32, 32), (48, 48), (256, 256)}.issubset(set(image.info.get("sizes", [])))


def test_browser_and_desktop_reference_the_user_supplied_icon():
    html = (ROOT / "frontend" / "templates" / "index.html").read_text(encoding="utf-8")
    desktop = (ROOT / "desktop_app.py").read_text(encoding="utf-8")
    build = (ROOT / "build_windows_exe.bat").read_text(encoding="utf-8")
    assert "/static/jarvis_h_icon.png" in html
    assert "jarvis_h_icon.ico" in desktop
    assert "--icon" in build and "jarvis_h_icon.ico" in build


def test_quick_guide_is_present_and_responsive():
    html = (ROOT / "frontend" / "templates" / "index.html").read_text(encoding="utf-8")
    css = (ROOT / "frontend" / "static" / "style.css").read_text(encoding="utf-8")
    for label in ("EXPLICA TU OBJETIVO", "ELIGE UNA HERRAMIENTA", "REVISA EL PLAN", "VERIFICA EL RESULTADO"):
        assert label in html
    assert ".quick-guide-grid" in css and "@media(max-width:560px)" in css


def test_cognitive_prompts_add_teaching_and_quality_contracts():
    engine = CognitiveEngine({})
    study = engine.analyze("Explícame gramática con ejemplos y ejercicios").to_dict()
    reasoning = engine.analyze("Analiza y compara las dos alternativas con evidencia").to_dict()
    study_prompt = engine.prompt_brief(type("Profile", (), study)())
    reasoning_prompt = engine.prompt_brief(type("Profile", (), reasoning)())
    assert "ejemplo resuelto" in study_prompt
    assert "pista" in study_prompt
    assert "contraejemplos" in reasoning_prompt
    assert "Didáctica" in reasoning_prompt
    assert "no reveles una cadena de pensamiento privada" in reasoning_prompt


def test_original_face_pack_aliases_auto_map_when_user_imports_sprites(tmp_path):
    store = FaceAssetStore(tmp_path)
    # A tiny valid PNG is enough to exercise the import + state mapping contract.
    from io import BytesIO
    image = Image.new("RGB", (8, 8), "white")
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    store.import_image("mp-wink", buffer.getvalue(), "image/png")
    store.import_image("mp-wideeye", buffer.getvalue(), "image/png")
    manifest = store.manifest()
    assert manifest["state_map"]["wink"] == "wink"
    assert manifest["state_map"]["shocked"] == "shocked"
