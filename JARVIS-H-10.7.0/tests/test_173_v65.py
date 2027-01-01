"""v65 — la IA aprende: ranking con recencia, memoria declarativa, caché
offline, feedback/skills/streaming en la API v1 y usage_insights.
"""
import json
import time
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from core.brain.llm_manager import LLMManager
from core.brain.tools import SAFE_AGENT_SKILLS
from core.memory.memory_engine import MemoryEngine
from core.skills import registry as registry_module
from core.skills.registry import SkillRegistry


def _run(skill_id, args):
    return SkillRegistry().run(skill_id, args)["result"]


def _open_client(monkeypatch):
    monkeypatch.delenv("JARVIS_API_KEYS", raising=False)
    monkeypatch.delenv("JARVIS_API_TOKEN", raising=False)
    return TestClient(app, base_url="http://127.0.0.1")


# ---------------------------------------------------------------- catálogo
def test_catalog_268_266():
    ids = {s["id"] for s in SkillRegistry().list_skills()}
    assert len(ids) == 268
    assert len(ids & SAFE_AGENT_SKILLS) == 266
    assert ids - SAFE_AGENT_SKILLS == {"secure_token", "task_create"}
    assert "usage_insights" in SAFE_AGENT_SKILLS


# ------------------------------------------------------------ memoria que aprende
def test_memory_learns_declared_facts(tmp_path):
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    learned = memory.learn_from_message("Hola, me llamo Ana García y tengo 30 años")
    assert "El usuario se llama Ana García" in learned
    assert "El usuario tiene 30 años" in learned
    assert any("Ana García" in f for f in memory.get_facts("Ana"))
    assert memory.learn_from_message("vivo en Lima, Perú") == ["El usuario vive en Lima, Perú"]
    assert memory.learn_from_message("mi color favorito es el azul") == [
        "Preferencia del usuario: su color favorito es el azul"]


def test_memory_learning_ignores_greetings_and_secrets(tmp_path):
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    assert memory.learn_from_message("Hola, ¿cómo estás?") == []
    learned = memory.learn_from_message("me llamo Ana y mi api_key=abc123456")
    assert learned == ["El usuario se llama Ana"]
    assert not any("api_key" in f for f in memory.get_facts("api_key"))


# ------------------------------------------------------------------ caché
def test_offline_reply_cache():
    manager = object.__new__(LLMManager)
    first = manager._cached_offline("cuantos fahrenheit son 212 grados", "fake-model")
    second = manager._cached_offline("cuantos fahrenheit son 212 grados", "fake-model")
    assert first == second and "413" in first
    assert len(manager._local_cache) == 1
    manager._cached_offline("qué hora es en Tokio", "fake-model")
    assert len(manager._local_cache) == 1  # las preguntas de hora no se cachean


# ------------------------------------------------------- ranking que aprende
def _calculator_score(tmp_path, monkeypatch, row):
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "skill_evolution.json").write_text(
        json.dumps({"skills": {"calculator": row}}), encoding="utf-8")
    monkeypatch.setattr(registry_module, "PROJECT_ROOT", tmp_path)
    registry = SkillRegistry()
    ranking = registry.rank_skills("calcula el área y suma estos números",
                                   allowed_ids=SAFE_AGENT_SKILLS)
    return next(r["score"] for r in ranking if r["skill_id"] == "calculator")


def _base_row(**overrides):
    row = {
        "uses": 10, "successes": 9, "failures": 1, "avg_ms": 5.0,
        "helpful": 0, "unhelpful": 0, "feedback_count": 0,
        "success_rate": 0.9,
        "last_used": datetime.now().astimezone().isoformat(timespec="seconds"),
        "recent_outcomes": [True] * 10,
    }
    row.update(overrides)
    return row


def test_ranking_weights_recent_outcomes(tmp_path, monkeypatch):
    good = _calculator_score(tmp_path, monkeypatch, _base_row())
    bad_recent = _calculator_score(
        tmp_path, monkeypatch, _base_row(recent_outcomes=[False] * 10))
    assert bad_recent < good


def test_ranking_cools_down_stale_skills(tmp_path, monkeypatch):
    fresh = _calculator_score(tmp_path, monkeypatch, _base_row())
    stale_iso = (datetime.now().astimezone() - timedelta(days=100)).isoformat(timespec="seconds")
    stale = _calculator_score(tmp_path, monkeypatch, _base_row(last_used=stale_iso))
    assert stale < fresh


# ------------------------------------------------------------- skill insights
def test_usage_insights_skill():
    out = _run("usage_insights", {"limit": 5})
    assert isinstance(out["total_uses"], int) and out["total_uses"] >= 0
    assert isinstance(out["top_used"], list) and len(out["top_used"]) <= 5
    assert out["suggestions"]


# ------------------------------------------------------------------ API v1
def test_v1_feedback_teaches_and_stats(monkeypatch):
    with _open_client(monkeypatch) as client:
        before = client.get("/api/v1/learning/stats").json()
        r = client.post("/api/v1/feedback", json={
            "session_id": "v65-test", "user_input": "hola",
            "assistant_output": "buenas", "rating": 5,
            "skill_ids": ["calculator"], "task_type": "conversation"})
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["status"] == "saved" and body["model_weights_changed"] is False
        assert "calculator" in body["skill_feedback"].get("updated", [])
        after = client.get("/api/v1/learning/stats").json()
        assert after["total_examples"] >= before["total_examples"] + 1
        examples = client.get("/api/v1/learning/examples", params={"limit": 3}).json()
        assert examples["examples"]


def test_v1_learning_example_add(monkeypatch):
    with _open_client(monkeypatch) as client:
        r = client.post("/api/v1/learning/examples", json={
            "user_input": "capital de Francia", "ideal_output": "París.",
            "task_type": "conversation"})
        assert r.status_code == 201, r.text
        assert r.json()["learning_mode"] == "supervised_retrieval"


def test_v1_skills_endpoint_filters(monkeypatch):
    with _open_client(monkeypatch) as client:
        found = client.get("/api/v1/skills", params={"q": "totp"}).json()
        assert any(s["id"] == "totp_generator" for s in found["skills"])
        math_only = client.get("/api/v1/skills", params={"category": "Matemáticas"}).json()
        assert math_only["total"] >= 5
        assert all(s["category"] == "Matemáticas" for s in math_only["skills"])
        excluded = client.get("/api/v1/skills", params={"safe_only": "true", "q": "secure_token"}).json()
        assert excluded["total"] == 0  # la excluida nunca aparece como segura
        learned_skill = client.get("/api/v1/skills", params={"safe_only": "true", "q": "usage_insights"}).json()
        assert any(s["id"] == "usage_insights" for s in learned_skill["skills"])
        page = client.get("/api/v1/skills", params={"limit": 2, "offset": 0}).json()
        assert page["count"] == 2 and page["total"] > 2


def test_v1_chat_stream_sse(monkeypatch):
    with _open_client(monkeypatch) as client:
        with client.stream("POST", "/api/v1/chat/stream",
                           json={"message": "calcula 6*7"}) as response:
            assert response.status_code == 200, response.text if hasattr(response, "text") else ""
            assert "text/event-stream" in response.headers.get("content-type", "")
            body = "".join(response.iter_text())
    assert "42" in body
    assert "event:" in body


def test_v1_jobs_offset_pagination(monkeypatch):
    with _open_client(monkeypatch) as client:
        created_ids = set()
        for _ in range(3):
            created = client.post("/api/v1/jobs", json={
                "skill_id": "calculator", "arguments": {"expression": "6*7"}})
            assert created.status_code == 202, created.text
            created_ids.add(created.json()["job"]["job_id"])
        deadline = time.time() + 30
        while time.time() < deadline:
            listed = client.get("/api/v1/jobs", params={
                "status": "succeeded", "limit": 10}).json()["jobs"]
            if created_ids <= {j["job_id"] for j in listed}:
                break
            time.sleep(0.2)
        page1 = client.get("/api/v1/jobs", params={
            "status": "succeeded", "limit": 2, "offset": 0}).json()["jobs"]
        page2 = client.get("/api/v1/jobs", params={
            "status": "succeeded", "limit": 2, "offset": 2}).json()["jobs"]
        ids1 = {j["job_id"] for j in page1}
        ids2 = {j["job_id"] for j in page2}
        assert len(page1) == 2 and ids1.isdisjoint(ids2)
        assert created_ids <= (ids1 | ids2)
