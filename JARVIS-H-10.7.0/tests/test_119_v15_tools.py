"""Tests for the v15 perfection batch: new tools, ranking tripwires, deep aliases."""
from __future__ import annotations

import json

import pytest

from core.brain.deep_reasoning import DEEP_REASONING_VERSION, _domain_checklist
from core.brain.tools import SAFE_AGENT_SKILLS
from core.skills import registry as registry_module
from core.skills import v15_tools
from core.skills.registry import SkillRegistry

V15_IDS = ("git_log_parse", "yaml_pretty", "word_diff", "sparkline", "iban_tools",
           "phone_normalize", "binary_codec", "text_wrap", "moon_phase")


def _run(registry, skill_id, args):
    return registry.run(skill_id, args)["result"]


def test_v15_skills_registered_safe_and_hints_run() -> None:
    registry = SkillRegistry()
    by_id = {s["id"]: s for s in registry.list_skills()}
    assert len(by_id) == 175
    for skill_id in V15_IDS:
        assert skill_id in by_id and skill_id in SAFE_AGENT_SKILLS
        result = _run(registry, skill_id, json.loads(by_id[skill_id]["input_hint"]))
        assert isinstance(result, dict)


def test_no_early_skill_hijacks_calculator_token() -> None:
    """Tripwire: the tokenizer canonicalizes suma/calcula/raíz → 'calculator'.

    Any skill whose ranker text contains that token and whose id sorts before
    'calculator' would win the alphabetical tie-break on Spanish math queries
    in a fresh registry (the v14 business_days bug). Guard it permanently.
    """
    registry = SkillRegistry()
    hijackers = []
    for skill in registry.list_skills():
        joined = " ".join((skill["id"], skill["name"], skill["category"],
                           skill["description"], skill["input_hint"]))
        if "calculator" in registry._tokens(joined) and skill["id"] < "calculator":
            hijackers.append(skill["id"])
    assert hijackers == []


def test_spanish_math_query_still_promotes_calculator(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(registry_module, "PROJECT_ROOT", tmp_path)
    registry = SkillRegistry()
    ranking = registry.rank_skills("calcula el área y suma estos números", allowed_ids=SAFE_AGENT_SKILLS)
    assert ranking[0]["skill_id"] == "calculator"


def test_git_log_parse_classic_and_oneline() -> None:
    registry = SkillRegistry()
    classic = ("commit 0123abcd4567\nAuthor: Ana Pérez\nDate: 2026-12-26\n\n"
               "    Arregla el login\n\ncommit 89abcdef0123\nAuthor: Luis\nDate: 2026-12-25\n\n"
               "    Añade tests\n")
    out = _run(registry, "git_log_parse", {"log_text": classic})
    assert out["count"] == 2
    assert out["commits"][0]["subject"] == "Arregla el login"
    assert out["commits"][0]["author"] == "Ana Pérez" and out["commits"][0]["short_hash"] == "0123abc"
    oneline = "a1b2c3d (HEAD -> main) Sujeta algo\n0123abcd Otro cambio\n"
    out2 = _run(registry, "git_log_parse", {"log_text": oneline})
    assert out2["commits"][0]["decorations"] == "HEAD -> main"
    assert out2["commits"][0]["subject"] == "Sujeta algo"
    assert out2["commits"][1]["subject"] == "Otro cambio"


def test_yaml_pretty_sorts_and_masks() -> None:
    registry = SkillRegistry()
    out = _run(registry, "yaml_pretty", {"content": "b: 2\na: 1\ntoken: abc123\n", "sort_keys": True})
    assert out["yaml"].startswith("a: 1")
    assert "••••••" in out["yaml"] and "abc123" not in out["yaml"]
    assert out["masked_values"] == 1
    with pytest.raises(ValueError):
        v15_tools.yaml_pretty({"content": "a: [sin cerrar"})


def test_word_diff_marks_changes() -> None:
    registry = SkillRegistry()
    out = _run(registry, "word_diff", {"a": "la casa es grande", "b": "la casa es pequeña"})
    assert "[-grande-]" in out["marked"] and "{+pequeña+}" in out["marked"]
    assert out["equal"] is False and 0.5 < out["similarity"] < 1.0
    same = _run(registry, "word_diff", {"a": "hola mundo", "b": "hola mundo"})
    assert same["equal"] is True and same["marked"] == "hola mundo"


def test_sparkline_shapes_and_stats() -> None:
    registry = SkillRegistry()
    assert _run(registry, "sparkline", {"values": [0, 7]})["sparkline"] == "▁█"
    assert _run(registry, "sparkline", {"values": [5, 5, 5]})["sparkline"] == "▄▄▄"
    out = _run(registry, "sparkline", {"values": "1, 2, 3, 4"})
    assert out["count"] == 4 and out["min"] == 1 and out["max"] == 4 and out["average"] == 2.5
    blocks = [i for i in range(8)]
    rendered = _run(registry, "sparkline", {"values": list(range(8))})["sparkline"]
    assert [ "▁▂▃▄▅▆▇█".index(ch) for ch in rendered] == blocks


def test_iban_tools_valid_invalid_and_format() -> None:
    registry = SkillRegistry()
    ok = _run(registry, "iban_tools", {"iban": "ES91 2100 0418 4502 0005 1332"})
    assert ok["valid"] is True and ok["expected_length"] == 24 and ok["mod97_remainder"] == 1
    assert ok["iban"] == "ES91 2100 0418 4502 0005 1332"
    bad = _run(registry, "iban_tools", {"iban": "ES82 2100 0418 4502 0005 1332"})
    assert bad["valid"] is False
    short = _run(registry, "iban_tools", {"iban": "ES91 2100", "operation": "format"})
    assert short["valid"] is False and short["length"] == 8


def test_phone_normalize_e164_cases() -> None:
    registry = SkillRegistry()
    intl = _run(registry, "phone_normalize", {"phone": "+34 612-345-678"})
    assert intl["normalized"] == "+34612345678" and intl["e164_valid"] is True
    national = _run(registry, "phone_normalize", {"phone": "612 345 678", "default_country_code": "34"})
    assert national["normalized"] == "+34612345678"
    peru = _run(registry, "phone_normalize", {"phone": "987 654 321", "default_country_code": "+51"})
    assert peru["normalized"] == "+51987654321" and peru["e164_valid"] is True
    bare = _run(registry, "phone_normalize", {"phone": "12345"})
    assert bare["e164_valid"] is False and bare["has_country_code"] is False


def test_binary_codec_roundtrip_and_errors() -> None:
    registry = SkillRegistry()
    encoded = _run(registry, "binary_codec", {"text": "Hola", "mode": "encode"})
    assert encoded["bytes"] == 4 and set(encoded["result"]) <= {"0", "1", " "}
    decoded = _run(registry, "binary_codec", {"text": encoded["result"], "mode": "decode"})
    assert decoded["result"] == "Hola"
    with pytest.raises(ValueError):
        v15_tools.binary_codec({"text": "0123", "mode": "decode"})


def test_text_wrap_respects_width_and_paragraphs() -> None:
    registry = SkillRegistry()
    text = "Este es un párrafo bastante largo que debe ajustarse.\n\nY este es otro párrafo corto."
    out = _run(registry, "text_wrap", {"text": text, "width": 20})
    for line in out["wrapped"].splitlines():
        assert len(line) <= 20
    assert "\n\n" in out["wrapped"]
    with pytest.raises(ValueError):
        v15_tools.text_wrap({"text": "hola", "width": 5})


def test_moon_phase_known_dates() -> None:
    registry = SkillRegistry()
    new_moon = _run(registry, "moon_phase", {"date": "2000-01-07"})
    assert new_moon["phase"] == "Luna nueva" and new_moon["illumination"] < 0.15
    full = _run(registry, "moon_phase", {"date": "2000-01-21"})
    assert full["phase"] == "Luna llena" and full["illumination"] > 0.9
    today = _run(registry, "moon_phase", {"date": "2026-12-26"})
    assert 0.0 <= today["age_days"] < 29.530588853 + 0.01
    assert today["approximate"] is True


def test_deep_reasoning_domain_aliases_and_v12_items() -> None:
    assert DEEP_REASONING_VERSION == "1.4.0"
    assert _domain_checklist("code") == _domain_checklist("coding") != []
    assert _domain_checklist("business") == _domain_checklist("planning") != []
    assert any("config_parse" in item for item in _domain_checklist("coding"))
    assert any("timezone_convert" in item for item in _domain_checklist("data"))
    assert any("sparkline" in item for item in _domain_checklist("math"))
