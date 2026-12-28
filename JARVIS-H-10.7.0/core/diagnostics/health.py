from __future__ import annotations

import platform
import shutil
import sqlite3
import time
from contextlib import closing
from urllib.parse import quote
from pathlib import Path
from typing import Any


def _sqlite_check(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"status": "missing", "integrity": None, "size_bytes": 0}
    try:
        # Read-only connection; diagnostics must never mutate or repair databases.
        uri = f"file:{quote(path.as_posix(), safe='/:')}?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=4)) as db:
            row = db.execute("PRAGMA quick_check").fetchone()
        integrity = str(row[0]) if row else "no_result"
        return {"status": "ok" if integrity == "ok" else "warning",
                "integrity": integrity, "size_bytes": path.stat().st_size}
    except (sqlite3.Error, OSError) as exc:
        return {"status": "error", "integrity": type(exc).__name__, "size_bytes": 0}


def build_diagnostics(runtime: Any) -> dict[str, Any]:
    """Returns an operational snapshot without secrets, paths, or database contents."""
    stores = {
        "memory": runtime.memory.db_path,
        "tasks": runtime.tasks.db_path,
        "jobs": runtime.job_queue.path,
        "security": runtime.actions.ledger.path,
        "learning": runtime.learning.path,
        "reminders": runtime.reminders.path,
        "notifications": runtime.notifications.path,
        "knowledge": runtime.knowledge.path,
        "workflows": runtime.workflows.path,
        "profiles": runtime.profiles.path,
        "usage": runtime.llm.usage.path,
    }
    databases = {name: _sqlite_check(Path(path)) for name, path in stores.items()}
    audit = runtime.actions.verify_audit()
    job_audit = runtime.job_queue.verify_events()
    disk = shutil.disk_usage(Path(runtime.learning.path).parent)
    components = {
        "llm_client": runtime.llm.client is not None,
        "job_worker": runtime.job_worker.alive,
        "reminder_scheduler": runtime.reminder_scheduler.alive,
        "emergency_stop": runtime.actions.is_emergency_stopped(),
        "fts5": runtime.knowledge.fts_available,
        "learning_retrieval": True,
        "semantic_embeddings": bool(runtime.embedder.enabled),
        "profiles": True,
        "usage_telemetry": True,
    }
    database_ok = all(item["status"] == "ok" for item in databases.values())
    healthy = database_ok and bool(audit.get("intact")) and bool(job_audit.get("intact")) \
        and components["job_worker"] and components["reminder_scheduler"]
    return {
        "healthy": healthy,
        "generated_at": time.time(),
        "version": str(runtime.config.get("app", {}).get("version", "unknown")),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "uptime_seconds": int(time.time() - runtime.started_at),
        "components": components,
        "databases": databases,
        "audit": {"actions_intact": bool(audit.get("intact")),
                  "action_entries": int(audit.get("entries", 0)),
                  "jobs_intact": bool(job_audit.get("intact")),
                  "job_events": int(job_audit.get("entries", 0))},
        "disk": {"free_bytes": disk.free, "total_bytes": disk.total,
                 "free_gb": round(disk.free / (1024 ** 3), 2)},
    }
