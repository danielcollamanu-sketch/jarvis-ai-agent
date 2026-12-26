from core.task_manager.task_manager import TaskManager


def test_task_lifecycle(tmp_path):
    manager = TaskManager(str(tmp_path / "tasks.db"))
    task = manager.create("Probar JARVIS", "Descripción", "high")
    assert task["status"] == "pending"
    updated = manager.update_status(task["id"], "done")
    assert updated["status"] == "done"
    assert manager.delete(task["id"]) is True
    assert manager.get(task["id"]) is None


def test_task_count_by_status(tmp_path):
    from core.task_manager.task_manager import TaskManager

    manager = TaskManager(str(tmp_path / "tasks.db"))
    assert manager.count() == 0
    task = manager.create("Preparar examen")
    assert manager.count("pending") == 1
    manager.update_status(task["id"], "done")
    assert manager.count("pending") == 0
    assert manager.count("done") == 1


def test_create_many_is_atomic_and_preserves_input_order(tmp_path, monkeypatch):
    import pytest
    import sqlite3
    import core.task_manager.task_manager as manager_module

    manager = TaskManager(str(tmp_path / "many.db"))
    created = manager.create_many(["Primera tarea", "Segunda tarea"])
    assert [item["title"] for item in created] == ["Primera tarea", "Segunda tarea"]
    before = manager.count()
    with pytest.raises(ValueError):
        manager.create_many(["Tarea válida", ""])
    assert manager.count() == before

    class SameUUID:
        hex = "same-identifier"
    monkeypatch.setattr(manager_module.uuid, "uuid4", lambda: SameUUID())
    with pytest.raises(sqlite3.IntegrityError):
        manager.create_many(["No guardar uno", "No guardar dos"])
    assert manager.count() == before
