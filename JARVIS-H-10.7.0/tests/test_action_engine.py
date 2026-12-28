import yaml
import pytest
from engine.action_engine import ActionEngine


def build_engine(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir(exist_ok=True)
    config = {
        "actions": {
            "allowed_roots": [str(workspace)],
            "max_file_size_mb": 1,
            "max_directory_entries": 50,
            "scripts_root": str(workspace / "scripts"),
            "allowed_scripts": [],
            "emergency_stop_file": str(tmp_path / "emergency.stop"),
            "desktop_control": {"enabled": False, "allow_click": False},
        },
        "security": {"approval_ttl_seconds": 30, "db_path": str(tmp_path / "security.db")},
    }
    cfg = tmp_path / "config.yaml"
    cfg.write_text(yaml.safe_dump(config), encoding="utf-8")
    return ActionEngine(cfg), workspace


def test_write_action_requires_one_time_approval(tmp_path):
    engine, workspace = build_engine(tmp_path)
    args = {"path": "hola.txt", "content": "contenido"}
    prepared = engine.prepare("write_file", args)
    assert prepared["status"] == "approval_required"
    executed = engine.confirm(prepared["approval_token"], "write_file", args)
    assert executed["status"] == "executed"
    assert (workspace / "hola.txt").read_text(encoding="utf-8") == "contenido"
    reused = engine.confirm(prepared["approval_token"], "write_file", args)
    assert reused["status"] == "denied"


def test_emergency_stop_blocks_modifying_actions(tmp_path):
    engine, _ = build_engine(tmp_path)
    engine.trigger_emergency_stop()
    assert engine.prepare("write_file", {"path": "x.txt", "content": "x"})["status"] == "stopped"
    assert engine.prepare("shell", {"cmd": "dir"})["status"] == "blocked"


def test_required_arguments_are_validated(tmp_path):
    engine, _ = build_engine(tmp_path)
    result = engine.prepare("write_file", {"path": "x.txt"})
    assert result["status"] == "invalid"


def test_planning_only_mode_blocks_even_safe_tools(tmp_path):
    from engine.action_engine import ActionEngine
    config = {
        "autonomy": {"mode": "planning_only"},
        "actions": {"allowed_roots": [str(tmp_path)], "emergency_stop_file": str(tmp_path / "stop")},
    }
    engine = ActionEngine.__new__(ActionEngine)
    engine.config = config
    engine.autonomy_mode = "planning_only"
    result = engine.prepare("list_files", {"directory": str(tmp_path)})
    assert result["status"] == "blocked"
    assert "planning_only" in result["error"]


def test_planning_only_blocks_confirmation_too():
    from engine.action_engine import ActionEngine
    engine = ActionEngine.__new__(ActionEngine)
    engine.autonomy_mode = "planning_only"
    result = engine.confirm("a" * 40, "write_file", {"path": "x", "content": "y"})
    assert result["status"] == "blocked"


def test_action_engine_rejects_malformed_names_arguments_and_non_finite_duration(tmp_path):
    import math
    engine, _ = build_engine(tmp_path)
    assert engine.prepare([], {})["status"] == "invalid"
    assert engine.prepare("list_files", None)["status"] == "invalid"
    assert engine.prepare("list_files", {1: "no"})["status"] == "invalid"
    result = engine.prepare("move_cursor", {"x": 1, "y": 1, "duration": math.nan})
    assert result["status"] == "invalid"
    assert engine.confirm(123, "write_file", {"path": "x", "content": "y"})["status"] == "denied"


def test_action_engine_rejects_overflowing_duration(tmp_path):
    engine, _ = build_engine(tmp_path)
    result = engine.prepare("move_cursor", {"x": 1, "y": 1, "duration": 10 ** 1000})
    assert result["status"] == "invalid"


def test_approval_survives_action_engine_restart(tmp_path):
    engine, workspace = build_engine(tmp_path)
    args = {"path": "persistente.txt", "content": "aprobado"}
    prepared = engine.prepare("write_file", args)
    assert prepared["status"] == "approval_required"
    engine.close()

    # A new process/runtime can safely consume the same still-valid approval.
    engine2, _ = build_engine(tmp_path)
    try:
        result = engine2.confirm(prepared["approval_token"], "write_file", args)
        assert result["status"] == "executed"
        assert (workspace / "persistente.txt").read_text(encoding="utf-8") == "aprobado"
        assert engine2.verify_audit()["intact"] is True
    finally:
        engine2.close()


def test_action_audit_does_not_store_file_contents(tmp_path):
    engine, _ = build_engine(tmp_path)
    try:
        secret_text = "contenido privado no debe aparecer en auditoria"
        prepared = engine.prepare("write_file", {"path": "privado.txt", "content": secret_text})
        assert prepared["status"] == "approval_required"
        entries = engine.ledger.recent(20)
        rendered = str(entries)
        assert secret_text not in rendered
        assert engine.verify_audit()["intact"] is True
    finally:
        engine.close()


def test_cursor_easing_profiles_are_bounded():
    from engine.action_engine import ActionEngine
    assert ActionEngine._validate_arguments("move_cursor", {"x": 10, "y": 20, "easing": "smooth"})["easing"] == "smooth"
    with pytest.raises(ValueError):
        ActionEngine._validate_arguments("move_cursor", {"x": 10, "y": 20, "easing": "teleport"})
