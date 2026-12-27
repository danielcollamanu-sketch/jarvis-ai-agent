"""Tests for the v16 batch: processing upgrades from the video guides,
tool hardening (crash fixes + upgrades) from the mutation audit."""
from __future__ import annotations

import json

import pytest

from core.brain.best_of import best_of_brief, best_of_profile
from core.brain.deep_reasoning import DEEP_REASONING_VERSION, _domain_checklist, verification_pass
from core.brain.prompt_craft import craft_prompt_profile
from core.skills.registry import SkillRegistry


def _run(registry, skill_id, args):
    return registry.run(skill_id, args)["result"]


# --------------------------------------------------------------------------- #
# Processing: stack lessons (live info, long documents, follow-up questions)
# --------------------------------------------------------------------------- #
def test_live_info_gets_search_first_directive() -> None:
    profile = craft_prompt_profile("¿Qué noticias hay hoy sobre el clima en Lima?")
    assert profile["live_info"] is True
    joined = "\n".join(profile["directives"])
    assert "busca primero" in joined and "de memoria" in joined
    calm = craft_prompt_profile("cuéntame un chiste corto")
    assert calm["live_info"] is False
    assert "busca primero" not in "\n".join(calm["directives"])


def test_long_document_directive_names_section_tools() -> None:
    message = " ".join(["palabra"] * 2500)
    profile = craft_prompt_profile(message)
    assert profile["estimated_tokens"] >= 2000
    joined = "\n".join(profile["directives"])
    assert "Contexto extenso" in joined
    assert "text_sections" in joined and "summarize_text" in joined


def test_research_domain_adds_followup_questions_directive() -> None:
    profile = craft_prompt_profile("investiga fuentes recientes sobre energía solar",
                                   cognitive_data={}, best_of_id="investigacion")
    assert profile["domain"] == "research"
    assert any("preguntas sugeridas" in d for d in profile["directives"])


def test_documentos_profile_routes_long_document_requests() -> None:
    profile = best_of_profile("analiza este documento largo sobre contratos")
    assert profile.id == "documentos"
    assert "text_sections" in best_of_brief(profile)


def test_investigacion_profile_has_followup_step_and_check() -> None:
    profile = best_of_profile("investiga las noticias recientes sobre la bolsa")
    assert profile.id == "investigacion"
    assert any("profundizar" in step for step in profile.processing_steps)
    assert "follow_up_questions" in profile.quality_checks


# --------------------------------------------------------------------------- #
# Processing: probabilistic-model lesson (numeric claims need sources/tools)
# --------------------------------------------------------------------------- #
_NUMBER_DENSE = ("El precio fue de 1234 euros en 2026 y la población llegó a "
                 "33000000 habitantes según los datos revisados. " * 3)


def test_verification_flags_numeric_claims_without_sources() -> None:
    result = verification_pass(_NUMBER_DENSE, sources=[])
    assert result["numeric_claims"] > 0
    assert any("cifra" in flag for flag in result["flags"])
    assert result["needs_revision"] is True


def test_verification_numeric_claims_silent_with_sources() -> None:
    result = verification_pass(_NUMBER_DENSE, sources=["ine.gob.pe"])
    assert not any("cifra" in flag for flag in result["flags"])


def test_deep_reasoning_v13_items() -> None:
    assert DEEP_REASONING_VERSION == "1.4.0"
    assert any("data_quality_audit" in item for item in _domain_checklist("data"))
    assert any("herramienta o de una fuente" in item for item in _domain_checklist("math"))


# --------------------------------------------------------------------------- #
# Tool hardening: mutation-audit crash fixes
# --------------------------------------------------------------------------- #
def test_readability_bad_language_type_is_clean_error() -> None:
    registry = SkillRegistry()
    with pytest.raises(ValueError):
        _run(registry, "readability_score", {"text": "Hola mundo.", "language": {}})


def test_bmi_bad_height_type_is_clean_error() -> None:
    registry = SkillRegistry()
    with pytest.raises(ValueError):
        _run(registry, "bmi_calculator", {"weight_kg": 70, "height_m": {}})
    with pytest.raises(ValueError):
        _run(registry, "bmi_calculator", {"weight_kg": 70, "height_m": True})
    ok = _run(registry, "bmi_calculator", {"weight_kg": 70, "height_m": 1.75})
    assert ok["bmi"] > 20


# --------------------------------------------------------------------------- #
# Tool upgrades: time_now timezone, uuid v5, json_path wildcard/negative,
# sentiment negation
# --------------------------------------------------------------------------- #
def test_time_now_with_iana_timezone() -> None:
    registry = SkillRegistry()
    out = _run(registry, "time_now", {"timezone": "America/Lima"})
    assert out["timezone"] == "America/Lima"
    assert out["iso"].endswith("-05:00")  # Lima es UTC-5 sin horario de verano
    assert out["weekday"] in ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
    assert out["unix_seconds"] > 0
    with pytest.raises(ValueError):
        _run(registry, "time_now", {"timezone": "Marte/Olympus"})


def test_uuid_generator_v5_deterministic() -> None:
    registry = SkillRegistry()
    expected = "886313e1-3b8a-5372-9b90-0c9aee199e5d"  # uuid5(NAMESPACE_DNS, "python.org")
    first = _run(registry, "uuid_generator", {"version": 5, "namespace": "dns", "name": "python.org"})
    second = _run(registry, "uuid_generator", {"version": 5, "namespace": "dns", "name": "python.org"})
    assert first["uuid"] == expected == second["uuid"]
    v4 = _run(registry, "uuid_generator", {"count": 2})
    assert v4["version"] == 4 and len(v4["uuids"]) == 2
    with pytest.raises(ValueError):
        _run(registry, "uuid_generator", {"version": 5})


def test_json_path_wildcard_and_negative_index() -> None:
    registry = SkillRegistry()
    text = json.dumps({"items": [{"name": "a"}, {"name": "b"}, {"name": "c"}]})
    wild = _run(registry, "json_path_query", {"text": text, "path": "items[*].name"})
    assert wild["value"] == ["a", "b", "c"] and wild["wildcard"] is True
    last = _run(registry, "json_path_query", {"text": text, "path": "items[-1].name"})
    assert last["value"] == "c"
    first = _run(registry, "json_path_query", {"text": text, "path": "items[0].name"})
    assert first["value"] == "a"


def test_sentiment_negation_flips_polarity() -> None:
    registry = SkillRegistry()
    out = _run(registry, "sentiment_analysis", {"text": "La comida no es buena, es terrible"})
    assert out["sentiment"] == "negative"
    assert "buena" in out["negated_terms"]
    control = _run(registry, "sentiment_analysis", {"text": "This is excellent and useful"})
    assert control["sentiment"] == "positive" and control["negated_terms"] == []
