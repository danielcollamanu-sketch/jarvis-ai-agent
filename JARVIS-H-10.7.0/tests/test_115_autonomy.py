"""Tests for semi-autonomous goal planning (safe steps only)."""
from __future__ import annotations

from core.brain.autonomy import autonomy_brief, build_autonomy_plan, detect_autonomy_intent
from core.brain.tools import SAFE_AGENT_SKILLS


def test_detects_open_goal_and_plans_safe_steps() -> None:
    plan = detect_autonomy_intent("Ve preparando una comparación de precios y calcula el total")
    assert plan is not None and plan["enabled"] is True
    tools = [s["tool"] for s in plan["steps"] if s["tool"]]
    assert "skill.calculator" in tools
    assert "skill.text_diff" in tools
    for tool in tools:
        assert tool.partition(".")[2] in SAFE_AGENT_SKILLS
    assert plan["steps"][-1]["needs_permission"] is True


def test_plain_question_has_no_autonomy() -> None:
    assert detect_autonomy_intent("¿Cuánto es 2+2?") is None
    assert detect_autonomy_intent("Resume este texto") is None


def test_fallback_step_uses_tool_discover() -> None:
    plan = build_autonomy_plan("algo completamente nuevo")
    assert plan["steps"][0]["tool"] == "skill.tool_discover"


def test_brief_is_empty_without_plan() -> None:
    assert autonomy_brief(None) == ""
    brief = autonomy_brief(build_autonomy_plan("investiga los precios"))
    assert "AUTONOMÍA SUPERVISADA" in brief and "skill.web_search" in brief
