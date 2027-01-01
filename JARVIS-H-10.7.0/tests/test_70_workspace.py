from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

from core.workspace.projects import ProjectStore
from core.workspace.artifacts import ArtifactFactory, ArtifactError
from core.brain.specialists import route_specialists
from tools.app_control import AppControl, AppControlError
from tools.media_processor import MediaProcessor, MediaError
from voice.background_listener import BackgroundVoiceListener


def test_project_crud_tasks_and_archive(tmp_path):
    store = ProjectStore(tmp_path / "projects.db", tmp_path / "root")
    project = store.create("JARVIS 7", "Construir herramientas", ["ai", "desktop"])
    assert len(project["id"]) == 32
    assert (Path(tmp_path / "root") / project["id"] / "README.md").is_file()
    task = store.add_task(project["id"], "Construir Office Lab", priority="high")
    assert task["status"] == "todo"
    changed = store.update_task(project["id"], task["id"], status="doing")
    assert changed["status"] == "doing"
    archived = store.update(project["id"], status="archived")
    assert archived["status"] == "archived"
    assert store.list(status="archived")[0]["id"] == project["id"]


def test_project_rejects_path_traversal(tmp_path):
    store = ProjectStore(tmp_path / "projects.db", tmp_path / "root")
    with pytest.raises(ValueError):
        store.project_dir("../outside")


def test_artifact_factory_generates_office_and_text_files(tmp_path):
    store = ProjectStore(tmp_path / "projects.db", tmp_path / "root")
    project = store.create("Deliverables", "Test artifacts")
    factory = ArtifactFactory(store)
    txt = factory.create(project["id"], "txt", "Brief", "Hello JARVIS")
    assert (store.project_dir(project["id"]) / "artifacts" / txt["filename"]).read_text() == "Hello JARVIS"
    xlsx = factory.create(project["id"], "xlsx", "Budget", rows=[["Name", "Amount"], ["=1+1", 23]])
    from openpyxl import load_workbook
    book = load_workbook(store.project_dir(project["id"]) / "artifacts" / xlsx["filename"], data_only=False)
    assert book.active["A2"].value == "'=1+1"
    docx = factory.create(project["id"], "docx", "Report", "Paragraph one\nParagraph two")
    assert (store.project_dir(project["id"]) / "artifacts" / docx["filename"]).stat().st_size > 1000
    pptx = factory.create(project["id"], "pptx", "Deck", slides=[{"title": "Slide 1", "body": "Body"}])
    assert (store.project_dir(project["id"]) / "artifacts" / pptx["filename"]).stat().st_size > 1000
    pdf = factory.create(project["id"], "pdf", "PDF report", "Line one\nLine two")
    assert (store.project_dir(project["id"]) / "artifacts" / pdf["filename"]).read_bytes().startswith(b"%PDF")


def test_artifact_factory_rejects_invalid_json_and_format(tmp_path):
    store = ProjectStore(tmp_path / "projects.db", tmp_path / "root")
    project = store.create("Invalid artifact")
    factory = ArtifactFactory(store)
    with pytest.raises(ArtifactError):
        factory.create(project["id"], "json", "Bad", "{not-json}")
    with pytest.raises(ArtifactError):
        factory.create(project["id"], "exe", "Bad", "x")


def test_project_zip_export_contains_only_project_files(tmp_path):
    store = ProjectStore(tmp_path / "projects.db", tmp_path / "root")
    project = store.create("Zip test", "Export safely")
    ArtifactFactory(store).create(project["id"], "md", "Notes", "Safe notes")
    target = store.export_zip(project["id"], tmp_path / "exports")
    import zipfile
    with zipfile.ZipFile(target) as archive:
        names = archive.namelist()
        assert "README.md" in names
        assert any(name.startswith("artifacts/") for name in names)
        assert not any(".." in name for name in names)


def test_app_control_requires_enable_and_allowlist(tmp_path, monkeypatch):
    disabled = AppControl({"pc_control": {"enabled": False, "applications": {}}})
    with pytest.raises(PermissionError): disabled.launch("notepad")
    config = {"pc_control": {"enabled": True, "applications": {
        "notepad": {"label": "Notepad", "command": ["fake-notepad"]}}, "allowed_web_hosts": ["docs.example.com"]}}
    control = AppControl(config)
    monkeypatch.setattr("tools.app_control.shutil.which", lambda name: "/usr/bin/fake-notepad")
    monkeypatch.setattr("tools.app_control.Path.is_file", lambda self: True)
    popen = Mock(); popen.return_value.pid = 4321
    monkeypatch.setattr("tools.app_control.subprocess.Popen", popen)
    result = control.launch("notepad")
    assert result["pid"] == 4321
    assert popen.call_args.kwargs["shell"] is False
    with pytest.raises(PermissionError): control.launch("terminal")


def test_app_control_blocks_ip_and_unlisted_hosts(monkeypatch):
    control = AppControl({"pc_control": {"enabled": True, "applications": {}, "allowed_web_hosts": ["docs.example.com"]}})
    with pytest.raises(AppControlError): control.open_url("http://127.0.0.1:8000/")
    with pytest.raises(PermissionError): control.open_url("https://evil.example/")
    monkeypatch.setattr("tools.app_control.webbrowser.open", lambda *a, **k: True)
    assert control.open_url("https://docs.example.com/guide") ["status"] == "opened"


def test_media_paths_and_formats_are_bounded(tmp_path):
    uploads = tmp_path / "uploads"; uploads.mkdir()
    (uploads / "sound.wav").write_bytes(b"RIFF")
    processor = MediaProcessor(uploads, tmp_path / "exports")
    with pytest.raises(MediaError): processor._source("../secret.wav")
    with pytest.raises(MediaError): processor._source("notes.txt")
    with pytest.raises(MediaError): processor.convert("sound.wav", "exe")


def test_media_inspect_uses_ffprobe_without_shell(tmp_path, monkeypatch):
    uploads = tmp_path / "uploads"; uploads.mkdir(); (uploads / "sound.wav").write_bytes(b"RIFF")
    processor = MediaProcessor(uploads, tmp_path / "exports")
    monkeypatch.setattr("tools.media_processor.shutil.which", lambda name: "/usr/bin/ffprobe")
    result = subprocess.CompletedProcess([], 0, json.dumps({"format": {"duration": "2.5", "size": "4"}, "streams": []}), "")
    run = Mock(return_value=result); monkeypatch.setattr("tools.media_processor.subprocess.run", run)
    payload = processor.inspect("sound.wav")
    assert payload["duration_seconds"] == 2.5
    assert run.call_args.kwargs["shell"] is False
    assert isinstance(run.call_args.args[0], list)


def test_specialist_router_returns_distinct_explainable_roles():
    result = route_specialists("Diseña una interfaz, programa la aplicación y analiza sus riesgos y arquitectura")
    ids = {item["id"] for item in result["team"]}
    assert {"designer", "engineer", "analyst", "architect"} & ids
    assert result["note"].startswith("Asignación heurística")


def test_background_voice_is_off_by_default_and_requires_opt_in():
    listener = BackgroundVoiceListener({"background_voice": {"enabled": False}})
    assert listener.status()["state"] == "stopped"
    assert listener.status()["audio_saved"] is False
    with pytest.raises(RuntimeError): listener.start(lambda text: "reply")
    assert listener.stop()["state"] == "stopped"


def test_secure_project_zip_import_and_zip_slip_rejection(tmp_path):
    import io
    import zipfile
    store = ProjectStore(tmp_path / "projects.db", tmp_path / "root")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("README.md", "# Imported\n")
        archive.writestr("src/main.py", "print('hello')\n")
    imported = store.import_zip_bytes("Imported Project", "Imported inert project", buffer.getvalue())
    directory = store.project_dir(imported["id"])
    assert (directory / "src/main.py").read_text() == "print('hello')\n"
    assert imported["tags"] == ["importado"]
    unsafe = io.BytesIO()
    with zipfile.ZipFile(unsafe, "w") as archive:
        archive.writestr("../escape.txt", "not allowed")
    with pytest.raises(ValueError): store.import_zip_bytes("Bad", "", unsafe.getvalue())
    assert not (tmp_path / "escape.txt").exists()


def test_generic_file_import_and_static_apk_inspection(tmp_path):
    import io
    import zipfile
    from tools.file_imports import FileImportService, FileImportError
    service = FileImportService(tmp_path / "uploads")
    uploaded = service.upload("voice-sample.wav", b"RIFF" + b"0" * 100)
    assert uploaded["status"] == "uploaded" and uploaded["executed"] is False
    assert service.upload("voice-sample.wav", b"RIFF" + b"0" * 100)["status"] == "already_exists"
    assert service.path_for_download("voice-sample.wav").read_bytes().startswith(b"RIFF")
    with pytest.raises(FileImportError): service.path_for_download("../secret.wav")
    with pytest.raises(FileImportError): service.upload("setup.exe", b"MZ")
    apk = io.BytesIO()
    with zipfile.ZipFile(apk, "w") as archive:
        archive.writestr("AndroidManifest.xml", '<manifest xmlns:android="http://schemas.android.com/apk/res/android"><uses-permission android:name="android.permission.CAMERA" /></manifest>')
        archive.writestr("classes.dex", b"dex\n035\x00")
    service.upload("sample.apk", apk.getvalue())
    report = service.inspect_apk("sample.apk")
    assert "android.permission.CAMERA" in report["permissions"]
    assert report["installation_performed"] is False
    assert report["execution_performed"] is False


def test_file_import_rejects_extension_and_limits(tmp_path):
    from tools.file_imports import FileImportService, FileImportError
    service = FileImportService(tmp_path / "uploads")
    with pytest.raises(FileImportError): service.upload("malware.exe", b"MZ")
    with pytest.raises(FileImportError): service.upload("huge.txt", b"x" * (31 * 1024 * 1024))


def test_new_backup_includes_project_database():
    from core.runtime.backup import BackupService
    assert "projects.db" in BackupService.DEFAULT_DBS


def test_70_workspace_html_and_frontend_controls_are_connected():
    root = Path(__file__).resolve().parents[1]
    html = (root / "frontend/templates/index.html").read_text(encoding="utf-8")
    js = (root / "frontend/static/app.js").read_text(encoding="utf-8")
    required = ["workspace-view", "project-import-input", "btn-create-artifact", "btn-upload-media",
                "btn-inspect-apk", "btn-background-voice-start", "btn-route-specialists", "project-template-select", "btn-apply-project-template", "workspace-upload-list"]
    for item in required:
        assert item in html, item
        assert item in js, item
    assert "window.location.assign" in js


def test_workspace_api_projects_artifacts_and_pc_permissions():
    import re
    from fastapi.testclient import TestClient
    from backend.main import app
    with TestClient(app, base_url="http://127.0.0.1") as client:
        page = client.get("/")
        token = re.search(r'<meta name="jarvis-token" content="([^"]+)"', page.text).group(1)
        headers = {"X-Jarvis-Token": token}
        created = client.post("/api/projects", headers=headers,
                             json={"name": "API Project", "goal": "Test the 7.0 workspace"})
        assert created.status_code == 201, created.text
        project_id = created.json()["project"]["id"]
        templates = client.get("/api/project-templates").json()["templates"]
        assert {item["id"] for item in templates} >= {"html_canvas_game", "pygame_2d", "godot_2d"}
        applied = client.post(f"/api/projects/{project_id}/templates", headers=headers, json={"template_id": "html_canvas_game"})
        assert applied.status_code == 201, applied.text
        assert "templates/html_canvas_game/game.js" in applied.json()["template"]["files"]
        game_audit = client.get(f"/api/projects/{project_id}/game-audit")
        assert game_audit.status_code == 200, game_audit.text
        assert game_audit.json()["audit"]["files_scanned"] >= 2
        assert game_audit.json()["audit"]["executed"] is False
        task = client.post(f"/api/projects/{project_id}/tasks", headers=headers, json={"title": "Create report"})
        assert task.status_code == 201, task.text
        artifact = client.post(f"/api/projects/{project_id}/artifacts", headers=headers,
                               json={"format": "md", "title": "Report", "content": "# Done"})
        assert artifact.status_code == 201, artifact.text
        download = client.get(artifact.json()["artifact"]["download_path"])
        assert download.status_code == 200 and download.text == "# Done"
        exported = client.get(f"/api/projects/{project_id}/export")
        assert exported.status_code == 200 and exported.headers["content-type"].startswith("application/zip")
        import io, zipfile
        with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
            assert "templates/html_canvas_game/game.js" in archive.namelist()
        assert client.get("/api/system/capabilities").json()["version"] == "10.7.0"
        assert client.get("/api/system/apps").json()["enabled"] is False
        blocked = client.post("/api/system/apps/notepad/launch", headers=headers, json={})
        assert blocked.status_code == 403
        route = client.post("/api/agents/route", headers=headers,
                            json={"objective": "Diseña una interfaz y programa una aplicación"})
        assert route.status_code == 200
        assert route.json()["routing"]["team"]
        voice = client.post("/api/voice/background/start", headers=headers, json={"session_id": "test"})
        assert voice.status_code == 503


def test_workspace_import_and_binary_upload_api_are_inert():
    import io
    import re
    import zipfile
    from fastapi.testclient import TestClient
    from backend.main import app, RequestBodyLimitMiddleware

    with TestClient(app, base_url="http://127.0.0.1") as client:
        page = client.get("/")
        token = re.search(r'<meta name="jarvis-token" content="([^"]+)"', page.text).group(1)
        headers = {"X-Jarvis-Token": token, "Content-Type": "application/octet-stream"}
        uploaded = client.post("/api/files/upload?filename=api-note.txt", headers=headers, content=b"notes are inert")
        assert uploaded.status_code == 201, uploaded.text
        assert uploaded.json()["executed"] is False
        assert client.get("/api/files/uploads").json()["files"]
        downloaded = client.get("/api/files/uploads/api-note.txt/download")
        assert downloaded.status_code == 200 and downloaded.content == b"notes are inert"

        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr("README.md", "# Imported through API")
            archive.writestr("scripts/hello.py", "raise RuntimeError('must not run')")
        imported = client.post("/api/projects/import?name=API-Imported&goal=Safe+data", headers={
            "X-Jarvis-Token": token, "Content-Type": "application/zip"}, content=stream.getvalue())
        assert imported.status_code == 201, imported.text
        assert imported.json()["executed_files"] is False

    middleware = RequestBodyLimitMiddleware(lambda scope, receive, send: None)
    assert middleware.max_concurrent_bodies == 16
    assert middleware._large_upload_slots._initial_value == 2


def test_apk_inspection_does_not_decompress_every_archive_entry(tmp_path, monkeypatch):
    import io
    import zipfile
    from tools.file_imports import FileImportService
    service = FileImportService(tmp_path / "uploads")
    apk = io.BytesIO()
    with zipfile.ZipFile(apk, "w") as archive:
        archive.writestr("AndroidManifest.xml", "<manifest />")
        archive.writestr("classes.dex", b"dex")
    service.upload("bounded.apk", apk.getvalue())
    monkeypatch.setattr(zipfile.ZipFile, "testzip", lambda self: (_ for _ in ()).throw(AssertionError("full decompression is forbidden")))
    report = service.inspect_apk("bounded.apk")
    assert report["installation_performed"] is False


def test_media_input_limit_and_conversion_output_limits(tmp_path, monkeypatch):
    uploads = tmp_path / "uploads"; uploads.mkdir()
    oversized = uploads / "huge.mp4"
    with oversized.open("wb") as handle:
        handle.truncate(30 * 1024 * 1024 + 1)
    processor = MediaProcessor(uploads, tmp_path / "exports")
    with pytest.raises(MediaError): processor._source("huge.mp4")

    source = uploads / "small.wav"; source.write_bytes(b"RIFF")
    monkeypatch.setattr("tools.media_processor.shutil.which", lambda name: "/usr/bin/ffmpeg")
    def fake_run(command, **kwargs):
        assert kwargs["shell"] is False
        assert "-fs" in command and str(500 * 1024 * 1024) in command
        assert "-t" in command and "3600" in command
        Path(command[-1]).write_bytes(b"converted")
        return subprocess.CompletedProcess(command, 0, "", "")
    monkeypatch.setattr("tools.media_processor.subprocess.run", fake_run)
    result = processor.convert("small.wav", "mp3")
    assert result["status"] == "converted"


def test_background_voice_tts_path_uses_in_memory_audio(monkeypatch):
    import base64
    import sys
    import types
    import numpy as np
    from voice.background_listener import BackgroundVoiceListener

    played = []
    fake_sd = types.SimpleNamespace(play=lambda audio, rate, blocking: played.append((audio.copy(), rate, blocking)))
    fake_sf = types.SimpleNamespace(read=lambda buffer, dtype: (np.asarray([0.0, 0.1], dtype=np.float32), 22050))
    monkeypatch.setitem(sys.modules, "sounddevice", fake_sd)
    monkeypatch.setitem(sys.modules, "soundfile", fake_sf)
    monkeypatch.setattr("core.settings.get_config", lambda: {"voice": {"background_tts_enabled": True}})

    class FakeVoice:
        def __init__(self, config): self.enabled_tts = False
        def synthesize(self, text):
            assert text == "Respuesta hablada"
            return {"audio_base64": base64.b64encode(b"fake-audio").decode("ascii")}
    monkeypatch.setattr("voice.local_voice.LocalVoiceService", FakeVoice)

    class Segment:
        text = "Hola JARVIS"
    class FakeModel:
        def transcribe(self, audio, **kwargs):
            assert isinstance(audio, np.ndarray) and audio.dtype == np.float32
            return [Segment()], object()

    listener = BackgroundVoiceListener({"background_voice": {"enabled": True}})
    listener._model = FakeModel()
    received = []
    listener._callback = lambda text: received.append(text) or "Respuesta hablada"
    listener._transcribe_and_respond(np.asarray([0, 1000, -1000], dtype=np.int16).tobytes())
    assert received == ["Hola JARVIS"]
    assert len(played) == 1 and played[0][1:] == (22050, True)
    assert listener.status()["audio_saved"] is False


def test_project_templates_generate_real_game_and_service_scaffolds(tmp_path):
    from core.workspace.templates import WorkspaceTemplateFactory, TemplateError
    store = ProjectStore(tmp_path / "projects.db", tmp_path / "root")
    project = store.create("Template project")
    factory = WorkspaceTemplateFactory(store)
    catalog = factory.catalog()
    assert {"html_canvas_game", "pygame_2d", "godot_2d", "web_portfolio", "fastapi_service",
            "html_canvas_platformer", "html_canvas_topdown", "html_visual_novel", "godot_platformer_2d",
            "phaser_3_arcade", "web_app_dashboard", "fastapi_fullstack", "desktop_pyside6",
            "creative_storyboard_pack", "creative_asset_pack", "subtitle_production_pack", "html5_2d_engine"} == {x["id"] for x in catalog}
    game = factory.apply(project["id"], "html_canvas_game")
    base = store.project_dir(project["id"])
    assert (base / "templates/html_canvas_game/game.js").is_file()
    assert "requestAnimationFrame" in (base / "templates/html_canvas_game/game.js").read_text(encoding="utf-8")
    api = factory.apply(project["id"], "fastapi_service")
    assert (base / "templates/fastapi_service/main.py").is_file()
    engine_pack = factory.apply(project["id"], "html5_2d_engine")
    engine_dir = base / "templates/html5_2d_engine"
    assert {"index.html", "style.css", "engine.js", "game.js", "README.md"}.issubset({p.name for p in engine_dir.iterdir()})
    engine_source = (engine_dir / "engine.js").read_text(encoding="utf-8")
    assert all(token in engine_source for token in ("fixedStep", "class Entity", "class Scene", "class Camera2D", "class TileMap", "class ParticleSystem", "drawDebug"))
    assert game["executed"] is False and api["executed"] is False and engine_pack["executed"] is False
    with pytest.raises(TemplateError): factory.apply(project["id"], "html_canvas_game")
