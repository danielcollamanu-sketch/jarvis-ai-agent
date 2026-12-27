"""Online/offline awareness for JARVIS-H (pure inspection, no network calls).

The web_search executor only works when BRAVE_SEARCH_API_KEY is present in
the environment — this module mirrors exactly that truth so the UI, the
prompt directives and the user always agree with reality. An explicit
override is supported for demos and restricted environments:

    JARVIS_MODE / JARVIS_CONNECTIVITY_MODE = offline -> always offline
    JARVIS_MODE / JARVIS_CONNECTIVITY_MODE = online  -> forced online
                                                       (search may still
                                                       fail at call time)

No sockets are opened here and no secret value is ever returned.
"""
from __future__ import annotations

import os
from typing import Any

_OFFLINE_VALUES = {"offline", "off", "local"}
_ONLINE_VALUES = {"online", "on"}
_PROVIDER = "Brave Search"


def _config_search_key(config: Any) -> str:
    if not isinstance(config, dict):
        return ""
    search = config.get("search") if isinstance(config.get("search"), dict) else {}
    for container in (search, config):
        for key in ("brave_api_key", "brave_search_api_key", "api_key", "search_api_key"):
            value = str(container.get(key) or "").strip()
            if value:
                return value
    return ""


def _llm_configured(config: Any, env: Any) -> bool:
    """True when an LLM provider looks configured (presence only; no secret is returned)."""
    if str(env.get("OPENAI_API_KEY") or "").strip():
        return True
    if str(env.get("OLLAMA_HOST") or env.get("OPENAI_API_BASE") or "").strip():
        return True
    if not isinstance(config, dict):
        return False
    if str(config.get("openai_api_key") or "").strip():
        return True
    llm = config.get("llm") if isinstance(config.get("llm"), dict) else {}
    return any(str(llm.get(key) or "").strip() for key in
               ("api_key", "openai_api_key", "llm_api_key", "base_url", "ollama_url"))


def connectivity_status(config: Any = None, environ: Any = None) -> dict[str, Any]:
    """Return {mode, online, web_search_available, forced, llm_configured, provider, reason}."""
    env = os.environ if environ is None else environ
    forced = str(env.get("JARVIS_CONNECTIVITY_MODE") or env.get("JARVIS_MODE") or "").strip().lower()
    configured = bool(str(env.get("BRAVE_SEARCH_API_KEY") or "").strip() or _config_search_key(config))
    llm_ok = _llm_configured(config, env)
    if forced in _OFFLINE_VALUES:
        return {"mode": "offline", "online": False, "web_search_available": False,
                "forced": True, "llm_configured": llm_ok, "provider": _PROVIDER,
                "reason": "Modo offline forzado por configuración del entorno."}
    if forced in _ONLINE_VALUES:
        return {"mode": "online", "online": True, "web_search_available": True,
                "forced": True, "llm_configured": llm_ok, "provider": _PROVIDER,
                "reason": "Modo online forzado por configuración del entorno."}
    if configured:
        return {"mode": "online", "online": True, "web_search_available": True,
                "forced": False, "llm_configured": llm_ok, "provider": _PROVIDER,
                "reason": "Clave de búsqueda web configurada (BRAVE_SEARCH_API_KEY)."}
    return {"mode": "offline", "online": False, "web_search_available": False,
            "forced": False, "llm_configured": llm_ok, "provider": _PROVIDER,
            "reason": "Sin BRAVE_SEARCH_API_KEY: la búsqueda web no está disponible (modo offline)."}
