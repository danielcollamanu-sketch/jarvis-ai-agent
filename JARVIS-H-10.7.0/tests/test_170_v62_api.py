"""v62 — API pública v1 (claves dedicadas) + pool de workers de jobs.

La API v1 se protege con JARVIS_API_KEYS (X-API-Key o Bearer) solo en
/api/v1/*; sin claves configuradas sigue el modelo local histórico,
y el token maestro JARVIS_API_TOKEN también la protege. El JobWorker
pasa a pool (workers 1..8) apoyado en el claim transaccional de la
cola, sin duplicar ejecuciones.
"""
import time

from fastapi.testclient import TestClient

from backend.main import app
from core.ops.middleware import configured_api_keys
from core.runtime.hybrid_runtime import JobWorker, PersistentJobQueue


def test_api_keys_parsing(monkeypatch):
    monkeypatch.setenv("JARVIS_API_KEYS", " k1, k2 ,,k1 ,")
    assert configured_api_keys() == ["k1", "k2"]
    monkeypatch.setenv("JARVIS_API_KEYS", "")
    assert configured_api_keys() == []


def test_v1_health_open_without_keys(monkeypatch):
    monkeypatch.delenv("JARVIS_API_KEYS", raising=False)
    monkeypatch.delenv("JARVIS_API_TOKEN", raising=False)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        r = client.get("/api/v1/health")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["status"] == "ok" and body["api_version"] == "v1"
        assert body["jobs"]["workers"] >= 1


def test_v1_requires_key_when_configured(monkeypatch):
    monkeypatch.setenv("JARVIS_API_KEYS", "secreta-v62")
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get("/api/v1/capabilities").status_code == 401
        assert client.get("/api/v1/capabilities",
                          headers={"X-API-Key": "mala"}).status_code == 401
        ok = client.get("/api/v1/capabilities", headers={"X-API-Key": "secreta-v62"})
        assert ok.status_code == 200, ok.text
        body = ok.json()
        assert body["skills_total"] == 268 and body["skills_safe"] == 266
        bearer = client.get("/api/v1/capabilities",
                            headers={"Authorization": "Bearer secreta-v62"})
        assert bearer.status_code == 200


def test_v1_chat_and_job_with_key(monkeypatch):
    monkeypatch.setenv("JARVIS_API_KEYS", "secreta-v62")
    headers = {"X-API-Key": "secreta-v62"}
    with TestClient(app, base_url="http://127.0.0.1") as client:
        chat = client.post("/api/v1/chat", headers=headers,
                           json={"message": "calcula 6*7"})
        assert chat.status_code == 200, chat.text
        assert "42" in chat.json()["response"]

        job = client.post("/api/v1/jobs", headers=headers,
                          json={"skill_id": "calculator",
                                "arguments": {"expression": "6*7"}})
        assert job.status_code == 202, job.text
        job_id = job.json()["job"]["job_id"]
        deadline = time.time() + 15
        current = {}
        while time.time() < deadline:
            current = client.get(f"/api/v1/jobs/{job_id}", headers=headers).json()["job"]
            if current["status"] in ("succeeded", "failed"):
                break
            time.sleep(0.25)
        assert current["status"] == "succeeded", current
        assert "42" in str(current.get("result"))


def test_job_worker_pool_clamps_and_runs(tmp_path):
    queue = PersistentJobQueue(tmp_path / "jobs.db", allowed_skills={"echo"})
    assert JobWorker(None, lambda a, b: {}, lambda: False, workers=99).workers == 8
    assert JobWorker(None, lambda a, b: {}, lambda: False, workers=0).workers == 1
    worker = JobWorker(queue, lambda skill_id, arguments: {"echo": arguments},
                       lambda: False, workers=2)
    assert worker.workers == 2
    worker.start()
    try:
        job = queue.enqueue("echo", {"hola": "mundo"})
        worker.notify()
        deadline = time.time() + 10
        current = {}
        while time.time() < deadline:
            current = queue.get(job["job_id"])
            if current["status"] in ("succeeded", "failed"):
                break
            time.sleep(0.1)
        assert current["status"] == "succeeded", current
        assert current["result"] == {"echo": {"hola": "mundo"}}
    finally:
        assert worker.stop(timeout=5)
