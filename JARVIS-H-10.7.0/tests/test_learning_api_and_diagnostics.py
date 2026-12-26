import re
from fastapi.testclient import TestClient

from backend.main import app


def _token(client):
    page = client.get("/")
    return re.search(r'<meta name="jarvis-token" content="([^"]+)"', page.text).group(1)


def test_learning_api_feedback_training_export_and_csrf():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.post("/api/learning/examples", json={
            "user_input": "explica álgebra", "ideal_output": "usa ejemplos sencillos",
        }).status_code == 403
        headers = {"X-Jarvis-Token": _token(client)}
        result = client.post("/api/learning/examples", headers=headers, json={
            "user_input": "Explica álgebra con un ejemplo paso a paso.",
            "ideal_output": "Primero identifica la incógnita; después despeja y comprueba el resultado.",
            "task_type": "study",
        })
        assert result.status_code == 201, result.text
        example_id = result.json()["example"]["id"]
        assert result.json()["model_weights_changed"] is False

        missing_session = client.post("/api/learning/feedback", headers=headers, json={
            "user_input": "explica una ecuación lineal", "assistant_output": "respuesta", "rating": 3,
        })
        assert missing_session.status_code == 422
        feedback = client.post("/api/learning/feedback", headers=headers, json={
            "session_id": "api-learning-session", "user_input": "explica una ecuación lineal",
            "assistant_output": "Una respuesta breve", "rating": 2,
            "corrected_output": "Una ecuación lineal tiene una incógnita de exponente uno.",
            "task_type": "study",
        })
        assert feedback.status_code == 201, feedback.text
        assert client.get("/api/learning/stats", headers=headers).json()["corrected_examples"] >= 1
        exported = client.get("/api/learning/export", headers=headers).json()
        assert exported["examples"] >= 2 and '"messages"' in exported["jsonl"]

        listing = client.get("/api/learning/examples", headers=headers).json()["examples"]
        assert any(item["id"] == example_id for item in listing)
        assert client.patch(f"/api/learning/examples/{example_id}", headers=headers,
                            json={"active": False}).status_code == 200
        assert client.delete(f"/api/learning/examples/{example_id}", headers=headers).status_code == 200


def test_integrity_diagnostics_and_conversation_session_management():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        headers = {"X-Jarvis-Token": _token(client)}
        runtime = client.app.state.runtime
        runtime.memory.add_message("session-diagnostics-test", "user", "Mensaje de prueba")
        runtime.memory.add_message("session-diagnostics-test", "assistant", "Respuesta de prueba")
        runtime.learning.record_feedback(
            session_id="session-diagnostics-test", user_input="Mensaje de prueba",
            assistant_output="Respuesta de prueba", rating=5,
        )

        sessions = client.get("/api/sessions").json()["sessions"]
        found = next(item for item in sessions if item["session_id"] == "session-diagnostics-test")
        assert found["message_count"] == 2
        exported = client.get("/api/sessions/session-diagnostics-test/export").json()
        assert exported["message_count"] == 2
        assert client.delete("/api/sessions/session-diagnostics-test").status_code == 403
        deleted = client.delete("/api/sessions/session-diagnostics-test", headers=headers)
        assert deleted.status_code == 200 and deleted.json()["messages_deleted"] == 2
        assert deleted.json()["learning_examples_deleted"] == 1

        assert client.get("/api/status").status_code == 403
        assert client.get("/api/status", headers=headers).status_code == 200
        diagnostic = client.get("/api/system/diagnostics", headers=headers)
        assert diagnostic.status_code == 200, diagnostic.text
        data = diagnostic.json()
        assert data["version"] == "10.7.0"
        assert data["audit"]["actions_intact"] is True
        assert data["audit"]["jobs_intact"] is True
        assert data["databases"]["learning"]["status"] == "ok"
        assert data["databases"]["memory"]["status"] == "ok"


def test_plan_steps_require_preview_then_explicit_confirmation():
    import uuid
    suffix = uuid.uuid4().hex[:8]
    titles = [f"Investigar los requisitos principales {suffix}",
              f"Crear un prototipo funcional {suffix}",
              f"Probar el prototipo y corregir errores {suffix}"]
    with TestClient(app, base_url="http://127.0.0.1") as client:
        headers = {"X-Jarvis-Token": _token(client)}
        plan = "Objetivo: preparar un proyecto\n" + "\n".join(
            f"{index}. {title}" for index, title in enumerate(titles, 1)
        ) + "\nRiesgos: retrasos"
        preview = client.post("/api/plan/task-candidates", headers=headers, json={"plan": plan})
        assert preview.status_code == 200
        assert preview.json()["saved"] is False
        assert preview.json()["count"] == 3
        assert not any(task["title"] in preview.json()["candidates"]
                       for task in client.get("/api/tasks").json()["tasks"])

        denied = client.post("/api/plan/tasks-from-steps", json={"titles": preview.json()["candidates"]})
        assert denied.status_code == 403
        created = client.post("/api/plan/tasks-from-steps", headers=headers,
                              json={"titles": preview.json()["candidates"]})
        assert created.status_code == 201
        assert created.json()["count"] == 3
        assert created.json()["executed"] is False
        for task in created.json()["tasks"]:
            client.delete(f"/api/tasks/{task['id']}", headers=headers)
