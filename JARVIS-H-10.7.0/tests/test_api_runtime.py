from fastapi.testclient import TestClient

from backend.main import app


def test_runtime_status_and_memory_learning_endpoints():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        page = client.get("/")
        import re
        token = re.search(r'<meta name="jarvis-token" content="([^"]+)"', page.text).group(1)
        headers = {"X-Jarvis-Token": token}
        assert client.get("/api/status").status_code == 403
        status = client.get("/api/status", headers=headers)
        assert status.status_code == 200
        assert status.json()["version"] == "10.7.0"
        assert status.json()["personality"]["profile"] == "puzzle_showrunner"
        assert status.json()["personality"]["label"] == "Puzzle Showrunner"
        assert status.json()["learning"]["learning_mode"] == "supervised_retrieval"
        assert status.json()["desktop_control"]["enabled"] is False
        assert status.json()["voice"]["local"]["local_stt_enabled"] is False

        skills = client.get("/api/skills")
        assert skills.status_code == 200
        assert skills.json()["count"] == 186
        assert {"calculator", "text_diff", "hash_text", "base64_codec", "csv_to_json", "json_diff", "url_inspector"}.issubset({item["id"] for item in skills.json()["skills"]})

        insights = client.get("/api/memory/learning-insights")
        assert insights.status_code == 200
        assert "success_rate" in insights.json()
        assert status.json()["security"]["audit_chain"]["intact"] is True
        assert status.json()["jobs"]["audit_chain"]["intact"] is True

        audit = client.get("/api/security/audit", headers=headers)
        assert audit.status_code == 200
        assert audit.json()["integrity"]["intact"] is True
        assert client.get("/api/jobs/audit").json()["intact"] is True

        search = client.get("/api/memory/search", params={"q": "jarvis"})
        assert search.status_code == 200
        assert "results" in search.json()

        page = client.get("/")
        assert page.status_code == 200
        assert "__JARVIS_CSRF_TOKEN__" not in page.text


def test_skill_execution_requires_csrf_and_returns_real_calculation():
    import re

    with TestClient(app, base_url="http://127.0.0.1") as client:
        denied = client.post("/api/skills/run", json={
            "skill_id": "calculator", "arguments": {"expression": "6 * 7"},
        })
        assert denied.status_code == 403
        page = client.get("/")
        token = re.search(r'<meta name="jarvis-token" content="([^"]+)"', page.text).group(1)
        result = client.post("/api/skills/run", headers={"X-Jarvis-Token": token}, json={
            "skill_id": "calculator", "arguments": {"expression": "6 * 7"},
        })
        assert result.status_code == 200
        assert result.json()["result"]["value"] == 42


def test_clear_chat_skill_command_runs_without_model_connection():
    import re

    with TestClient(app, base_url="http://127.0.0.1") as client:
        page = client.get("/")
        token = re.search(r'<meta name="jarvis-token" content="([^"]+)"', page.text).group(1)
        response = client.post("/api/chat", headers={"X-Jarvis-Token": token}, json={
            "message": "¿Cuánto es 6 * 7?", "session_id": "skill-api-test",
        })
        assert response.status_code == 200
        assert "42" in response.json()["response"]
        assert response.json()["agent"]["skill_used"] == "calculator"
