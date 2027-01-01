from contextlib import closing
import time
import pytest

from core.runtime.hybrid_runtime import PersistentJobQueue, JobWorker, JobError


def test_queue_lifecycle_and_cancel(tmp_path):
    q = PersistentJobQueue(tmp_path / "jobs.db", allowed_skills={"calculator"})
    try:
        job = q.enqueue("calculator", {"expression": "6*7"})
        assert job["status"] == "queued"
        claimed = q.claim_next()
        assert claimed["job_id"] == job["job_id"]
        q.finish(job["job_id"], {"value": 42})
        assert q.get(job["job_id"])["status"] == "succeeded"
        assert q.get(job["job_id"])["result"]["value"] == 42
        assert [e["event"] for e in q.events(job["job_id"])] == [
            "job.queued", "job.started", "job.succeeded"
        ]
    finally:
        q.close()


def test_queue_rejects_unapproved_skill_and_bad_json(tmp_path):
    q = PersistentJobQueue(tmp_path / "jobs.db", allowed_skills={"calculator"})
    try:
        with pytest.raises(JobError):
            q.enqueue("shell", {"command": "whoami"})
        with pytest.raises(JobError):
            q.enqueue("calculator", {"bad": object()})
    finally:
        q.close()


def test_running_job_is_interrupted_not_replayed(tmp_path):
    db = tmp_path / "jobs.db"
    q = PersistentJobQueue(db, allowed_skills={"calculator"})
    job = q.enqueue("calculator", {})
    q.claim_next()
    q.close()
    q2 = PersistentJobQueue(db, allowed_skills={"calculator"})
    try:
        assert q2.get(job["job_id"])["status"] == "interrupted"
        assert q2.claim_next() is None
    finally:
        q2.close()


def test_worker_processes_only_allowlisted_jobs(tmp_path):
    q = PersistentJobQueue(tmp_path / "jobs.db", allowed_skills={"calculator"})
    seen = []
    worker = JobWorker(q, lambda skill, args: seen.append((skill, args)) or {"value": 42},
                       emergency_stopped=lambda: False, poll_seconds=0.1)
    try:
        job = q.enqueue("calculator", {"expression": "6*7"})
        worker.start()
        worker.notify()
        deadline = time.time() + 3
        while time.time() < deadline and q.get(job["job_id"])["status"] not in {"succeeded", "failed"}:
            time.sleep(0.02)
        assert q.get(job["job_id"])["status"] == "succeeded"
        assert seen == [("calculator", {"expression": "6*7"})]
    finally:
        assert worker.stop()
        q.close()


def test_cancel_queued_job(tmp_path):
    q = PersistentJobQueue(tmp_path / "jobs.db", allowed_skills={"calculator"})
    try:
        job = q.enqueue("calculator", {})
        assert q.cancel(job["job_id"])["status"] == "cancelled"
        assert q.claim_next() is None
    finally:
        q.close()


def test_job_event_hash_chain_detects_tampering(tmp_path):
    import sqlite3

    db_path = tmp_path / "jobs.db"
    queue = PersistentJobQueue(db_path, allowed_skills={"calculator"})
    try:
        queue.enqueue("calculator", {"expression": "6*7"})
        assert queue.verify_events()["intact"] is True
    finally:
        queue.close()

    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute("UPDATE hybrid_events SET detail_json='{}' WHERE event_id=1")

    tampered = PersistentJobQueue(db_path, allowed_skills={"calculator"})
    try:
        result = tampered.verify_events()
        assert result["intact"] is False
        assert result["bad_event_id"] == 1
    finally:
        tampered.close()


def test_legacy_53_job_events_are_migrated_to_hash_chain(tmp_path):
    import json
    import sqlite3

    db_path = tmp_path / "legacy-jobs.db"
    with closing(sqlite3.connect(db_path)) as db, db:
        db.executescript("""
            CREATE TABLE hybrid_jobs (
                job_id TEXT PRIMARY KEY, skill_id TEXT NOT NULL, arguments_json TEXT NOT NULL,
                status TEXT NOT NULL, created_at REAL NOT NULL, started_at REAL, finished_at REAL,
                updated_at REAL NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
                cancel_requested INTEGER NOT NULL DEFAULT 0, result_json TEXT, error TEXT
            );
            CREATE TABLE hybrid_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL,
                at REAL NOT NULL, event TEXT NOT NULL, detail_json TEXT NOT NULL
            );
            INSERT INTO hybrid_jobs(job_id,skill_id,arguments_json,status,created_at,updated_at)
            VALUES('legacy-job','calculator','{}','queued',1,1);
            INSERT INTO hybrid_events(job_id,at,event,detail_json)
            VALUES('legacy-job',1.0,'job.queued','{"source":"5.3"}');
        """)

    queue = PersistentJobQueue(db_path, allowed_skills={"calculator"})
    try:
        integrity = queue.verify_events()
        assert integrity["intact"] is True
        assert integrity["entries"] == 1
        event = queue.events("legacy-job")[0]
        assert event["detail"]["source"] == "5.3"
    finally:
        queue.close()


def test_emergency_cancel_pending_jobs_does_not_resume_after_clear(tmp_path):
    q = PersistentJobQueue(tmp_path / "jobs.db", allowed_skills={"calculator"})
    try:
        first = q.enqueue("calculator", {"expression": "2+2"})
        second = q.enqueue("calculator", {"expression": "3+3"})
        result = q.cancel_pending("emergency_stop")
        assert result == {"queued_cancelled": 2, "running_flagged": 0}
        assert q.get(first["job_id"])["status"] == "cancelled"
        assert q.get(second["job_id"])["status"] == "cancelled"
        assert q.claim_next() is None
        assert q.verify_events()["intact"] is True
    finally:
        q.close()


def test_running_job_cancel_request_is_reported_as_too_late_if_executor_finishes(tmp_path):
    q = PersistentJobQueue(tmp_path / "jobs.db", allowed_skills={"calculator"})
    try:
        job = q.enqueue("calculator", {})
        q.claim_next()
        assert q.cancel(job["job_id"])["cancel_requested"] is True
        q.finish(job["job_id"], {"value": 42})
        assert q.get(job["job_id"])["status"] == "succeeded"
        assert q.events(job["job_id"])[-1]["event"] == "job.finished_after_cancel_request"
    finally:
        q.close()
