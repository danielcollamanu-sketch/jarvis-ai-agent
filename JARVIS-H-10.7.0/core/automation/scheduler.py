from __future__ import annotations

import json
import math
import logging
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from core.notifications.center import NotificationCenter

logger = logging.getLogger("jarvis.scheduler")


class ReminderError(ValueError):
    pass


class ReminderService:
    """Almacena recordatorios únicos o recurrentes en UTC (epoch Unix)."""

    def __init__(self, db_path: str | Path, notifications: NotificationCenter) -> None:
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.notifications = notifications
        self._lock = threading.RLock()
        self._closed = False
        self._db = sqlite3.connect(str(self.path), check_same_thread=False, isolation_level=None, timeout=10)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute("PRAGMA busy_timeout=10000")
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS reminders (
                reminder_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                due_at REAL NOT NULL,
                interval_seconds INTEGER,
                enabled INTEGER NOT NULL DEFAULT 1,
                fire_count INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL,
                last_fired_at REAL
            );
            CREATE INDEX IF NOT EXISTS idx_reminders_due ON reminders(enabled,due_at);
        """)

    def _ensure_open(self) -> None:
        if self._closed:
            raise ReminderError("El servicio de recordatorios está cerrado.")

    @staticmethod
    def _decode(row: sqlite3.Row) -> dict[str, Any]:
        return {"id": row["reminder_id"], "title": row["title"], "message": row["message"],
                "due_at": row["due_at"], "interval_seconds": row["interval_seconds"],
                "enabled": bool(row["enabled"]), "fire_count": int(row["fire_count"]),
                "created_at": row["created_at"], "last_fired_at": row["last_fired_at"]}

    def create(self, title: str, message: str, due_at: float,
               interval_seconds: int | None = None) -> dict[str, Any]:
        title, message = str(title).strip(), str(message).strip()
        try:
            due_at = float(due_at)
        except (TypeError, ValueError) as exc:
            raise ReminderError("La fecha del recordatorio no es válida.") from exc
        now = time.time()
        if not title or len(title) > 180:
            raise ReminderError("El título debe contener entre 1 y 180 caracteres.")
        if not message or len(message) > 3000:
            raise ReminderError("El mensaje debe contener entre 1 y 3000 caracteres.")
        if not now < due_at <= now + 365 * 86400:
            raise ReminderError("La fecha debe estar dentro del próximo año.")
        if interval_seconds is not None:
            if isinstance(interval_seconds, bool) or not isinstance(interval_seconds, int):
                raise ReminderError("La repetición debe expresarse en segundos enteros.")
            if not 60 <= interval_seconds <= 365 * 86400:
                raise ReminderError("La repetición debe estar entre 1 minuto y 365 días.")
        reminder_id = str(uuid.uuid4())
        with self._lock:
            self._ensure_open()
            self._db.execute("""INSERT INTO reminders
                (reminder_id,title,message,due_at,interval_seconds,enabled,created_at)
                VALUES(?,?,?,?,?,1,?)""",
                (reminder_id, title, message, due_at, interval_seconds, now))
            row = self._db.execute("SELECT * FROM reminders WHERE reminder_id=?", (reminder_id,)).fetchone()
        return self._decode(row)

    def list(self, include_disabled: bool = True, limit: int = 100) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 200))
        query = "SELECT * FROM reminders"
        if not include_disabled:
            query += " WHERE enabled=1"
        query += " ORDER BY enabled DESC,due_at ASC LIMIT ?"
        with self._lock:
            self._ensure_open()
            rows = self._db.execute(query, (limit,)).fetchall()
        return [self._decode(row) for row in rows]

    def delete(self, reminder_id: str) -> bool:
        with self._lock:
            self._ensure_open()
            return self._db.execute("DELETE FROM reminders WHERE reminder_id=?", (reminder_id,)).rowcount == 1

    def set_enabled(self, reminder_id: str, enabled: bool) -> dict[str, Any]:
        with self._lock:
            self._ensure_open()
            changed = self._db.execute("UPDATE reminders SET enabled=? WHERE reminder_id=?",
                                       (int(bool(enabled)), reminder_id)).rowcount
            if changed != 1:
                raise ReminderError("Recordatorio no encontrado.")
            row = self._db.execute("SELECT * FROM reminders WHERE reminder_id=?", (reminder_id,)).fetchone()
        return self._decode(row)

    def dispatch_due(self, now: float | None = None) -> int:
        """Dispara recordatorios vencidos. La clave única evita duplicados tras reinicio."""
        now = time.time() if now is None else float(now)
        with self._lock:
            self._ensure_open()
            rows = self._db.execute("SELECT * FROM reminders WHERE enabled=1 AND due_at<=? ORDER BY due_at LIMIT 100",
                                    (now,)).fetchall()
        dispatched = 0
        for row in rows:
            reminder_id = row["reminder_id"]
            due_at = float(row["due_at"])
            fire_count = int(row["fire_count"]) + 1
            # Primero se crea la notificación con una clave idempotente. Si el
            # proceso cae antes de actualizar el recordatorio, el siguiente ciclo
            # recupera el mismo registro sin crear una segunda notificación.
            self.notifications.create(
                title=f"Recordatorio: {row['title']}", message=row["message"],
                severity="info", category="reminder",
                source_key=f"reminder:{reminder_id}:{due_at:.6f}",
            )
            with self._lock:
                self._ensure_open()
                if row["interval_seconds"] is None:
                    changed = self._db.execute("""UPDATE reminders SET enabled=0,fire_count=?,last_fired_at=?
                        WHERE reminder_id=? AND enabled=1 AND due_at=?""",
                        (fire_count, now, reminder_id, due_at)).rowcount
                else:
                    interval = int(row["interval_seconds"])
                    next_due = due_at + interval
                    # Evita una ráfaga y calcula el siguiente intervalo en O(1),
                    # incluso tras meses de suspensión del equipo.
                    if next_due <= now:
                        missed = math.floor((now - next_due) / interval) + 1
                        next_due += missed * interval
                    changed = self._db.execute("""UPDATE reminders SET due_at=?,fire_count=?,last_fired_at=?
                        WHERE reminder_id=? AND enabled=1 AND due_at=?""",
                        (next_due, fire_count, now, reminder_id, due_at)).rowcount
            dispatched += int(changed == 1)
        return dispatched

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._db.close()
                self._closed = True


class ReminderScheduler:
    """Hilo residente de baja actividad; no ejecuta código externo."""

    def __init__(self, service: ReminderService, poll_seconds: float = 1.0) -> None:
        self.service = service
        self.poll_seconds = max(0.25, min(float(poll_seconds), 10.0))
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.last_error: str | None = None
        self.last_tick: float | None = None

    @property
    def alive(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def start(self) -> None:
        if self.alive:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="jarvis-reminder-scheduler", daemon=False)
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> bool:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(max(0.1, min(float(timeout), 20.0)))
        return not self.alive

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.service.dispatch_due()
                self.last_error = None
                self.last_tick = time.time()
            except Exception as exc:
                self.last_error = type(exc).__name__
                logger.exception("Error en el planificador de recordatorios")
            self._stop.wait(self.poll_seconds)
