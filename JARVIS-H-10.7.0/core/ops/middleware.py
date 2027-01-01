"""Middlewares ASGI de producción: request-id y token de API opcional.

`RequestIdMiddleware` acepta un `X-Request-ID` entrante bien formado
(1-64 caracteres [A-Za-z0-9._-]) o genera uno nuevo, lo expone en la
respuesta y en `scope["jarvis_request_id"]`, lo propaga a los logs por
ContextVar y registra UNA línea por petición con método, ruta (sin query,
que podría traer datos sensibles), estado y duración. Para respuestas
streaming la línea se escribe al terminar el último fragmento.

`ApiTokenMiddleware` solo actúa si `JARVIS_API_TOKEN` está configurado:
exige la cabecera `X-Jarvis-Api-Token` (comparación en tiempo constante)
en todo `/api/*` salvo los probes públicos de salud. El token nunca se
registra. Sin token configurado es un passthrough total: el modelo
local de un solo usuario (loopback + host confiable + CSRF) no cambia.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import re
import time
import uuid
from typing import Any

from .logging_config import request_id_var

logger = logging.getLogger("jarvis.http")

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_PUBLIC_API_PATHS = frozenset({"/api/health"})


def configured_api_token(environ: Any = None) -> str:
    import os
    env = os.environ if environ is None else environ
    return str(env.get("JARVIS_API_TOKEN", "") or "").strip()


def configured_api_keys(environ: Any = None) -> list[str]:
    """Claves dedicadas de la API pública v1: JARVIS_API_KEYS (por comas).

    Se leen en cada petición (rotación sin reiniciar el servidor) y las
    claves nunca se escriben en logs.
    """
    import os
    env = os.environ if environ is None else environ
    seen: list[str] = []
    for part in str(env.get("JARVIS_API_KEYS", "") or "").split(","):
        key = part.strip()
        if key and key not in seen:
            seen.append(key)
    return seen


async def _send_json(send: Any, status: int, body: bytes) -> None:
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode("ascii")),
        ],
    })
    await send({"type": "http.response.body", "body": body})


def _header(scope: dict[str, Any], name: bytes) -> str:
    for key, value in scope.get("headers", []) or []:
        if key.lower() == name:
            return value.decode("latin-1", "ignore")
    return ""


class RequestIdMiddleware:
    """ASGI puro: cabecera de correlación + log de acceso sin cuerpos."""

    def __init__(self, app: Any):
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        incoming = _header(scope, b"x-request-id").strip()
        request_id = incoming if _REQUEST_ID_RE.match(incoming) else uuid.uuid4().hex
        scope["jarvis_request_id"] = request_id
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        status = 0
        try:
            async def send_with_id(message: dict[str, Any]) -> None:
                nonlocal status
                if message["type"] == "http.response.start":
                    status = int(message.get("status", 0))
                    headers = [
                        (k, v) for k, v in list(message.get("headers", []))
                        if k.lower() != b"x-request-id"
                    ]
                    headers.append((b"x-request-id", request_id.encode("latin-1")))
                    message["headers"] = headers
                await send(message)
                if message["type"] == "http.response.body" and not message.get("more_body", False):
                    elapsed_ms = (time.perf_counter() - started) * 1000
                    logger.info(
                        "http %s %s %s %.1fms",
                        str(scope.get("method", "?")).upper(),
                        str(scope.get("path", "?"))[:200],
                        status or "-",
                        elapsed_ms,
                    )
            await self.app(scope, receive, send_with_id)
        finally:
            request_id_var.reset(token)


class ApiTokenMiddleware:
    """Exige `X-Jarvis-Api-Token` en /api/* cuando hay token configurado."""

    def __init__(self, app: Any, token: str = ""):
        self.app = app
        self.token = token or ""

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        path = str(scope.get("path", ""))
        # v62: la API pública /api/v1 se protege con claves dedicadas
        # (X-API-Key o Authorization: Bearer) cuando JARVIS_API_KEYS está
        # configurado; el token maestro sigue valiendo como equivalente.
        # Sin claves, /api/v1 cae en la lógica histórica (abierta en
        # local o protegida por JARVIS_API_TOKEN).
        if path.startswith("/api/v1/"):
            keys = configured_api_keys()
            if keys:
                provided_key = _header(scope, b"x-api-key").strip()
                if not provided_key:
                    auth = _header(scope, b"authorization").strip()
                    if auth.lower().startswith("bearer "):
                        provided_key = auth[7:].strip()
                if provided_key and any(
                        hmac.compare_digest(provided_key, key) for key in keys):
                    await self.app(scope, receive, send)
                    return
                if self.token and hmac.compare_digest(
                        _header(scope, b"x-jarvis-api-token").strip(), self.token):
                    await self.app(scope, receive, send)
                    return
                _fp = (hashlib.sha256(provided_key.encode("utf-8")).hexdigest()[:12]
                       if provided_key else "sin-clave")
                logger.warning("API v1: acceso rechazado path=%s fingerprint=%s", path, _fp)
                await _send_json(send, 401,
                                 b'{"detail":"Clave de API invalida o ausente (X-API-Key)."}')
                return
        if not self.token:
            await self.app(scope, receive, send)
            return
        if not path.startswith("/api/") or path in _PUBLIC_API_PATHS:
            await self.app(scope, receive, send)
            return
        provided = _header(scope, b"x-jarvis-api-token").strip()
        if provided and hmac.compare_digest(provided, self.token):
            await self.app(scope, receive, send)
            return
        await _send_json(send, 401, b'{"detail":"Token de API invalido o ausente."}')
