from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

from core.brain.cognition import CognitiveEngine
from core.skills.registry import SkillRegistry
from core.workspace.templates import TEMPLATES

ROOT = Path(__file__).resolve().parents[1]


def test_bundled_showrunner_face_pack_contains_sixteen_valid_portraits_and_maps_all_states():
    manifest_path = ROOT / "frontend/static/facepacks/showrunner/manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert len(manifest["assets"]) == 16
    assert len(manifest["state_map"]) == 24
    for key, asset in manifest["assets"].items():
        path = manifest_path.parent / asset["file"]
        assert path.is_file()
        with Image.open(path) as image:
            assert image.format == "PNG"
            assert image.size == (320, 320)
            assert image.mode == "RGBA"
        assert asset["url"] == f"/static/facepacks/showrunner/{key}.png"
    assert all(value in manifest["assets"] for value in manifest["state_map"].values())
    assert "not official" in manifest["origin"]


def test_avatar_loads_bundled_pack_and_preserves_imported_texture_priority():
    js = (ROOT / "frontend/static/face_expressions.js").read_text(encoding="utf-8")
    html = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")
    css = (ROOT / "frontend/static/style.css").read_text(encoding="utf-8")
    assert "/static/facepacks/showrunner/manifest.json" in js
    assert "userAsset || bundledAsset" in js or "if (userAsset" in js
    assert 'id="showrunner-bundled-face"' in html
    assert 'id="showrunner-original-face"' in html
    assert 'data-face-source="bundled"' in css
    assert "16 EXPRESIONES" in html or "16 expresiones" in html


def test_skill_directory_returns_specific_step_by_step_guides():
    registry = SkillRegistry()
    skills = {item["id"]: item for item in registry.list_skills()}
    game = skills["game_balance_audit"]["guide"]
    csv_guide = skills["csv_analyzer"]["guide"]
    assert "videojuegos" in game["best_for"]
    assert "motor real" in game["steps"]
    assert "estáticas" in game["limits"]
    assert "unidades" in csv_guide["steps"]
    app_js = (ROOT / "frontend/static/app.js").read_text(encoding="utf-8")
    assert "APRENDE A USAR ESTA HERRAMIENTA" in app_js
    assert "QUÉ OBTENDRÁS" in app_js and "LÍMITES" in app_js


def test_advanced_html5_engine_template_is_registered_and_has_core_subsystems():
    template = TEMPLATES["html5_2d_engine"]
    assert {"index.html", "style.css", "engine.js", "game.js", "README.md"} == set(template["files"])
    source = template["files"]["engine.js"]
    for required in ("fixedStep", "class Entity", "class Scene", "class Camera2D", "class TileMap", "class AssetLoader", "class ParticleSystem", "drawDebug"):
        assert required in source
    assert "ECS-lite" in template["files"]["README.md"]
    assert "AABB" in template["files"]["README.md"]


def test_cognitive_contract_adds_verifiable_reasoning_and_persona_continuity_without_private_cot():
    engine = CognitiveEngine({})
    profile = engine.analyze("Analiza esta arquitectura, compara alternativas y verifica riesgos", thinking_mode="deep")
    prompt = engine.prompt_brief(profile)
    assert "Protocolo de razonamiento robusto" in prompt
    assert "hechos aportados" in prompt
    assert "alternativa" in prompt
    assert "No inventes benchmarks" in prompt
    assert "No reveles cadenas de pensamiento privadas" in prompt
    persona = (ROOT / "config/personalities.yaml").read_text(encoding="utf-8")
    assert "Mantén continuidad de personaje" in persona
    assert "No finjas ser una persona" in persona
    assert "eres una IA llamada" in persona and "no ocultes que eres IA" in persona


def test_engine_template_is_didactic_and_not_misrepresented_as_full_physics_engine():
    readme = TEMPLATES["html5_2d_engine"]["files"]["README.md"]
    assert "simulación a 60 Hz" in readme
    assert "física continua" in readme
    assert "debe probarse" in readme.casefold()
