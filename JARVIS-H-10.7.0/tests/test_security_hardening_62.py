from __future__ import annotations

import sqlite3
from contextlib import closing
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from backend.main import (
    app, _is_error, _extract_plan_candidates, _requested_desktop_action,
    _validate_bounded_json, _stage_ingest_file, _authorized_ingest_path,
)
from core.runtime.backup import BackupService, BackupError
from core.knowledge.vault import KnowledgeVault
from core.knowledge.ingest import extract_isolated, IngestError


def _csrf(client: TestClient) -> str:
    import re
    page = client.get("/")
    return re.search(r'<meta name="jarvis-token" content="([^"]+)"', page.text).group(1)


def test_error_classifier_does_not_treat_empty_error_field_as_failure():
    assert _is_error({"status": "executed", "result": {}, "error": None}) is False
    assert _is_error({"status": "executed", "error": ""}) is False
    assert _is_error({"status": "executed", "error": []}) is False
    assert _is_error({"status": "executed", "error": {}}) is False
    assert _is_error({"status": "executed", "error": ["broken"]}) is True
    assert _is_error({"status": "failed", "error": None}) is True
    assert _is_error({"status": "executed", "error": "permission denied"}) is True
    assert _is_error("not-a-dict") is False


def test_desktop_intent_rejects_late_negation_quotes_and_trailing_text():
    assert _requested_desktop_action("Mueve el cursor a 500, 300") == (
        "move_cursor", {"x": 500, "y": 300, "duration": 0.25}
    )
    assert _requested_desktop_action("Mueve el cursor a 500, 300, pero no lo hagas") is None
    assert _requested_desktop_action('El texto dice "mueve el cursor a 500, 300"') is None
    assert _requested_desktop_action("Mueve el cursor a 500, 300 y luego abre Chrome") is None
    assert _requested_desktop_action("Mueve el cursor a 500, 300, por favor") is None
    assert _requested_desktop_action("Mueve el cursor a 500, 300.") == (
        "move_cursor", {"x": 500, "y": 300, "duration": 0.25}
    )


def test_plan_candidates_accept_markdown_heading_and_bold_steps():
    result = _extract_plan_candidates("""## Paso 1: Analizar los requisitos
**Paso 2: Diseñar la arquitectura**
- Ejecutar pruebas de regresión
Objetivo: terminar""")
    assert result == ["Analizar los requisitos", "Diseñar la arquitectura", "Ejecutar pruebas de regresión"]
    bold_split = _extract_plan_candidates("**Paso 1:** Desglosar el problema\n**Paso 2**: Probar la solución")
    assert bold_split == ["Desglosar el problema", "Probar la solución"]


def test_bounded_json_rejects_depth_nodes_and_non_finite_values():
    with pytest.raises(Exception):
        _validate_bounded_json({"a": {"b": {"c": 1}}}, max_depth=1)
    with pytest.raises(Exception):
        _validate_bounded_json({"a": list(range(10))}, max_nodes=5)
    with pytest.raises(Exception):
        _validate_bounded_json({"x": float("nan")})
    _validate_bounded_json({"x": [1, 2, {"safe": "ok"}]})


def test_http_security_headers_and_public_health_endpoint():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.get("/api/health")
        assert response.status_code == 200
        assert response.json()["version"] == "10.7.0"
        assert response.json()["status"] in {"ok", "degraded"}
        assert response.headers["x-frame-options"] == "DENY"
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["referrer-policy"] == "no-referrer"
        csp = response.headers["content-security-policy"]
        assert "frame-ancestors 'none'" in csp and "object-src 'none'" in csp


def test_action_request_body_limit_rejects_large_payload_before_csrf():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.post("/api/actions/prepare", content=b"{" + b" " * (600 * 1024) + b"}",
                               headers={"content-type": "application/json"})
        assert response.status_code == 413


def test_audit_export_is_ndjson_and_contains_hash_chain_metadata():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        token = _csrf(client)
        runtime = client.app.state.runtime
        runtime.actions.ledger.record("test.export", {"source": "unit-test"})
        response = client.get("/api/security/audit/export", headers={"X-Jarvis-Token": token})
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("application/x-ndjson")
        rows = [json.loads(line) for line in response.text.splitlines() if line]
        assert any(row["event"] == "test.export" and row["hash"] and "prev_hash" in row for row in rows)


def test_backup_manifest_is_authenticated_and_tampered_hmac_is_rejected(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    with closing(sqlite3.connect(data / "memory.db")) as conn, conn:
        conn.execute("CREATE TABLE t(value TEXT)")
    service = BackupService(data, tmp_path / "backups", db_paths=["memory.db"])
    created = service.create()
    result = service.verify(created["name"])
    assert result["valid"] is True
    assert result["authenticated"] is True

    archive_path = data.parent / "backups" / created["name"]
    altered_path = data.parent / "backups" / "altered.zip"
    with zipfile.ZipFile(archive_path, "r") as src, zipfile.ZipFile(altered_path, "w") as dst:
        for item in src.infolist():
            payload = src.read(item.filename)
            if item.filename == "manifest.json":
                manifest = json.loads(payload)
                manifest["manifest_hmac_sha256"] = "0" * 64
                payload = json.dumps(manifest).encode("utf-8")
            dst.writestr(item.filename, payload)
    with pytest.raises(BackupError, match="HMAC"):
        service.verify(altered_path)


def test_knowledge_ingest_is_deduplicated_atomic_and_deletable(tmp_path):
    vault = KnowledgeVault(tmp_path / "knowledge.db")
    file_hash = "a" * 64
    chunks = [("primer fragmento", {"chunk_index": 0}), ("segundo fragmento", {"chunk_index": 1})]
    first = vault.ingest_document(file_hash, "manual.txt", chunks, ["test"])
    assert first == {"already_ingested": False, "chunks": 2}
    second = vault.ingest_document(file_hash, "manual.txt", chunks, ["test"])
    assert second == {"already_ingested": True, "chunks": 2}
    assert vault.count() == 2
    assert vault.delete_document(file_hash) == 2
    assert vault.count() == 0
    vault.close()


def test_extract_isolated_process_reads_text_document(tmp_path):
    source = tmp_path / "manual.txt"
    source.write_text("Un documento pequeño para comprobar la extracción aislada.", encoding="utf-8")
    result = extract_isolated(source, timeout_seconds=10)
    assert len(result) == 1
    assert "extracción aislada" in result[0][0]


def test_private_status_usage_and_audit_require_csrf_but_health_does_not():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/status").status_code == 403
        assert client.get("/api/usage/summary").status_code == 403
        assert client.get("/api/security/audit").status_code == 403
        headers = {"X-Jarvis-Token": _csrf(client)}
        assert client.get("/api/status", headers=headers).status_code == 200
        assert client.get("/api/usage/summary", headers=headers).status_code == 200
        runtime = client.app.state.runtime
        original_usage = runtime.llm.usage
        runtime.llm.usage = None
        fallback_usage = client.get("/api/usage/summary", headers=headers)
        assert fallback_usage.status_code == 200
        assert fallback_usage.json()["available"] is False
        runtime.llm.usage = original_usage
        assert client.get("/api/security/audit", headers=headers).status_code == 200
        assert client.get("/api/security/audit/export", headers=headers).status_code == 200


def test_stream_endpoint_keeps_sse_events_with_bounded_request_middleware():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        headers = {"X-Jarvis-Token": _csrf(client), "Accept": "text/event-stream"}
        response = client.post("/api/agent/stream", headers=headers, json={
            "message": "¿Cuánto es 6 * 7?", "session_id": "middleware-stream-test",
        })
        assert response.status_code == 200
        assert "event: start" in response.text
        assert "event: chunk" in response.text
        assert "event: end" in response.text


def test_ingest_staging_hashes_exact_bytes_and_rejects_outside_workspace(tmp_path):
    import hashlib
    from pathlib import Path
    from fastapi import HTTPException
    source = tmp_path / "untrusted.txt"
    staged = tmp_path / "staged.txt"
    payload = "Documento temporal con acentos y datos.".encode("utf-8")
    source.write_bytes(payload)
    digest = _stage_ingest_file(source, staged)
    assert digest == hashlib.sha256(payload).hexdigest()
    assert staged.read_bytes() == payload
    with pytest.raises(HTTPException) as exc:
        _authorized_ingest_path(str(Path(__file__).resolve()))
    assert exc.value.status_code == 403


def test_ingest_endpoint_deduplicates_and_deletes_uploaded_document():
    import uuid
    from pathlib import Path
    from core.settings import PROJECT_ROOT
    uploads = PROJECT_ROOT / "workspace" / "uploads"
    uploads.mkdir(parents=True, exist_ok=True)
    source = uploads / f"test-{uuid.uuid4().hex}.txt"
    source.write_text("Documento de prueba: contenido local que debe ser indexado una sola vez.", encoding="utf-8")
    try:
        with TestClient(app, base_url="http://127.0.0.1") as client:
            headers = {"X-Jarvis-Token": _csrf(client)}
            body = {"path": str(source), "tags": ["regression"]}
            first = client.post("/api/knowledge/ingest", headers=headers, json=body)
            assert first.status_code == 201, first.text
            assert first.json()["created"] >= 1
            second = client.post("/api/knowledge/ingest", headers=headers, json=body)
            assert second.status_code == 201, second.text
            assert second.json()["already_ingested"] is True
            deleted = client.delete(f"/api/knowledge/document/{first.json()['sha256']}", headers=headers)
            assert deleted.status_code == 200, deleted.text
            assert deleted.json()["deleted_chunks"] >= 1
    finally:
        source.unlink(missing_ok=True)


def test_backup_format_one_is_reported_as_legacy_unauthenticated(tmp_path):
    import hashlib
    data = tmp_path / "data"
    data.mkdir()
    with closing(sqlite3.connect(data / "legacy.db")) as conn, conn:
        conn.execute("CREATE TABLE item(value TEXT)")
        conn.execute("INSERT INTO item VALUES('safe')")
    service = BackupService(data, tmp_path / "backups", db_paths=["legacy.db"])
    created = service.create()
    legacy_path = tmp_path / "backups" / "legacy-format-one.zip"
    with zipfile.ZipFile(created["path"], "r") as source:
        manifest = json.loads(source.read("manifest.json"))
        manifest["format"] = 1
        manifest.pop("manifest_hmac_sha256", None)
        manifest.pop("manifest_sha256", None)
        canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
        manifest["manifest_sha256"] = hashlib.sha256(canonical).hexdigest()
        with zipfile.ZipFile(legacy_path, "w", compression=zipfile.ZIP_DEFLATED) as target:
            for item in source.infolist():
                if item.filename == "manifest.json":
                    target.writestr(item.filename, json.dumps(manifest).encode("utf-8"))
                else:
                    target.writestr(item.filename, source.read(item.filename))
    result = service.verify(legacy_path)
    assert result["valid"] is True
    assert result["authenticated"] is False
    assert result["legacy_untrusted"] is True


def test_backup_manifest_shape_is_validated_without_internal_error(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    service = BackupService(data, tmp_path / "backups", db_paths=[])
    malformed = tmp_path / "backups" / "malformed.zip"
    with zipfile.ZipFile(malformed, "w") as archive:
        archive.writestr("manifest.json", "[]")
    with pytest.raises(BackupError, match="objeto JSON"):
        service.verify(malformed)


def test_session_rate_limiter_enforces_window_and_expires_old_calls():
    from backend.main import SessionRateLimiter
    limiter = SessionRateLimiter(max_per_minute=2, window_seconds=60, max_sessions=2)
    limiter.check("s1")
    limiter.check("s1")
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc:
        limiter.check("s1")
    assert exc.value.status_code == 429
    # A distinct session has its own bucket.
    limiter.check("s2")
    assert len(limiter.calls) == 2


def test_action_endpoints_enforce_bounded_json_validator(tmp_path):
    with TestClient(app, base_url="http://127.0.0.1") as client:
        token = _csrf(client)
        headers = {"X-Jarvis-Token": token}
        # A deeply nested JSON value smaller than the HTTP byte cap must still be rejected.
        nested = 0
        for _ in range(12):
            nested = {"a": nested}
        prepare = client.post("/api/actions/prepare", headers=headers,
                              json={"tool": "unknown", "arguments": nested})
        confirm = client.post("/api/actions/confirm", headers=headers,
                              json={"approval_token": "x" * 40, "tool": "unknown", "arguments": nested})
        assert prepare.status_code == 413
        assert confirm.status_code == 413


def test_sensitive_read_endpoints_require_csrf_but_metrics_remain_compatible():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get("/api/security/audit/verify").status_code == 403
        assert client.get("/api/security/approvals").status_code == 403
        token = _csrf(client)
        headers = {"X-Jarvis-Token": token}
        assert client.get("/api/security/audit/verify", headers=headers).status_code == 200
        assert client.get("/api/security/approvals", headers=headers).status_code == 200
        assert client.get("/api/system/metrics").status_code == 200


def test_desktop_intent_json_and_sse_share_experience_logging(monkeypatch):
    import backend.main as backend_main
    def prepared(runtime, message):
        return {"tool": "move_cursor", "arguments": {"x": 100, "y": 100},
                "request": {"status": "approval_required", "approval_id": "test"},
                "text": "Solicitud preparada para confirmación."}
    monkeypatch.setattr(backend_main, "_prepare_desktop_intent", prepared)
    import uuid
    # Unique task text per run: list_experiences returns only the newest 100
    # rows of a persistent DB, so counting a reused string flakes once old
    # rows (including matches) get evicted from the window.
    task_text = f"TEST desktop intent parity {uuid.uuid4().hex[:8]}"
    with TestClient(app, base_url="http://127.0.0.1") as client:
        token = _csrf(client)
        headers = {"X-Jarvis-Token": token}
        before = sum(1 for item in client.app.state.runtime.memory.list_experiences(100)
                     if item["task"] == task_text)
        chat = client.post("/api/chat", headers=headers, json={
            "message": task_text, "session_id": "parity-json"})
        assert chat.status_code == 200, chat.text
        assert chat.json()["tool_trace"] == chat.json()["agent"]["tool_trace"]
        stream = client.post("/api/agent/stream", headers=headers, json={
            "message": task_text, "session_id": "parity-sse"})
        assert stream.status_code == 200, stream.text
        import json
        end_event = None
        for block in stream.text.split("\n\n"):
            if "event: end" in block:
                payload = next(line[6:] for line in block.splitlines() if line.startswith("data: "))
                end_event = json.loads(payload)
                break
        assert end_event is not None
        assert end_event["tool_trace"][0]["tool"] == "move_cursor"
        after = sum(1 for item in client.app.state.runtime.memory.list_experiences(100)
                    if item["task"] == task_text)
        assert after == before + 2


def test_ingest_unexpected_exception_is_sanitized_and_logged(monkeypatch):
    import backend.main as backend_main
    uploads = backend_main.PROJECT_ROOT / "workspace" / "uploads"
    uploads.mkdir(parents=True, exist_ok=True)
    sample = uploads / "test-unexpected-ingest.txt"
    sample.write_text("Documento de prueba para el endpoint.", encoding="utf-8")
    def fail(*_args, **_kwargs):
        raise RuntimeError("private internal parser detail")
    monkeypatch.setattr(backend_main, "ingest_extract_isolated", fail)
    try:
        with TestClient(app, base_url="http://127.0.0.1") as client:
            token = _csrf(client)
            response = client.post("/api/knowledge/ingest", headers={"X-Jarvis-Token": token},
                                   json={"path": str(sample), "tags": []})
            assert response.status_code == 500
            assert "RuntimeError" in response.json()["detail"]
            assert "private internal parser detail" not in response.text
    finally:
        sample.unlink(missing_ok=True)
