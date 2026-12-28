import os
import re
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from core.knowledge.vault import KnowledgeVault
from core.skills.registry import SkillError, SkillRegistry


def test_csv_json_structural_diff_and_url_inspection():
    tools = SkillRegistry()
    converted = tools.run("csv_to_json", {
        "text": "name,score\nAna,18\nLuis,17", "has_header": True,
    })["result"]
    assert converted["count"] == 2
    assert converted["records"][0] == {"name": "Ana", "score": "18"}
    with pytest.raises(SkillError):
        tools.run("csv_to_json", {"text": "a,a\n1,2", "has_header": True})

    diff = tools.run("json_diff", {
        "a": '{"user":{"name":"Ana","score":18}}',
        "b": '{"user":{"name":"Ana","score":20},"active":true}',
    })["result"]
    assert diff["different"] is True
    assert {item["path"] for item in diff["changes"]} == {"/user/score", "/active"}

    url = tools.run("url_inspector", {"url": "https://example.com/path?q=1"})["result"]
    assert url["host"] == "example.com"
    assert url["network_access"] is False
    with pytest.raises(SkillError):
        tools.run("url_inspector", {"url": "file:///etc/passwd"})


def test_knowledge_vault_retrieves_uploaded_document_by_source(tmp_path):
    vault = KnowledgeVault(tmp_path / "knowledge.db")
    try:
        vault.ingest_document("a" * 64, "manual_prueba.txt", [
            ("Contenido específico del documento de prueba.", {"chunk": 0}),
        ], ["adjunto", "txt"])
        hits = vault.search_source("manual_prueba.txt")
        assert len(hits) == 1
        assert "Contenido específico" in hits[0]["body"]
        assert vault.search_source("otro_documento.txt") == []
    finally:
        vault.close()


def test_document_upload_is_indexed_and_retrievable_then_removable():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        page = client.get("/")
        token = re.search(r'<meta name="jarvis-token" content="([^"]+)"', page.text).group(1)
        headers = {"X-Jarvis-Token": token, "Content-Type": "application/octet-stream"}
        content = b"Manual exclusivo para la prueba de carga. Codigo de proyecto ORION-742."
        response = client.post("/api/knowledge/upload?filename=manual_prueba_67.txt", headers=headers, content=content)
        assert response.status_code == 201, response.text
        digest = response.json()["sha256"]
        runtime = client.app.state.runtime
        hits = runtime.knowledge.search_source("manual_prueba_67.txt")
        assert hits and "ORION-742" in " ".join(item["body"] for item in hits)
        assert runtime.knowledge.delete_document(digest) >= 1


def test_health_probe_exposes_current_process_for_background_attach():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.get("/api/health")
        assert response.status_code in {200, 503}
        payload = response.json()
        assert payload["pid"] == os.getpid()
        assert payload["version"] == "10.7.0"


def test_image_generation_requires_a_key_and_returns_a_local_png(monkeypatch):
    import base64
    import io
    import backend.main as backend_main

    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p3sAAAAASUVORK5CYII="
    )
    with TestClient(app, base_url="http://127.0.0.1") as client:
        page = client.get("/")
        token = re.search(r'<meta name="jarvis-token" content="([^"]+)"', page.text).group(1)
        headers = {"X-Jarvis-Token": token}
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        missing_key = client.post("/api/images/generate", headers=headers, json={
            "prompt": "Una ilustración técnica de un robot asistente.",
        })
        assert missing_key.status_code == 503

        monkeypatch.setenv("OPENAI_API_KEY", "test-key-never-real")
        captured = {}

        def fake_urlopen(request, timeout=0):
            captured["url"] = request.full_url
            captured["timeout"] = timeout
            captured["body"] = request.data
            captured["authorization"] = request.get_header("Authorization")
            return io.BytesIO((
                '{"data":[{"b64_json":"' + base64.b64encode(png).decode("ascii") + '"}]}'
            ).encode("utf-8"))

        monkeypatch.setattr(backend_main, "urlopen", fake_urlopen)
        generated = client.post("/api/images/generate", headers=headers, json={
            "prompt": "Una ilustración técnica de un robot asistente.",
            "model": "gpt-image-2.5-flare", "size": "1024x1024", "quality": "high",
        })
        assert generated.status_code == 201, generated.text
        payload = generated.json()
        assert payload["status"] == "generated"
        assert captured["url"] == "https://api.openai.com/v1/images/generations"
        assert captured["authorization"] == "Bearer test-key-never-real"
        image_response = client.get(payload["url"])
        assert image_response.status_code == 200
        assert image_response.content == png
        assert image_response.headers["content-type"].startswith("image/png")


def test_image_generation_rejects_invalid_models_and_paths():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        page = client.get("/")
        token = re.search(r'<meta name="jarvis-token" content="([^"]+)"', page.text).group(1)
        response = client.post("/api/images/generate", headers={"X-Jarvis-Token": token}, json={
            "prompt": "Una imagen suficientemente descriptiva.", "model": "untrusted-model",
        })
        assert response.status_code == 422
        assert client.get("/api/generated-images/../../etc/passwd").status_code in {404, 405}


def test_background_service_treats_degraded_http_health_as_alive(monkeypatch):
    import io
    import json
    import urllib.error
    import background_service

    payload = json.dumps({"status": "degraded", "version": "6.8.0", "pid": 7321}).encode("utf-8")
    def fake_urlopen(request, timeout=0):
        raise urllib.error.HTTPError(request.full_url, 503, "degraded", {}, io.BytesIO(payload))

    monkeypatch.setattr(background_service.urllib.request, "urlopen", fake_urlopen)
    assert background_service._health(8000)["pid"] == 7321


def test_67_workspace_surfaces_image_generation_and_background_controls():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        page = client.get("/")
        assert page.status_code == 200
        for element_id in (
            "skill-image-prompt", "skill-image-model", "skill-image-size",
            "skill-image-quality", "btn-skill-image", "skill-image-preview",
            "background-status", "attachment-input",
        ):
            assert f'id="{element_id}"' in page.text
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    assert (root / "start_background.bat").exists()
    assert (root / "stop_background.bat").exists()
    assert (root / "install_background_startup.bat").exists()
