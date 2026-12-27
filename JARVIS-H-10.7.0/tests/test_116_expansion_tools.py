"""Tests for the v12 expansion toolset (41 new deterministic skills)."""
from __future__ import annotations

import json

import pytest

from core.brain.autonomy import detect_autonomy_intent
from core.brain.deep_reasoning import apply_deep_reasoning
from core.brain.tools import SAFE_AGENT_SKILLS
from core.skills import expansion_tools
from core.skills.registry import SkillRegistry


def _run(registry, skill_id, args):
    return registry.run(skill_id, args)["result"]


def test_all_expansion_skills_registered_and_agent_safe() -> None:
    registry = SkillRegistry()
    ids = {s["id"] for s in registry.list_skills()}
    assert len(ids) == 175
    for spec in expansion_tools.EXPANSION_SKILL_SPECS:
        assert spec[0] in ids
        assert spec[0] in SAFE_AGENT_SKILLS


def test_every_expansion_hint_runs_cleanly() -> None:
    registry = SkillRegistry()
    by_id = {s["id"]: s for s in registry.list_skills()}
    for spec in expansion_tools.EXPANSION_SKILL_SPECS:
        args = json.loads(by_id[spec[0]]["input_hint"])
        result = _run(registry, spec[0], args)
        assert isinstance(result, dict), spec[0]


def test_text_codecs_roundtrip() -> None:
    r = SkillRegistry()
    assert _run(r, "morse_codec", {"text": "SOS", "mode": "encode"})["result"] == "... --- ..."
    assert _run(r, "morse_codec", {"text": "... --- ...", "mode": "decode"})["result"] == "SOS"
    assert _run(r, "hex_codec", {"text": _run(r, "hex_codec", {"text": "Hola ñ", "mode": "encode"})["result"], "mode": "decode"})["result"] == "Hola ñ"
    b32 = _run(r, "base32_codec", {"text": "JARVIS", "mode": "encode"})["result"]
    assert _run(r, "base32_codec", {"text": b32, "mode": "decode"})["result"] == "JARVIS"
    assert _run(r, "nato_phonetic", {"text": "A1", "mode": "encode"})["result"] == "Alfa One"
    assert _run(r, "nato_phonetic", {"text": "Alfa One", "mode": "decode"})["result"] == "A1"
    assert _run(r, "crc32_text", {"text": "123456789"})["crc32_hex"] == "cbf43926"
    rot = _run(r, "text_transform", {"text": "Hola", "mode": "rot13"})["result"]
    assert _run(r, "text_transform", {"text": rot, "mode": "rot13"})["result"] == "Hola"


def test_roman_and_number_words() -> None:
    r = SkillRegistry()
    assert _run(r, "roman_numerals", {"value": 2026, "mode": "to_roman"})["result"] == "MMXXVI"
    assert _run(r, "roman_numerals", {"value": "MCMXCIV", "mode": "from_roman"})["result"] == 1994
    with pytest.raises(Exception):
        _run(r, "roman_numerals", {"value": "IIII", "mode": "from_roman"})
    assert _run(r, "number_to_words", {"value": 1000000, "language": "es"})["result"] == "un millón"
    assert _run(r, "number_to_words", {"value": 2026, "language": "es"})["result"] == "dos mil veintiséis"
    assert _run(r, "number_to_words", {"value": 42, "language": "en"})["result"] == "forty-two"
    assert _run(r, "text_language_detect", {"text": "El zorro marrón rápido salta sobre el perro perezoso y corre hacia el bosque"})["language"] == "es"


def test_numeric_tools_known_values() -> None:
    r = SkillRegistry()
    stats = _run(r, "list_stats", {"values": [4, 8, 15, 16, 23, 42]})
    assert stats["mean"] == 18 and stats["median"] == 15.5 and stats["count"] == 6
    assert _run(r, "percentage_calc", {"mode": "change", "from": 80, "to": 100})["percent"] == 25.0
    loan = _run(r, "loan_schedule", {"principal": 10000, "annual_rate_percent": 5.5, "months": 36})
    assert 300 < loan["monthly_payment"] < 304
    assert _run(r, "loan_schedule", {"principal": 1200, "annual_rate_percent": 0, "months": 12})["monthly_payment"] == 100.0
    dist = _run(r, "haversine_distance", {"lat1": 40.4168, "lon1": -3.7038, "lat2": 41.3874, "lon2": 2.1686})
    assert 495 < dist["distance_km"] < 515  # Madrid–Barcelona ortodrómica ≈ 505 km
    roll1 = _run(r, "dice_roll", {"notation": "2d6+3", "seed": 11})
    roll2 = _run(r, "dice_roll", {"notation": "2d6+3", "seed": 11})
    assert roll1 == roll2 and 5 <= roll1["total"] <= 15
    assert _run(r, "number_format", {"value": 1234567.891, "decimals": 2, "locale": "es-ES"})["result"] == "1.234.567,89"


def test_dev_tools() -> None:
    r = SkillRegistry()
    todos = _run(r, "todo_scanner", {"code": "# TODO: uno\nx = 1  # FIXME: dos\n# nota normal"})
    assert todos["counts"] == {"TODO": 1, "FIXME": 1} and todos["items"][0]["line"] == 1
    audit = _run(r, "python_docstring_audit", {"code": 'def ok():\n    """Doc."""\n\ndef sin_doc():\n    pass\n'})
    assert audit["total_public"] == 2 and audit["missing"][0]["name"] == "sin_doc"
    imports = _run(r, "import_analyzer", {"code": "import os\nfrom typing import Any\nimport requests", "language": "python"})
    assert "os" in imports["stdlib"] and "requests" in imports["external"]
    valid = _run(r, "json_schema_validate", {"instance": {"nombre": "Ana"},
                 "schema": {"type": "object", "required": ["nombre", "edad"]}})
    assert valid["valid"] is False and any("edad" in e["message"] for e in valid["errors"])
    one_of = _run(r, "json_schema_validate", {"instance": {"a": 1, "b": 2},
                  "schema": {"oneOf": [{"required": ["a"]}, {"required": ["b"]}]}})
    assert one_of["valid"] is False
    ordered = _run(r, "semver_tools", {"mode": "sort", "versions": [
        "1.0.0", "1.0.0-beta.11", "1.0.0-alpha", "1.0.0-rc.1",
        "1.0.0-beta", "1.0.0-beta.2", "1.0.0-alpha.1", "1.0.0-alpha.beta"]})["sorted"]
    assert ordered == ["1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta", "1.0.0-beta",
                       "1.0.0-beta.2", "1.0.0-beta.11", "1.0.0-rc.1", "1.0.0"]
    flat = _run(r, "json_flatten", {"data": {"a": {"b": [1, 2]}}, "mode": "flatten"})["flat"]
    assert flat == {"a.b.0": 1, "a.b.1": 2}
    assert _run(r, "json_flatten", {"data": flat, "mode": "unflatten"})["result"] == {"a": {"b": [1, 2]}}
    regex = _run(r, "regex_tester", {"pattern": r"(\w+)@(\w+)", "text": "ana@correo y luis@web", "flags": "i"})
    assert regex["total_matches"] == 2 and regex["matches"][0]["groups"] == ["ana", "correo"]


def test_network_and_date_tools() -> None:
    r = SkillRegistry()
    ip = _run(r, "ip_info", {"ip": "192.168.1.10"})
    assert ip["is_private"] is True and ip["class"] == "C"
    cidr = _run(r, "cidr_info", {"cidr": "192.168.1.0/24"})
    assert cidr["usable_hosts"] == 254 and cidr["broadcast"] == "192.168.1.255"
    links = _run(r, "markdown_links", {"text": "Ver [docs](https://example.com/docs) y https://example.com/ayuda"})
    assert links["total"] == 2 and links["unique_urls"] == 2
    rng = _run(r, "date_range_info", {"start": "2026-01-01", "end": "2026-03-31"})
    assert rng["days_inclusive"] == 90 and rng["full_months"] == 2
    assert _run(r, "duration_format", {"text": "1h30m", "mode": "parse"})["seconds"] == 5400
    assert _run(r, "duration_format", {"seconds": 3661, "mode": "to_human"})["result"] == "1h 1m 1s"
    age = _run(r, "age_calculator", {"birthdate": "1990-05-20", "at": "2026-12-26"})
    assert (age["years"], age["months"], age["days"]) == (36, 7, 6)


def test_utility_tools() -> None:
    r = SkillRegistry()
    assert _run(r, "luhn_check", {"number": "4539 1488 0343 6467", "mode": "validate"})["valid"] is True
    assert _run(r, "isbn_tools", {"isbn": "978-3-16-148410-0", "mode": "validate"})["valid"] is True
    color = _run(r, "color_tools", {"hex": "#8e69d8", "mode": "convert"})
    assert color["rgb"] == [142, 105, 216]
    strong = _run(r, "password_strength", {"password": "Caballo-Correo-7!Azul2026"})
    assert strong["score_0_100"] >= 65 and "Caballo" not in json.dumps(strong)
    weak = _run(r, "password_strength", {"password": "password"})
    assert weak["score_0_100"] <= 10
    pick1 = _run(r, "random_picker", {"items": ["Ana", "Luis", "María"], "mode": "pick", "seed": 3})
    pick2 = _run(r, "random_picker", {"items": ["Ana", "Luis", "María"], "mode": "pick", "seed": 3})
    assert pick1 == pick2
    nxt = _run(r, "cron_next", {"expression": "0 9 * * 1-5", "count": 2, "from": "2026-12-26T10:00"})
    assert nxt["next"] == ["2026-12-28T09:00", "2026-12-29T09:00"]  # sábado → lunes
    either = _run(r, "cron_next", {"expression": "0 9 1 * 1", "count": 3, "from": "2026-12-26T10:00"})
    assert "2027-01-01T09:00" in either["next"]  # día 1 O lunes (semántica cron clásica)


def test_brain_expansions() -> None:
    plan = detect_autonomy_intent("Ve preparando el esquema JSON y valida los datos")
    assert plan is not None
    tools = [s["tool"] for s in plan["steps"] if s["tool"]]
    assert "skill.json_schema_validate" in tools
    plan2 = detect_autonomy_intent("Pon en marcha la extracción de enlaces del informe")
    assert plan2 is not None
    assert "skill.markdown_links" in [s["tool"] for s in plan2["steps"] if s["tool"]]
    deep = apply_deep_reasoning({"effort_tier": "deep", "plan": []}, domain="coding")
    assert deep["enabled"] is True and len(deep["steps"]) == 5
    assert deep["domain"] == "coding" and len(deep["domain_checklist"]) >= 3
    assert apply_deep_reasoning({"effort_tier": "deep"}, domain="unknown")["domain_checklist"] == []
