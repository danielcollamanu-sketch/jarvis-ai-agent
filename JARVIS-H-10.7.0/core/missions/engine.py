from __future__ import annotations

import json
import math
import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any


class MissionError(ValueError):
    """Error de validación o transición de una misión."""


_TERMINAL = {"succeeded", "failed", "cancelled"}


class MissionEngine:
    """Planificador durable con dependencias, aprobaciones, leases y auditoría.

    No ejecuta comandos ni código. El runtime reclama pasos y los entrega a
    herramientas autorizadas; las acciones sensibles conservan su aprobación.
    """

    def __init__(self, db_path: str | Path, lease_seconds: int = 900) -> None:
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        try:
            lease_value = int(lease_seconds)
        except (TypeError, ValueError, OverflowError):
            lease_value = 900
        self.lease_seconds = max(30, min(lease_value, 86_400))
        self._db = sqlite3.connect(str(self.path), check_same_thread=False, timeout=10)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute("PRAGMA busy_timeout=10000")
        self._db.executescript("""
        CREATE TABLE IF NOT EXISTS missions(
          id TEXT PRIMARY KEY, title TEXT NOT NULL, objective TEXT NOT NULL,
          status TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS mission_steps(
          id TEXT PRIMARY KEY, mission_id TEXT NOT NULL, ordinal INTEGER NOT NULL,
          title TEXT NOT NULL, detail TEXT NOT NULL, status TEXT NOT NULL,
          depends_json TEXT NOT NULL, approval_required INTEGER NOT NULL DEFAULT 0,
          attempts INTEGER NOT NULL DEFAULT 0, max_attempts INTEGER NOT NULL DEFAULT 2,
          result_json TEXT, error TEXT, updated REAL NOT NULL,
          lease_until REAL, claim_token TEXT,
          UNIQUE(mission_id, ordinal), FOREIGN KEY(mission_id) REFERENCES missions(id) ON DELETE CASCADE);
        CREATE INDEX IF NOT EXISTS idx_mission_steps ON mission_steps(mission_id,status,ordinal);
        CREATE TABLE IF NOT EXISTS mission_events(
          seq INTEGER PRIMARY KEY AUTOINCREMENT, mission_id TEXT NOT NULL,
          step_id TEXT, event TEXT NOT NULL, detail_json TEXT NOT NULL, created REAL NOT NULL);
        """)
        # Safe migration for databases produced by releases before 8.1.
        columns = {row["name"] for row in self._db.execute("PRAGMA table_info(mission_steps)").fetchall()}
        if "lease_until" not in columns:
            self._db.execute("ALTER TABLE mission_steps ADD COLUMN lease_until REAL")
        if "claim_token" not in columns:
            self._db.execute("ALTER TABLE mission_steps ADD COLUMN claim_token TEXT")
        self._db.execute(
            "UPDATE mission_steps SET lease_until=updated+? WHERE status='running' AND lease_until IS NULL",
            (self.lease_seconds,),
        )
        self._db.execute("PRAGMA foreign_keys=ON")

    @staticmethod
    def _json(value: Any) -> str:
        try:
            payload = json.dumps(value, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError, RecursionError) as exc:
            raise MissionError("Los datos deben ser JSON válido.") from exc
        if len(payload.encode("utf-8")) > 100_000:
            raise MissionError("Los datos superan el límite de 100 KB.")
        return payload

    def _event(self, mission_id: str, step_id: str | None, event: str, detail: Any = None) -> None:
        self._db.execute(
            "INSERT INTO mission_events(mission_id,step_id,event,detail_json,created) VALUES(?,?,?,?,?)",
            (mission_id, step_id, event, self._json(detail or {}), time.time()),
        )

    def create(self, title: str, objective: str, steps: list[dict[str, Any]]) -> dict[str, Any]:
        if not isinstance(title, str) or not isinstance(objective, str):
            raise MissionError("El título y el objetivo deben ser texto.")
        title, objective = title.strip(), objective.strip()
        if not title or len(title) > 160 or not objective or len(objective) > 4000:
            raise MissionError("Título u objetivo fuera de los límites permitidos.")
        if not isinstance(steps, list) or not 1 <= len(steps) <= 50:
            raise MissionError("Una misión requiere entre 1 y 50 pasos.")
        clean, names = [], set()
        for index, raw in enumerate(steps):
            if not isinstance(raw, dict):
                raise MissionError(f"Paso {index + 1} inválido.")
            name, detail, key = raw.get("title"), raw.get("detail", ""), raw.get("key", str(index))
            if not isinstance(name, str) or not isinstance(detail, str) or not isinstance(key, str):
                raise MissionError(f"Nombre, detalle o clave inválida en el paso {index + 1}.")
            name, detail, key = name.strip(), detail.strip(), key.strip()
            if (not name or len(name) > 160 or len(detail) > 2000
                    or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", key) or key in names):
                raise MissionError(f"Nombre, detalle o clave inválida en el paso {index + 1}.")
            names.add(key)
            deps = raw.get("depends_on", [])
            if (not isinstance(deps, list) or any(not isinstance(dep, str) for dep in deps)
                    or len(set(deps)) != len(deps) or key in deps):
                raise MissionError("Dependencias inválidas.")
            approval_required = raw.get("approval_required", False)
            max_attempts = raw.get("max_attempts", 2)
            if not isinstance(approval_required, bool):
                raise MissionError("approval_required debe ser booleano real.")
            if isinstance(max_attempts, bool) or not isinstance(max_attempts, int) or not 1 <= max_attempts <= 5:
                raise MissionError("max_attempts debe ser un entero entre 1 y 5.")
            clean.append({"key": key, "title": name, "detail": detail,
                          "depends_on": list(deps), "approval_required": approval_required,
                          "max_attempts": max_attempts})
        keys = {item["key"] for item in clean}
        if any(set(item["depends_on"]) - keys for item in clean):
            raise MissionError("Una dependencia apunta a un paso inexistente.")
        from core.brain.task_graph import TaskGraph, TaskGraphError
        try:
            TaskGraph.build([{"id": item["key"], "title": item["title"],
                              "depends_on": item["depends_on"]} for item in clean])
        except TaskGraphError as exc:
            raise MissionError(str(exc)) from exc

        mission_id, now = str(uuid.uuid4()), time.time()
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO missions VALUES(?,?,?,?,?,?)",
                (mission_id, title, objective, "active", now, now),
            )
            ids = {item["key"]: str(uuid.uuid4()) for item in clean}
            for index, item in enumerate(clean):
                dependency_ids = [ids[dep] for dep in item["depends_on"]]
                self._db.execute("""INSERT INTO mission_steps
                    (id,mission_id,ordinal,title,detail,status,depends_json,approval_required,max_attempts,updated)
                    VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (ids[item["key"]], mission_id, index, item["title"], item["detail"], "pending",
                     self._json(dependency_ids), int(item["approval_required"]), item["max_attempts"], now),
                )
            self._event(mission_id, None, "mission_created", {"steps": len(clean)})
        return self.get(mission_id)

    def get(self, mission_id: str) -> dict[str, Any]:
        with self._lock:
            mission = self._db.execute("SELECT * FROM missions WHERE id=?", (mission_id,)).fetchone()
            if not mission:
                raise MissionError("Misión no encontrada.")
            rows = self._db.execute(
                "SELECT * FROM mission_steps WHERE mission_id=? ORDER BY ordinal", (mission_id,)
            ).fetchall()
            events = self._db.execute(
                "SELECT seq,event,detail_json,created FROM mission_events WHERE mission_id=? "
                "ORDER BY seq DESC LIMIT 100", (mission_id,),
            ).fetchall()
        return {
            "id": mission["id"], "title": mission["title"], "objective": mission["objective"],
            "status": mission["status"], "created_at": mission["created"], "updated_at": mission["updated"],
            "steps": [{
                "id": row["id"], "title": row["title"], "detail": row["detail"], "status": row["status"],
                "depends_on": json.loads(row["depends_json"]), "approval_required": bool(row["approval_required"]),
                "attempts": row["attempts"], "max_attempts": row["max_attempts"],
                "lease_until": row["lease_until"],
                "result": json.loads(row["result_json"]) if row["result_json"] else None,
                "error": row["error"],
            } for row in rows],
            "events": [{"seq": event["seq"], "event": event["event"],
                        "detail": json.loads(event["detail_json"]), "created_at": event["created"]}
                       for event in events],
        }

    def approve(self, step_id: str) -> dict[str, Any]:
        with self._lock, self._db:
            row = self._db.execute("SELECT * FROM mission_steps WHERE id=?", (step_id,)).fetchone()
            if not row or not row["approval_required"] or row["status"] != "awaiting_approval":
                raise MissionError("El paso no está pendiente de aprobación.")
            mission = self._db.execute(
                "SELECT status FROM missions WHERE id=?", (row["mission_id"],)
            ).fetchone()
            if not mission or mission["status"] != "active":
                raise MissionError("No se puede aprobar un paso de una misión pausada o terminal.")
            self._db.execute(
                "UPDATE mission_steps SET status='pending',approval_required=0,updated=? WHERE id=?",
                (time.time(), step_id),
            )
            self._event(row["mission_id"], step_id, "approved")
        return self.get(row["mission_id"])

    def claim_next(self, mission_id: str) -> dict[str, Any] | None:
        """Claim a ready step with a bounded lease; does not execute its work."""
        with self._lock, self._db:
            mission = self._db.execute("SELECT status FROM missions WHERE id=?", (mission_id,)).fetchone()
            if not mission:
                raise MissionError("Misión no encontrada.")
            if mission["status"] != "active":
                return None
            now = time.time()
            expired = self._db.execute(
                "SELECT * FROM mission_steps WHERE mission_id=? AND status='running' "
                "AND lease_until IS NOT NULL AND lease_until<=? ORDER BY ordinal", (mission_id, now),
            ).fetchall()
            for row in expired:
                retryable = row["attempts"] < row["max_attempts"]
                next_status = "pending" if retryable else "failed"
                self._db.execute(
                    "UPDATE mission_steps SET status=?,error=?,lease_until=NULL,claim_token=NULL,updated=? "
                    "WHERE id=? AND status='running' AND lease_until<=?",
                    (next_status, "Lease vencido; paso recuperado." if retryable else "Lease vencido y se agotaron los intentos.",
                     now, row["id"], now),
                )
                self._event(mission_id, row["id"], "lease_expired_retry" if retryable else "lease_expired_failed")
            self._refresh_status(mission_id)
            mission = self._db.execute("SELECT status FROM missions WHERE id=?", (mission_id,)).fetchone()
            if not mission or mission["status"] != "active":
                return None

            rows = self._db.execute(
                "SELECT * FROM mission_steps WHERE mission_id=? AND status='pending' ORDER BY ordinal",
                (mission_id,),
            ).fetchall()
            for row in rows:
                dependencies = json.loads(row["depends_json"])
                if dependencies:
                    placeholders = ",".join("?" for _ in dependencies)
                    completed = self._db.execute(
                        f"SELECT COUNT(*) FROM mission_steps WHERE id IN ({placeholders}) AND status='succeeded'",
                        dependencies,
                    ).fetchone()[0]
                    if completed != len(dependencies):
                        continue
                if row["approval_required"]:
                    self._db.execute(
                        "UPDATE mission_steps SET status='awaiting_approval',updated=? WHERE id=?",
                        (now, row["id"]),
                    )
                    self._event(mission_id, row["id"], "approval_requested")
                    continue
                token, lease_until = uuid.uuid4().hex, now + self.lease_seconds
                changed = self._db.execute(
                    "UPDATE mission_steps SET status='running',attempts=attempts+1,updated=?,lease_until=?,claim_token=? "
                    "WHERE id=? AND status='pending'",
                    (now, lease_until, token, row["id"]),
                ).rowcount
                if changed:
                    self._event(mission_id, row["id"], "step_claimed", {"lease_seconds": self.lease_seconds})
                    return {"id": row["id"], "title": row["title"], "detail": row["detail"],
                            "attempt": row["attempts"] + 1, "claim_token": token, "lease_until": lease_until}
            self._refresh_status(mission_id)
            return None

    def renew_lease(self, step_id: str, claim_token: str, lease_seconds: int | None = None) -> dict[str, Any]:
        """Extend a running step's lease; possession of its claim token is mandatory."""
        if not isinstance(claim_token, str) or len(claim_token) != 32:
            raise MissionError("Se requiere el token de reclamación válido.")
        try:
            duration = self.lease_seconds if lease_seconds is None else int(lease_seconds)
        except (TypeError, ValueError, OverflowError) as exc:
            raise MissionError("Duración de concesión no válida.") from exc
        if isinstance(lease_seconds, bool) or not 30 <= duration <= 86_400:
            raise MissionError("La renovación debe estar entre 30 segundos y 24 horas.")
        with self._lock, self._db:
            row = self._db.execute("SELECT * FROM mission_steps WHERE id=?", (step_id,)).fetchone()
            now = time.time()
            if not row or row["status"] != "running" or row["claim_token"] != claim_token:
                raise MissionError("La tarea no está activa o el token no coincide.")
            if row["lease_until"] is None or row["lease_until"] <= now:
                raise MissionError("La concesión ya expiró; no puede renovarse.")
            lease_until = now + duration
            self._db.execute("UPDATE mission_steps SET lease_until=?,updated=? WHERE id=?", (lease_until, now, step_id))
            self._event(row["mission_id"], step_id, "lease_renewed", {"lease_seconds": duration})
        return {"step_id": step_id, "lease_until": lease_until, "renewed": True}

    def complete(self, step_id: str, result: Any = None, claim_token: str | None = None) -> dict[str, Any]:
        payload = self._json(result)
        with self._lock, self._db:
            row = self._db.execute("SELECT * FROM mission_steps WHERE id=?", (step_id,)).fetchone()
            if not row or row["status"] != "running":
                raise MissionError("El paso no está en ejecución o su concesión ya expiró.")
            if row["lease_until"] is not None and row["lease_until"] <= time.time():
                raise MissionError("La concesión de ejecución expiró; reclama de nuevo el paso.")
            if claim_token is not None and claim_token != row["claim_token"]:
                raise MissionError("El token de reclamación no coincide.")
            self._db.execute(
                "UPDATE mission_steps SET status='succeeded',result_json=?,error=NULL,updated=?,lease_until=NULL,claim_token=NULL WHERE id=?",
                (payload, time.time(), step_id),
            )
            self._event(row["mission_id"], step_id, "step_succeeded")
            self._refresh_status(row["mission_id"])
        return self.get(row["mission_id"])

    def fail(self, step_id: str, error: str, retry: bool = True,
             claim_token: str | None = None) -> dict[str, Any]:
        if not isinstance(retry, bool):
            raise MissionError("retry debe ser booleano real.")
        error = str(error)[:1000]
        with self._lock, self._db:
            row = self._db.execute("SELECT * FROM mission_steps WHERE id=?", (step_id,)).fetchone()
            if not row or row["status"] != "running":
                raise MissionError("El paso no está en ejecución o su concesión ya expiró.")
            if row["lease_until"] is not None and row["lease_until"] <= time.time():
                raise MissionError("La concesión de ejecución expiró; reclama de nuevo el paso.")
            if claim_token is not None and claim_token != row["claim_token"]:
                raise MissionError("El token de reclamación no coincide.")
            status = "pending" if retry and row["attempts"] < row["max_attempts"] else "failed"
            self._db.execute(
                "UPDATE mission_steps SET status=?,error=?,updated=?,lease_until=NULL,claim_token=NULL WHERE id=?",
                (status, error, time.time(), step_id),
            )
            self._event(row["mission_id"], step_id, "step_retry" if status == "pending" else "step_failed", {"error": error})
            self._refresh_status(row["mission_id"])
        return self.get(row["mission_id"])

    def pause(self, mission_id: str) -> dict[str, Any]:
        return self._set_mission(mission_id, "paused")

    def resume(self, mission_id: str) -> dict[str, Any]:
        return self._set_mission(mission_id, "active")

    def cancel(self, mission_id: str) -> dict[str, Any]:
        with self._lock, self._db:
            exists = self._db.execute("SELECT 1 FROM missions WHERE id=?", (mission_id,)).fetchone()
            if not exists:
                raise MissionError("Misión no encontrada.")
            self._db.execute(
                "UPDATE mission_steps SET status='cancelled',updated=?,lease_until=NULL,claim_token=NULL "
                "WHERE mission_id=? AND status IN ('pending','awaiting_approval','running')",
                (time.time(), mission_id),
            )
            self._db.execute("UPDATE missions SET status='cancelled',updated=? WHERE id=?", (time.time(), mission_id))
            self._event(mission_id, None, "mission_cancelled")
        return self.get(mission_id)

    def _set_mission(self, mission_id: str, status: str) -> dict[str, Any]:
        with self._lock, self._db:
            changed = self._db.execute(
                "UPDATE missions SET status=?,updated=? WHERE id=? AND status IN ('active','paused')",
                (status, time.time(), mission_id),
            ).rowcount
            if not changed:
                raise MissionError("Misión no encontrada o en estado terminal.")
            self._event(mission_id, None, f"mission_{status}")
        return self.get(mission_id)

    def _refresh_status(self, mission_id: str) -> None:
        rows = self._db.execute("SELECT status FROM mission_steps WHERE mission_id=?", (mission_id,)).fetchall()
        states = {row["status"] for row in rows}
        status = "failed" if "failed" in states else "succeeded" if states == {"succeeded"} else "active"
        self._db.execute(
            "UPDATE missions SET status=?,updated=? WHERE id=? AND status='active'",
            (status, time.time(), mission_id),
        )

    def close(self) -> None:
        with self._lock:
            self._db.close()
