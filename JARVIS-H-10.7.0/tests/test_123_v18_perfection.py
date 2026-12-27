"""v18 perfection pass: ReDoS guards on every regex surface, loan overflow
fix, explicit agent-exclusion boundary, correction signal, overconfidence
check, llm_configured connectivity field, dead-code cleanup regression and
the 3 new skills (regex_replace, timestamp_parse, json_yaml_convert).

Note on error assertions: expansion/v18 executors raise plain ValueError,
which SkillRegistry.run wraps into a generic SkillError. Message-precise
assertions therefore call the executor directly; registry-level calls assert
the SkillError type.
"""
import time
from datetime import date

import pytest

from core.brain.connectivity import connectivity_status
from core.brain.deep_reasoning import verification_pass
from core.brain.prompt_craft import assess_effort, craft_prompt_profile
from core.brain.tools import AGENT_EXCLUDED_SKILLS, SAFE_AGENT_SKILLS
from core.skills.expansion_tools import loan_schedule, pattern_is_risky, regex_tester
from core.skills.registry import SkillRegistry, SkillError
from core.skills.v18_tools import regex_replace


@pytest.fixture(scope="module")
def registry():
    return SkillRegistry()


# ---------------------------------------------------------------- loan_schedule

def test_loan_schedule_rejects_absurd_rate_instead_of_overflow():
    # v17 fuzz found OverflowError with rate=10**30 + balance_after_month.
    with pytest.raises(ValueError, match="1000"):
        loan_schedule({"principal": 1000, "annual_rate_percent": 10**30,
                       "months": 12, "balance_after_month": 6})
    with pytest.raises(ValueError, match="1000"):
        loan_schedule({"principal": 1000, "annual_rate_percent": 1001, "months": 12})


def test_loan_schedule_normal_case_still_works(registry):
    out = registry.run("loan_schedule", {"principal": 1000, "annual_rate_percent": 12,
                                         "months": 12, "balance_after_month": 6})
    assert out["result"]["monthly_payment"] == pytest.approx(88.8488, abs=0.01)
    assert out["result"]["balance_after"] > 0


# ------------------------------------------------------------------- regex guard

@pytest.mark.parametrize("pattern,risky", [
    (r"(a+)+$", True), (r"(a)\1+", True), (r"(a|aa)+$", True), (r"(\w+\s?)*", True),
    (r"(?:foo|bar)+", True),
    (r"(ab)+", False), (r"(\d+)", False), (r"[A-Z]-\d+", False), (r"\d{3}-\d{4}", False),
    (r"colou?r", False),
])
def test_pattern_is_risky_table(pattern, risky):
    assert pattern_is_risky(pattern) is risky


def test_regex_tester_rejects_evil_pattern_quickly():
    started = time.perf_counter()
    with pytest.raises(ValueError, match="potencialmente costosa"):
        regex_tester({"pattern": "(a+)+$", "text": "a" * 28 + "b"})
    assert time.perf_counter() - started < 2.0


def test_regex_replace_basic_and_guards(registry):
    out = registry.run("regex_replace", {"pattern": r"\b(\w+)@ejemplo\.com",
                                         "text": "ana@ejemplo.com y luis@ejemplo.com",
                                         "replacement": r"\1@correo.local", "flags": "i"})
    assert out["result"]["replacements"] == 2
    assert out["result"]["text"] == "ana@correo.local y luis@correo.local"
    limited = registry.run("regex_replace", {"pattern": r"\d", "text": "a1b2c3",
                                            "replacement": "#", "count": 2})
    assert limited["result"]["replacements"] == 2
    assert limited["result"]["text"] == "a#b#c3"
    with pytest.raises(ValueError, match="potencialmente costosa"):
        regex_replace({"pattern": "(a+)+$", "text": "aaa", "replacement": "x"})
    with pytest.raises(ValueError, match="Reemplazo inválido"):
        regex_replace({"pattern": r"(\w+)", "text": "hola", "replacement": r"\2"})


def test_regex_explain_never_executes_risky_sample(registry):
    started = time.perf_counter()
    out = registry.run("regex_explain", {"pattern": "(a+)+$", "sample": "a" * 28 + "b"})
    assert time.perf_counter() - started < 2.0
    assert out["result"]["sample_matches"] == []
    assert "potencialmente costoso" in out["result"]["sample_skipped"]


def test_schema_validate_flags_risky_pattern_without_hanging(registry):
    started = time.perf_counter()
    out = registry.run("json_schema_validate",
                       {"instance": "a" * 30, "schema": {"type": "string", "pattern": "(a+)+$"}})
    assert time.perf_counter() - started < 2.0
    messages = [e["message"] for e in out["result"]["errors"]]
    assert any("potencialmente costoso" in m for m in messages)


def test_regex_extract_parity_after_refactor(registry):
    with pytest.raises(SkillError, match="potencialmente costosa"):
        registry.run("regex_extract", {"text": "a" * 5000 + "!", "pattern": "(a+)+$"})
    safe = registry.run("regex_extract", {"text": "ID A-102 y B-205", "pattern": r"[A-Z]-\d+"})
    assert safe["result"]["matches"] == ["A-102", "B-205"]


# ------------------------------------------------------- explicit agent boundary

def test_agent_excluded_boundary_is_explicit(registry):
    ids = {s["id"] for s in registry.list_skills()}
    assert ids - set(SAFE_AGENT_SKILLS) == set(AGENT_EXCLUDED_SKILLS)
    assert set(AGENT_EXCLUDED_SKILLS) == {"secure_token", "task_create"}
    assert all(reason.strip() for reason in AGENT_EXCLUDED_SKILLS.values())
    assert "web_search" in ids and "web_search" in SAFE_AGENT_SKILLS
    for sid in ("regex_replace", "timestamp_parse", "json_yaml_convert"):
        assert sid in ids and sid in SAFE_AGENT_SKILLS


# ----------------------------------------------------------------- new utilities

def test_timestamp_parse_epoch_ms_iso_and_relative(registry):
    out = registry.run("timestamp_parse", {"value": 1798243200})["result"]
    assert out["date"] == "2026-12-26" and out["iso_utc"] == "2026-12-26T00:00:00Z"
    names = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
    assert out["weekday"] == names[date(2026, 12, 26).weekday()]
    ms = registry.run("timestamp_parse", {"value": 1798243200000})["result"]
    assert ms["unix_seconds"] == 1798243200
    iso = registry.run("timestamp_parse", {"value": "2026-12-26T10:00:00+02:00"})["result"]
    assert iso["iso_utc"] == "2026-12-26T08:00:00Z"
    assert iso["utc_offset_seconds"] == 7200 and iso["assumed_utc"] is False
    dmy = registry.run("timestamp_parse", {"value": "26/12/2026"})["result"]
    assert dmy["date"] == "2026-12-26" and dmy["assumed_utc"] is True
    with pytest.raises(SkillError):
        registry.run("timestamp_parse", {"value": "no-es-una-fecha"})
    with pytest.raises(SkillError):
        registry.run("timestamp_parse", {"value": True})


def test_json_yaml_convert_masks_by_default(registry):
    out = registry.run("json_yaml_convert", {"direction": "yaml_to_json",
                                             "text": "usuario: ana\npassword: secreta123\npuerto: 8000"})["result"]
    assert "secreta123" not in out["result"] and out["masked_values"] == 1
    plain = registry.run("json_yaml_convert", {"direction": "yaml_to_json", "mask_secrets": False,
                                               "text": "password: secreta123"})["result"]
    assert "secreta123" in plain["result"]
    back = registry.run("json_yaml_convert", {"direction": "json_to_yaml",
                                              "text": "{\"puerto\": 8000}"})["result"]
    assert "puerto: 8000" in back["result"]
    dated = registry.run("json_yaml_convert", {"direction": "yaml_to_json", "text": "fecha: 2026-12-26"})["result"]
    assert "2026-12-26" in dated["result"]
    with pytest.raises(SkillError):
        registry.run("json_yaml_convert", {"direction": "yaml_to_json", "text": "\t- item"})
    with pytest.raises(SkillError):
        registry.run("json_yaml_convert", {"direction": "xml", "text": "x"})


# --------------------------------------------------------------------- processing

def test_correction_signal_directive_and_effort():
    msg = "Corrige eso, en realidad no es así: mejor hazlo con los datos de 2024."
    prof = craft_prompt_profile(msg)
    assert prof["correction"] is True
    assert any("corrige o ajusta" in d for d in prof["directives"])
    assert any("corrección" in r for r in assess_effort(msg)["reasons"])
    quiet = craft_prompt_profile("Cuéntame un chiste corto.")
    assert quiet["correction"] is False


def test_verification_pass_flags_overconfidence():
    v = verification_pass("Seguramente es así. Sin duda, es la mejor opción. Obviamente funciona siempre.")
    assert v["overconfidence_count"] >= 2
    assert "sin duda" in v["overconfidence_terms"]
    assert any("certeza absoluta" in f for f in v["flags"])
    calm = verification_pass("El valor ronda las 42 unidades según el informe adjunto.")
    assert calm["overconfidence_count"] == 0


def test_connectivity_llm_configured_without_leaking():
    assert connectivity_status({}, environ={})["llm_configured"] is False
    with_key = connectivity_status({}, environ={"OPENAI_API_KEY": "sk-secret-xyz"})
    assert with_key["llm_configured"] is True
    assert "sk-secret-xyz" not in str(with_key)
    assert connectivity_status({"llm": {"base_url": "http://localhost:11434"}}, environ={})["llm_configured"] is True
    brave_only = connectivity_status({"api_key": "brave-key"}, environ={"BRAVE_SEARCH_API_KEY": "b"})
    assert brave_only["llm_configured"] is False and brave_only["mode"] == "online"


# ------------------------------------------------------------------------ misc fix

def test_list_stats_modes_after_counter_refactor(registry):
    out = registry.run("list_stats", {"values": [1, 2, 2, 3, 3, 3]})
    assert out["result"]["modes"] == [3.0]
    assert out["result"]["count"] == 6
