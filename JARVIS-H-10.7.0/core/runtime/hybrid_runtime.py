from __future__ import annotations

import json
import sqlite3
import hashlib
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable


class JobError(ValueError):
    """Error de validación o estado de un trabajo."""


class PersistentJobQueue:
    """Cola persistente con reclamación atómica y recuperación conservadora."""

    STATUSES = ("queued", "running", "succeeded", "failed", "interrupted", "cancelled")
    DEFAULT_SAFE_SKILLS = frozenset({
        "calculator", "unit_converter", "text_analyzer", "json_formatter",
        "time_now", "system_diagnostics", "date_calculator", "csv_analyzer",
        "python_syntax_check", "text_diff", "hash_text", "base64_codec",
        "data_statistics", "markdown_outline", "html_text_extract", "json_path_query",
        "text_similarity", "uuid_generator", "csv_to_json", "json_diff", "url_inspector",
    })

    def __init__(self, db_path: str | Path, allowed_skills: set[str] | frozenset[str] | None = None) -> None:
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.allowed_skills = frozenset(allowed_skills or self.DEFAULT_SAFE_SKILLS)
        self._lock = threading.RLock()
        self._closed = False
        self._db = sqlite3.connect(str(self.path), check_same_thread=False, isolation_level=None, timeout=10)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.execute("PRAGMA busy_timeout=10000")
        self._db.executescript("""
        CREATE TABLE IF NOT EXISTS hybrid_jobs (
            job_id TEXT PRIMARY KEY,
            skill_id TEXT NOT NULL,
            arguments_json TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN
                ('queued','running','succeeded','failed','interrupted','cancelled')),
            created_at REAL NOT NULL,
            started_at REAL,
            finished_at REAL,
            updated_at REAL NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,
            cancel_requested INTEGER NOT NULL DEFAULT 0,
            result_json TEXT,
            error TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_hybrid_jobs_status_created
            ON hybrid_jobs(status, created_at);
        CREATE TABLE IF NOT EXISTS hybrid_events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id TEXT NOT NULL,
            at REAL NOT NULL,
            event TEXT NOT NULL,
            detail_json TEXT NOT NULL,
            previous_hash TEXT NOT NULL DEFAULT '',
            entry_hash TEXT NOT NULL DEFAULT '',
            FOREIGN KEY(job_id) REFERENCES hybrid_jobs(job_id)
        );
        """)
        # Forward-compatible migration for databases created by 5.3.0.
        columns = {row["name"] for row in self._db.execute("PRAGMA table_info(hybrid_events)").fetchall()}
        if "previous_hash" not in columns:
            self._db.execute("ALTER TABLE hybrid_events ADD COLUMN previous_hash TEXT NOT NULL DEFAULT ''")
        if "entry_hash" not in columns:
            self._db.execute("ALTER TABLE hybrid_events ADD COLUMN entry_hash TEXT NOT NULL DEFAULT ''")
        self._rebuild_missing_event_hashes()
        # Un trabajo running al arrancar pudo haber producido efectos externos.
        # Se marca interrupted; nunca se repite a ciegas.
        with self._transaction() as db:
            rows = db.execute("SELECT job_id FROM hybrid_jobs WHERE status='running'").fetchall()
            now = time.time()
            for row in rows:
                db.execute("""UPDATE hybrid_jobs SET status='interrupted',updated_at=?,
                    finished_at=?,error=? WHERE job_id=? AND status='running'""",
                    (now, now, "El proceso terminó antes de confirmar el resultado.", row["job_id"]))
                self._event(db, row["job_id"], "job.interrupted", {"reason": "runtime_restart"})

    def _transaction(self):
        return _Transaction(self)

    def _ensure_open(self):
        if self._closed:
            raise JobError("La cola ya está cerrada.")

    @staticmethod
    def _event_hash(previous_hash: str, at: float, job_id: str, event: str, detail_json: str) -> str:
        material = f"{previous_hash}|{at:.6f}|{job_id}|{event}|{detail_json}".encode("utf-8")
        return hashlib.sha256(material).hexdigest()

    def _rebuild_missing_event_hashes(self) -> None:
        """Backfill the new hash chain for pre-5.4 job histories."""
        with self._lock:
            rows = self._db.execute("SELECT event_id,job_id,at,event,detail_json,entry_hash FROM hybrid_events ORDER BY event_id").fetchall()
            if not rows or all(row["entry_hash"] for row in rows):
                return
            previous = "0" * 64
            self._db.execute("BEGIN IMMEDIATE")
            try:
                for row in rows:
                    entry = self._event_hash(previous, row["at"], row["job_id"], row["event"], row["detail_json"])
                    self._db.execute("UPDATE hybrid_events SET previous_hash=?,entry_hash=? WHERE event_id=?",
                                     (previous, entry, row["event_id"]))
                    previous = entry
                self._db.execute("COMMIT")
            except Exception:
                self._db.execute("ROLLBACK")
                raise

    def _event(self, db: sqlite3.Connection, job_id: str, event: str, detail: dict[str, Any]) -> None:
        detail_json = json.dumps(detail, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))
        previous_row = db.execute("SELECT entry_hash FROM hybrid_events ORDER BY event_id DESC LIMIT 1").fetchone()
        previous = previous_row["entry_hash"] if previous_row and previous_row["entry_hash"] else "0" * 64
        at = time.time()
        entry = self._event_hash(previous, at, job_id, event, detail_json)
        db.execute("INSERT INTO hybrid_events(job_id,at,event,detail_json,previous_hash,entry_hash) VALUES(?,?,?,?,?,?)",
                   (job_id, at, event, detail_json, previous, entry))

    def enqueue(self, skill_id: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(skill_id, str) or skill_id not in self.allowed_skills:
            raise JobError("La habilidad no está autorizada para trabajos en segundo plano.")
        if not isinstance(arguments, dict) or len(arguments) > 20:
            raise JobError("Los argumentos deben ser un objeto de hasta 20 campos.")
        try:
            payload = json.dumps(arguments, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError, RecursionError) as exc:
            raise JobError("Los argumentos no son JSON válido.") from exc
        if len(payload.encode("utf-8")) > 100_000:
            raise JobError("Los argumentos superan el límite de 100 KB.")
        now, job_id = time.time(), str(uuid.uuid4())
        with self._transaction() as db:
            self._ensure_open()
            db.execute("""INSERT INTO hybrid_jobs
                (job_id,skill_id,arguments_json,status,created_at,updated_at)
                VALUES(?,?,?,?,?,?)""", (job_id, skill_id, payload, "queued", now, now))
            self._event(db, job_id, "job.queued", {"skill_id": skill_id})
        return self.get(job_id)

    def claim_next(self) -> dict[str, Any] | None:
        now = time.time()
        with self._transaction() as db:
            self._ensure_open()
            row = db.execute("""SELECT * FROM hybrid_jobs
                WHERE status='queued' AND cancel_requested=0
                ORDER BY created_at ASC LIMIT 1""").fetchone()
            if row is None:
                return None
            changed = db.execute("""UPDATE hybrid_jobs
                SET status='running',started_at=?,updated_at=?,attempts=attempts+1
                WHERE job_id=? AND status='queued' AND cancel_requested=0""",
                (now, now, row["job_id"])).rowcount
            if changed != 1:
                return None
            self._event(db, row["job_id"], "job.started", {"attempt": row["attempts"] + 1})
            return self._decode(db.execute(
                "SELECT * FROM hybrid_jobs WHERE job_id=?", (row["job_id"],)).fetchone())

    def finish(self, job_id: str, result: dict[str, Any]) -> None:
        if not isinstance(result, dict):
            raise JobError("El resultado debe ser un objeto.")
        try:
            result_json = json.dumps(result, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError, RecursionError) as exc:
            raise JobError("El resultado no es JSON serializable.") from exc
        if len(result_json.encode("utf-8")) > 200_000:
            raise JobError("El resultado supera el límite de 200 KB.")
        now = time.time()
        with self._transaction() as db:
            row = db.execute("SELECT status,cancel_requested FROM hybrid_jobs WHERE job_id=?",
                             (job_id,)).fetchone()
            if row is None or row["status"] != "running":
                raise JobError("El trabajo ya no está en ejecución.")
            # A running Python executor cannot be force-killed safely. Preserve the
            # truthful outcome and record when a cancellation request arrived too late.
            status = "succeeded"
            db.execute("""UPDATE hybrid_jobs SET status=?,result_json=?,finished_at=?,updated_at=?,error=NULL
                WHERE job_id=? AND status='running'""", (status, result_json, now, now, job_id))
            event = "job.finished_after_cancel_request" if row["cancel_requested"] else "job.succeeded"
            self._event(db, job_id, event, {"result_keys": sorted(result.keys())[:30],
                                            "cancel_requested": bool(row["cancel_requested"])})

    def fail(self, job_id: str, error: str) -> None:
        now = time.time()
        safe_error = str(error)[:300]
        with self._transaction() as db:
            row = db.execute("SELECT status,cancel_requested FROM hybrid_jobs WHERE job_id=?",
                             (job_id,)).fetchone()
            if row is None or row["status"] != "running":
                return
            status = "failed"
            db.execute("""UPDATE hybrid_jobs SET status=?,error=?,finished_at=?,updated_at=?
                WHERE job_id=? AND status='running'""", (status, safe_error, now, now, job_id))
            self._event(db, job_id, "job.failed", {"error": safe_error,
                                                     "cancel_requested": bool(row["cancel_requested"])})

    def cancel(self, job_id: str) -> dict[str, Any]:
        now = time.time()
        with self._transaction() as db:
            row = db.execute("SELECT status FROM hybrid_jobs WHERE job_id=?", (job_id,)).fetchone()
            if row is None:
                raise JobError("Trabajo no encontrado.")
            status = row["status"]
            if status == "queued":
                db.execute("""UPDATE hybrid_jobs SET status='cancelled',cancel_requested=1,
                    finished_at=?,updated_at=? WHERE job_id=? AND status='queued'""",
                    (now, now, job_id))
                self._event(db, job_id, "job.cancelled", {"phase": "queued"})
            elif status == "running":
                db.execute("UPDATE hybrid_jobs SET cancel_requested=1,updated_at=? WHERE job_id=?",
                           (now, job_id))
                self._event(db, job_id, "job.cancel_requested", {"phase": "running"})
            elif status != "cancelled":
                raise JobError(f"No se puede cancelar un trabajo en estado {status}.")
        return self.get(job_id)

    def cancel_pending(self, reason: str = "emergency_stop") -> dict[str, int]:
        """Cancel queued work and flag running work without pretending to kill it."""
        now = time.time()
        queued_count = 0
        running_count = 0
        safe_reason = str(reason)[:80]
        with self._transaction() as db:
            queued = db.execute("SELECT job_id FROM hybrid_jobs WHERE status='queued'").fetchall()
            for row in queued:
                changed = db.execute("""UPDATE hybrid_jobs SET status='cancelled',cancel_requested=1,
                    finished_at=?,updated_at=? WHERE job_id=? AND status='queued'""",
                    (now, now, row["job_id"])).rowcount
                if changed:
                    queued_count += 1
                    self._event(db, row["job_id"], "job.cancelled", {"reason": safe_reason, "phase": "queued"})
            running = db.execute("SELECT job_id FROM hybrid_jobs WHERE status='running' AND cancel_requested=0").fetchall()
            for row in running:
                changed = db.execute("UPDATE hybrid_jobs SET cancel_requested=1,updated_at=? WHERE job_id=? AND status='running' AND cancel_requested=0",
                                     (now, row["job_id"])).rowcount
                if changed:
                    running_count += 1
                    self._event(db, row["job_id"], "job.cancel_requested", {"reason": safe_reason, "phase": "running"})
        return {"queued_cancelled": queued_count, "running_flagged": running_count}

    def get(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            self._ensure_open()
            row = self._db.execute("SELECT * FROM hybrid_jobs WHERE job_id=?", (job_id,)).fetchone()
        if row is None:
            raise JobError("Trabajo no encontrado.")
        return self._decode(row)

    def list(self, status: str | None = None, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:  # offset v65
        if status is not None and status not in self.STATUSES:
            raise JobError("Estado de trabajo inválido.")
        limit = max(1, min(int(limit), 100))
        offset = max(0, min(int(offset), 100000))
        with self._lock:
            self._ensure_open()
            # rowid DESC como desempate: sin él, dos jobs con el mismo
            # created_at pueden cambiar de orden entre páginas (offset).
            if status:
                rows = self._db.execute("SELECT * FROM hybrid_jobs WHERE status=? ORDER BY created_at DESC, rowid DESC LIMIT ? OFFSET ?",
                                        (status, limit, offset)).fetchall()
            else:
                rows = self._db.execute("SELECT * FROM hybrid_jobs ORDER BY created_at DESC, rowid DESC LIMIT ? OFFSET ?",
                                        (limit, offset)).fetchall()
        return [self._decode(row) for row in rows]

    def events(self, job_id: str, limit: int = 100) -> list[dict[str, Any]]:
        self.get(job_id)
        with self._lock:
            rows = self._db.execute("""SELECT at,event,detail_json FROM hybrid_events
                WHERE job_id=? ORDER BY event_id DESC LIMIT ?""",
                (job_id, max(1, min(int(limit), 200)))).fetchall()
        return [{"at": r["at"], "event": r["event"], "detail": json.loads(r["detail_json"])}
                for r in reversed(rows)]

    def verify_events(self) -> dict[str, Any]:
        with self._lock:
            self._ensure_open()
            rows = self._db.execute("SELECT * FROM hybrid_events ORDER BY event_id").fetchall()
        previous = "0" * 64
        for row in rows:
            expected = self._event_hash(previous, row["at"], row["job_id"], row["event"], row["detail_json"])
            if row["previous_hash"] != previous or row["entry_hash"] != expected:
                return {"intact": False, "bad_event_id": int(row["event_id"]), "entries": len(rows)}
            previous = row["entry_hash"]
        return {"intact": True, "bad_event_id": None, "entries": len(rows)}

    @staticmethod
    def _decode(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "job_id": row["job_id"], "skill_id": row["skill_id"], "status": row["status"],
            "arguments": json.loads(row["arguments_json"]), "created_at": row["created_at"],
            "started_at": row["started_at"], "finished_at": row["finished_at"],
            "updated_at": row["updated_at"], "attempts": row["attempts"],
            "cancel_requested": bool(row["cancel_requested"]),
            "result": json.loads(row["result_json"]) if row["result_json"] else None,
            "error": row["error"],
        }

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._db.close()
                self._closed = True


class _Transaction:
    def __init__(self, queue: PersistentJobQueue) -> None:
        self.queue = queue

    def __enter__(self):
        self.queue._lock.acquire()
        try:
            self.queue._ensure_open()
            self.queue._db.execute("BEGIN IMMEDIATE")
            return self.queue._db
        except Exception:
            self.queue._lock.release()
            raise

    def __exit__(self, exc_type, exc, tb):
        try:
            self.queue._db.execute("ROLLBACK" if exc_type else "COMMIT")
        finally:
            self.queue._lock.release()


class JobWorker:
    """Pool de workers (v62: `workers` hilos, 1..8); no reintenta tareas.

    El claim de jobs es transaccional (BEGIN IMMEDIATE + UPDATE con
    rowcount), así que varios hilos pueden reclamar trabajos distintos
    en paralelo sin duplicar ejecuciones. Con el valor histórico de 1
    el comportamiento es idéntico al anterior.
    """

    def __init__(self, queue: PersistentJobQueue,
                 skill_runner: Callable[[str, dict[str, Any]], dict[str, Any]],
                 emergency_stopped: Callable[[], bool], poll_seconds: float = 0.5,
                 workers: int = 1) -> None:
        self.queue, self.skill_runner = queue, skill_runner
        self.emergency_stopped = emergency_stopped
        self.poll_seconds = max(0.1, min(float(poll_seconds), 5.0))
        try:
            self.workers = max(1, min(int(workers), 8))
        except (TypeError, ValueError):
            self.workers = 1
        self._stop, self._wake = threading.Event(), threading.Event()
        self._threads: list[threading.Thread] = []
        self._thread: threading.Thread | None = None  # compat: primer hilo

    @property
    def alive(self) -> bool:
        return any(thread.is_alive() for thread in self._threads)

    @property
    def worker_count(self) -> int:
        return len(self._threads)

    def start(self) -> None:
        if self.alive:
            return
        self._stop.clear()
        self._threads = [
            threading.Thread(target=self._run, name=f"jarvis-job-worker-{index + 1}",
                             daemon=False)
            for index in range(self.workers)
        ]
        self._thread = self._threads[0] if self._threads else None
        for thread in self._threads:
            thread.start()

    def notify(self) -> None:
        self._wake.set()

    def stop(self, timeout: float = 10.0) -> bool:
        self._stop.set()
        self._wake.set()
        budget = max(0.1, min(float(timeout), 30.0))
        deadline = time.monotonic() + budget
        for thread in self._threads:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            thread.join(remaining)
        return not self.alive

    def _run(self) -> None:
        while not self._stop.is_set():
            if self.emergency_stopped():
                self._wake.wait(self.poll_seconds)
                self._wake.clear()
                continue
            job = self.queue.claim_next()
            if job is None:
                self._wake.wait(self.poll_seconds)
                self._wake.clear()
                continue
            try:
                if self.emergency_stopped():
                    self.queue.fail(job["job_id"], "Parada de emergencia activa.")
                    continue
                result = self.skill_runner(job["skill_id"], job["arguments"])
                if not isinstance(result, dict):
                    raise JobError("El ejecutor no devolvió un objeto.")
                self.queue.finish(job["job_id"], result)
            except Exception as exc:
                self.queue.fail(job["job_id"], f"Fallo: {type(exc).__name__}")
