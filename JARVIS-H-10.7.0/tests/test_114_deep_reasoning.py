"""Tests for the deep-reasoning scaffolding (decompose->verify->critique)."""
from __future__ import annotations

from core.brain.deep_reasoning import (
    apply_deep_reasoning,
    deep_reasoning_brief,
    verification_pass,
)


def test_deep_brief_only_for_deep_tier() -> None:
    deep = apply_deep_reasoning({"effort_tier": "deep", "plan": ["paso 1"]})
    assert deep["enabled"] is True
    assert deep["method"] == "decompose_verify_critique"
    assert len(deep["steps"]) == 5
    fast = apply_deep_reasoning({"effort_tier": "fast"})
    assert fast["enabled"] is False


def test_verification_pass_flags_hedging() -> None:
    draft = ("Quizás sea así. Tal vez probablemente puede que creo que sí. "
             * 6)
    result = verification_pass(draft, sources=[])
    assert result["needs_revision"] is True
    assert result["flags"]
    clean = verification_pass("La capital es Lima. Está en Perú. Tiene unos 10 millones de habitantes según el censo.", sources=["ine.gob.pe"])
    assert clean["checked_chars"] > 0


def test_deep_brief_carries_plan() -> None:
    brief = deep_reasoning_brief({"plan": [{"step": "reunir datos"}]})
    assert brief["plan"] == [{"step": "reunir datos"}]
    assert "stop_rule" in brief
