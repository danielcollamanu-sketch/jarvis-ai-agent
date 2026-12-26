from __future__ import annotations

"""Persistent one-time approvals and tamper-evident action audit for JARVIS-H."""

import hashlib
import json
import secrets
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any


class SecurityLedgerError(RuntimeError):
    """Raised when the durable security ledger cannot safely record an event."""


def _canonical_json(value: Any) -> str:
    try:
        return json.dumps(value, ensure_ascii=False, allow_nan=False,
                          sort_keys=True, separators=(",", ":"))
    except (TypeError, ValueError, RecursionError) as exc:
        raise SecurityLedgerError("Los datos de seguridad no son JSON válido.") from exc


class SecurityLedger:
    """SQLite ledger with atomic approvals and a SHA-256 chained audit trail.

    Only hashes of approval tokens and action arguments are stored. Raw tokens are
    returned once to the caller; argument values (which may contain file contents)
    are never written to the audit table.
    """

    ZERO_HASH = "0" * 64

    def __init__(self, path: str | Path, ttl_seconds: int = 90) -> None:
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.ttl_seconds = max(15, min(int(ttl_seconds), 300))
        self._lock = threading.RLock()
        self._closed = False
        self._db = sqlite3.connect(str(self.path), timeout=15, check_same_thread=False,
                                   isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.execute("PRAGMA busy_timeout=15000")
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS action_approvals (
                token_hash TEXT PRIMARY KEY,
                tool_name TEXT NOT NULL,
                fingerprint TEXT NOT NULL,
                created_at REAL NOT NULL,
                expires_at REAL NOT NULL,
                consumed_at REAL
            );
            CREATE INDEX IF NOT EXISTS idx_action_approvals_pending
                ON action_approvals(consumed_at, expires_at);
            CREATE TABLE IF NOT EXISTS security_audit (
                audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                at REAL NOT NULL,
                event TEXT NOT NULL,
                details_json TEXT NOT NULL,
                previous_hash TEXT NOT NULL,
                entry_hash TEXT NOT NULL
            );
        """)
        # Expired approvals are unusable even if the application was offline.
        with self._transaction() as db:
            db.execute("UPDATE action_approvals SET consumed_at=? WHERE consumed_at IS NULL AND expires_at < ?",
                       (time.time(), time.time()))

    def _ensure_open(self) -> None:
        if self._closed:
            raise SecurityLedgerError("El registro de seguridad está cerrado.")

    class _Tx:
        def __init__(self, owner: "SecurityLedger") -> None:
            self.owner = owner

        def __enter__(self):
            owner = self.owner
            owner._lock.acquire()
            try:
                owner._ensure_open()
                owner._db.execute("BEGIN IMMEDIATE")
                return owner._db
            except Exception:
                owner._lock.release()
                raise

        def __exit__(self, exc_type, exc, tb):
            try:
                self.owner._db.execute("ROLLBACK" if exc_type else "COMMIT")
            finally:
                self.owner._lock.release()

    def _transaction(self):
        return self._Tx(self)

    @staticmethod
    def fingerprint(tool_name: str, arguments: dict[str, Any]) -> str:
        material = _canonical_json({"tool": tool_name, "arguments": arguments})
        return hashlib.sha256(material.encode("utf-8")).hexdigest()

    @staticmethod
    def _token_hash(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def issue(self, tool_name: str, arguments: dict[str, Any]) -> str:
        if not isinstance(tool_name, str) or not tool_name or not isinstance(arguments, dict):
            raise SecurityLedgerError("No se puede emitir una aprobación para esta acción.")
        token = secrets.token_urlsafe(32)
        now = time.time()
        with self._transaction() as db:
            db.execute("INSERT INTO action_approvals(token_hash,tool_name,fingerprint,created_at,expires_at) VALUES(?,?,?,?,?)",
                       (self._token_hash(token), tool_name, self.fingerprint(tool_name, arguments),
                        now, now + self.ttl_seconds))
            self._audit_in_transaction(db, "approval.issued", {"tool": tool_name, "expires_in_seconds": self.ttl_seconds})
        return token

    def consume(self, token: str, tool_name: str, arguments: dict[str, Any]) -> bool:
        if not isinstance(token, str) or not token or len(token) > 200:
            return False
        if not isinstance(tool_name, str) or not isinstance(arguments, dict):
            return False
        expected = self.fingerprint(tool_name, arguments)
        now = time.time()
        token_hash = self._token_hash(token)
        with self._transaction() as db:
            row = db.execute("SELECT * FROM action_approvals WHERE token_hash=?", (token_hash,)).fetchone()
            if row is None or row["consumed_at"] is not None:
                self._audit_in_transaction(db, "approval.rejected", {"tool": tool_name, "reason": "unknown_or_used"})
                return False
            # Consume atomically, including mismatched or expired attempts.
            db.execute("UPDATE action_approvals SET consumed_at=? WHERE token_hash=? AND consumed_at IS NULL",
                       (now, token_hash))
            valid = (now <= float(row["expires_at"])
                     and row["tool_name"] == tool_name
                     and secrets.compare_digest(row["fingerprint"], expected))
            self._audit_in_transaction(db, "approval.consumed" if valid else "approval.rejected",
                                       {"tool": tool_name, "reason": "valid" if valid else "expired_or_mismatch"})
            return valid

    def _audit_in_transaction(self, db: sqlite3.Connection, event: str,
                              details: dict[str, Any] | None = None) -> None:
        details_json = _canonical_json(details or {})
        latest = db.execute("SELECT entry_hash FROM security_audit ORDER BY audit_id DESC LIMIT 1").fetchone()
        previous = latest["entry_hash"] if latest else self.ZERO_HASH
        at = time.time()
        material = f"{previous}|{at:.6f}|{event}|{details_json}".encode("utf-8")
        entry_hash = hashlib.sha256(material).hexdigest()
        db.execute("INSERT INTO security_audit(at,event,details_json,previous_hash,entry_hash) VALUES(?,?,?,?,?)",
                   (at, event, details_json, previous, entry_hash))

    def record(self, event: str, details: dict[str, Any] | None = None) -> None:
        safe_event = str(event)[:100]
        safe_details = details or {}
        if not isinstance(safe_details, dict):
            raise SecurityLedgerError("Los detalles de auditoría deben ser un objeto.")
        # Defensive allowlist of metadata only; never accept file content or tokens.
        allowed = {"tool", "status", "permission", "reason", "warning", "source", "job_id"}
        filtered = {str(k): v for k, v in safe_details.items() if k in allowed}
        with self._transaction() as db:
            self._audit_in_transaction(db, safe_event, filtered)

    def pending_count(self) -> int:
        with self._lock:
            self._ensure_open()
            row = self._db.execute("SELECT COUNT(*) AS n FROM action_approvals WHERE consumed_at IS NULL AND expires_at >= ?",
                                   (time.time(),)).fetchone()
            return int(row["n"])

    def recent(self, limit: int = 50) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 200))
        with self._lock:
            self._ensure_open()
            rows = self._db.execute("SELECT audit_id,at,event,details_json,previous_hash,entry_hash FROM security_audit ORDER BY audit_id DESC LIMIT ?",
                                    (limit,)).fetchall()
        return [{"audit_id": row["audit_id"], "at": row["at"], "event": row["event"],
                 "details": json.loads(row["details_json"]), "entry_hash": row["entry_hash"]}
                for row in reversed(rows)]

    def export_entries(self, since: float | None = None) -> list[dict[str, Any]]:
        """Return complete append-only audit metadata for an external user-held copy."""
        with self._lock:
            self._ensure_open()
            if since is None:
                rows = self._db.execute("SELECT audit_id,at,event,details_json,previous_hash,entry_hash FROM security_audit ORDER BY audit_id").fetchall()
            else:
                rows = self._db.execute("SELECT audit_id,at,event,details_json,previous_hash,entry_hash FROM security_audit WHERE at>=? ORDER BY audit_id", (float(since),)).fetchall()
        return [{"seq": int(row["audit_id"]), "at": float(row["at"]), "event": row["event"],
                 "details": json.loads(row["details_json"]), "prev_hash": row["previous_hash"],
                 "hash": row["entry_hash"]} for row in rows]

    def verify(self) -> dict[str, Any]:
        with self._lock:
            self._ensure_open()
            rows = self._db.execute("SELECT * FROM security_audit ORDER BY audit_id").fetchall()
        previous = self.ZERO_HASH
        for row in rows:
            material = f"{previous}|{row['at']:.6f}|{row['event']}|{row['details_json']}".encode("utf-8")
            expected = hashlib.sha256(material).hexdigest()
            if row["previous_hash"] != previous or not secrets.compare_digest(row["entry_hash"], expected):
                return {"intact": False, "bad_audit_id": int(row["audit_id"]), "entries": len(rows)}
            previous = row["entry_hash"]
        return {"intact": True, "bad_audit_id": None, "entries": len(rows)}

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._db.close()
                self._closed = True
