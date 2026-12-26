"""Tests for coder_tools skills and the Qwen <tool_call> parser path."""
from __future__ import annotations

# The extractor is a @staticmethod on PersonalAgent; use it via the class.
from core.brain.agent import PersonalAgent
from core.brain.tools import SAFE_AGENT_SKILLS
from core.skills.registry import SkillRegistry


def _run(registry, skill_id, args):
    return registry.run(skill_id, args)["result"]


def test_coder_skills_registered_and_agent_safe() -> None:
    registry = SkillRegistry()
    ids = {s["id"] for s in registry.list_skills()}
    for skill in ("js_syntax_check", "code_scaffold", "text_sections"):
        assert skill in ids
        assert skill in SAFE_AGENT_SKILLS


def test_js_syntax_check_balanced_and_unbalanced() -> None:
    registry = SkillRegistry()
    ok = _run(registry, "js_syntax_check",
              {"code": "function f() { const a = [1, 2]; return a.length; }"})
    assert ok["valid"] is True and ok["functions"] >= 1 and ok["executed"] is False
    bad = _run(registry, "js_syntax_check", {"code": "function f() { return 1;"})
    assert bad["valid"] is False and bad["problems"]
    in_string = _run(registry, "js_syntax_check",
                     {"code": 'const s = "{not a brace"; function g() {}'})
    assert in_string["valid"] is True


def test_code_scaffold_kinds() -> None:
    registry = SkillRegistry()
    fn = _run(registry, "code_scaffold", {"kind": "python_function", "name": "saludar"})
    assert "def saludar" in fn["code"] and fn["language"] == "python"
    api = _run(registry, "code_scaffold", {"kind": "fastapi_endpoint", "name": "hola_mundo"})
    assert "@router.get" in api["code"]
    page = _run(registry, "code_scaffold", {"kind": "html_page", "name": "Inicio"})
    assert page["code"].startswith("<!DOCTYPE html>")


def test_text_sections_markdown_and_split() -> None:
    registry = SkillRegistry()
    text = "# Uno\n\n" + ("palabra " * 2000) + "\n\n# Dos\n\nfinal"
    result = _run(registry, "text_sections", {"text": text, "max_chars": 800, "overlap": 100})
    assert result["section_count"] >= 3
    assert result["sections"][0]["title"] == "Uno"
    assert result["sections"][-1]["title"] == "Dos"


def test_qwen_tool_call_parses_and_maps() -> None:
    extract = PersonalAgent._extract_tool_call
    call = extract('<tool_call>{"name":"skill.calculator","arguments":{"expression":"2+2"}}</tool_call>')
    assert call == ("skill.calculator", {"expression": "2+2"})
    # Bare name (no skill. prefix) also maps to the internal skill id.
    bare = extract('<tool_call>{"name":"calculator","arguments":{"expression":"1+1"}}</tool_call>')
    assert bare == ("skill.calculator", {"expression": "1+1"})
    # Prose around the block or junk names are rejected (strictness kept).
    assert extract('texto <tool_call>{"name":"calculator","arguments":{}}</tool_call>') is None
    assert extract('<tool_call>{"name":"mala-id","arguments":{}}</tool_call>') is None
    assert extract('<tool_call>{"name":"calculator","arguments":[],"extra":1}</tool_call>') is None


def test_jarvis_json_still_parses() -> None:
    extract = PersonalAgent._extract_tool_call
    call = extract('{"tool":"skill.calculator","args":{"expression":"3*3"}}')
    assert call == ("skill.calculator", {"expression": "3*3"})
