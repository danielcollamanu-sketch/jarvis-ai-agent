import time

import pytest

from core.notifications.center import NotificationCenter, NotificationError
from core.automation.scheduler import ReminderService, ReminderError, ReminderScheduler
from core.knowledge.vault import KnowledgeVault, KnowledgeError
from core.workflows.engine import WorkflowEngine, WorkflowError


def test_notifications_are_idempotent_and_markable(tmp_path):
    center = NotificationCenter(tmp_path / "notifications.db")
    try:
        first = center.create("Hola", "Mensaje", source_key="unit-test:event-1")
        duplicate = center.create("Otro título", "Otro texto", source_key="unit-test:event-1")
        assert first["id"] == duplicate["id"]
        assert center.unread_count() == 1
        center.mark_read(first["id"])
        assert center.unread_count() == 0
        center.create("Segundo", "Aviso")
        assert center.mark_all_read() == 1
        assert center.delete_read() == 2
        with pytest.raises(NotificationError):
            center.create("", "vacío")
    finally:
        center.close()


def test_reminder_one_shot_fires_once_and_survives_database(tmp_path):
    notifications = NotificationCenter(tmp_path / "notifications.db")
    reminders = ReminderService(tmp_path / "reminders.db", notifications)
    try:
        due = time.time() + 10
        reminder = reminders.create("Estudiar", "Repasar inglés", due)
        assert reminders.dispatch_due(now=due + 1) == 1
        assert reminders.dispatch_due(now=due + 2) == 0
        assert reminders.list()[0]["enabled"] is False
        assert notifications.unread_count() == 1
        notification = notifications.list()[0]
        assert notification["title"] == "Recordatorio: Estudiar"
    finally:
        reminders.close()
        notifications.close()


def test_recurring_reminder_skips_missed_intervals(tmp_path):
    center = NotificationCenter(tmp_path / "notifications.db")
    reminders = ReminderService(tmp_path / "reminders.db", center)
    try:
        now = time.time()
        reminder = reminders.create("Pausa", "Descansar", now + 5, interval_seconds=60)
        assert reminders.dispatch_due(now=now + 186) == 1
        item = reminders.list()[0]
        assert item["enabled"] is True
        assert item["fire_count"] == 1
        assert item["due_at"] > now + 186
        assert center.unread_count() == 1
    finally:
        reminders.close()
        center.close()


def test_reminder_validation_and_scheduler_lifecycle(tmp_path):
    center = NotificationCenter(tmp_path / "notifications.db")
    reminders = ReminderService(tmp_path / "reminders.db", center)
    try:
        with pytest.raises(ReminderError):
            reminders.create("Bad", "Message", time.time() - 5)
        with pytest.raises(ReminderError):
            reminders.create("Bad", "Message", time.time() + 10, interval_seconds=1)
        scheduler = ReminderScheduler(reminders, poll_seconds=0.25)
        scheduler.start()
        deadline = time.time() + 2
        while time.time() < deadline and not scheduler.last_tick:
            time.sleep(0.02)
        assert scheduler.alive is True
        assert scheduler.stop(timeout=2) is True
    finally:
        reminders.close()
        center.close()


def test_knowledge_vault_fts_create_search_update_delete(tmp_path):
    vault = KnowledgeVault(tmp_path / "knowledge.db")
    try:
        note = vault.create("Proyecto de robótica", "Diseñar un asistente personal con módulos seguros.", ["robotica", "jarvis"])
        assert note["id"] > 0
        results = vault.search("asistente personal")
        assert results and results[0]["id"] == note["id"]
        updated = vault.update(note["id"], "Proyecto de robótica actualizado", "Diseñar un agente local modular.", ["agente"])
        assert updated["title"].endswith("actualizado")
        assert vault.search("modular")[0]["id"] == note["id"]
        assert vault.delete(note["id"]) is True
        assert vault.search("modular") == []
    finally:
        vault.close()


def test_knowledge_vault_limits_and_tag_validation(tmp_path):
    vault = KnowledgeVault(tmp_path / "knowledge.db")
    try:
        with pytest.raises(KnowledgeError):
            vault.create("", "body")
        with pytest.raises(KnowledgeError):
            vault.create("valid", "body", ["x" * 50])
        with pytest.raises(KnowledgeError):
            vault.search("")
    finally:
        vault.close()


def test_workflow_runs_allowlisted_skills_and_keeps_run_history(tmp_path):
    seen = []
    def runner(skill_id, arguments):
        seen.append((skill_id, arguments))
        return {"output": skill_id, **arguments}
    engine = WorkflowEngine(tmp_path / "workflows.db", runner, {"calculator", "text_analyzer"})
    try:
        workflow = engine.create("Prueba", "Flujo de dos pasos", [
            {"label": "Cálculo", "skill_id": "calculator", "arguments": {"expression": "6*7"}},
            {"label": "Texto", "skill_id": "text_analyzer", "arguments": {"text": "hola"}},
        ])
        result = engine.run(workflow["id"])
        assert result["status"] == "succeeded"
        assert [item[0] for item in seen] == ["calculator", "text_analyzer"]
        assert len(engine.recent_runs()) == 1
        assert engine.delete(workflow["id"]) is True
        assert engine.recent_runs()[0]["workflow_name"] == "Prueba"
    finally:
        engine.close()


def test_workflow_rejects_unsafe_steps_and_stops_after_failure(tmp_path):
    calls = []
    def runner(skill_id, arguments):
        calls.append(skill_id)
        if skill_id == "text_analyzer":
            return {"error": "expected failure"}
        return {"ok": True}
    engine = WorkflowEngine(tmp_path / "workflows.db", runner, {"calculator", "text_analyzer"})
    try:
        with pytest.raises(WorkflowError):
            engine.create("Unsafe", "", [{"skill_id": "run_script", "arguments": {"script": "bad.py"}}])
        wf = engine.create("Controlled", "", [
            {"skill_id": "calculator", "arguments": {"expression": "2+2"}},
            {"skill_id": "text_analyzer", "arguments": {"text": "x"}},
            {"skill_id": "calculator", "arguments": {"expression": "99"}},
        ])
        result = engine.run(wf["id"])
        assert result["status"] == "failed"
        assert calls == ["calculator", "text_analyzer"]
    finally:
        engine.close()
