"""v63 — lote pesado: 14 skills nuevas (252/250), calculadora con palabras,
familias offline nuevas, retroceso exponencial del cortocircuito LLM,
rate-limit con cabeceras/salud en la API v1 y /api/v1/me.
"""
import hashlib
import time

import pytest
from fastapi.testclient import TestClient

from backend.main import SessionRateLimiter, app
from core.brain.llm_manager import LLMManager
from core.brain.offline_fallback import offline_response as off
from core.brain.tools import SAFE_AGENT_SKILLS
from core.skills import v63_tools
from core.skills.registry import SkillRegistry

NEW_IDS = {
    "totp_generator", "mac_address", "transfer_time", "ascii_chart",
    "tax_tools", "budget_503020", "physics_tools", "trig_solver",
    "complex_numbers", "gpa_calculator", "caesar_codec", "citation_format",
    "heart_rate_zones", "coordinate_convert",
}


def _run(skill_id, args):
    return SkillRegistry().run(skill_id, args)["result"]


# ---------------------------------------------------------------- catálogo
def test_catalog_252_250():
    ids = {s["id"] for s in SkillRegistry().list_skills()}
    assert len(ids) == 268
    assert len(ids & SAFE_AGENT_SKILLS) == 266
    assert ids - SAFE_AGENT_SKILLS == {"secure_token", "task_create"}
    assert NEW_IDS <= ids and NEW_IDS <= SAFE_AGENT_SKILLS


# ------------------------------------------------------------------ skills
def test_totp_rfc_vector():
    # RFC 6238 (SHA-1): secreto ASCII "12345678901234567890", T=59 -> 94287082.
    out = _run("totp_generator", {
        "secret": "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ",
        "digits": 8, "period": 30, "at": 59,
    })
    assert out["code"] == "94287082" and out["counter"] == 1
    with pytest.raises(ValueError):
        v63_tools.totp_generator({"secret": "¡no es base32!"})


def test_mac_classification():
    out = _run("mac_address", {"address": "01:00:5e:00:00:01"})
    assert out["is_multicast"] is True and out["is_broadcast"] is False
    assert out["normalized"] == "01:00:5E:00:00:01" and "FF:FE" in out["eui64"]
    assert _run("mac_address", {"address": "FF-FF-FF-FF-FF-FF"})["is_broadcast"] is True
    plain = _run("mac_address", {"address": "001a2b3c4d5e"})
    assert plain["is_multicast"] is False and plain["is_locally_administered"] is False


def test_transfer_time():
    out = _run("transfer_time", {"size": "500 MB", "bandwidth": "100 Mbps"})
    assert out["seconds"] == 40.0 and out["size_bytes"] == 500_000_000
    assert _run("transfer_time", {"size": "1 GB", "bandwidth": "1 Gbps"})["seconds"] == 8.0


def test_ascii_chart():
    out = _run("ascii_chart", {
        "data": [{"label": "Ene", "value": 12}, {"label": "Feb", "value": 30}],
        "width": 30,
    })
    assert out["rows"] == 2 and out["max_value"] == 30
    assert "Ene" in out["chart"] and "█" * 30 in out["chart"]


def test_tax_tools():
    add = _run("tax_tools", {"operation": "add_tax", "amount": 100, "preset": "peru_igv"})
    assert add["rate_percent"] == 18.0 and add["tax"] == 18.0 and add["gross"] == 118.0
    rem = _run("tax_tools", {"operation": "remove_tax", "amount": 118, "rate_percent": 18})
    assert rem["net"] == 100.0 and rem["tax"] == 18.0


def test_budget_503020():
    out = _run("budget_503020", {
        "income": 3000,
        "expenses": {"renta": 900, "comida": 400, "ocio": 300, "ahorro": 500},
    })
    assert out["buckets"]["needs"]["amount"] == 1300.0
    assert out["buckets"]["wants"]["percent_of_income"] == 10.0
    assert out["remaining"] == 900.0
    assert out["detail"]["ocio"]["bucket"] == "wants"
    assert out["detail"]["ahorro"]["bucket"] == "savings"


def test_physics_tools():
    assert _run("physics_tools", {"operation": "force", "mass": 5, "acceleration": 3})["result"] == 15.0
    vel = _run("physics_tools", {"operation": "velocity", "distance": 100, "time": 20})
    assert vel["result"] == 5.0 and vel["solved"] == "velocity"
    den = _run("physics_tools", {"operation": "density", "mass": 10, "volume": 2})
    assert den["result"] == 5.0 and den["unit"] == "kg/m³"
    assert _run("physics_tools", {"operation": "power_electric", "voltage": 220, "current": 2})["result"] == 440.0


def test_trig_solver():
    out = _run("trig_solver", {"a": 3, "b": 4})
    assert out["c"] == 5.0 and out["area"] == 6.0 and out["C_deg"] == 90.0
    out2 = _run("trig_solver", {"a": 5, "A": 30})
    assert out2["b"] == pytest.approx(8.66, abs=0.01)
    with pytest.raises(ValueError):
        v63_tools.trig_solver({"a": 5, "c": 3})


def test_complex_numbers():
    out = _run("complex_numbers", {"operation": "multiply", "a": "3+4i", "b": "1-2i"})
    assert out["result"] == {"real": 11.0, "imag": -2.0} and out["text"] == "11-2i"
    mod = _run("complex_numbers", {"operation": "modulus", "a": "3+4i"})
    assert mod["modulus"] == 5.0 and mod["argument_degrees"] == pytest.approx(53.13, abs=0.01)


def test_gpa_calculator():
    out = _run("gpa_calculator", {"courses": [
        {"name": "Cálculo", "credits": 4, "grade": "A"},
        {"name": "Física", "credits": 3, "grade": "B+"},
    ]})
    assert out["gpa"] == 3.7 and out["total_credits"] == 7.0


def test_caesar_codec():
    enc = _run("caesar_codec", {"operation": "encode", "text": "Hola", "shift": 3})
    assert enc["result"] == "Krod"
    dec = _run("caesar_codec", {"operation": "decode", "text": "Krod", "shift": 3})
    assert dec["result"] == "Hola"
    crack = _run("caesar_codec", {"operation": "crack", "text": "Krod"})
    assert any(c["text"] == "Hola" for c in crack["candidates"])


def test_citation_format():
    apa = _run("citation_format", {
        "authors": ["García, M."], "year": 2024, "title": "Redes neuronales",
        "outlet": "Revista XY", "type": "article", "style": "apa", "doi": "10.1/abc",
    })
    assert "(2024)" in apa["citation"] and "https://doi.org/10.1/abc" in apa["citation"]
    mla = _run("citation_format", {
        "authors": ["Pérez, J.", "Ruiz, A."], "year": 2021, "title": "Atlas",
        "outlet": "Ed. Sur", "type": "book", "style": "mla",
    })
    assert "et al." in mla["citation"] and "Atlas" in mla["citation"]


def test_heart_rate_zones():
    out = _run("heart_rate_zones", {"age": 30, "resting_hr": 60})
    assert out["max_hr_tanaka"] == 187.0 and len(out["zones"]) == 5
    assert out["zones"][4]["range_bpm"] == [168, 187]
    assert out["zones"][0]["karvonen_bpm"] == [123, 136]


def test_coordinate_convert():
    dms = _run("coordinate_convert", {"operation": "to_dms", "value": 40.7411, "axis": "lat"})
    assert dms["degrees"] == 40 and dms["minutes"] == 44 and dms["hemisphere"] == "N"
    dec = _run("coordinate_convert", {
        "operation": "to_decimal", "degrees": 40, "minutes": 44,
        "seconds": 27.96, "hemisphere": "N", "axis": "lat",
    })
    assert dec["decimal_degrees"] == pytest.approx(40.7411, abs=1e-6)


# ------------------------------------------------------- calculadora palabra
def test_calculator_worded_math():
    assert _run("calculator", {"expression": "6 por 7"})["value"] == 42
    assert _run("calculator", {"expression": "cuanto es 2 mas 2"})["value"] == 4
    assert _run("calculator", {"expression": "calcula 10 entre 4"})["value"] == 2.5
    assert _run("calculator", {"expression": "3 mas 4 multiplicado por 2"})["value"] == 11
    assert _run("calculator", {"expression": "5 al cuadrado"})["value"] == 25
    # la sintaxis simbólica de siempre sigue igual
    assert _run("calculator", {"expression": "6*7"})["value"] == 42


# ------------------------------------------------------------ cerebro offline
def test_offline_v63_families():
    assert "413" in off("cuantos fahrenheit son 212 grados")
    assert "Celsius" in off("cuantos fahrenheit son 212 grados")  # supuesto declarado
    assert "118" in off("impuesto del 18% de 100")
    assert "18" in off("cual es el 18% de 100")  # porcentaje genérico intacto
    assert "44" in off("40.7411 a dms")
    dec = (off("40°44′55″ norte a decimal") or "").replace(",", ".")
    assert "40.748" in dec
    assert "187" in off("zonas de frecuencia cardiaca para 30 anos")
    assert "multicast" in off("mi mac es 01:00:5e:00:00:01")


# ------------------------------------------------------- robustez LLM (v63)
def test_provider_backoff_and_health():
    mgr = LLMManager.__new__(LLMManager)
    mgr._provider_outages = 0
    mgr._provider_down_until = 0.0
    mgr.last_health_status = "offline"
    assert mgr._next_cooldown() == 60.0
    assert mgr._next_cooldown() == 120.0
    assert mgr._next_cooldown() == 240.0
    assert mgr._next_cooldown() == 300.0
    assert mgr._next_cooldown() == 300.0
    health = mgr.provider_health()
    assert health["status"] == "offline" and health["consecutive_outages"] == 5
    assert health["circuit_open"] is False
    mgr._provider_down_until = time.monotonic() + 90
    assert mgr.provider_health()["circuit_open"] is True


def test_session_rate_limiter_status():
    limiter = SessionRateLimiter(max_per_minute=3, window_seconds=60)
    limit, remaining, reset = limiter.status("s1")
    assert (limit, remaining) == (3, 3) and reset == 0.0
    limiter.check("s1")
    limiter.check("s1")
    limit, remaining, reset = limiter.status("s1")
    assert remaining == 1 and reset > 0


# ------------------------------------------------------------------ API v1
def test_v1_health_and_capabilities_v63(monkeypatch):
    monkeypatch.delenv("JARVIS_API_KEYS", raising=False)
    monkeypatch.delenv("JARVIS_API_TOKEN", raising=False)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        h = client.get("/api/v1/health")
        assert h.status_code == 200, h.text
        body = h.json()
        assert "llm" in body and "circuit_open" in body["llm"]
        assert "status" in body["llm"] and "cooldown_remaining_s" in body["llm"]
        c = client.get("/api/v1/capabilities")
        assert c.status_code == 200, c.text
        caps = c.json()
        assert caps["skills_total"] == 268 and caps["skills_safe"] == 266
        assert caps["options"]["job_workers"]["current"] >= 1
        assert caps["options"]["rate_limit_per_minute"] == 60


def test_v1_chat_worded_math_and_rate_headers(monkeypatch):
    monkeypatch.delenv("JARVIS_API_KEYS", raising=False)
    monkeypatch.delenv("JARVIS_API_TOKEN", raising=False)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        r = client.post("/api/v1/chat", json={"message": "calcula 10 entre 4"})
        assert r.status_code == 200, r.text
        assert "2.5" in r.json()["response"]
        assert r.headers.get("x-ratelimit-limit") == "60"
        assert "x-ratelimit-remaining" in r.headers
        assert "x-ratelimit-reset" in r.headers


def test_v1_me_identity(monkeypatch):
    monkeypatch.setenv("JARVIS_API_KEYS", "clave-secreta-v63")
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get("/api/v1/me").status_code == 401
        r = client.get("/api/v1/me", headers={"X-API-Key": "clave-secreta-v63"})
        assert r.status_code == 200, r.text
        body = r.json()
        expected = hashlib.sha256(b"clave-secreta-v63").hexdigest()[:12]
        assert body["auth"] == "api_key" and body["key_fingerprint"] == expected
        assert "clave-secreta-v63" not in body["key_fingerprint"]


def test_v1_me_open_local(monkeypatch):
    monkeypatch.delenv("JARVIS_API_KEYS", raising=False)
    monkeypatch.delenv("JARVIS_API_TOKEN", raising=False)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        r = client.get("/api/v1/me")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["auth"] == "open_local" and body["key_fingerprint"] is None
