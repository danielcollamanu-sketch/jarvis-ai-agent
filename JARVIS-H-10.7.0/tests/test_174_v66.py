"""v66 — conversiones y documentos: color_palette, base_convert,
url_query_build, markdown_toc, detalle de skill y retry de jobs en la
API v1; saneamiento de conexiones sqlite en tests (closing + commit).
"""
import json
import time

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from core.brain.tools import SAFE_AGENT_SKILLS
from core.skills.registry import SkillRegistry

V66_IDS = ("color_palette", "base_convert", "url_query_build", "markdown_toc")


def _run(skill_id, args):
    return SkillRegistry().run(skill_id, args)["result"]


def _open_client(monkeypatch):
    monkeypatch.delenv("JARVIS_API_KEYS", raising=False)
    monkeypatch.delenv("JARVIS_API_TOKEN", raising=False)
    return TestClient(app, base_url="http://127.0.0.1")


def _wait_terminal(client, job_id, deadline_s=30):
    deadline = time.time() + deadline_s
    payload = {}
    while time.time() < deadline:
        payload = client.get(f"/api/v1/jobs/{job_id}").json()
        if payload.get("job", {}).get("status") in ("succeeded", "failed", "cancelled"):
            return payload["job"]
        time.sleep(0.2)
    raise AssertionError(f"El trabajo {job_id} no terminó a tiempo: {payload}")


# ------------------------------------------------------------------ catálogo
def test_v66_skills_registered_safe_and_hints_run():
    registry = SkillRegistry()
    by_id = {s["id"]: s for s in registry.list_skills()}
    for skill_id in V66_IDS:
        assert skill_id in by_id, skill_id
        assert skill_id in SAFE_AGENT_SKILLS, skill_id
        result = registry.run(skill_id, json.loads(by_id[skill_id]["input_hint"]))["result"]
        assert result is not None


# ------------------------------------------------------------------ paleta
def test_color_palette_harmonic_set():
    out = _run("color_palette", {"color": "#8e69d8", "steps": 3})
    assert out["base"]["hex"] == "#8E69D8"
    assert out["base"]["rgb"] == [142, 105, 216]
    assert out["base"]["hsl"] == [260, 59, 63]
    # Complementario = +180° de tono (80°): verde lima del probe v66.
    assert out["complementary"]["hex"] == "#B3D869"
    assert len(out["analogous"]) == 2 and len(out["triadic"]) == 2
    assert len(out["shades"]) == 3 and len(out["tints"]) == 3

    def luminance(entry):
        r, g, b = (c / 255 for c in entry["rgb"])
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    base_lum = luminance(out["base"])
    assert all(luminance(s) < base_lum for s in out["shades"])
    assert all(luminance(t) > base_lum for t in out["tints"])
    # Formas #rgb y rgb() equivalen a la misma base.
    assert _run("color_palette", {"color": "#fff"})["base"]["hex"] == "#FFFFFF"
    assert _run("color_palette", {"color": "rgb(142, 105, 216)"})["base"]["hex"] == "#8E69D8"
    with pytest.raises(ValueError):
        _run("color_palette", {"color": "no-es-un-color"})
    with pytest.raises(ValueError):
        _run("color_palette", {})


# ------------------------------------------------------------------ bases
def test_base_convert_variants_bigints_and_errors():
    assert _run("base_convert", {"value": "255", "from_base": 10, "to_base": 16})["result"] == "ff"
    assert _run("base_convert", {"value": "FF", "from_base": 16, "to_base": 2})["result"] == "11111111"
    assert _run("base_convert", {"value": "-1010", "from_base": 2, "to_base": 16})["result"] == "-a"
    assert _run("base_convert", {"value": "0", "from_base": 10, "to_base": 2})["result"] == "0"
    big = str(2 ** 100)
    as_hex = _run("base_convert", {"value": big, "to_base": 16})["result"]
    assert _run("base_convert", {"value": as_hex, "from_base": 16, "to_base": 10})["result"] == big
    # Alias from/to y clamp de bases fuera de rango (2..36).
    assert _run("base_convert", {"value": "z", "from": 36, "to": 10})["result"] == "35"
    with pytest.raises(ValueError):
        _run("base_convert", {"value": "102", "from_base": 2, "to_base": 10})
    with pytest.raises(ValueError):
        _run("base_convert", {})


# ------------------------------------------------------------------ URL
def test_url_query_build_encodings_and_fragments():
    out = _run("url_query_build", {"base": "https://example.com/items",
                                   "params": {"q": "hola mundo", "page": 2}})
    assert out["url"] == "https://example.com/items?q=hola%20mundo&page=2"
    assert out["parameters"] == 2
    dup = _run("url_query_build", {"base": "https://x.test/p#frag",
                                   "params": [["a", "1"], ["a", "2"], ["skip", None]]})
    assert dup["url"] == "https://x.test/p?a=1&a=2#frag"
    assert dup["parameters"] == 2
    with_existing_q = _run("url_query_build", {"base": "https://x.test/p?lang=es",
                                               "params": {"q": "a/b"}})
    assert with_existing_q["url"] == "https://x.test/p?lang=es&q=a%2Fb"
    flags = _run("url_query_build", {"base": "https://x.test/", "params": {"debug": True, "n": None}})
    assert flags["url"] == "https://x.test/?debug=true"
    with pytest.raises(ValueError):
        _run("url_query_build", {"params": {"a": 1}})


# ------------------------------------------------------------------ TOC
def test_markdown_toc_anchors_dedupe_and_fences():
    doc = "# Título\n## Título\n```\n# no es encabezado\n```\n## ¡Hola, **mundo**!\nTexto."
    out = _run("markdown_toc", {"text": doc})
    assert out["heading_count"] == 3
    assert out["toc"] == "- [Título](#título)\n  - [Título](#título-1)\n  - [¡Hola, mundo!](#hola-mundo)"
    only_h1 = _run("markdown_toc", {"text": doc, "min_level": 2})
    assert only_h1["heading_count"] == 2
    ordered = _run("markdown_toc", {"text": "# A\n# B", "ordered": True})
    assert ordered["toc"] == "1. [A](#a)\n2. [B](#b)"
    empty = _run("markdown_toc", {"text": "Sin encabezados aquí."})
    assert empty["heading_count"] == 0 and empty["toc"] == ""
    with pytest.raises(ValueError):
        _run("markdown_toc", {"text": "# A", "min_level": 3, "max_level": 2})


# ------------------------------------------------------------------ API: ficha
def test_v1_skill_detail_endpoint(monkeypatch):
    with _open_client(monkeypatch) as client:
        found = client.get("/api/v1/skills/color_palette")
        assert found.status_code == 200, found.text
        skill = found.json()["skill"]
        assert skill["id"] == "color_palette"
        assert skill["safe"] is True
        assert json.loads(skill["input_hint"]) == {"color": "#8e69d8"}
        missing = client.get("/api/v1/skills/no-existe-xyz")
        assert missing.status_code == 404


# ------------------------------------------------------------------ API: retry
def test_v1_job_retry_endpoint(monkeypatch):
    with _open_client(monkeypatch) as client:
        bad = client.post("/api/v1/jobs", json={
            "skill_id": "calculator",
            "arguments": {"expression": "esto no es una operacion"}})
        assert bad.status_code == 202, bad.text
        bad_id = bad.json()["job"]["job_id"]
        failed_job = _wait_terminal(client, bad_id)
        assert failed_job["status"] == "failed"

        retried = client.post(f"/api/v1/jobs/{bad_id}/retry")
        assert retried.status_code == 202, retried.text
        payload = retried.json()
        assert payload["retry_of"] == bad_id
        new_id = payload["job"]["job_id"]
        assert new_id != bad_id
        retried_job = _wait_terminal(client, new_id)
        assert retried_job["status"] == "failed"  # mismos argumentos: vuelve a fallar
        assert retried_job["skill_id"] == "calculator"

        good = client.post("/api/v1/jobs", json={
            "skill_id": "calculator", "arguments": {"expression": "6*7"}})
        good_id = good.json()["job"]["job_id"]
        assert _wait_terminal(client, good_id)["status"] == "succeeded"
        conflict = client.post(f"/api/v1/jobs/{good_id}/retry")
        assert conflict.status_code == 409

        missing = client.post("/api/v1/jobs/job-que-no-existe/retry")
        assert missing.status_code == 404
