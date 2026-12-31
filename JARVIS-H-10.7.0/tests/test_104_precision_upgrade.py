from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.workspace.projects import ProjectStore
from core.workspace.templates import WorkspaceTemplateFactory
from core.workspace.studio_manager import CreatorStudioService, StudioError


def _studios(tmp_path):
    projects = ProjectStore(tmp_path / "projects.db", tmp_path / "projects")
    return CreatorStudioService(projects, WorkspaceTemplateFactory(projects))


@pytest.mark.parametrize("studio", ["game", "app_web", "creative"])
def test_creator_studio_scope_levels_add_real_distinct_phases(tmp_path, studio):
    service = _studios(tmp_path)
    prototype = service.build_brief(studio, "Proyecto de prueba", scope="prototype")
    standard = service.build_brief(studio, "Proyecto de prueba", scope="standard")
    advanced = service.build_brief(studio, "Proyecto de prueba", scope="advanced")
    production = service.build_brief(studio, "Proyecto de prueba", scope="production")
    counts = [len(item["workflow"]) for item in (prototype, standard, advanced, production)]
    assert counts[0] < counts[1] < counts[2] < counts[3]
    assert len({task["name"] for task in production["workflow"]}) == counts[3]
    assert all(task["deliverable"] and task["quality_gate"] for task in production["workflow"])
    assert production["workflow"][-1]["depends_on"] == [production["workflow"][-2]["id"]]


def test_creator_studio_rejects_untyped_scope_and_studio(tmp_path):
    service = _studios(tmp_path)
    with pytest.raises(StudioError):
        service.build_brief([], "goal")
    with pytest.raises(StudioError):
        service.build_brief("game", "goal", scope=[])


def test_studio_safe_scan_rejects_unbounded_limits(tmp_path):
    with pytest.raises(StudioError):
        CreatorStudioService._safe_scan(tmp_path, max_files=0)
    with pytest.raises(StudioError):
        CreatorStudioService._safe_scan(tmp_path, max_bytes=10)


def test_llm_retry_policy_only_retries_transient_failures(monkeypatch):
    from core.brain.llm_manager import LLMManager

    class APITimeoutError(Exception):
        pass

    class FakeClient:
        def __init__(self):
            self.calls = 0
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

        def create(self, **kwargs):
            self.calls += 1
            if self.calls == 1:
                raise APITimeoutError("temporary timeout")
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="Respuesta recuperada"))],
                usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5),
            )

    manager = object.__new__(LLMManager)
    manager.max_memory_context_chars = 12000
    manager.max_system_addendum_chars = 12000
    manager.max_retries = 1
    manager.retry_backoff_seconds = 0.01
    manager.models = {"max_tokens": 800}
    manager.default_temperature = 0.3
    manager.client = FakeClient()
    manager.personality = SimpleNamespace(get_system_prompt=lambda: "Sistema")
    manager.usage = SimpleNamespace(cost_per_1k={})
    manager.last_health_error = None
    manager.last_health_status = "unknown"
    manager.select_model = lambda task_type: "fake-model"
    manager._temperature_for = lambda task_type: 0.2
    manager._record_usage = lambda *args, **kwargs: None
    sleeps = []
    monkeypatch.setattr("core.brain.llm_manager.time.sleep", lambda value: sleeps.append(value))
    result = manager.chat("Hola")
    assert result == "Respuesta recuperada"
    assert manager.client.calls == 2
    assert len(sleeps) == 1 and 0.008 <= sleeps[0] <= 0.012  # v64: backoff con jitter ±15%
    assert manager.last_health_status == "online"


def test_llm_retry_policy_does_not_retry_auth_or_bad_request(monkeypatch):
    from core.brain.llm_manager import LLMManager

    class AuthenticationError(Exception):
        status_code = 401

    class FakeClient:
        def __init__(self):
            self.calls = 0
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

        def create(self, **kwargs):
            self.calls += 1
            raise AuthenticationError("do not expose this secret detail")

    manager = object.__new__(LLMManager)
    manager.max_memory_context_chars = 12000
    manager.max_system_addendum_chars = 12000
    manager.max_retries = 2
    manager.retry_backoff_seconds = 0.01
    manager.models = {"max_tokens": 800}
    manager.default_temperature = 0.3
    manager.client = FakeClient()
    manager.personality = SimpleNamespace(get_system_prompt=lambda: "Sistema")
    manager.usage = SimpleNamespace(cost_per_1k={})
    manager.last_health_error = None
    manager.last_health_status = "unknown"
    manager.select_model = lambda task_type: "fake-model"
    manager._temperature_for = lambda task_type: 0.2
    manager._record_usage = lambda *args, **kwargs: None
    sleeps = []
    monkeypatch.setattr("core.brain.llm_manager.time.sleep", lambda value: sleeps.append(value))
    result = manager.chat("Hola")
    # v26: sin proveedor, ni siquiera el saludo muestra la excepción
    # cruda; se responde en local y en amable. La política de reintentos
    # (aquí fijada) no cambia: auth nunca se reintenta.
    assert "AuthenticationError" not in result
    assert "Soy JARVIS-H" in result
    assert manager.client.calls == 1
    assert sleeps == []
    assert "do not expose" not in result


def test_llm_bounded_config_values_handle_nan_and_invalid_types():
    from core.brain.llm_manager import LLMManager
    assert LLMManager._bounded_float(float("nan"), 0.35, 0, 1.2) == 0.35
    assert LLMManager._bounded_float(float("inf"), 0.35, 0, 1.2) == 0.35
    assert LLMManager._bounded_int(True, 3, 0, 5) == 3
    assert LLMManager._max_output_tokens("bad", 1000) == 1000
    assert LLMManager._max_output_tokens(999999) == 12000


def test_app_project_audit_includes_hygiene_and_never_echoes_secret_values(tmp_path):
    service = _studios(tmp_path)
    project = service.projects.create("Demo app", "Aplicación de prueba")
    root = service.projects.project_dir(project["id"])
    (root / "index.html").write_text(
        '<html><head><meta name="viewport" content="width=device-width"></head>'
        '<body><img src="x.png"></body></html>', encoding="utf-8"
    )
    secret = "sk_" "live_" "1234567890abcdefghijklmnopqrstuvwxyz"  # clave falsa de fixture
    (root / "settings.py").write_text(f'API_KEY = "{secret}"\n', encoding="utf-8")
    report = service.audit_project(project["id"], "app_web")
    hygiene = report["project_hygiene"]
    assert hygiene["executed"] is False
    assert any(item["code"] == "test_suite_not_detected" for item in hygiene["findings"])
    secret_findings = [item for item in hygiene["findings"] if item["code"] == "possible_hardcoded_secret"]
    assert secret_findings
    assert secret not in str(report)
    assert any(item["code"] == "image_alt_missing" for item in report["findings"])


def test_game_audit_preserves_game_findings_and_adds_project_hygiene(tmp_path):
    service = _studios(tmp_path)
    project = service.projects.create("Demo game", "Juego de prueba")
    root = service.projects.project_dir(project["id"])
    (root / "game.js").write_text("function update(){ eval(userInput); }", encoding="utf-8")
    report = service.audit_project(project["id"], "game")
    assert "audit" in report
    assert "project_hygiene" in report["audit"]
    assert report["audit"]["project_hygiene"]["executed"] is False


def test_workflow_rejects_invalid_runtime_budgets_and_non_object_args():
    from core.skills.workflow_engine import WorkflowError, run_skill_workflow
    with pytest.raises(WorkflowError):
        run_skill_workflow(None, [], allowed_skill_ids={"calculator"})
    with pytest.raises(WorkflowError):
        run_skill_workflow(None, {"steps": []}, allowed_skill_ids={"calculator"}, max_steps=0)
    with pytest.raises(WorkflowError):
        run_skill_workflow(None, {"steps": []}, allowed_skill_ids={"calculator"}, max_total_output_bytes=100)
    with pytest.raises(WorkflowError):
        run_skill_workflow(None, {"steps": []}, allowed_skill_ids=["calculator"])


def test_task_graph_rejects_invalid_maximum_and_accepts_large_stable_dag():
    from core.brain.task_graph import TaskGraph, TaskGraphError
    with pytest.raises(TaskGraphError):
        TaskGraph.build([], maximum=True)
    tasks = [{"id": f"task_{index}", "title": f"Task {index}",
              "depends_on": [f"task_{index - 1}"] if index else [],
              "estimated_minutes": 1} for index in range(120)]
    graph = TaskGraph.build(tasks, maximum=120)
    assert len(graph.layers()) == 120
    assert graph.critical_path_minutes() == 120


def test_compile_lockfile_missing_tool_returns_clear_code(monkeypatch, capsys):
    import tools.compile_lockfile as command
    monkeypatch.setattr(command.shutil, "which", lambda name: None)
    assert command.main() == 2
    assert "Falta pip-tools" in capsys.readouterr().err


def test_compile_lockfile_rejects_lock_without_hashes(tmp_path, monkeypatch):
    import tools.compile_lockfile as command
    monkeypatch.setattr(command, "ROOT", tmp_path)
    monkeypatch.setattr(command.shutil, "which", lambda name: "/fake/pip-compile")
    (tmp_path / "requirements-6.lock.in").write_text("requests>=2", encoding="utf-8")
    lock = tmp_path / "requirements-6.lock"
    def fake_run(*args, **kwargs):
        lock.write_text("requests==2.0\n", encoding="utf-8")
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(command.subprocess, "run", fake_run)
    assert command.main() == 3
    assert not lock.exists()


def test_compile_lockfile_accepts_hashed_lock(tmp_path, monkeypatch, capsys):
    import tools.compile_lockfile as command
    monkeypatch.setattr(command, "ROOT", tmp_path)
    monkeypatch.setattr(command.shutil, "which", lambda name: "/fake/pip-compile")
    (tmp_path / "requirements-6.lock.in").write_text("requests>=2", encoding="utf-8")
    def fake_run(*args, **kwargs):
        (tmp_path / "requirements-6.lock").write_text(
            "requests==2.0 --hash=sha256:" + "a" * 64, encoding="utf-8")
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(command.subprocess, "run", fake_run)
    assert command.main() == 0
    assert "Lock verificado" in capsys.readouterr().out


def test_restore_backup_releases_runtime_lock_on_restore_error(monkeypatch, tmp_path, capsys):
    import sys
    import tools.restore_backup as command
    class Lock:
        released = False
        def __init__(self, path): pass
        def acquire(self): pass
        def release(self): self.released = True
    class Backup:
        def __init__(self, *args, **kwargs): pass
        def restore(self, name): raise command.BackupError("invalid backup")
    lock = Lock("unused")
    monkeypatch.setattr(command, "ROOT", tmp_path)
    monkeypatch.setattr(command, "RuntimeProcessLock", lambda path: lock)
    monkeypatch.setattr(command, "BackupService", Backup)
    monkeypatch.setattr(command, "get_config", lambda path: {"backup": {"dir": "data/backups", "keep_last": 2}})
    monkeypatch.setattr(sys, "argv", ["restore_backup.py", "backup.zip"])
    assert command.main() == 1
    assert lock.released
    assert "invalid backup" in capsys.readouterr().err


def test_restore_backup_stops_if_runtime_lock_is_held(monkeypatch, tmp_path, capsys):
    import sys
    import tools.restore_backup as command
    class Lock:
        released = False
        def __init__(self, path): pass
        def acquire(self): raise command.ProcessLockError("already running")
        def release(self): self.released = True
    lock = Lock("unused")
    monkeypatch.setattr(command, "ROOT", tmp_path)
    monkeypatch.setattr(command, "RuntimeProcessLock", lambda path: lock)
    monkeypatch.setattr(command, "get_config", lambda path: {"backup": {}})
    monkeypatch.setattr(sys, "argv", ["restore_backup.py", "backup.zip"])
    assert command.main() == 2
    assert not lock.released
    assert "Detén el backend" in capsys.readouterr().err


def test_llm_chat_rejects_non_text_prompt_without_provider_call():
    from core.brain.llm_manager import LLMManager
    manager = object.__new__(LLMManager)
    with pytest.raises(ValueError, match="debe ser texto"):
        manager.chat({"prompt": "no"})


def test_llm_chat_stream_rejects_non_text_prompt_without_provider_call():
    from core.brain.llm_manager import LLMManager
    manager = object.__new__(LLMManager)
    with pytest.raises(ValueError, match="debe ser texto"):
        list(manager.chat_stream(["not", "text"]))


def test_project_store_connection_closes_after_success_and_exception(tmp_path):
    projects = ProjectStore(tmp_path / "projects.db", tmp_path / "projects")
    with projects._connect() as db:
        db.execute("SELECT 1").fetchone()
    with pytest.raises(Exception):
        db.execute("SELECT 1")
    connection = None
    with pytest.raises(RuntimeError):
        with projects._connect() as connection:
            connection.execute("SELECT 1")
            raise RuntimeError("rollback probe")
    with pytest.raises(Exception):
        connection.execute("SELECT 1")


def test_sqlite_diagnostic_closes_read_only_connection(tmp_path, monkeypatch):
    import sqlite3
    from core.diagnostics.health import _sqlite_check
    path = tmp_path / "health.db"
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE sample (value INTEGER)")
    connection.commit()
    connection.close()
    original = sqlite3.connect
    opened = []
    def tracked(*args, **kwargs):
        conn = original(*args, **kwargs)
        opened.append(conn)
        return conn
    monkeypatch.setattr("core.diagnostics.health.sqlite3.connect", tracked)
    result = _sqlite_check(path)
    assert result["status"] == "ok"
    with pytest.raises(sqlite3.ProgrammingError):
        opened[0].execute("SELECT 1")
