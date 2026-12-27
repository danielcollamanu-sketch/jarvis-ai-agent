"""Tests for v17 connectivity (online/offline) and deeper reasoning harness."""
from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest

from backend.main import connectivity as connectivity_endpoint
from core.brain.connectivity import connectivity_status
from core.brain.deep_reasoning import DEEP_REASONING_VERSION, deep_reasoning_brief, verification_pass
from core.brain.prompt_craft import assess_effort, craft_prompt_profile
from core.skills.registry import SkillRegistry


def _run(registry, skill_id, args):
    return registry.run(skill_id, args)["result"]


# --------------------------------------------------------------------------- #
# Connectivity: mirrors web_search truth (BRAVE_SEARCH_API_KEY) + overrides
# --------------------------------------------------------------------------- #
def test_connectivity_offline_without_key() -> None:
    status = connectivity_status({}, environ={})
    assert status["mode"] == "offline" and status["web_search_available"] is False


def test_connectivity_online_with_env_key() -> None:
    status = connectivity_status({}, environ={"BRAVE_SEARCH_API_KEY": "supersecretvalue"})
    assert status["mode"] == "online" and status["web_search_available"] is True
    assert "supersecretvalue" not in json.dumps(status)  # never leak the key


def test_connectivity_forced_offline_overrides_key() -> None:
    status = connectivity_status({}, environ={"BRAVE_SEARCH_API_KEY": "x", "JARVIS_MODE": "offline"})
    assert status["mode"] == "offline" and status["forced"] is True


def test_connectivity_config_key_counts() -> None:
    status = connectivity_status({"search": {"api_key": "cfgkey"}}, environ={})
    assert status["mode"] == "online"


def test_connectivity_endpoint(monkeypatch) -> None:
    monkeypatch.delenv("BRAVE_SEARCH_API_KEY", raising=False)
    monkeypatch.delenv("JARVIS_MODE", raising=False)
    monkeypatch.delenv("JARVIS_CONNECTIVITY_MODE", raising=False)
    runtime = SimpleNamespace(config={})
    offline = asyncio.run(connectivity_endpoint(runtime))
    assert offline["mode"] == "offline" and offline["provider"] == "Brave Search"
    monkeypatch.setenv("BRAVE_SEARCH_API_KEY", "test-key")
    online = asyncio.run(connectivity_endpoint(runtime))
    assert online["mode"] == "online" and online["web_search_available"] is True


def test_offline_directive_overrides_live_search_directive() -> None:
    profile = craft_prompt_profile("¿Qué noticias hay hoy?", connectivity={"mode": "offline"})
    joined = "\n".join(profile["directives"])
    assert profile["connectivity_mode"] == "offline"
    assert "MODO OFFLINE" in joined and "busca primero" not in joined
    online = craft_prompt_profile("¿Qué noticias hay hoy?", connectivity={"mode": "online"})
    assert "busca primero" in "\n".join(online["directives"])


# --------------------------------------------------------------------------- #
# Deeper reasoning: effort routing + brief contracts + assumption ledger
# --------------------------------------------------------------------------- #
def test_multi_question_signal_raises_effort() -> None:
    single = assess_effort("¿Cómo funciona esto?", {})
    multi = assess_effort("¿Cómo funciona esto? ¿Y qué pasa si falla? ¿Hay alternativas?", {})
    assert multi["score"] > single["score"]
    assert any("varias preguntas" in reason for reason in multi["reasons"])


def test_complex_profiles_reach_deep_tier() -> None:
    heavy = {"complexity": 0.9, "verification_need": 0.8, "evidence_need": 0.7}
    prompts = [
        "Analiza en profundidad las causas y consecuencias de este cambio, comparando escenarios.",
        "Diseña la arquitectura completa y justifica cada decisión con pros y contras.",
        "Evalúa esta estrategia paso a paso, considerando riesgos y casos alternativos.",
    ]
    for prompt in prompts:
        assert assess_effort(prompt, heavy)["tier"] == "deep", prompt
    assert assess_effort("hola", {})["tier"] == "fast"


def test_deep_brief_carries_new_contract_fields() -> None:
    brief = deep_reasoning_brief({})
    assert DEEP_REASONING_VERSION == "1.5.0"
    assert "Supuesto:" in brief["assumption_policy"]
    assert "dos vías" in brief["cross_check"]


def test_verification_extracts_explicit_assumptions() -> None:
    text = ("Supongo que el servidor aguanta la carga prevista para este mes. "
            "Asumiendo que la red es estable, el despliegue debería salir bien. "
            "El plan ya está revisado por el equipo.")
    result = verification_pass(text, sources=["interno"])
    assert len(result["assumptions"]) == 2
    assert any("supuesto" in flag for flag in result["flags"])
    clean = verification_pass("El servidor respondió en 120 ms según el registro.", sources=["logs"])
    assert clean["assumptions"] == []


# --------------------------------------------------------------------------- #
# Tool power-ups: calculator functions, sha3
# --------------------------------------------------------------------------- #
def test_calculator_extended_functions() -> None:
    registry = SkillRegistry()
    assert _run(registry, "calculator", {"expression": "log2(8)"})["value"] == 3.0
    assert _run(registry, "calculator", {"expression": "abs(-5)"})["value"] == 5
    assert _run(registry, "calculator", {"expression": "sinh(0)"})["value"] == 0.0
    with pytest.raises(ValueError):
        _run(registry, "calculator", {"expression": "__import__('os')"})


def test_hash_text_sha3_256() -> None:
    registry = SkillRegistry()
    out = _run(registry, "hash_text", {"text": "hola", "algorithm": "sha3_256"})
    assert out["algorithm"] == "sha3_256" and len(out["digest"]) == 64
    with pytest.raises(ValueError):
        _run(registry, "hash_text", {"text": "hola", "algorithm": "md5"})
