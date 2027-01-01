from __future__ import annotations

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import pytest
from fastapi import HTTPException

from core.memory.memory_engine import MemoryEngine
from core.runtime.process_lock import RuntimeProcessLock, ProcessLockError
from core.runtime.backup import BackupService, BackupError
from backend.main import SessionRateLimiter


def test_process_lock_prevents_second_runtime_and_releases(tmp_path):
    path = tmp_path / ".jarvis-runtime.lock"
    first = RuntimeProcessLock(path)
    second = RuntimeProcessLock(path)
    first.acquire()
    try:
        with pytest.raises(ProcessLockError):
            second.acquire()
    finally:
        first.release()
    second.acquire()
    second.release()


def test_backup_restore_requires_valid_hmac_and_creates_pre_restore_copy(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    db_path = data / "memory.db"
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute("CREATE TABLE notes(value TEXT)")
        db.execute("INSERT INTO notes VALUES('original')")
    service = BackupService(data, tmp_path / "backups", db_paths=["memory.db"])
    source = service.create()
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute("UPDATE notes SET value='changed'")
    result = service.restore(source["name"])
    with closing(sqlite3.connect(db_path)) as db, db:
        value = db.execute("SELECT value FROM notes").fetchone()[0]
    assert value == "original"
    assert result["restart_required"] is True
    assert result["authenticated"] is True
    assert result["restored_files"] == ["memory.db"]
    prior = service.verify(result["pre_restore_backup"])
    assert prior["valid"] is True and prior["authenticated"] is True


def test_backup_restore_rejects_unsigned_legacy(tmp_path):
    import json
    import zipfile
    data = tmp_path / "data"
    data.mkdir()
    with closing(sqlite3.connect(data / "memory.db")) as db, db:
        db.execute("CREATE TABLE t(value TEXT)")
    service = BackupService(data, tmp_path / "backups", db_paths=["memory.db"])
    created = service.create()
    archive_path = Path(created["path"])
    legacy_path = archive_path.parent / "legacy.zip"
    with zipfile.ZipFile(archive_path, "r") as src, zipfile.ZipFile(legacy_path, "w") as dst:
        for item in src.infolist():
            raw = src.read(item.filename)
            if item.filename == "manifest.json":
                manifest = json.loads(raw)
                manifest["format"] = 1
                manifest.pop("manifest_hmac_sha256", None)
                manifest.pop("manifest_sha256", None)
                canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
                import hashlib
                manifest["manifest_sha256"] = hashlib.sha256(canonical).hexdigest()
                raw = json.dumps(manifest).encode()
            dst.writestr(item.filename, raw)
    with pytest.raises(BackupError, match="autenticados"):
        service.restore("legacy.zip")


def test_pinned_sessions_survive_opt_in_retention_cleanup(tmp_path):
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    memory.add_message("stale", "user", "old message", "default")
    memory.add_message("keep", "user", "pinned message", "default")
    with closing(sqlite3.connect(memory.db_path)) as db, db:
        db.execute("UPDATE conversation_context SET timestamp='2000-01-01T00:00:00.000Z'")
    assert memory.pin_session("keep", "default", True) is True
    cleaned = memory.cleanup_sessions(older_than_days=30)
    assert cleaned["deleted_sessions"] == 1
    sessions = memory.list_sessions(profile_id="default")
    assert len(sessions) == 1 and sessions[0]["session_id"] == "keep"
    assert sessions[0]["pinned"] is True
    assert memory.pin_session("keep", "default", False) is True
    cleaned_again = memory.cleanup_sessions(older_than_days=30)
    assert cleaned_again["deleted_sessions"] == 1
    assert memory.list_sessions(profile_id="default") == []
    memory.close()


def test_session_rate_limiter_is_thread_safe_under_contention():
    limiter = SessionRateLimiter(max_per_minute=7, max_sessions=50)
    def attempt(_):
        try:
            limiter.check("127.0.0.1")
            return True
        except HTTPException as exc:
            assert exc.status_code == 429
            return False
    with ThreadPoolExecutor(max_workers=24) as pool:
        outcomes = list(pool.map(attempt, range(80)))
    assert sum(outcomes) == 7


def test_fastapi_chat_pipeline_handles_concurrent_sessions(monkeypatch):
    import time
    from concurrent.futures import ThreadPoolExecutor
    from fastapi.testclient import TestClient
    import re
    from backend.main import app
    from core.brain.agent import AgentReply

    with TestClient(app, base_url="http://127.0.0.1") as client:
        page = client.get("/")
        token = re.search(r'<meta name="jarvis-token" content="([^"]+)"', page.text).group(1)
        runtime = client.app.state.runtime
        def fake_respond(message, session_id="default", task_type="conversation", model=None,
                         explicitly_saved=None, profile_id="default"):
            time.sleep(0.01)
            return AgentReply(response=f"OK:{session_id}", duration_ms=10, memory_used=False,
                              retrieved_items=0, model="test-model", tool_trace=[])
        monkeypatch.setattr(runtime.agent, "respond", fake_respond)
        def send(index):
            return client.post("/api/chat", headers={"X-Jarvis-Token": token}, json={
                "message": f"concurrent probe {index}", "session_id": f"concurrent-{index}"})
        with ThreadPoolExecutor(max_workers=8) as pool:
            responses = list(pool.map(send, range(8)))
        assert all(response.status_code == 200 for response in responses)
        assert {response.json()["response"] for response in responses} == {
            f"OK:concurrent-{index}" for index in range(8)
        }


def test_public_health_reports_degraded_state_when_core_check_fails(monkeypatch):
    import backend.main as backend_main
    from fastapi.testclient import TestClient
    monkeypatch.setattr(backend_main, "build_diagnostics", lambda _runtime: {
        "healthy": False, "uptime_seconds": 4,
        "components": {"job_worker": False, "reminder_scheduler": True},
        "audit": {"actions_intact": True, "jobs_intact": False},
        "databases": {"memory": {"status": "error"}},
    })
    with TestClient(backend_main.app, base_url="http://127.0.0.1") as client:
        response = client.get("/api/health")
        assert response.status_code == 503
        assert response.json()["status"] == "degraded"
        assert response.json()["version"] == "10.7.0"
        assert response.json()["components"]["audit_integrity"] is False


def test_web_runtime_holds_exclusive_data_lock():
    import re
    from fastapi.testclient import TestClient
    from backend.main import app, PROJECT_ROOT
    lock_path = PROJECT_ROOT / "data" / ".jarvis-runtime.lock"
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get("/api/health").status_code in {200, 503}
        with pytest.raises(ProcessLockError):
            RuntimeProcessLock(lock_path).acquire()
    # Once lifespan shuts down, offline restore tooling can acquire the same lock.
    probe = RuntimeProcessLock(lock_path)
    probe.acquire()
    probe.release()


def test_chat_ip_limiter_cannot_be_bypassed_with_new_session_ids(monkeypatch):
    import re
    from fastapi.testclient import TestClient
    import backend.main as backend_main
    from core.brain.agent import AgentReply
    monkeypatch.setattr(backend_main, "CHAT_IP_RATE_LIMITER", SessionRateLimiter(max_per_minute=2))
    with TestClient(backend_main.app, base_url="http://127.0.0.1") as client:
        token = re.search(r'<meta name="jarvis-token" content="([^"]+)"', client.get("/").text).group(1)
        runtime = client.app.state.runtime
        monkeypatch.setattr(runtime.agent, "respond", lambda message, session_id="default", task_type="conversation",
                            model=None, explicitly_saved=None, profile_id="default":
                            AgentReply(response="ok", duration_ms=0, memory_used=False,
                                       retrieved_items=0, model="test", tool_trace=[]))
        def send(i):
            return client.post("/api/chat", headers={"X-Jarvis-Token": token}, json={
                "message": f"ip cap test {i}", "session_id": f"unique-session-{i}"})
        first = send(1)
        second = send(2)
        third = send(3)
        assert first.status_code == 200 and second.status_code == 200
        assert third.status_code == 429


def test_restore_failure_rolls_back_to_pre_restore_database(tmp_path, monkeypatch):
    import core.runtime.backup as backup_module
    data = tmp_path / "data"
    data.mkdir()
    db_path = data / "memory.db"
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute("CREATE TABLE notes(value TEXT)")
        db.execute("INSERT INTO notes VALUES('backup-state')")
    service = BackupService(data, tmp_path / "backups", db_paths=["memory.db"])
    source = service.create()
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute("UPDATE notes SET value='live-state'")

    real_replace = backup_module.os.replace
    failed = {"value": False}
    def fail_first_install(src, dst):
        if not failed["value"] and "stage" in str(src) and str(dst).endswith("memory.db"):
            failed["value"] = True
            raise OSError("simulated install failure")
        return real_replace(src, dst)
    monkeypatch.setattr(backup_module.os, "replace", fail_first_install)
    with pytest.raises(BackupError, match="estado previo fue recuperado"):
        service.restore(source["name"])
    with closing(sqlite3.connect(db_path)) as db, db:
        restored_value = db.execute("SELECT value FROM notes").fetchone()[0]
    assert restored_value == "live-state"
