"""v64 — robustez total: 15 skills nuevas (267/265), cooldown configurable
y sonda semiabierta, jobs listables/cancelables, cabeceras de seguridad
v1, aritmética con raíz cuadrada y familias offline nuevas.
"""
import time

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from core.brain.llm_manager import LLMManager
from core.brain.offline_fallback import offline_response as off
from core.brain.tools import SAFE_AGENT_SKILLS
from core.runtime.hybrid_runtime import PersistentJobQueue
from core.skills import v64_tools
from core.skills.registry import SkillRegistry

NEW_IDS = {
    "outlier_detect", "percentile_rank", "ideal_gas_law", "note_frequency",
    "sleep_cycles", "roi_calculator", "eisenhower_matrix", "unit_price_compare",
    "race_pace", "decibel_convert", "interval_timer", "beaufort_wind",
    "dew_point", "earthquake_energy", "grade_curve",
}


def _run(skill_id, args):
    return SkillRegistry().run(skill_id, args)["result"]


def _open_client(monkeypatch):
    monkeypatch.delenv("JARVIS_API_KEYS", raising=False)
    monkeypatch.delenv("JARVIS_API_TOKEN", raising=False)
    return TestClient(app, base_url="http://127.0.0.1")


# ---------------------------------------------------------------- catálogo
def test_catalog_267_265():
    ids = {s["id"] for s in SkillRegistry().list_skills()}
    assert len(ids) == 272
    assert len(ids & SAFE_AGENT_SKILLS) == 270
    assert ids - SAFE_AGENT_SKILLS == {"secure_token", "task_create"}
    assert NEW_IDS <= ids and NEW_IDS <= SAFE_AGENT_SKILLS


# ------------------------------------------------------------------ skills
def test_outlier_detect():
    out = _run("outlier_detect", {"data": [10, 11, 9, 10, 12, 11, 10, 95]})
    assert out["count"] == 8
    assert len(out["outliers"]) == 1
    assert out["outliers"][0]["value"] == 95.0 and out["outliers"][0]["level"] == "extremo"
    small = _run("outlier_detect", {"data": [1, 2, 3]})
    assert small["outliers"] == [] and "IQR" in small["note"]


def test_percentile_rank():
    at = _run("percentile_rank", {"data": list(range(1, 11)), "operation": "value_at", "percentile": 90})
    assert at["value"] == pytest.approx(9.1)
    rank = _run("percentile_rank", {"data": list(range(1, 11)), "value": 7})
    assert rank["percentile_rank"] == 65.0 and rank["count_below"] == 6


def test_ideal_gas_law():
    out = _run("ideal_gas_law", {"pressure_kpa": 101.325, "volume_l": 24.5, "moles": 1})
    assert out["solved"] == "temperature_c"
    assert out["temperature_c"] == pytest.approx(25.43, abs=0.05)
    roundtrip = _run("ideal_gas_law", {"volume_l": 24.5, "moles": 1, "temperature_c": out["temperature_c"]})
    assert roundtrip["pressure_kpa"] == pytest.approx(101.325, abs=0.05)


def test_note_frequency():
    assert _run("note_frequency", {"note": "A4"})["frequency_hz"] == 440.0
    assert _run("note_frequency", {"note": "La4"})["frequency_hz"] == 440.0
    assert _run("note_frequency", {"note": "C4"})["frequency_hz"] == pytest.approx(261.626, abs=0.01)
    assert _run("note_frequency", {"note": "Bb3"})["frequency_hz"] == pytest.approx(233.082, abs=0.01)
    back = _run("note_frequency", {"operation": "from_frequency", "frequency_hz": 440})
    assert back["nearest_note"] == "A4" and back["cents_deviation"] == 0.0
    with pytest.raises(ValueError):
        v64_tools.note_frequency({"note": "XYZ9"})


def test_sleep_cycles():
    out = _run("sleep_cycles", {"wake_time": "07:00"})
    plan = {p["cycles"]: p for p in out["plan"]}
    assert plan[6]["bedtime"] == "21:45" and plan[6]["bedtime_day_offset"] == -1
    assert plan[5]["bedtime"] == "23:15"
    assert plan[3]["sleep_minutes"] == 270
    wake = _run("sleep_cycles", {"bedtime": "22:30"})
    assert any(p["wake_time"] == "06:15" for p in wake["plan"])  # 22:30 + 15m latencia + 5 ciclos (7h30)


def test_roi_calculator():
    out = _run("roi_calculator", {"initial": 1000, "final": 1350, "years": 3})
    assert out["roi_percent"] == 35.0 and out["multiple"] == 1.35
    assert out["annualized_percent"] == pytest.approx(10.52, abs=0.02)


def test_eisenhower_matrix():
    out = _run("eisenhower_matrix", {"tasks": [
        {"title": "Urgente e importante", "urgent": True, "important": True},
        {"title": "Importante", "important": True},
        {"title": "Urgente", "urgent": True},
        {"title": "Relleno"},
    ]})
    quads = out["quadrants"]
    do = next(v for k, v in quads.items() if k.startswith("1"))
    sch = next(v for k, v in quads.items() if k.startswith("2"))
    dele = next(v for k, v in quads.items() if k.startswith("3"))
    elim = next(v for k, v in quads.items() if k.startswith("4"))
    assert do["tasks"] == ["Urgente e importante"] and sch["tasks"] == ["Importante"]
    assert dele["tasks"] == ["Urgente"] and elim["tasks"] == ["Relleno"]
    assert out["total_tasks"] == 4


def test_unit_price_compare():
    out = _run("unit_price_compare", {"items": [
        {"name": "Arroz A", "price": 8.5, "quantity": 1, "unit": "kg"},
        {"name": "Arroz B", "price": 4.6, "quantity": 500, "unit": "g"},
    ]})
    assert out["cheapest_by_family"]["precio por kg"] == "Arroz A"
    b = next(i for i in out["items"] if i["name"] == "Arroz B")
    assert b["per_kg"] == pytest.approx(9.2)


def test_race_pace():
    out = _run("race_pace", {"distance_km": 10, "time": "49:30"})
    assert out["pace"] == "4:57 /km" and out["speed_kmh"] == pytest.approx(12.12, abs=0.01)
    pred = _run("race_pace", {"distance_km": 10, "time": "49:30", "target_distance_km": 21.0975})
    hh, mm, ss = (int(x) for x in pred["predicted_time"].split(":"))
    seconds = hh * 3600 + mm * 60 + ss
    assert abs(seconds - 6551) <= 90  # Riegel: 2970 * 2.10975^1.06


def test_decibel_convert():
    assert _run("decibel_convert", {"operation": "gain_to_ratio", "db": 20, "kind": "power"})["ratio"] == 100.0
    assert _run("decibel_convert", {"operation": "ratio_to_gain", "ratio": 10, "kind": "voltage"})["db"] == 20.0
    summed = _run("decibel_convert", {"operation": "sum_sources", "levels_db": [60, 60]})
    assert summed["total_db"] == pytest.approx(63.01, abs=0.01)


def test_interval_timer():
    out = _run("interval_timer", {"rounds": 2, "work_seconds": 40, "rest_seconds": 20, "prepare_seconds": 10})
    assert out["total_seconds"] == 110.0 and out["total_clock"] == "1:50"
    types = [seg["type"] for seg in out["segments"]]
    assert types == ["Preparación", "Trabajo 1", "Descanso 1", "Trabajo 2"]


def test_beaufort_wind():
    out = _run("beaufort_wind", {"speed_kmh": 50})
    assert out["beaufort_force"] == 6 and out["beaufort_label"] == "Brisa fuerte"
    assert _run("beaufort_wind", {"speed_ms": 0})["beaufort_force"] == 0
    assert _run("beaufort_wind", {"speed_ms": 35})["beaufort_force"] == 12


def test_dew_point():
    out = _run("dew_point", {"temperature_c": 28, "relative_humidity_percent": 70})
    assert out["dew_point_c"] == pytest.approx(22.0, abs=0.2)
    assert out["comfort"] == "opresivo"
    assert out["spread_c"] == pytest.approx(6.0, abs=0.2)


def test_earthquake_energy():
    out = _run("earthquake_energy", {"magnitude": 7.1})
    assert "kt" in out["tnt_equivalent"]
    assert out["energy_vs_m6"] == pytest.approx(44.67, abs=0.1)
    assert out["amplitude_vs_m6"] == pytest.approx(12.589, abs=0.01)


def test_grade_curve():
    out = _run("grade_curve", {"scores": [42, 55, 61, 78, 90], "operation": "add_points", "points": 5})
    assert out["adjusted"] == [47.0, 60.0, 66.0, 83.0, 95.0]
    assert out["approved_before_60"] == 3 and out["approved_after_60"] == 4
    sqrt = _run("grade_curve", {"scores": [25, 100], "operation": "sqrt_curve"})
    assert sqrt["adjusted"] == [50.0, 100.0]


# ------------------------------------------------- calculadora y cerebro v64
def test_calculator_worded_roots():
    assert _run("calculator", {"expression": "raiz cuadrada de 81"})["value"] == 9
    assert _run("calculator", {"expression": "calcula la raiz cubica de 27"})["value"] == pytest.approx(3.0, abs=1e-9)
    # como llega desde el agente (verbo ya retirado, artículo delante):
    assert _run("calculator", {"expression": "la raiz cuadrada de 81"})["value"] == 9
    assert _run("calculator", {"expression": "el cuadrado de 9"})["value"] == 81
    assert _run("calculator", {"expression": "calcula el cubo de 3"})["value"] == 27
    assert _run("calculator", {"expression": "cuanto es el percentil 90 de 1 2 3 4 5 6 7 8 9 10"})["value"] == pytest.approx(9.1)


def test_offline_v64_families():
    assert "180.000" in off("cuantos grados son 3.1416 radianes")
    assert "3.1415" in off("cuantos radianes son 180 grados")
    temp = off("212 fahrenheit a grados") or ""
    assert "100" in temp and "Celsius" in temp
    pct = off("cuanto es el percentil 90 de 1 2 3 4 5 6 7 8 9 10") or ""
    assert "9.1" in pct
    # lo anterior sigue igual:
    assert "413" in off("cuantos fahrenheit son 212 grados")
    assert "118" in off("impuesto del 18% de 100")


# ------------------------------------------------------- robustez del LLM
def test_cooldown_cap_from_env(monkeypatch):
    mgr = LLMManager.__new__(LLMManager)
    mgr._provider_outages = 0
    monkeypatch.setenv("JARVIS_DOWN_COOLDOWN_MAX", "120")
    assert mgr._next_cooldown() == 60.0
    assert mgr._next_cooldown() == 120.0
    assert mgr._next_cooldown() == 120.0
    monkeypatch.setenv("JARVIS_DOWN_COOLDOWN_MAX", "basura")
    mgr._provider_outages = 0
    assert mgr._next_cooldown() == 60.0  # inválido -> defecto 300 (primer escalón 60)


def test_provider_health_half_open():
    mgr = LLMManager.__new__(LLMManager)
    mgr._provider_outages = 2
    mgr.last_health_status = "offline"
    mgr._provider_down_until = time.monotonic() - 1.0  # enfriamiento expired
    health = mgr.provider_health()
    assert health["circuit_open"] is False and health["half_open_ready"] is True
    mgr._provider_down_until = time.monotonic() + 30
    assert mgr.provider_health()["half_open_ready"] is False
    mgr._provider_outages = 0
    mgr._provider_down_until = 0.0
    assert mgr.provider_health()["half_open_ready"] is False


# ---------------------------------------------------------------- jobs queue
def test_job_queue_cancel_queued(tmp_path):
    queue = PersistentJobQueue(tmp_path / "jobs.db")
    try:
        first = queue.enqueue("calculator", {"expression": "6*7"})
        second = queue.enqueue("calculator", {"expression": "2+2"})
        cancelled = queue.cancel(first["job_id"])
        assert cancelled["status"] == "cancelled" and cancelled["cancel_requested"] is True
        claimed = queue.claim_next()  # el cancelado se salta
        assert claimed["job_id"] == second["job_id"]
        # cancelar un ya cancelado es idempotente (devuelve el trabajo)
        again = queue.cancel(first["job_id"])
        assert again["status"] == "cancelled"
        with pytest.raises(Exception):
            queue.cancel("no-existe")
    finally:
        queue.close()


# ------------------------------------------------------------------ API v1
def test_v1_security_headers_and_health_queue(monkeypatch):
    with _open_client(monkeypatch) as client:
        h = client.get("/api/v1/health")
        assert h.status_code == 200, h.text
        assert h.headers.get("x-content-type-options") == "nosniff"
        assert h.headers.get("cache-control") == "no-store"
        body = h.json()
        assert "queued" in body["jobs"] and "running" in body["jobs"]
        assert "half_open_ready" in body["llm"]
        caps = client.get("/api/v1/capabilities").json()
        assert caps["options"]["down_cooldown_max_s"]["env"] == "JARVIS_DOWN_COOLDOWN_MAX"


def test_v1_jobs_list_and_cancel_unknown(monkeypatch):
    with _open_client(monkeypatch) as client:
        listed = client.get("/api/v1/jobs", params={"status": "queued", "limit": 5})
        assert listed.status_code == 200, listed.text
        body = listed.json()
        assert body["count"] == len(body["jobs"]) and body["api_version"] == "v1"
        bad = client.get("/api/v1/jobs", params={"status": "inventado"})
        assert bad.status_code == 400
        missing = client.delete("/api/v1/jobs/no-existe-123")
        assert missing.status_code == 404


def test_v1_job_lifecycle_then_cancel_conflict(monkeypatch):
    with _open_client(monkeypatch) as client:
        created = client.post("/api/v1/jobs", json={
            "skill_id": "calculator", "arguments": {"expression": "6*7"}})
        assert created.status_code == 202, created.text
        job_id = created.json()["job"]["job_id"]
        deadline = time.time() + 10
        job = {}
        while time.time() < deadline:
            job = client.get(f"/api/v1/jobs/{job_id}").json()["job"]
            if job["status"] in ("succeeded", "failed"):
                break
            time.sleep(0.1)
        assert job["status"] == "succeeded" and "42" in str(job["result"])
        conflict = client.delete(f"/api/v1/jobs/{job_id}")
        assert conflict.status_code == 400  # ya terminó: no cancelable
        listed = client.get("/api/v1/jobs", params={"status": "succeeded", "limit": 3}).json()
        assert any(j["job_id"] == job_id for j in listed["jobs"])
