import re
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from backend.main import app


def get_token(client):
    page = client.get("/")
    return re.search(r'<meta name="jarvis-token" content="([^"]+)"', page.text).group(1)


def test_notifications_reminders_knowledge_and_workflows_api():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        token = get_token(client)
        headers = {"X-Jarvis-Token": token}
        status = client.get("/api/status", headers=headers).json()
        assert status["version"] == "10.7.0"
        assert status["automation"]["scheduler_alive"] is True
        assert "unread" in status["notifications"]
        assert "fts5" in status["knowledge"]

        # Notifications are private and read-only from the HTTP API; only server
        # services can create operational messages.
        runtime = client.app.state.runtime
        notification = runtime.notifications.create("API test", "Aviso de prueba")
        listing = client.get("/api/notifications")
        assert listing.status_code == 200
        assert listing.json()["unread"] >= 1
        assert client.post(f"/api/notifications/{notification['id']}/read", headers=headers, json={}).status_code == 200

        due_at = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
        reminder = client.post("/api/reminders", headers=headers, json={
            "title": "Prueba API", "message": "Recordatorio desde test", "due_at": due_at,
        })
        assert reminder.status_code == 201
        reminder_id = reminder.json()["reminder"]["id"]
        assert client.get("/api/reminders").json()["reminders"]
        assert client.patch(f"/api/reminders/{reminder_id}", headers=headers, json={"enabled": False}).status_code == 200

        note = client.post("/api/knowledge", headers=headers, json={
            "title": "Nota API", "body": "Contenido especial de conocimiento para búsqueda.", "tags": ["api", "test"],
        })
        assert note.status_code == 201
        note_id = note.json()["note"]["id"]
        assert client.get("/api/knowledge/search", params={"q": "especial conocimiento"}).json()["results"]
        assert client.put(f"/api/knowledge/{note_id}", headers=headers, json={
            "title": "Nota API editada", "body": "Contenido actualizado.", "tags": [],
        }).status_code == 200
        assert client.delete(f"/api/knowledge/{note_id}", headers=headers).status_code == 200

        workflow = client.post("/api/workflows", headers=headers, json={
            "name": "Cálculo API", "description": "Prueba del flujo",
            "steps": [{"label": "Calcular", "skill_id": "calculator", "arguments": {"expression": "6*7"}}],
        })
        assert workflow.status_code == 201, workflow.text
        workflow_id = workflow.json()["workflow"]["id"]
        run = client.post(f"/api/workflows/{workflow_id}/run", headers=headers, json={})
        assert run.status_code == 200, run.text
        assert run.json()["run"]["status"] == "succeeded"
        assert client.get("/api/workflows/runs").json()["runs"]


def test_new_mutation_endpoints_require_csrf():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        payload = {"title": "A", "message": "B", "due_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()}
        assert client.post("/api/reminders", json=payload).status_code == 403
        assert client.post("/api/knowledge", json={"title": "A", "body": "B", "tags": []}).status_code == 403
        assert client.post("/api/workflows", json={"name": "A", "steps": [{"skill_id": "calculator"}]}).status_code == 403
