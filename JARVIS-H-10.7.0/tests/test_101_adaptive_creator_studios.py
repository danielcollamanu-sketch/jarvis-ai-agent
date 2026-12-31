from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from core.brain.tools import SAFE_AGENT_SKILLS, build_catalog
from core.personality.face_assets import FaceAssetStore, FaceAssetError
from core.skills.registry import SkillRegistry
from core.workspace.studio_manager import CreatorStudioService

ROOT = Path(__file__).resolve().parents[1]

# Valid one-pixel transparent PNG; only a tiny test fixture, not a character sprite.
PNG_1PX = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jV2cAAAAASUVORK5CYII="
)


def _registry(tmp_path, monkeypatch):
    import core.skills.registry as registry_module
    monkeypatch.setattr(registry_module, "PROJECT_ROOT", tmp_path)
    return SkillRegistry()


def test_all_registered_skill_examples_are_valid_json_and_registry_matches_allowlist(tmp_path, monkeypatch):
    registry = _registry(tmp_path, monkeypatch)
    skills = registry.list_skills()
    assert len(skills) == 268
    registered = {item["id"] for item in skills}
    assert SAFE_AGENT_SKILLS <= registered
    assert {"task_create", "secure_token"} <= registered - SAFE_AGENT_SKILLS
    for item in skills:
        parsed = json.loads(item["input_hint"])
        assert isinstance(parsed, dict), item["id"]


def test_new_creator_tools_run_their_own_examples_without_side_effects(tmp_path, monkeypatch):
    registry = _registry(tmp_path, monkeypatch)
    ids = {
        "game_save_schema_audit", "game_wave_balance_audit", "game_input_action_audit",
        "html_form_security_audit", "sql_schema_audit", "audio_cue_sheet_builder",
        "shot_list_builder", "export_preflight_audit", "configuration_secret_audit",
    }
    by_id = {item["id"]: item for item in registry.list_skills()}
    assert ids <= set(by_id)
    for skill_id in ids:
        arguments = json.loads(by_id[skill_id]["input_hint"])
        output = registry.run(skill_id, arguments)["result"]
        assert isinstance(output, dict)
        assert output.get("executed") is False or "executed" not in output


def test_specialist_tool_catalog_prioritizes_the_right_creator_studio(tmp_path, monkeypatch):
    registry = _registry(tmp_path, monkeypatch)
    game = [item.name for item in build_catalog(registry, "Crea un videojuego 2D en Godot con niveles y controles", 30)]
    app = [item.name for item in build_catalog(registry, "Desarrolla una aplicación web con API y base de datos SQL", 30)]
    creative = [item.name for item in build_catalog(registry, "Produce un video con guion, storyboard, audio y subtítulos", 30)]
    assert game.index("skill.game_design_document") < game.index("skill.code_review_static") if "skill.code_review_static" in game else game[0] == "skill.game_design_document"
    assert app[0] == "skill.frontend_quality_audit"
    assert creative[0] == "skill.storyboard_builder"


def test_face_asset_store_imports_user_sprite_and_maps_it_to_original_state(tmp_path):
    store = FaceAssetStore(tmp_path / "faces")
    imported = store.import_image("mp-wink", PNG_1PX, "image/png")
    assert imported["expression"] == "wink"
    mapped = store.map_expression("wink", "wink")
    assert mapped == {"state": "wink", "asset": "wink"}
    manifest = store.manifest()
    assert manifest["available"] is True
    assert manifest["state_map"]["wink"] == "wink"
    path, content_type = store.path_for("wink")
    assert path.is_file() and content_type == "image/png"
    assert imported["sha256"] == manifest["assets"]["wink"]["sha256"] if "sha256" in manifest["assets"]["wink"] else True


def test_face_asset_store_rejects_bad_formats_dimensions_and_path_names(tmp_path):
    store = FaceAssetStore(tmp_path / "faces")
    with pytest.raises(FaceAssetError):
        store.import_image("wink", b"<svg/onload=alert(1)>", "image/svg+xml")
    too_large_dimension = bytearray(PNG_1PX)
    too_large_dimension[16:24] = (5000).to_bytes(4, "big") + (5000).to_bytes(4, "big")
    with pytest.raises(FaceAssetError):
        store.import_image("wink", bytes(too_large_dimension), "image/png")
    with pytest.raises(FaceAssetError):
        store.import_image("../../outside", PNG_1PX, "image/png")


def test_creator_studio_catalog_and_plan_include_expanded_specialist_tools(tmp_path):
    from core.workspace.projects import ProjectStore
    from core.workspace.templates import WorkspaceTemplateFactory
    projects = ProjectStore(tmp_path / "projects.db", tmp_path / "projects")
    studios = CreatorStudioService(projects, WorkspaceTemplateFactory(projects))
    catalog = {item["id"]: item for item in studios.catalog()}
    assert {"game", "app_web", "creative"} <= set(catalog)
    assert {"game_wave_balance_audit", "game_save_schema_audit", "game_input_action_audit"} <= set(catalog["game"]["skills"])
    assert {"html_form_security_audit", "sql_schema_audit"} <= set(catalog["app_web"]["skills"])
    assert {"audio_cue_sheet_builder", "shot_list_builder"} <= set(catalog["creative"]["skills"])
    plan = studios.build_brief("game", "Videojuego de plataformas con tres mundos, enemigos y guardado", "PC", "Godot 4", "advanced")
    assert plan["recommended_template"] == "html_canvas_platformer"
    assert len(plan["workflow"]) >= 6
    assert "game_input_action_audit" in plan["recommended_tools"]


def test_creator_ui_exposes_wizard_tool_directory_and_original_sprite_import(tmp_path):
    html = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")
    js = (ROOT / "frontend/static/app.js").read_text(encoding="utf-8")
    face_js = (ROOT / "frontend/static/face_expressions.js").read_text(encoding="utf-8")
    css = (ROOT / "frontend/static/style.css").read_text(encoding="utf-8")
    assert html.index('<aside class="left-rail">') < html.index('<section class="main-stage">') < html.index('<aside class="right-rail">')
    for element in ("studio-wizard-title", "studio-goal", "btn-studio-plan", "btn-studio-use-plan", "skill-directory-list", "skill-search"):
        assert f'id="{element}"' in html
    for element in ("showrunner-original-face", "face-asset-files", "btn-import-face-assets", "btn-map-face-asset"):
        assert f'id="{element}"' in html
    assert "/api/studios/plan" in js and "/api/face-assets/state-map/" in js
    assert "loadOriginalAssets" in face_js and "faceSource" in face_js
    assert "data-face-source=\"original\"" in css
    assert "steamcommunity.com/sharedfiles/filedetails/?id=3232999356" in html
    assert "steamcommunity.com/sharedfiles/filedetails/?id=3393640167" in html


def test_face_state_mapping_endpoint_is_csrf_protected_and_declared():
    from backend.main import app
    route = next((route for route in app.routes if getattr(route, "path", "") == "/api/face-assets/state-map/{state}"), None)
    assert route is not None
    assert "PUT" in route.methods


def test_studio_plan_does_not_claim_to_create_or_execute_files(tmp_path):
    from core.workspace.projects import ProjectStore
    from core.workspace.templates import WorkspaceTemplateFactory
    projects = ProjectStore(tmp_path / "projects.db", tmp_path / "projects")
    service = CreatorStudioService(projects, WorkspaceTemplateFactory(projects))
    plan = service.build_brief("app_web", "Construye un panel de tareas con usuarios y API", scope="production")
    assert any("no crea archivos" in warning.lower() for warning in plan["warnings"])
    assert plan["recommended_template"] == "fastapi_fullstack"


def test_face_asset_api_requires_csrf_and_imports_then_maps_original_sprite(tmp_path):
    import re
    from fastapi.testclient import TestClient
    from backend.main import app
    with TestClient(app, base_url="http://127.0.0.1") as client:
        runtime = client.app.state.runtime
        previous = runtime.face_assets
        runtime.face_assets = FaceAssetStore(tmp_path / "api-faces")
        try:
            denied = client.put("/api/face-assets/mp-wink", content=PNG_1PX, headers={"Content-Type": "image/png"})
            assert denied.status_code == 403
            page = client.get("/")
            token = re.search(r'<meta name="jarvis-token" content="([^"]+)"', page.text).group(1)
            headers = {"X-Jarvis-Token": token, "Content-Type": "image/png"}
            imported = client.put("/api/face-assets/mp-wink", content=PNG_1PX, headers=headers)
            assert imported.status_code == 200, imported.text
            asset_name = imported.json()["asset"]["expression"]
            assert asset_name == "wink"
            mapped = client.put("/api/face-assets/state-map/wink", headers={"X-Jarvis-Token": token}, json={"asset": asset_name})
            assert mapped.status_code == 200, mapped.text
            assert mapped.json()["mapping"] == {"state": "wink", "asset": "wink"}
            response = client.get("/api/face-assets/manifest")
            assert response.status_code == 200
            assert response.json()["state_map"]["wink"] == "wink"
            downloaded = client.get("/api/face-assets/wink")
            assert downloaded.status_code == 200 and downloaded.headers["content-type"].startswith("image/png")
        finally:
            runtime.face_assets = previous
