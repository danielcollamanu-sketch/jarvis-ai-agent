from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path
from typing import Any


class UsageMeter:
    """Local token and cost telemetry. Missing provider usage is explicitly estimated."""

    def __init__(self, db_path: str | Path, cost_per_1k: dict[str, Any] | None = None) -> None:
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(str(self.path), check_same_thread=False, isolation_level=None, timeout=10)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute("PRAGMA busy_timeout=10000")
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS usage_events(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                model TEXT NOT NULL,
                task_type TEXT NOT NULL,
                session_id TEXT NOT NULL,
                profile_id TEXT NOT NULL,
                prompt_tokens INTEGER NOT NULL,
                completion_tokens INTEGER NOT NULL,
                estimated INTEGER NOT NULL,
                cost_usd REAL NOT NULL,
                duration_ms INTEGER NOT NULL,
                created_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_usage_created ON usage_events(created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_usage_session ON usage_events(session_id,created_at DESC);
        """)
        self.cost_per_1k = cost_per_1k or {}
        self._closed = False

    def record(self, *, model: str, task_type: str, session_id: str, profile_id: str,
               prompt_tokens: int, completion_tokens: int, estimated: bool,
               duration_ms: int, input_cost_per_1k: float = 0.0,
               output_cost_per_1k: float = 0.0) -> None:
        p = max(0, min(int(prompt_tokens), 10_000_000))
        c = max(0, min(int(completion_tokens), 10_000_000))
        cost = (p * max(0.0, float(input_cost_per_1k)) + c * max(0.0, float(output_cost_per_1k))) / 1000.0
        with self._lock:
            if self._closed:
                return
            self._db.execute("""INSERT INTO usage_events
                (model,task_type,session_id,profile_id,prompt_tokens,completion_tokens,estimated,cost_usd,duration_ms,created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (str(model)[:120], str(task_type)[:40], str(session_id)[:128], str(profile_id)[:80],
                 p, c, int(bool(estimated)), round(cost, 10), max(0, int(duration_ms)), time.time()))

    def summary(self, profile_id: str | None = None, limit: int = 20) -> dict:
        limit = max(1, min(int(limit), 100))
        where, params = ("WHERE profile_id=?", [profile_id]) if profile_id else ("", [])
        with self._lock:
            if self._closed:
                raise RuntimeError("El medidor de uso está cerrado.")
            row = self._db.execute(f"""SELECT COUNT(*) AS calls,
                COALESCE(SUM(prompt_tokens),0) AS prompt_tokens,
                COALESCE(SUM(completion_tokens),0) AS completion_tokens,
                COALESCE(SUM(cost_usd),0) AS cost_usd,
                COALESCE(AVG(duration_ms),0) AS avg_duration_ms,
                COALESCE(SUM(estimated),0) AS estimated_calls
                FROM usage_events {where}""", params).fetchone()
            recent = self._db.execute(f"SELECT * FROM usage_events {where} ORDER BY id DESC LIMIT ?",
                                      [*params, limit]).fetchall()
        return {"totals": {"calls": int(row["calls"]), "prompt_tokens": int(row["prompt_tokens"]),
                           "completion_tokens": int(row["completion_tokens"]),
                           "total_tokens": int(row["prompt_tokens"] + row["completion_tokens"]),
                           "cost_usd": round(float(row["cost_usd"]), 8),
                           "avg_duration_ms": round(float(row["avg_duration_ms"]), 1),
                           "estimated_calls": int(row["estimated_calls"])},
                "recent": [dict(item) for item in recent]}

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._db.close()
                self._closed = True
