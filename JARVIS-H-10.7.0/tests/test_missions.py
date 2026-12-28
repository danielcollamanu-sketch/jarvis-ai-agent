import pytest
from core.missions import MissionEngine, MissionError

@pytest.fixture
def engine(tmp_path):
    e = MissionEngine(tmp_path / "missions.db")
    yield e
    e.close()

def test_dependency_order_and_completion(engine):
    m = engine.create("Build", "Ship a demo", [
        {"key":"a", "title":"Research"},
        {"key":"b", "title":"Implement", "depends_on":["a"]},
    ])
    a = engine.claim_next(m["id"])
    assert a["title"] == "Research"
    assert engine.claim_next(m["id"]) is None
    engine.complete(a["id"], {"notes":"done"})
    b = engine.claim_next(m["id"])
    assert b["title"] == "Implement"
    assert engine.complete(b["id"])["status"] == "succeeded"

def test_approval_gate(engine):
    m = engine.create("Sensitive", "Do a sensitive action", [{"title":"Send", "approval_required":True}])
    assert engine.claim_next(m["id"]) is None
    step = engine.get(m["id"])["steps"][0]
    assert step["status"] == "awaiting_approval"
    engine.approve(step["id"])
    assert engine.claim_next(m["id"])["id"] == step["id"]

def test_retry_is_bounded(engine):
    m = engine.create("Retry", "Retry task", [{"title":"Work", "max_attempts":2}])
    step = engine.claim_next(m["id"])
    assert engine.fail(step["id"], "temporary")["steps"][0]["status"] == "pending"
    step = engine.claim_next(m["id"])
    assert engine.fail(step["id"], "again")["status"] == "failed"

def test_rejects_cycles(engine):
    with pytest.raises(MissionError):
        engine.create("Cycle", "bad graph", [
            {"key":"a", "title":"A", "depends_on":["b"]},
            {"key":"b", "title":"B", "depends_on":["a"]},
        ])

def test_pause_and_cancel(engine):
    m = engine.create("Pause", "Pause it", [{"title":"One"}])
    engine.pause(m["id"])
    assert engine.claim_next(m["id"]) is None
    engine.resume(m["id"])
    assert engine.claim_next(m["id"]) is not None
    assert engine.cancel(m["id"])["status"] == "cancelled"

def test_persistence(tmp_path):
    path = tmp_path / "persistent.db"
    e = MissionEngine(path)
    m = e.create("Persist", "Keep state", [{"title":"Step"}])
    e.close()
    e = MissionEngine(path)
    assert e.get(m["id"])["title"] == "Persist"
    e.close()
