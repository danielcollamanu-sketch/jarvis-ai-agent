"""Reference-model replication: Qwen2.5-Coder-7B-Instruct DNA in JARVIS-H.

The user attached this model's config files (not its 15.2 GB weights).
These tests pin the copied traits — generation defaults, architecture,
context, ChatML/tool format — and their wiring into the stream and the
LLM manager, without touching base behaviour.
"""
import json
import types
from pathlib import Path

import pytest

from core.brain import model_profile as mp
from core.brain.agent import PersonalAgent
from core.brain.prompt_craft import craft_prompt_profile

ROOT = Path(__file__).resolve().parents[1]


def test_profile_file_copies_attached_generation_config():
    raw = json.loads((ROOT / "config/model_profile.json").read_text(encoding="utf-8"))
    generation = raw["generation"]
    # verbatim from the attached generation_config.json
    assert generation["temperature"] == 0.7
    assert generation["top_p"] == 0.8
    assert generation["top_k"] == 20
    assert generation["repetition_penalty"] == 1.1
    assert raw["parameters_billion"] == 7.61
    assert raw["context_tokens"] == 32768
    assert raw["extended_context_tokens"] == 131072
    assert raw["vocab_size"] == 152064
    assert raw["eos_token_ids"] == [151645, 151643]


def test_load_model_profile_env_override_merges(tmp_path, monkeypatch):
    custom = tmp_path / "profile.json"
    custom.write_text(json.dumps({"name": "Otro-Modelo", "generation": {"temperature": 0.42}}),
                      encoding="utf-8")
    monkeypatch.setenv("JARVIS_MODEL_PROFILE", str(custom))
    try:
        profile = mp.load_model_profile(force=True)
        assert profile["name"] == "Otro-Modelo"
        assert profile["generation"]["temperature"] == 0.42
        assert profile["generation"]["top_p"] == 0.8  # builtin base preserved
        assert profile["vocab_size"] == 152064
    finally:
        monkeypatch.delenv("JARVIS_MODEL_PROFILE", raising=False)
        mp.load_model_profile(force=True)


def test_generation_params_domain_tuning():
    code = mp.generation_params(domain="codigo")
    assert code["domain"] == "code" and code["temperature"] == 0.3
    assert code["top_p"] == 0.8 and code["top_k"] == 20
    research = mp.generation_params(domain="investigacion")
    assert research["temperature"] == 0.5
    chat = mp.generation_params()
    assert chat["temperature"] == 0.7 and chat["repetition_penalty"] == 1.1


def test_estimate_tokens_and_long_context_directive():
    assert mp.estimate_tokens("") == 0
    assert mp.estimate_tokens("abcd") == 1
    craft = craft_prompt_profile("palabra " * 1500, {})
    assert craft["estimated_tokens"] >= 2000
    assert "Contexto extenso" in craft["brief"]


def test_render_chatml_replicates_template():
    basic = mp.render_chatml([
        {"role": "system", "content": "Eres JARVIS-H"},
        {"role": "user", "content": "hola"},
    ])
    assert basic == ("<|im_start|>system\nEres JARVIS-H<|im_end|>\n"
                     "<|im_start|>user\nhola<|im_end|>\n"
                     "<|im_start|>assistant\n")

    defaulted = mp.render_chatml([{"role": "user", "content": "hola"}],
                                 add_generation_prompt=False)
    assert defaulted.startswith("<|im_start|>system\nYou are Qwen, created by Alibaba Cloud.")

    with_tools = mp.render_chatml(
        [{"role": "user", "content": "clima?"}],
        tools=[{"type": "function", "function": {"name": "get_weather", "parameters": {}}}])
    assert "<tools>" in with_tools and "get_weather" in with_tools
    assert "<tool_call>" in with_tools and "<|im_end|>" in with_tools

    turns = mp.render_chatml([
        {"role": "assistant", "content": "",
         "tool_calls": [{"function": {"name": "get_weather", "arguments": {"city": "Lima"}}}]},
        {"role": "tool", "content": "soleado"},
        {"role": "tool", "content": "22C"},
    ], add_generation_prompt=False)
    assert '<tool_call>\n{"name": "get_weather", "arguments": {"city": "Lima"}}\n</tool_call>' in turns
    assert turns.count("<|im_start|>user") == 1  # grouped tool responses
    assert turns.count("<tool_response>") == 2


class _FakeMemory:
    def get_recent_context(self, session_id, limit, profile_id=None):
        return ""

    def relevant_memory_context(self, message, limit, profile_id=None):
        return ""

    def list_preferences(self):
        return []

    def get_facts(self, query, limit):
        return []

    def add_message(self, session, role, content):
        pass

    def log_experience(self, *args):
        pass


class _FakeLLM:
    def __init__(self):
        self.chat_calls = []

    def select_model(self, task_type):
        return "fake-model"

    def chat(self, message, **kwargs):
        self.chat_calls.append(kwargs)
        return "Respuesta de prueba"


def test_agent_stream_exposes_model_profile_and_forwards_top_p():
    llm = _FakeLLM()
    agent = PersonalAgent(llm, _FakeMemory(), {"memory": {}})
    events = list(agent.respond_stream(
        "Corrige este bug de sintaxis en mi código Python y pasa los tests", "mp-session"))
    cognition = next(e["data"] for e in events if e["event"] == "cognition")
    assert cognition["model_profile"]["name"] == "Qwen2.5-Coder-7B-Instruct"
    assert cognition["model_profile"]["generation"]["top_p"] == 0.8
    assert cognition["model_profile"]["generation"]["domain"] == "code"
    assert all(call.get("top_p") == 0.8 for call in llm.chat_calls)
    addendums = " ".join(str(c.get("system_addendum", "")) for c in llm.chat_calls)
    assert "Qwen2.5-Coder-7B-Instruct" in addendums
    assert "Modo agente de código" in addendums


def test_llm_manager_forwards_top_p_only_when_supplied():
    from core.brain.llm_manager import LLMManager

    captured: dict = {}

    class _Completions:
        def create(self, **kwargs):
            captured.update(kwargs)
            message = types.SimpleNamespace(content="OK")
            return types.SimpleNamespace(choices=[types.SimpleNamespace(message=message)])

    manager = object.__new__(LLMManager)
    manager.client = types.SimpleNamespace(
        chat=types.SimpleNamespace(completions=_Completions()))
    manager.models = {"primary": "qwen2.5-coder:7b", "max_tokens": 100}
    manager.config = {}
    manager.default_temperature = 0.35
    manager.personality = types.SimpleNamespace(get_system_prompt=lambda: "SYS")
    manager.max_system_addendum_chars = 12000
    manager.max_memory_context_chars = 18000
    manager._record_usage = lambda *args, **kwargs: None

    assert manager.chat("hola", top_p=0.8) == "OK"
    assert captured["top_p"] == 0.8 and captured["temperature"] is not None

    captured.clear()
    assert manager.chat("hola") == "OK"
    assert "top_p" not in captured  # base behaviour unchanged when not supplied
