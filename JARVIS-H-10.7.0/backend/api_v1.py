"""API pública versionada de JARVIS-H (`/api/v1`) — v62.

Superficie propia para clientes externos: chat del agente, capacidades,
salud y trabajos pesados asíncronos (cola de jobs con pool de workers).

Autenticación: claves dedicadas en cabecera `X-API-Key` (o
`Authorization: Bearer <clave>`), configuradas con JARVIS_API_KEYS y
verificadas en ApiTokenMiddleware solo para /api/v1/*. Sin claves
configuradas, /api/v1 sigue el comportamiento local histórico (abierta
en loopback) o el del token maestro JARVIS_API_TOKEN si está activo.
El token maestro también se acepta como clave equivalente en v1.

Las mutaciones v1 no usan `require_csrf`: la credencial viaja en
cabecera y no es un secreto ambiental del navegador, así que el vector
CSRF no aplica; a cambio, con claves configuradas se exigen siempre.
La API de sesión web (/api/*) conserva token + CSRF intactos.
"""
from __future__ import annotations

import hashlib
import hmac
import inspect
import time
import uuid
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from backend.streaming import sse_event
from core.learning import LearningError

from core.brain.tools import SAFE_AGENT_SKILLS
from core.runtime.hybrid_runtime import JobError
from core.settings import PROJECT_ROOT
from core.ops.middleware import configured_api_keys, configured_api_token

try:
    APP_VERSION = (PROJECT_ROOT / "VERSION").read_text(encoding="utf-8").strip() or "unknown"
except OSError:  # empaquetados sin la raíz del proyecto (p. ej. PyInstaller)
    APP_VERSION = "unknown"

router = APIRouter(prefix="/api/v1", tags=["API pública v1"])

_limiter = None


def _v1_limiter():
    """Rate limiter por clave (huella, nunca la clave en claro)."""
    global _limiter
    if _limiter is None:
        from backend.main import SessionRateLimiter

        _limiter = SessionRateLimiter(max_per_minute=60, max_sessions=512)
    return _limiter


def _runtime(request: Request):
    runtime = getattr(request.app.state, "runtime", None)
    if runtime is None:
        raise HTTPException(status_code=503, detail="El núcleo todavía está iniciándose.")
    return runtime


def _key_fingerprint(request: Request) -> str:
    raw = request.headers.get("x-api-key", "").strip()
    if not raw:
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            raw = auth[7:].strip()
    if raw:
        return "key:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    return "ip:" + (request.client.host if request.client else "unknown")


def _llm_health(runtime) -> dict:
    manager = getattr(runtime, "llm", None)
    provider_health = getattr(manager, "provider_health", None)
    if callable(provider_health):
        try:
            return provider_health()
        except Exception:
            pass
    return {"status": getattr(manager, "last_health_status", "unknown")}


def _check_rate(request: Request) -> None:
    """Rate limit v63: 429 con Retry-After y cabeceras X-RateLimit-*."""
    key = _key_fingerprint(request)
    try:
        _v1_limiter().check(key)
    except HTTPException as exc:
        if exc.status_code == 429:
            limit, _remaining, reset = _v1_limiter().status(key)
            exc.headers = {
                **(exc.headers or {}),
                "Retry-After": str(max(1, int(reset))),
                "X-RateLimit-Limit": str(limit),
                "X-RateLimit-Remaining": "0",
            }
        raise


def _security_headers(response: Response) -> None:
    """v64: cabeceras duras en toda respuesta v1 (sin datos sensibles en caché)."""
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"


def _apply_rate_headers(response: Response, request: Request) -> None:
    _security_headers(response)
    limit, remaining, reset = _v1_limiter().status(_key_fingerprint(request))
    response.headers["X-RateLimit-Limit"] = str(limit)
    response.headers["X-RateLimit-Remaining"] = str(remaining)
    response.headers["X-RateLimit-Reset"] = str(int(reset))


class ChatV1Request(BaseModel):
    message: str = Field(min_length=1, max_length=12000)
    session_id: str | None = Field(default=None, max_length=128)
    profile_id: str = Field(default="default", min_length=1, max_length=80)
    task_type: Literal["conversation", "quick", "classification", "summary",
                       "technical", "coding", "reasoning", "planning", "creative"] = "conversation"
    model: str | None = Field(default=None, max_length=120)
    thinking_mode: Literal["auto", "fast", "deep"] = "auto"
    response_style: Literal["adaptive", "executive", "scholarly", "creative"] = "adaptive"
    initiative_level: Literal["balanced", "proactive", "bold"] = "proactive"


class JobV1Request(BaseModel):
    skill_id: str = Field(min_length=1, max_length=120)
    arguments: dict[str, Any] = Field(default_factory=dict)


class FeedbackV1Request(BaseModel):
    """v65: feedback supervisado (espejo de la sesión web)."""
    session_id: str = Field(min_length=1, max_length=128)
    user_input: str = Field(min_length=1, max_length=12000)
    assistant_output: str = Field(min_length=1, max_length=12000)
    rating: int = Field(ge=1, le=5)
    corrected_output: str | None = Field(default=None, max_length=12000)
    task_type: Literal["conversation", "quick", "classification", "summary",
                       "technical", "coding", "reasoning", "planning",
                       "creative", "study", "translation"] = "conversation"
    notes: str = Field(default="", max_length=1000)
    skill_ids: list[str] = Field(default_factory=list, max_length=8)


class ExampleV1Request(BaseModel):
    """v65: ejemplo ideal para el almacén de aprendizaje supervisado."""
    user_input: str = Field(min_length=1, max_length=12000)
    ideal_output: str = Field(min_length=1, max_length=12000)
    task_type: Literal["conversation", "quick", "classification", "summary",
                       "technical", "coding", "reasoning", "planning",
                       "creative", "study", "translation"] = "conversation"
    notes: str = Field(default="", max_length=1000)


@router.get("/health")
async def v1_health(request: Request, response: Response):
    runtime = _runtime(request)
    _security_headers(response)
    started = getattr(runtime, "started_at", None)
    queued = await run_in_threadpool(runtime.job_queue.list, "queued", 1000)
    running = await run_in_threadpool(runtime.job_queue.list, "running", 1000)
    return {
        "status": "ok",
        "api_version": "v1",
        "app_version": APP_VERSION,
        "uptime_seconds": int(time.time() - started) if started else None,
        "llm": _llm_health(runtime),
        "jobs": {
            "workers": runtime.job_worker.workers,
            "worker_alive": runtime.job_worker.alive,
            "queued": len(queued),
            "running": len(running),
        },
    }


@router.get("/capabilities")
async def v1_capabilities(request: Request, response: Response):
    _security_headers(response)
    runtime = _runtime(request)
    skills = await run_in_threadpool(runtime.skills.list_skills)
    ids = [str(item.get("id", "")) for item in skills]
    safe = sum(1 for item_id in ids if item_id in SAFE_AGENT_SKILLS)
    categories: dict[str, int] = {}
    for item in skills:
        name = str(item.get("category") or "otros")
        categories[name] = categories.get(name, 0) + 1
    queued = await run_in_threadpool(runtime.job_queue.list, "queued", 1000)
    running = await run_in_threadpool(runtime.job_queue.list, "running", 1000)
    return {
        "api_version": "v1",
        "app_version": APP_VERSION,
        "skills_total": len(ids),
        "skills_safe": safe,
        "skills_excluded": len(ids) - safe,
        "categories": dict(sorted(categories.items())),
        "jobs": {
            "workers": runtime.job_worker.workers,
            "worker_alive": runtime.job_worker.alive,
            "queued": len(queued),
            "running": len(running),
        },
        "options": {
            "job_workers": {"current": runtime.job_worker.workers, "min": 1, "max": 8,
                            "env": "JARVIS_JOB_WORKERS"},
            "rate_limit_per_minute": 60,
            "api_keys_configured": bool(configured_api_keys()),
            "down_cooldown_max_s": {"env": "JARVIS_DOWN_COOLDOWN_MAX", "default_s": 300, "min_s": 60, "max_s": 3600},
        },
    }


@router.post("/chat")
async def v1_chat(req: ChatV1Request, request: Request, response: Response):
    runtime = _runtime(request)
    _check_rate(request)
    if not await run_in_threadpool(runtime.profiles.exists, req.profile_id):
        raise HTTPException(status_code=404, detail="Perfil no encontrado.")
    session_id = req.session_id or f"api-v1-{uuid.uuid4().hex[:12]}"
    memory_saved = None
    try:
        memory_saved = await run_in_threadpool(
            runtime.memory.remember_explicit_message, req.message)
    except ValueError:
        memory_saved = None
    if not memory_saved:  # v65: aprende datos declarados si no hubo orden explícita
        try:
            _learned = await run_in_threadpool(runtime.memory.learn_from_message, req.message)
            if _learned:
                memory_saved = "; ".join(_learned)
        except (ValueError, AttributeError):
            pass
    respond = runtime.agent.respond
    try:
        respond_parameters = inspect.signature(respond).parameters
    except (TypeError, ValueError):
        respond_parameters = {}
    respond_kwargs = {}
    for key, value in (("thinking_mode", req.thinking_mode),
                       ("response_style", req.response_style),
                       ("initiative_level", req.initiative_level)):
        if key in respond_parameters:
            respond_kwargs[key] = value
    try:
        reply = await run_in_threadpool(
            respond, req.message, session_id, req.task_type, req.model,
            memory_saved, req.profile_id, **respond_kwargs)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    _apply_rate_headers(response, request)
    return {
        "response": reply.response,
        "session_id": session_id,
        "memory_used": reply.memory_used,
        "memory_saved": bool(memory_saved),
        "duration_ms": reply.duration_ms,
        "api_version": "v1",
    }


@router.post("/jobs", status_code=202)
async def v1_enqueue_job(req: JobV1Request, request: Request, response: Response):
    from backend.main import SkillError  # import perezoso: evita el ciclo

    runtime = _runtime(request)
    _check_rate(request)
    try:
        job = runtime.job_queue.enqueue(req.skill_id, req.arguments)
        runtime.job_worker.notify()
        _apply_rate_headers(response, request)
        return {
            "job": job,
            "worker_alive": runtime.job_worker.alive,
            "workers": runtime.job_worker.workers,
            "api_version": "v1",
        }
    except (JobError, SkillError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/jobs/{job_id}")
async def v1_get_job(job_id: str, request: Request, response: Response):
    _security_headers(response)
    runtime = _runtime(request)
    try:
        return {
            "job": runtime.job_queue.get(job_id),
            "events": runtime.job_queue.events(job_id),
            "api_version": "v1",
        }
    except JobError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/jobs")
async def v1_list_jobs(request: Request, response: Response,
                       status: str | None = None, limit: int = 20, offset: int = 0):
    """v64: lista trabajos recientes (filtro por estado opcional)."""
    _check_rate(request)
    _apply_rate_headers(response, request)
    runtime = _runtime(request)
    try:
        jobs = await run_in_threadpool(runtime.job_queue.list, status, max(1, min(int(limit), 100)), max(0, int(offset)))
    except JobError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"jobs": jobs, "count": len(jobs), "api_version": "v1"}


@router.delete("/jobs/{job_id}")
async def v1_cancel_job(job_id: str, request: Request, response: Response):
    """v64: cancela un trabajo en cola; si ya corre, marca la petición."""
    _check_rate(request)
    _apply_rate_headers(response, request)
    runtime = _runtime(request)
    try:
        job = runtime.job_queue.cancel(job_id)
    except JobError as exc:
        code = 404 if "no encontrado" in str(exc) else 400
        raise HTTPException(status_code=code, detail=str(exc)) from exc
    return {
        "job": job,
        "cancelled": job.get("status") == "cancelled",
        "cancel_requested": bool(job.get("cancel_requested")),
        "api_version": "v1",
    }

@router.post("/jobs/{job_id}/retry", status_code=202)
async def v1_retry_job(job_id: str, request: Request, response: Response):
    """v66: reencola un trabajo fallido/cancelado/interrumpido como trabajo nuevo."""
    from backend.main import SkillError  # import perezoso: evita el ciclo

    _check_rate(request)
    _apply_rate_headers(response, request)
    runtime = _runtime(request)
    try:
        original = runtime.job_queue.get(job_id)
    except JobError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if original.get("status") not in ("failed", "cancelled", "interrupted"):
        raise HTTPException(
            status_code=409,
            detail=(f"El trabajo está en estado «{original.get('status')}»; solo se "
                    "pueden reintentar trabajos failed, cancelled o interrupted."))
    try:
        job = runtime.job_queue.enqueue(original["skill_id"], original["arguments"])
        runtime.job_worker.notify()
    except (JobError, SkillError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "job": job,
        "retry_of": job_id,
        "worker_alive": runtime.job_worker.alive,
        "workers": runtime.job_worker.workers,
        "api_version": "v1",
    }


@router.get("/me")
async def v1_me(request: Request, response: Response):
    _security_headers(response)
    """v63: quién llama (huella de clave, tipo de credencial) sin exponerla."""
    raw = request.headers.get("x-api-key", "").strip()
    kind = None
    if not raw:
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            raw = auth[7:].strip()
    if raw and raw in configured_api_keys():
        kind = "api_key"
    if kind is None and configured_api_token() and hmac.compare_digest(
            request.headers.get("x-jarvis-api-token", ""), configured_api_token()):
        kind = "master_token"
    if kind is None and not configured_api_keys() and not configured_api_token():
        kind = "open_local"
    fingerprint = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12] if raw else None
    return {"api_version": "v1", "auth": kind or "unknown", "key_fingerprint": fingerprint}


@router.get("/skills")
async def v1_list_skills(request: Request, response: Response, q: str = "",
                         category: str | None = None, safe_only: bool = False,
                         limit: int = 50, offset: int = 0):
    """v65: catálogo de habilidades con búsqueda, filtro y paginación."""
    _security_headers(response)
    runtime = _runtime(request)
    items = await run_in_threadpool(runtime.skills.list_skills)
    needle = q.strip().lower()
    filtered = []
    for item in items:
        if safe_only and str(item.get("id")) not in SAFE_AGENT_SKILLS:
            continue
        if category and str(item.get("category") or "") != category:
            continue
        if needle:
            haystack = " ".join(str(item.get(k) or "")
                                for k in ("id", "name", "category", "description")).lower()
            if needle not in haystack:
                continue
        filtered.append({
            "id": item.get("id"), "name": item.get("name"),
            "category": item.get("category"), "description": item.get("description"),
        })
    total = len(filtered)
    start = max(0, int(offset))
    stop = start + max(1, min(int(limit), 200))
    page = filtered[start:stop]
    return {"skills": page, "count": len(page), "total": total, "api_version": "v1"}

@router.get("/skills/{skill_id}")
async def v1_get_skill(skill_id: str, request: Request, response: Response):
    """v66: ficha completa de una habilidad por su id."""
    _security_headers(response)
    runtime = _runtime(request)
    items = await run_in_threadpool(runtime.skills.list_skills)
    for item in items:
        if str(item.get("id")) == skill_id:
            return {
                "skill": {
                    "id": item.get("id"), "name": item.get("name"),
                    "category": item.get("category"), "description": item.get("description"),
                    "input_hint": item.get("input_hint"),
                    "safe": str(item.get("id")) in SAFE_AGENT_SKILLS,
                },
                "api_version": "v1",
            }
    raise HTTPException(status_code=404, detail=f"Habilidad no encontrada: {skill_id}")


@router.post("/feedback", status_code=201)
async def v1_feedback(req: FeedbackV1Request, request: Request, response: Response):
    """v65: enseña al sistema (ejemplo supervisado + feedback de skills)."""
    _check_rate(request)
    _apply_rate_headers(response, request)
    runtime = _runtime(request)
    try:
        example = await run_in_threadpool(
            runtime.learning.record_feedback,
            session_id=req.session_id, user_input=req.user_input,
            assistant_output=req.assistant_output, rating=req.rating,
            corrected_output=req.corrected_output, task_type=req.task_type, notes=req.notes)
    except LearningError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    skill_feedback = (await run_in_threadpool(
        runtime.skills.record_feedback, req.skill_ids, req.rating >= 4)
        if req.skill_ids else {"updated": [], "helpful": req.rating >= 4})
    return {"status": "saved", "example": example, "skill_feedback": skill_feedback,
            "learning_mode": "supervised_retrieval + skill_outcomes",
            "model_weights_changed": False, "api_version": "v1"}


@router.get("/learning/stats")
async def v1_learning_stats(request: Request, response: Response):
    """v65: estado del almacén de aprendizaje supervisado."""
    _security_headers(response)
    runtime = _runtime(request)
    stats = await run_in_threadpool(runtime.learning.stats)
    if isinstance(stats, dict):
        return {**stats, "api_version": "v1"}
    return {"stats": stats, "api_version": "v1"}


@router.get("/learning/examples")
async def v1_learning_examples(request: Request, response: Response, limit: int = 20):
    """v65: últimos ejemplos de aprendizaje (sin credenciales)."""
    _security_headers(response)
    runtime = _runtime(request)
    examples = await run_in_threadpool(
        runtime.learning.list_examples, max(1, min(int(limit), 100)))
    return {"examples": examples, "api_version": "v1"}


@router.post("/learning/examples", status_code=201)
async def v1_add_learning_example(req: ExampleV1Request, request: Request, response: Response):
    """v65: añade un ejemplo ideal al almacén supervisado."""
    _check_rate(request)
    _apply_rate_headers(response, request)
    runtime = _runtime(request)
    try:
        example = await run_in_threadpool(
            runtime.learning.add_training_example,
            user_input=req.user_input, ideal_output=req.ideal_output,
            task_type=req.task_type, notes=req.notes)
    except LearningError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "saved", "example": example,
            "learning_mode": "supervised_retrieval",
            "model_weights_changed": False, "api_version": "v1"}


@router.post("/chat/stream")
async def v1_chat_stream(req: ChatV1Request, request: Request):
    """v65: chat en streaming (SSE) con el mismo agente que POST /chat."""
    _check_rate(request)
    runtime = _runtime(request)
    if not await run_in_threadpool(runtime.profiles.exists, req.profile_id):
        raise HTTPException(status_code=404, detail="Perfil no encontrado.")
    runtime.profiles.touch(req.profile_id)
    session_id = req.session_id or f"api-v1-{uuid.uuid4().hex[:12]}"
    saved_fact = None
    try:
        saved_fact = await run_in_threadpool(runtime.memory.remember_explicit_message, req.message)
    except ValueError:
        saved_fact = None
    if not saved_fact:
        try:
            _learned = await run_in_threadpool(runtime.memory.learn_from_message, req.message)
            if _learned:
                saved_fact = "; ".join(_learned)
        except (ValueError, AttributeError):
            pass
    stream_method = getattr(runtime.agent, "respond_stream", None)
    if not callable(stream_method):
        raise HTTPException(status_code=501, detail="Streaming no disponible en este agente.")
    try:
        params = inspect.signature(stream_method).parameters
    except (TypeError, ValueError):
        params = {}
    kwargs: dict[str, Any] = {"thinking_mode": req.thinking_mode}
    if "response_style" in params:
        kwargs["response_style"] = req.response_style
    if "initiative_level" in params:
        kwargs["initiative_level"] = req.initiative_level
    generator = stream_method(req.message, session_id, req.task_type, req.model,
                              req.profile_id, saved_fact, **kwargs)

    def _next(iterator):
        try:
            return True, next(iterator)
        except StopIteration:
            return False, None

    async def events():
        try:
            while True:
                if await request.is_disconnected():
                    break
                has_item, item = await run_in_threadpool(_next, generator)
                if not has_item:
                    break
                if isinstance(item, dict):
                    event = str(item.get("event", "message"))
                    data = item.get("data", {})
                else:
                    event, data = "chunk", {"text": str(item)}
                yield sse_event(event, data if isinstance(data, dict) else {"value": data})
        except Exception:
            yield sse_event("error", {"message": "Error interno en el flujo de chat."})
        finally:
            close = getattr(generator, "close", None)
            if callable(close):
                close()

    return StreamingResponse(events(), media_type="text/event-stream", headers={
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
        "X-Accel-Buffering": "no", "Connection": "keep-alive"})
