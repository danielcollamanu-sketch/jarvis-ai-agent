"""Reference-model profile: replicate Qwen2.5-Coder-7B-Instruct traits.

The user attached this model's configuration files (config.json,
generation_config.json, tokenizer_config.json, README.md — Apache-2.0)
but not its 15.2 GB weight shards, so JARVIS-H cannot embed the weights.
What it CAN replicate faithfully is the model's *processing DNA*:

- generation defaults copied verbatim (temperature 0.7, top_p 0.8,
  top_k 20, repetition_penalty 1.1) with per-domain tuning on top;
- its ChatML chat format, including the `<tools>` system block,
  `<tool_call>` JSON responses and grouped `<tool_response>` turns
  (`render_chatml`, a faithful reimplementation of its Jinja template);
- its capability profile (code generation/reasoning/fixing, code agents,
  mathematics, long context 32k native → 131072 with YaRN) expressed as
  prompt directives and token budgeting guidance;
- its recommended slot in JARVIS-H: the *technical* model
  (config `models.technical: qwen2.5-coder:7b`).

The profile is data-driven: `config/model_profile.json` overrides the
built-in copy, and `JARVIS_MODEL_PROFILE` may point elsewhere, so the
same mechanism can profile another attached model later. Everything
here is deterministic and makes no provider calls; wiring into real
calls happens in agent.py (top_p) and llm_manager (sampling params).
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from core.settings import PROJECT_ROOT

BUILTIN_PROFILE: dict[str, Any] = {
    "name": "Qwen2.5-Coder-7B-Instruct",
    "family": "Qwen2.5-Coder (Alibaba)",
    "architecture": "Qwen2ForCausalLM",
    "parameters_billion": 7.61,
    "non_embedding_billion": 6.53,
    "layers": 28,
    "hidden_size": 3584,
    "intermediate_size": 18944,
    "attention_heads": 28,
    "kv_heads": 4,
    "vocab_size": 152064,
    "context_tokens": 32768,
    "extended_context_tokens": 131072,
    "long_context_technique": "YaRN rope_scaling factor 4.0 over 32768",
    "rope_theta": 1000000.0,
    "dtype": "bfloat16",
    "eos_token_ids": [151645, 151643],
    "chat_format": "ChatML (<|im_start|>role ... <|im_end|>), system first; tools via <tools> XML in system and <tool_call> JSON responses",
    "generation": {"temperature": 0.7, "top_p": 0.8, "top_k": 20,
                   "repetition_penalty": 1.1, "do_sample": True},
    "strengths": ["code generation", "code reasoning", "code fixing",
                  "code agents (tool use)", "mathematics", "long-context processing"],
    "license": "Apache-2.0",
}

_CACHE: dict[str, Any] | None = None
_CACHE_PATH: str | None = None


def _profile_path() -> Path:
    env = os.environ.get("JARVIS_MODEL_PROFILE", "").strip()
    if env:
        return Path(env)
    return PROJECT_ROOT / "config" / "model_profile.json"


def load_model_profile(force: bool = False) -> dict[str, Any]:
    """Built-in Qwen profile, overridden by config/model_profile.json if present."""
    global _CACHE, _CACHE_PATH
    path = _profile_path()
    key = str(path)
    if not force and _CACHE is not None and _CACHE_PATH == key:
        return _CACHE
    profile = dict(BUILTIN_PROFILE)
    try:
        if path.is_file():
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                generation = {**profile.get("generation", {})}
                if isinstance(raw.get("generation"), dict):
                    generation.update(raw["generation"])
                profile.update(raw)
                profile["generation"] = generation
    except (OSError, ValueError):
        profile = dict(BUILTIN_PROFILE)
    _CACHE, _CACHE_PATH = profile, key
    return profile


def profile_summary(profile: dict[str, Any] | None = None) -> dict[str, Any]:
    data = profile if isinstance(profile, dict) else load_model_profile()
    return {
        "name": data.get("name"), "family": data.get("family"),
        "architecture": data.get("architecture"),
        "parameters_billion": data.get("parameters_billion"),
        "context_tokens": data.get("context_tokens"),
        "extended_context_tokens": data.get("extended_context_tokens"),
        "vocab_size": data.get("vocab_size"),
        "strengths": list(data.get("strengths") or []),
        "chat_format": data.get("chat_format"),
    }


_DOMAIN_TUNING: dict[str, dict[str, float]] = {
    # Deterministic-ish for code/reasoning (Qwen defaults are chat-oriented);
    # creative/conversation keeps the copied generation_config verbatim.
    "code": {"temperature": 0.3, "repetition_penalty": 1.05},
    "reasoning": {"temperature": 0.35, "repetition_penalty": 1.08},
    "research": {"temperature": 0.5, "repetition_penalty": 1.1},
}
_DOMAIN_ALIASES = {
    "codigo": "code", "apps_web": "code", "coding": "code", "game_dev": "code",
    "technical": "code", "reasoning": "reasoning", "planning": "reasoning",
    "decision": "reasoning", "data": "research", "investigacion": "research",
    "estudio": "research", "general": "chat", "escritura": "chat",
    "negocios": "chat", "conversation": "chat", "creative": "chat",
    "study": "research", "summary": "research", "translation": "chat",
}


def generation_params(domain: str = "", task_type: str = "", category: str = "",
                      profile: dict[str, Any] | None = None) -> dict[str, Any]:
    """Sampling parameters: copied generation_config base + domain tuning.

    Only `top_p` is forwarded to OpenAI-compatible providers by the agent
    (temperature stays under config task_temperatures; top_k and
    repetition_penalty belong to native Ollama `options`, see docs).
    """
    data = profile if isinstance(profile, dict) else load_model_profile()
    base = dict(data.get("generation") or {})
    params = {
        "temperature": float(base.get("temperature", 0.7)),
        "top_p": float(base.get("top_p", 0.8)),
        "top_k": int(base.get("top_k", 20)),
        "repetition_penalty": float(base.get("repetition_penalty", 1.1)),
    }
    key = _DOMAIN_ALIASES.get(str(domain or "").lower()) \
        or _DOMAIN_ALIASES.get(str(category or "").lower()) \
        or _DOMAIN_ALIASES.get(str(task_type or "").lower()) or "chat"
    params.update(_DOMAIN_TUNING.get(key, {}))
    params["domain"] = key
    params["source"] = "Qwen2.5-Coder generation_config (copied) + domain tuning"
    return params


def estimate_tokens(text: str) -> int:
    """Rough token estimate (~4 chars/token), matching the manager's usage fallback."""
    value = str(text or "")
    if not value:
        return 0
    return max(1, (len(value) + 3) // 4)


def profile_brief(profile: dict[str, Any] | None = None, domain: str = "") -> str:
    """Compact directives replicating the reference model's strengths."""
    data = profile if isinstance(profile, dict) else load_model_profile()
    key = _DOMAIN_ALIASES.get(str(domain or "").lower(), "")
    name = str(data.get("name") or "modelo de referencia")
    if key == "code":
        return (
            f"MODELO DE REFERENCIA PARA CÓDIGO — {name} (7,6B, contexto "
            f"{int(data.get('context_tokens') or 32768)} tokens): fortalezas de referencia en "
            "generación, razonamiento y corrección de código y agentes de código. "
            "Modo agente de código: entrega código completo y ejecutable, razona los casos "
            "límite, corrige tu propio borrador antes de entregar y declara qué no pudiste probar."
        )
    if key == "research":
        extended = int(data.get("extended_context_tokens") or 131072)
        return (
            f"CONTEXTO LARGO DE REFERENCIA — {name} trabaja hasta {extended} tokens "
            "(32k nativo, YaRN). Con documentos extensos: trabaja por secciones, resume "
            "con citas de la parte usada y no pierdas el hilo entre fragmentos."
        )
    return ""


def _tool_call_parts(tool_call: Any) -> tuple[str, Any]:
    if not isinstance(tool_call, dict):
        return "", {}
    fn = tool_call.get("function") if isinstance(tool_call.get("function"), dict) else tool_call
    name = str(fn.get("name") or tool_call.get("name") or "")
    arguments = fn.get("arguments", tool_call.get("arguments", {}))
    return name, arguments


def _arguments_json(arguments: Any) -> str:
    if isinstance(arguments, str):
        return arguments
    return json.dumps(arguments if arguments is not None else {}, ensure_ascii=False)


def render_chatml(messages: list[dict[str, Any]], tools: list[Any] | None = None,
                  add_generation_prompt: bool = True,
                  default_system: str = "You are Qwen, created by Alibaba Cloud. You are a helpful assistant.") -> str:
    """Faithful reimplementation of the attached model's Jinja chat template."""
    msgs = [m for m in (messages or []) if isinstance(m, dict)]
    first_system = None
    if msgs and str(msgs[0].get("role") or "") == "system":
        first_system = str(msgs[0].get("content") or "")
    out: list[str] = []
    if tools:
        out.append(f"<|im_start|>system\n{first_system if first_system is not None else default_system}")
        out.append(
            "\n\n# Tools\n\nYou may call one or more functions to assist with the user query.\n\n"
            "You are provided with function signatures within <tools></tools> XML tags:\n<tools>"
        )
        for tool in tools:
            out.append("\n" + json.dumps(tool, ensure_ascii=False))
        out.append(
            "\n</tools>\n\nFor each function call, return a json object with function name and "
            'arguments within <tool_call></tool_call> XML tags:\n<tool_call>\n'
            '{"name": <function-name>, "arguments": <args-json-object>}\n</tool_call><|im_end|>\n'
        )
    else:
        content = first_system if first_system is not None else default_system
        out.append(f"<|im_start|>system\n{content}<|im_end|>\n")

    index = 0
    while index < len(msgs):
        message = msgs[index]
        role = str(message.get("role") or "")
        if index == 0 and role == "system":
            index += 1
            continue
        content = message.get("content")
        content_text = "" if content is None else str(content)
        tool_calls = message.get("tool_calls") or []
        if role == "tool":
            # Consecutive tool results collapse into one user turn (template grouping).
            if index == 0 or str(msgs[index - 1].get("role") or "") != "tool":
                out.append("<|im_start|>user")
            out.append(f"\n<tool_response>\n{content_text}\n</tool_response>")
            if index == len(msgs) - 1 or str(msgs[index + 1].get("role") or "") != "tool":
                out.append("<|im_end|>\n")
        elif role == "assistant" and tool_calls:
            out.append("<|im_start|>assistant")
            if content_text:
                out.append(f"\n{content_text}")
            for tool_call in tool_calls:
                name, arguments = _tool_call_parts(tool_call)
                out.append(f'\n<tool_call>\n{{"name": "{name}", "arguments": {_arguments_json(arguments)}}}\n</tool_call>')
            out.append("<|im_end|>\n")
        else:
            out.append(f"<|im_start|>{role}\n{content_text}<|im_end|>\n")
        index += 1
    if add_generation_prompt:
        out.append("<|im_start|>assistant\n")
    return "".join(out)
