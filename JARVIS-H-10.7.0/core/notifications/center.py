from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any


class NotificationError(ValueError):
    pass


class NotificationCenter:
    """Centro local de notificaciones persistentes, con claves idempotentes."""

    SEVERITIES = {"info", "success", "warning", "error"}

    def __init__(self, db_path: str | Path) -> None:
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._closed = False
        self._db = sqlite3.connect(str(self.path), check_same_thread=False, isolation_level=None, timeout=10)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute("PRAGMA busy_timeout=10000")
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS notifications (
                notification_id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                severity TEXT NOT NULL CHECK(severity IN ('info','success','warning','error')),
                category TEXT NOT NULL DEFAULT 'general',
                created_at REAL NOT NULL,
                read_at REAL,
                source_key TEXT UNIQUE
            );
            CREATE INDEX IF NOT EXISTS idx_notifications_unread
                ON notifications(read_at, created_at DESC);
        """)

    def _ensure_open(self) -> None:
        if self._closed:
            raise NotificationError("El centro de notificaciones está cerrado.")

    def create(self, title: str, message: str, severity: str = "info",
               category: str = "general", source_key: str | None = None) -> dict[str, Any]:
        title = str(title).strip()
        message = str(message).strip()
        category = str(category).strip().lower()
        if not title or len(title) > 180:
            raise NotificationError("El título debe contener entre 1 y 180 caracteres.")
        if not message or len(message) > 3000:
            raise NotificationError("El mensaje debe contener entre 1 y 3000 caracteres.")
        if severity not in self.SEVERITIES:
            raise NotificationError("Severidad inválida.")
        if not category or len(category) > 40:
            raise NotificationError("Categoría inválida.")
        if source_key is not None and (not isinstance(source_key, str) or len(source_key) > 180):
            raise NotificationError("Clave de origen inválida.")
        now = time.time()
        with self._lock:
            self._ensure_open()
            self._db.execute("""INSERT INTO notifications
                (title,message,severity,category,created_at,source_key)
                VALUES(?,?,?,?,?,?) ON CONFLICT(source_key) DO NOTHING""",
                (title, message, severity, category, now, source_key))
            if source_key:
                row = self._db.execute("SELECT * FROM notifications WHERE source_key=?", (source_key,)).fetchone()
            else:
                row = self._db.execute("SELECT * FROM notifications WHERE notification_id=last_insert_rowid()").fetchone()
        return self._decode(row)

    @staticmethod
    def _decode(row: sqlite3.Row) -> dict[str, Any]:
        return {"id": int(row["notification_id"]), "title": row["title"], "message": row["message"],
                "severity": row["severity"], "category": row["category"], "created_at": row["created_at"],
                "read": row["read_at"] is not None, "read_at": row["read_at"]}

    def list(self, unread_only: bool = False, limit: int = 50) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 200))
        query = "SELECT * FROM notifications"
        params: tuple[Any, ...] = ()
        if unread_only:
            query += " WHERE read_at IS NULL"
        query += " ORDER BY created_at DESC, notification_id DESC LIMIT ?"
        params += (limit,)
        with self._lock:
            self._ensure_open()
            rows = self._db.execute(query, params).fetchall()
        return [self._decode(row) for row in rows]

    def unread_count(self) -> int:
        with self._lock:
            self._ensure_open()
            row = self._db.execute("SELECT COUNT(*) AS n FROM notifications WHERE read_at IS NULL").fetchone()
        return int(row["n"])

    def mark_read(self, notification_id: int) -> dict[str, Any]:
        now = time.time()
        with self._lock:
            self._ensure_open()
            changed = self._db.execute("UPDATE notifications SET read_at=COALESCE(read_at,?) WHERE notification_id=?",
                                       (now, int(notification_id))).rowcount
            if changed != 1:
                raise NotificationError("Notificación no encontrada.")
            row = self._db.execute("SELECT * FROM notifications WHERE notification_id=?", (int(notification_id),)).fetchone()
        return self._decode(row)

    def mark_all_read(self) -> int:
        with self._lock:
            self._ensure_open()
            return int(self._db.execute("UPDATE notifications SET read_at=? WHERE read_at IS NULL", (time.time(),)).rowcount)

    def delete_read(self) -> int:
        with self._lock:
            self._ensure_open()
            return int(self._db.execute("DELETE FROM notifications WHERE read_at IS NOT NULL").rowcount)

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._db.close()
                self._closed = True
