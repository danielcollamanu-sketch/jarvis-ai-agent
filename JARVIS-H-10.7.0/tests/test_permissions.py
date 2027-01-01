from contextlib import closing
from engine.permissions import ApprovalManager, PermissionChecker, PermissionLevel


def test_unknown_tools_are_blocked():
    assert PermissionChecker.check("run_shell") == PermissionLevel.BLOCKED
    assert PermissionChecker.check("read_file") == PermissionLevel.SAFE


def test_approval_is_single_use_and_bound_to_arguments():
    manager = ApprovalManager(ttl_seconds=30)
    args = {"path": "memo.txt", "content": "hello"}
    token = manager.issue("write_file", args)
    assert manager.consume(token, "write_file", args) is True
    assert manager.consume(token, "write_file", args) is False


def test_approval_rejects_modified_arguments():
    manager = ApprovalManager(ttl_seconds=30)
    token = manager.issue("write_file", {"path": "a.txt", "content": "one"})
    assert manager.consume(token, "write_file", {"path": "a.txt", "content": "two"}) is False


def test_durable_ledger_approval_is_single_use_after_reopen(tmp_path):
    from engine.security_ledger import SecurityLedger

    path = tmp_path / "security.db"
    first = SecurityLedger(path, ttl_seconds=30)
    args = {"path": "memo.txt", "content": "hello"}
    token = first.issue("write_file", args)
    first.close()

    second = SecurityLedger(path, ttl_seconds=30)
    try:
        assert second.consume(token, "write_file", args) is True
        assert second.consume(token, "write_file", args) is False
        assert second.verify()["intact"] is True
    finally:
        second.close()


def test_durable_ledger_detects_audit_tampering(tmp_path):
    import sqlite3
    from engine.security_ledger import SecurityLedger

    path = tmp_path / "security.db"
    ledger = SecurityLedger(path)
    ledger.record("action.test", {"tool": "list_files", "status": "success"})
    ledger.close()
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE security_audit SET details_json='{}' WHERE audit_id=1")
    tampered = SecurityLedger(path)
    try:
        result = tampered.verify()
        assert result["intact"] is False
        assert result["bad_audit_id"] == 1
    finally:
        tampered.close()
