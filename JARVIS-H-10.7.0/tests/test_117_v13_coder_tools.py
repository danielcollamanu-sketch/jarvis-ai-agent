"""Tests for v13 coder tools and the wired self-critique verification pass."""
from __future__ import annotations

import base64
import json

import pytest

from core.brain.agent import PersonalAgent
from core.brain.tools import SAFE_AGENT_SKILLS
from core.skills.registry import SkillRegistry

V13_IDS = ("git_diff_parse", "jwt_decode", "sql_query_builder", "env_file_audit",
           "function_extract", "http_status_info", "uuid_parse", "markdown_to_text")


def _run(registry, skill_id, args):
    return registry.run(skill_id, args)["result"]


class _Memory:
    def __init__(self):
        self.messages = []

    def get_recent_context(self, *a, **k):
        return ""

    def relevant_memory_context(self, *a, **k):
        return ""

    def get_similar_corrections(self, *a):
        return ""

    def list_preferences(self):
        return []

    def get_facts(self, *a):
        return []

    def add_message(self, *a, **k):
        self.messages.append(a)

    def log_experience(self, *a):
        pass


class _LLM:
    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []

    def select_model(self, task_type):
        return "fake-model"

    def chat(self, message, **kwargs):
        self.calls.append((message, kwargs))
        return self.answers.pop(0) if self.answers else "Respuesta final verificada."


def test_v13_skills_registered_safe_and_hints_run() -> None:
    registry = SkillRegistry()
    by_id = {s["id"]: s for s in registry.list_skills()}
    assert len(by_id) == 267
    for skill_id in V13_IDS:
        assert skill_id in by_id and skill_id in SAFE_AGENT_SKILLS
        result = _run(registry, skill_id, json.loads(by_id[skill_id]["input_hint"]))
        assert isinstance(result, dict), skill_id


def test_git_diff_parse_counts() -> None:
    r = SkillRegistry()
    diff = ("diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1,2 +1,2 @@\n-uno\n-dos\n+uno\n+dos\n+tres\n"
            "diff --git a/b.css b/b.css\n--- a/b.css\n+++ b/b.css\n@@ -1 +1 @@\n-color: red;\n+color: blue;\n")
    out = _run(r, "git_diff_parse", {"diff": diff})
    assert out["files_changed"] == 2
    assert out["total_additions"] == 4 and out["total_deletions"] == 3
    assert out["files"][0]["path"] == "a.py" and out["files"][0]["hunks"] == 1


def test_jwt_decode_never_trusts_signature() -> None:
    def seg(obj):
        raw = json.dumps(obj, separators=(",", ":")).encode()
        return base64.urlsafe_b64encode(raw).decode().rstrip("=")

    token = f"{seg({'alg': 'HS256', 'typ': 'JWT'})}.{seg({'sub': '123', 'exp': 2000000000})}.firma-de-prueba"
    out = _run(SkillRegistry(), "jwt_decode", {"token": token})
    assert out["payload"]["sub"] == "123"
    assert out["times_utc"]["exp"].startswith("2033-")
    assert out["signature_present"] is True
    assert any("NO se ha verificado" in w for w in out["warnings"])
    assert "firma-de-prueba" not in json.dumps(out)


def test_sql_builder_parameterizes_and_rejects_injection() -> None:
    r = SkillRegistry()
    out = _run(r, "sql_query_builder", {
        "table": "app.users", "columns": ["id", "name"],
        "where": [{"column": "age", "operator": ">=", "value": 18},
                  {"column": "role", "operator": "IN", "value": ["admin", "editor"]}],
        "order_by": {"column": "name", "direction": "DESC"}, "limit": 5})
    assert out["sql"] == ("SELECT id, name FROM app.users WHERE age >= %s AND role IN (%s, %s) "
                          "ORDER BY name DESC LIMIT 5")
    assert out["params"] == [18, "admin", "editor"]
    with pytest.raises(Exception):
        _run(r, "sql_query_builder", {"table": "users; DROP TABLE users"})
    with pytest.raises(Exception):
        _run(r, "sql_query_builder", {"table": "users", "where": [{"column": "x", "operator": "OR 1=1 --", "value": 1}]})


def test_env_audit_masks_values() -> None:
    out = _run(SkillRegistry(), "env_file_audit",
               {"text": "API_KEY=supersecreto123456\nDEBUG=true\nAPI_KEY=otra\nVACIA=\nMALFORMEDLINE\n"})
    dumped = json.dumps(out)
    assert "supersecreto123456" not in dumped
    assert out["duplicates"] == ["API_KEY"]
    assert any(i["key"] == "VACIA" for i in out["issues"])
    assert out["malformed_lines"] == [5]


def test_function_extract_python_and_js() -> None:
    r = SkillRegistry()
    code = "def saludar():\n    return 'hola'\n\n\ndef otra():\n    pass\n"
    out = _run(r, "function_extract", {"code": code, "name": "saludar", "language": "python"})
    assert out["found"] is True and out["start_line"] == 1 and "return 'hola'" in out["source"]
    missing = _run(r, "function_extract", {"code": code, "name": "nope", "language": "python"})
    assert missing["found"] is False and "saludar" in missing["available_functions"]
    js = _run(r, "function_extract", {"code": "function suma(a, b) {\n  return a + b;\n}\n", "name": "suma", "language": "javascript"})
    assert js["found"] is True and js["end_line"] == 3


def test_http_uuid_markdown() -> None:
    r = SkillRegistry()
    assert _run(r, "http_status_info", {"code": 429})["retriable"] is True
    assert _run(r, "http_status_info", {"code": 404})["class"] == "4xx"
    parsed = _run(r, "uuid_parse", {"value": "6ba7b810-9dad-11d1-80b4-00c04fd430c8"})
    assert parsed["valid"] is True and parsed["version"] == 1 and "timestamp_utc" in parsed
    md = _run(r, "markdown_to_text", {"text": "# Título\n\nHola **mundo**, ver [docs](https://example.com)."})
    assert md["result"].splitlines()[0] == "Título"
    assert "Hola mundo" in md["result"] and "https://example.com" in md["result"]


def test_verification_pass_wired_for_deep_tier_only() -> None:
    llm = _LLM(["Respuesta final verificada con calma."])
    agent = PersonalAgent(llm, _Memory(), {"memory": {}, "agent": {"react_enabled": True}},
                          skills=SkillRegistry())
    events = list(agent.respond_stream("Analiza con profundidad este proceso paso a paso", "v13-deep", thinking_mode="deep"))
    end = next(e["data"] for e in events if e["event"] == "end")
    assert end["verification"] is not None
    assert end["verification"]["checked_chars"] > 0
    assert end["cognitive_profile"]["verification"] is end["verification"] or \
        end["cognitive_profile"]["verification"]["checked_chars"] == end["verification"]["checked_chars"]

    fast_llm = _LLM(["Respuesta breve."])
    fast_agent = PersonalAgent(fast_llm, _Memory(), {"memory": {}, "agent": {"react_enabled": True}},
                               skills=SkillRegistry())
    fast_events = list(fast_agent.respond_stream("Hola", "v13-fast", thinking_mode="fast"))
    fast_end = next(e["data"] for e in fast_events if e["event"] == "end")
    assert fast_end["verification"] is None
