from __future__ import annotations

import sqlite3
import threading
import time
import uuid
from pathlib import Path


class ProfileStore:
    """Named conversation profiles. Conversation rows are scoped separately in memory.db."""

    def __init__(self, db_path: str | Path) -> None:
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(str(self.path), check_same_thread=False, isolation_level=None, timeout=10)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute("PRAGMA busy_timeout=10000")
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS profiles (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                created_at REAL NOT NULL,
                last_used REAL
            );
            INSERT OR IGNORE INTO profiles(id,name,created_at)
            VALUES('default','Predeterminado',strftime('%s','now'));
        """)
        self._closed = False

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("El almacén de perfiles está cerrado.")

    def list(self) -> list[dict]:
        with self._lock:
            self._ensure_open()
            return [dict(row) for row in self._db.execute(
                "SELECT id,name,created_at,last_used FROM profiles ORDER BY created_at,id"
            ).fetchall()]

    def exists(self, profile_id: str) -> bool:
        if not isinstance(profile_id, str) or not profile_id or len(profile_id) > 80:
            return False
        with self._lock:
            self._ensure_open()
            return self._db.execute("SELECT 1 FROM profiles WHERE id=?", (profile_id,)).fetchone() is not None

    def create(self, name: str) -> dict:
        if not isinstance(name, str):
            raise ValueError("El nombre del perfil debe ser texto.")
        name = " ".join(name.split())
        if not name or len(name) > 60:
            raise ValueError("El nombre del perfil debe tener entre 1 y 60 caracteres.")
        profile_id = str(uuid.uuid4())
        with self._lock:
            self._ensure_open()
            try:
                self._db.execute("INSERT INTO profiles(id,name,created_at) VALUES(?,?,?)",
                                 (profile_id, name, time.time()))
            except sqlite3.IntegrityError as exc:
                raise ValueError("Ya existe un perfil con ese nombre.") from exc
        return {"id": profile_id, "name": name}

    def touch(self, profile_id: str) -> None:
        with self._lock:
            self._ensure_open()
            self._db.execute("UPDATE profiles SET last_used=? WHERE id=?", (time.time(), profile_id))

    def delete(self, profile_id: str) -> bool:
        if profile_id == "default":
            raise ValueError("No se puede eliminar el perfil predeterminado.")
        with self._lock:
            self._ensure_open()
            return self._db.execute("DELETE FROM profiles WHERE id=?", (profile_id,)).rowcount == 1

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._db.close()
                self._closed = True
