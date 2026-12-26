from __future__ import annotations

import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator
from core.settings import resolve_project_path


class TaskManager:
    """Gestor persistente de tareas y estados."""

    def __init__(self, db_path: str = "data/tasks.db") -> None:
        self.db_path = resolve_project_path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._wal_initialized = False
        with self._db() as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS tasks(
                id TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending', priority TEXT NOT NULL DEFAULT 'normal',
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
            )""")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status, created_at DESC)")

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=15)
        conn.row_factory = sqlite3.Row
        if not self._wal_initialized:
            conn.execute("PRAGMA journal_mode=WAL")
            self._wal_initialized = True
        conn.execute("PRAGMA busy_timeout=15000")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def create(self, title: str, description: str = "", priority: str = "normal") -> dict:
        title = title.strip()
        if not title or len(title) > 200:
            raise ValueError("El título debe tener entre 1 y 200 caracteres.")
        if priority not in {"low", "normal", "high"}:
            raise ValueError("Prioridad no válida.")
        task_id = uuid.uuid4().hex[:12]
        with self._db() as conn:
            conn.execute("INSERT INTO tasks(id,title,description,priority) VALUES(?,?,?,?)",
                         (task_id, title, description[:2000], priority))
        return self.get(task_id)

    def create_many(self, titles: list[str], description: str = "", priority: str = "normal") -> list[dict]:
        """Creates a group of tasks atomically; either all are saved or none are."""
        if not isinstance(titles, list) or not 1 <= len(titles) <= 20:
            raise ValueError("Debes indicar entre 1 y 20 tareas.")
        if priority not in {"low", "normal", "high"}:
            raise ValueError("Prioridad no válida.")
        if not isinstance(description, str) or len(description) > 2000:
            raise ValueError("La descripción supera 2000 caracteres o no es texto.")
        clean_titles = []
        for title in titles:
            if not isinstance(title, str):
                raise ValueError("Todos los títulos deben ser texto.")
            item = title.strip()
            if not item or len(item) > 200:
                raise ValueError("Cada título debe tener entre 1 y 200 caracteres.")
            clean_titles.append(item)
        identifiers = [uuid.uuid4().hex[:12] for _ in clean_titles]
        with self._db() as conn:
            conn.executemany(
                "INSERT INTO tasks(id,title,description,priority) VALUES(?,?,?,?)",
                [(identifier, title, description, priority)
                 for identifier, title in zip(identifiers, clean_titles)],
            )
            rows = conn.execute(
                f"SELECT * FROM tasks WHERE id IN ({','.join('?' for _ in identifiers)})",
                identifiers,
            ).fetchall()
        by_id = {row["id"]: dict(row) for row in rows}
        return [by_id[identifier] for identifier in identifiers]

    def get(self, task_id: str) -> dict | None:
        with self._db() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        return dict(row) if row else None

    def list(self, status: str | None = None, limit: int = 100) -> list[dict]:
        limit = max(1, min(int(limit), 200))
        with self._db() as conn:
            if status and status not in {"pending", "in_progress", "done", "cancelled"}:
                raise ValueError("Estado no válido.")
            if status:
                rows = conn.execute("SELECT * FROM tasks WHERE status=? ORDER BY created_at DESC LIMIT ?",
                                    (status, limit)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(row) for row in rows]

    def count(self, status: str | None = None) -> int:
        if status and status not in {"pending", "in_progress", "done", "cancelled"}:
            raise ValueError("Estado no válido.")
        with self._db() as conn:
            if status:
                row = conn.execute("SELECT COUNT(*) AS total FROM tasks WHERE status=?", (status,)).fetchone()
            else:
                row = conn.execute("SELECT COUNT(*) AS total FROM tasks").fetchone()
        return int(row["total"])

    def update_status(self, task_id: str, status: str) -> dict | None:
        if status not in {"pending", "in_progress", "done", "cancelled"}:
            raise ValueError("Estado no válido.")
        with self._db() as conn:
            conn.execute("UPDATE tasks SET status=?, updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?",
                         (status, task_id))
        return self.get(task_id)

    def delete(self, task_id: str) -> bool:
        with self._db() as conn:
            cur = conn.execute("DELETE FROM tasks WHERE id=?", (task_id,))
        return cur.rowcount > 0
