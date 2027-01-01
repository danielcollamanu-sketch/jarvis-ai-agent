from __future__ import annotations

from contextlib import asynccontextmanager
import sqlite3
from pathlib import Path
from typing import Any, Literal
from datetime import datetime
import html
import hashlib
import base64
import json
import logging
import re
import os
import stat
import tempfile
import secrets
import time
import math
import threading
import inspect
from collections import defaultdict, deque

from fastapi import FastAPI, Depends, Header, HTTPException, Request, Query
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictBool
from urllib.request import Request as URLRequest, urlopen
from urllib.error import HTTPError, URLError
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from core.settings import APP_EDITION, environment_name, get_config, PROJECT_ROOT
from core.ops.logging_config import configure_logging, log_settings_from_env
from core.ops.middleware import ApiTokenMiddleware, RequestIdMiddleware, configured_api_token
from backend.api_v1 import router as api_v1_router  # v62: API pública /api/v1
from core.brain.llm_manager import LLMManager
from core.brain.agent import PersonalAgent
from core.brain import agent_method
from core.brain.awareness import OperationalAwareness
from core.brain.connectivity import connectivity_status
from core.skills.registry import SkillRegistry, SkillError
from core.memory.memory_engine import MemoryEngine
from core.task_manager.task_manager import TaskManager
from engine.action_engine import ActionEngine
from voice.stubs import VoiceManager
from voice.local_voice import LocalVoiceService
from voice.authorized_profiles import AuthorizedVoiceProfiles, VoiceProfileError
from core.brain.planner import Planner
from tools.system_monitor import SystemMonitor
from core.evolution.self_improvement import SelfImprovementEngine
from core.runtime.hybrid_runtime import PersistentJobQueue, JobWorker, JobError
from core.notifications.center import NotificationCenter, NotificationError
from core.automation.scheduler import ReminderService, ReminderScheduler, ReminderError
from core.knowledge.vault import KnowledgeVault, KnowledgeError
from core.workflows.engine import WorkflowEngine, WorkflowError
from core.learning import AdaptiveTrainer, LearningError
from core.diagnostics.health import build_diagnostics
from core.memory.embeddings import EmbeddingService
from core.runtime.profiles import ProfileStore
from core.runtime.backup import BackupService, BackupError
from core.knowledge.ingest import extract_isolated as ingest_extract_isolated, IngestError
from core.workspace.projects import ProjectStore
from core.workspace.artifacts import ArtifactFactory, ArtifactError
from core.workspace.templates import WorkspaceTemplateFactory, TemplateError
from core.workspace.game_quality import GameCodeAuditor, GameAuditError
from core.workspace.studio_manager import CreatorStudioService, StudioError
from core.personality.face_assets import FaceAssetStore, FaceAssetError
from tools.app_control import AppControl, AppControlError
from tools.media_processor import MediaProcessor, MediaError
from tools.file_imports import FileImportService, FileImportError
from core.brain.specialists import route_specialists, SPECIALISTS
from core.ops.background_observer import BackgroundObserver
from voice.background_listener import BackgroundVoiceListener
from voice.mr_puzzles_pipeline import MrPuzzlesVoice, VoiceEngineError
from backend.streaming import sse_event


LOG_DIR = PROJECT_ROOT / "data" / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
# Producción: log rotativo acotado (nunca crece sin límite) y JSON por
# defecto en modo producción; texto legible en desarrollo. Ver
# core/ops/logging_config.py y JARVIS_LOG_* en .env.example.
_log_settings = log_settings_from_env(
    default_format="json" if environment_name() == "production" else "text")
configure_logging(
    level=_log_settings["level"],
    fmt=_log_settings["format"],
    log_file=LOG_DIR / "jarvis.log",
    max_bytes=_log_settings["max_bytes"],
    backups=_log_settings["backups"],
)
logger = logging.getLogger("jarvis.backend")


def _job_workers_from_env() -> int:
    """v62: hilos del pool de jobs (JARVIS_JOB_WORKERS, 1..8; defecto 1)."""
    try:
        return max(1, min(int(os.environ.get("JARVIS_JOB_WORKERS", "1") or "1"), 8))
    except ValueError:
        return 1


class Runtime:
    def __init__(self) -> None:
        self.config = get_config("config/config.yaml")
        self.csrf_token = secrets.token_urlsafe(32)
        self.llm = LLMManager()
        self.planner = Planner(self.llm)
        self.system_monitor = SystemMonitor()
        self.memory = MemoryEngine(self.config.get("memory", {}).get("db_path", "data/memory.db"))
        retention_days = int(self.config.get("memory", {}).get("session_retention_days", 0) or 0)
        self.session_cleanup = ({"deleted_sessions": 0, "deleted_messages": 0}
                                if retention_days <= 0 else self.memory.cleanup_sessions(retention_days))
        embedding_cfg = self.config.get("embeddings", {})
        self.embedder = EmbeddingService(
            self.llm.client,
            model=embedding_cfg.get("model", "nomic-embed-text"),
            dimension=int(embedding_cfg.get("dimension", 768)),
            enabled=bool(embedding_cfg.get("enabled", True)),
            base_url=self.llm.base_url,
            require_local=bool(embedding_cfg.get("require_local", True)),
            cache_size=int(embedding_cfg.get("cache_size", 512)),
            cache_ttl_seconds=int(embedding_cfg.get("cache_ttl_seconds", 3600)),
        )
        self.memory.attach_embeddings(self.embedder)
        profile_path = PROJECT_ROOT / self.config.get("profiles", {}).get("db_path", "data/profiles.db")
        self.profiles = ProfileStore(profile_path)
        backup_cfg = self.config.get("backup", {})
        self.backups = BackupService(
            PROJECT_ROOT / "data",
            PROJECT_ROOT / backup_cfg.get("dir", "data/backups"),
            keep_last=int(backup_cfg.get("keep_last", 10)),
        )
        self.learning = AdaptiveTrainer(PROJECT_ROOT / self.config.get("learning", {}).get("db_path", "data/learning.db"))
        self.tasks = TaskManager(self.config.get("tasks", {}).get("db_path", "data/tasks.db"))
        self.skills = SkillRegistry(self.system_monitor, self.tasks)
        self.skills.set_self_awareness_provider(self._self_awareness_data)  # v42
        self.knowledge = KnowledgeVault(PROJECT_ROOT / self.config.get("knowledge", {}).get("db_path", "data/knowledge.db"))
        self.awareness = OperationalAwareness(self._operational_snapshot)
        self.agent = PersonalAgent(self.llm, self.memory, self.config,
                                   skills=self.skills, awareness=self.awareness.snapshot,
                                   learning=self.learning, knowledge=self.knowledge)
        self.actions = ActionEngine()
        self.voice = VoiceManager(self.config)
        self.local_voice = LocalVoiceService(self.config)
        # Voz Mr. Puzzles (RVC local, v27): construcción perezosa y sin
        # cargar torch/XTTS; si está desactivada, solo reporta estado.
        self.mr_puzzles = MrPuzzlesVoice(self.config)
        self.authorized_voice_profiles = AuthorizedVoiceProfiles(self.config)
        self.projects = ProjectStore(self.config.get("projects", {}).get("db_path", "data/projects.db"))
        self.artifacts = ArtifactFactory(self.projects)
        self.project_templates = WorkspaceTemplateFactory(self.projects)
        self.studios = CreatorStudioService(self.projects, self.project_templates)
        self.face_assets = FaceAssetStore(PROJECT_ROOT / "data" / "face_assets" / "mr_puzzles")
        self.app_control = AppControl(self.config)
        self.media = MediaProcessor()
        self.file_imports = FileImportService()
        self.background_voice = BackgroundVoiceListener(self.config)
        self.background_observer = BackgroundObserver(self.config)
        self.evolution = SelfImprovementEngine(self.llm)
        jobs_db = self.config.get("jobs", {}).get("db_path", "data/jobs.db")
        allowed = PersistentJobQueue.DEFAULT_SAFE_SKILLS.intersection(
            {item["id"] for item in self.skills.list_skills()}
        )
        self.job_queue = PersistentJobQueue(PROJECT_ROOT / jobs_db, allowed_skills=allowed)
        self.job_worker = JobWorker(
            self.job_queue,
            skill_runner=lambda skill_id, arguments: self.skills.run(skill_id, arguments),
            emergency_stopped=self.actions.is_emergency_stopped,
            workers=_job_workers_from_env(),
        )
        self.job_worker.start()
        self.notifications = NotificationCenter(PROJECT_ROOT / self.config.get("notifications", {}).get("db_path", "data/notifications.db"))
        self.reminders = ReminderService(PROJECT_ROOT / self.config.get("reminders", {}).get("db_path", "data/reminders.db"), self.notifications)
        self.reminder_scheduler = ReminderScheduler(self.reminders, poll_seconds=float(self.config.get("reminders", {}).get("poll_seconds", 1.0)))
        self.reminder_scheduler.start()
        self.workflows = WorkflowEngine(
            PROJECT_ROOT / self.config.get("workflows", {}).get("db_path", "data/workflows.db"),
            skill_runner=lambda skill_id, arguments: self.skills.run(skill_id, arguments),
            allowed_skills=allowed,
        )
        self.started_at = time.time()
        self._snapshot_lock = threading.Lock()
        self._snapshot_cached_at = 0.0
        self._snapshot_cache: dict[str, Any] | None = None
        self._snapshot_fetching = False
        # Detect a broken chain during startup and leave a persistent warning in the HUD.
        for label, result in (("acciones", self.actions.verify_audit()),
                              ("trabajos", self.job_queue.verify_events())):
            if not result.get("intact", False):
                try:
                    self.notifications.create(
                        "Integridad de auditoría comprometida",
                        f"La cadena de auditoría de {label} no superó la verificación. Evita confiar en su historial y conserva una copia externa.",
                        severity="error", category="security", source_key=f"audit-integrity:{label}",
                    )
                except Exception:
                    logger.exception("No se pudo crear la alerta de integridad para %s", label)

    def _self_awareness_data(self) -> dict[str, Any]:
        """Datos que el registro no tiene: memoria y observador (v42)."""
        facts = self.memory.list_facts(250)
        by_source: dict[str, int] = {}
        for row in facts:
            source = str(row.get("source") or "usuario")
            by_source[source] = by_source.get(source, 0) + 1
        observer = self.background_observer.status()
        try:
            routing = self.llm.routing_report()
        except Exception:
            routing = None
        return {
            "routing": routing,
            "memory_facts": len(facts),
            "memory_facts_minimum": len(facts) == 250,
            "memory_by_source": by_source,
            "observer": {"state": observer.get("state"),
                         "observations": observer.get("observations")},
        }

    def _operational_snapshot(self) -> dict[str, Any]:
        now = time.monotonic()
        with self._snapshot_lock:
            if self._snapshot_cache is not None and now - self._snapshot_cached_at < 3.0:
                return dict(self._snapshot_cache)
            if self._snapshot_fetching:
                # Return the last snapshot, even if stale, rather than serializing all
                # concurrent chat requests behind several SQLite round-trips.
                return dict(self._snapshot_cache or {"llm_status": "initializing"})
            self._snapshot_fetching = True
        try:
            pending = self.tasks.list(status="pending", limit=5)
            in_progress = self.tasks.list(status="in_progress", limit=5)
            snapshot = {
                "llm_status": self.llm.last_health_status,
                "emergency_stop": self.actions.is_emergency_stopped(),
                "pending_tasks": self.tasks.count(status="pending"),
                "in_progress_tasks": self.tasks.count(status="in_progress"),
                "total_tasks": self.tasks.count(),
                "next_tasks": [item.get("title", "") for item in (in_progress + pending)[:5]],
                "available_skills": [item["id"] for item in self.skills.list_skills()],
            }
            with self._snapshot_lock:
                self._snapshot_cache = snapshot
                self._snapshot_cached_at = time.monotonic()
            return dict(snapshot)
        finally:
            with self._snapshot_lock:
                self._snapshot_fetching = False



@asynccontextmanager
async def lifespan(app: FastAPI):
    from core.runtime.process_lock import RuntimeProcessLock
    process_lock = RuntimeProcessLock(PROJECT_ROOT / "data" / ".jarvis-runtime.lock")
    process_lock.acquire()
    app.state.runtime_lock = process_lock
    try:
        app.state.runtime = Runtime()
        logger.info("JARVIS-H iniciado — v%s (%s · %s)",
                    APP_VERSION, APP_EDITION, environment_name())
        try:
            agent_method.ensure_workspace(agent_method.GLOBAL_SLUG)
        except Exception as exc:
            logger.warning("No se pudo crear el manual del agente: %s", type(exc).__name__)
        yield
    finally:
        try:
            runtime = getattr(app.state, "runtime", None)
            if runtime is not None:
                def safe_close(label: str, resource: Any) -> None:
                    try:
                        close = getattr(resource, "close", None)
                        if callable(close):
                            close()
                    except Exception as exc:
                        logger.exception("Error al cerrar %s (%s)", label, type(exc).__name__)
                try:
                    runtime.background_voice.stop()
                except Exception:
                    logger.exception("No se pudo detener la escucha de voz en segundo plano.")
                try:
                    runtime.background_observer.stop()
                except Exception:
                    logger.exception("No se pudo detener el observador en segundo plano.")
                scheduler_stopped = runtime.reminder_scheduler.stop(timeout=5.0)
                if not scheduler_stopped:
                    logger.error("El planificador no terminó; se evita cerrar su almacén de recordatorios en uso.")
                else:
                    safe_close("recordatorios", runtime.reminders)
                stopped = runtime.job_worker.stop(timeout=10.0)
                if not stopped:
                    logger.error("El worker no terminó dentro del tiempo de apagado; se evita cerrar su base de datos en uso.")
                else:
                    safe_close("cola de trabajos", runtime.job_queue)
                if scheduler_stopped:
                    safe_close("notificaciones", runtime.notifications)
                safe_close("flujos", runtime.workflows)
                safe_close("conocimiento", runtime.knowledge)
                safe_close("acciones", runtime.actions)
                safe_close("aprendizaje", runtime.learning)
                safe_close("memoria", runtime.memory)
                safe_close("perfiles", runtime.profiles)
                safe_close("proveedor lingüístico", runtime.llm)
                logger.info("JARVIS-H detenido")
        finally:
            process_lock.release()


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12000)
    session_id: str = Field(default="default", min_length=1, max_length=128)
    model: str | None = Field(default=None, max_length=120)
    task_type: Literal["conversation", "quick", "classification", "summary", "technical", "coding", "reasoning", "planning", "creative"] = "conversation"
    thinking_mode: Literal["auto", "fast", "deep"] = "auto"
    response_style: Literal["adaptive", "executive", "scholarly", "creative"] = "adaptive"
    initiative_level: Literal["balanced", "proactive", "bold"] = "proactive"
    profile_id: str = Field(default="default", min_length=1, max_length=80)


class ProjectCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    goal: str = Field(default="", max_length=4000)
    tags: list[str] = Field(default_factory=list, max_length=20)


class AgentWorkspaceEnsureRequest(BaseModel):
    slug: str = Field(default="general", max_length=80)


class AgentManualSaveRequest(BaseModel):
    content: str = Field(max_length=20000)


class AgentLearnRequest(BaseModel):
    correction: str = Field(min_length=1, max_length=4000)
    skill_name: str | None = Field(default=None, max_length=120)
    objective: str = Field(default="", max_length=1000)


class AgentSkillRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    objective: str = Field(default="", max_length=1000)
    criteria: list[str] = Field(default_factory=list, max_length=50)
    steps: list[str] = Field(default_factory=list, max_length=30)


class ProjectUpdateRequest(BaseModel):
    name: str | None = Field(default=None, max_length=100)
    goal: str | None = Field(default=None, max_length=4000)
    status: Literal["active", "paused", "completed", "archived"] | None = None
    tags: list[str] | None = Field(default=None, max_length=20)


class ProjectTaskCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    description: str = Field(default="", max_length=2000)
    priority: Literal["low", "normal", "high", "urgent"] = "normal"
    due_at: str | None = Field(default=None, max_length=40)


class ProjectTaskUpdateRequest(BaseModel):
    status: Literal["todo", "doing", "blocked", "done"] | None = None
    priority: Literal["low", "normal", "high", "urgent"] | None = None


class ProjectTemplateRequest(BaseModel):
    template_id: str = Field(pattern=r"^[a-z][a-z0-9_]{2,48}$")


class StudioPlanRequest(BaseModel):
    studio: Literal["game", "app_web", "creative"]
    goal: str = Field(min_length=1, max_length=5000)
    platform: str = Field(default="", max_length=100)
    engine: str = Field(default="", max_length=100)
    scope: Literal["prototype", "standard", "advanced", "production"] = "standard"


class FaceMapRequest(BaseModel):
    asset: str = Field(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$")


class ArtifactCreateRequest(BaseModel):
    format: Literal["txt", "md", "json", "csv", "docx", "xlsx", "pptx", "pdf"]
    title: str = Field(min_length=1, max_length=140)
    content: str = Field(default="", max_length=1_500_000)
    rows: list[list[Any]] | None = Field(default=None, max_length=10000)
    slides: list[dict[str, str]] | None = Field(default=None, max_length=80)


class OpenUrlRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2048)


class MediaInspectRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=240)


class MediaConvertRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=240)
    output_format: Literal["wav", "mp3", "ogg", "mp4", "webm"]


class BackgroundVoiceRequest(BaseModel):
    session_id: str = Field(default="background-voice", min_length=1, max_length=128)


class ObserverOptionsRequest(BaseModel):
    # v41: opciones en caliente del observador (validadas y acotadas en el servicio).
    interval_seconds: int | None = None
    retention_days: int | None = None
    max_rows: int | None = None
    system_metrics: bool | None = None


class ProfileCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class IngestRequest(BaseModel):
    path: str = Field(min_length=1, max_length=1000)
    tags: list[str] = Field(default_factory=list, max_length=20)


class WorkflowRunRequest(BaseModel):
    input: dict[str, Any] = Field(default_factory=dict)


class BackupVerifyRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class PlanRequest(BaseModel):
    objective: str = Field(min_length=1, max_length=4000)


class PlanCandidatesRequest(BaseModel):
    plan: str = Field(min_length=1, max_length=12000)


class PlanTasksCommitRequest(BaseModel):
    titles: list[str] = Field(min_length=1, max_length=20)


class ActionPrepareRequest(BaseModel):
    tool: str = Field(min_length=1, max_length=80)
    arguments: dict[str, Any] = Field(default_factory=dict)


class ActionConfirmRequest(BaseModel):
    tool: str = Field(min_length=1, max_length=80)
    arguments: dict[str, Any] = Field(default_factory=dict)
    approval_token: str = Field(min_length=20, max_length=200)


class PreferenceRequest(BaseModel):
    value: str = Field(min_length=1, max_length=2000)


class FactRequest(BaseModel):
    fact: str = Field(min_length=1, max_length=2000)
    source: str = Field(default="usuario", max_length=80)
    confidence: float = Field(default=1.0, ge=0, le=1)


class CorrectionRequest(BaseModel):
    contexto: str = Field(min_length=1, max_length=2000)
    error: str = Field(min_length=1, max_length=2000)
    correccion: str = Field(min_length=1, max_length=2000)


class LearningFeedbackRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=128)
    user_input: str = Field(min_length=1, max_length=12000)
    assistant_output: str = Field(min_length=1, max_length=12000)
    rating: int = Field(ge=1, le=5)
    corrected_output: str | None = Field(default=None, max_length=12000)
    task_type: Literal["conversation", "quick", "classification", "summary", "technical", "coding", "reasoning", "planning", "creative", "study", "translation"] = "conversation"
    notes: str = Field(default="", max_length=1000)
    skill_ids: list[str] = Field(default_factory=list, max_length=8)


class LearningExampleRequest(BaseModel):
    user_input: str = Field(min_length=1, max_length=12000)
    ideal_output: str = Field(min_length=1, max_length=12000)
    task_type: Literal["conversation", "quick", "classification", "summary", "technical", "coding", "reasoning", "planning", "creative", "study", "translation"] = "conversation"
    notes: str = Field(default="", max_length=1000)


class LearningActiveRequest(BaseModel):
    active: bool


class TaskCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    priority: str = Field(default="normal", max_length=20)


class TaskStatusRequest(BaseModel):
    status: str = Field(min_length=1, max_length=20)


class EvolutionRequest(BaseModel):
    objective: str = Field(min_length=1, max_length=4000)


class EvolutionApplyRequest(BaseModel):
    proposal_id: str = Field(min_length=8, max_length=40)
    approval_token: str = Field(min_length=20, max_length=200)


class VoiceTranscribeRequest(BaseModel):
    audio_base64: str = Field(min_length=16, max_length=20_000_000)
    language: str = Field(default="es", min_length=2, max_length=8)


class VoiceSynthesizeRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


class VoiceProfileRegisterRequest(BaseModel):
    profile_id: str = Field(min_length=2, max_length=40)
    label: str = Field(min_length=1, max_length=60)
    sample_filename: str = Field(min_length=1, max_length=180)
    consent_confirmed: StrictBool


class VoiceProfileSynthesizeRequest(BaseModel):
    profile_id: str = Field(min_length=2, max_length=40)
    text: str = Field(min_length=1, max_length=1200)
    language: str = Field(default="es", min_length=2, max_length=5)


class MrPuzzlesSynthesizeRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    emotion: str | None = Field(default=None, max_length=32)


class ImageGenerateRequest(BaseModel):
    prompt: str = Field(min_length=8, max_length=4000)
    model: Literal["gpt-image-2.5-flare", "gpt-image-2.5-sunburst"] = "gpt-image-2.5-flare"
    size: Literal["1024x1024", "1536x1024", "1024x1536"] = "1024x1024"
    quality: Literal["low", "medium", "high", "xhigh"] = "high"


class SkillRunRequest(BaseModel):
    skill_id: str = Field(min_length=1, max_length=80)
    arguments: dict[str, Any] = Field(default_factory=dict)


class JobEnqueueRequest(BaseModel):
    skill_id: str = Field(min_length=1, max_length=80)
    arguments: dict[str, Any] = Field(default_factory=dict)


class ReminderCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    message: str = Field(min_length=1, max_length=3000)
    due_at: datetime
    interval_seconds: int | None = Field(default=None, ge=60, le=31536000)


class ReminderEnableRequest(BaseModel):
    enabled: bool


class KnowledgeNoteRequest(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    body: str = Field(min_length=1, max_length=100000)
    tags: list[str] = Field(default_factory=list, max_length=20)


class WorkflowCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=1000)
    steps: list[dict[str, Any]] = Field(min_length=1, max_length=8)


class DesktopRegionRequest(BaseModel):
    label: str = Field(min_length=1, max_length=60)
    x: int = Field(ge=0, le=10000)
    y: int = Field(ge=0, le=10000)
    width: int = Field(ge=20, le=10000)
    height: int = Field(ge=20, le=10000)


def get_runtime(request: Request) -> Runtime:
    runtime = getattr(request.app.state, "runtime", None)
    if runtime is None:
        raise HTTPException(status_code=503, detail="El núcleo todavía está iniciándose.")
    return runtime


def require_csrf(
    request: Request,
    x_jarvis_token: str | None = Header(default=None),
) -> Runtime:
    runtime = get_runtime(request)
    if not x_jarvis_token or not secrets.compare_digest(x_jarvis_token, runtime.csrf_token):
        raise HTTPException(status_code=403, detail="Token de sesión inválido. Recarga la interfaz.")
    return runtime


def _llm_response_failed(response: str) -> bool:
    return response.startswith((
        "No está instalada la biblioteca del motor lingüístico",
        "No pude conectar con el motor lingüístico",
        "No se obtuvo respuesta del motor lingüístico",
    ))


def _is_error(result: dict) -> bool:
    """Treat explicit non-empty errors or known failure statuses as failures."""
    if not isinstance(result, dict):
        return False
    error_value = result.get("error")
    # Empty containers are commonly used by adapters to mean "no error".
    if error_value is not None and error_value is not False and error_value != "":
        if not (isinstance(error_value, (dict, list, tuple, set)) and len(error_value) == 0):
            return True
    return result.get("status") in {"failed", "blocked", "invalid", "denied", "stopped", "error"}


def _extract_plan_candidates(plan: str) -> list[str]:
    """Extract numbered, bulleted and Markdown-heading steps for preview only."""
    candidates: list[str] = []
    seen: set[str] = set()
    for raw_line in str(plan).splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = re.match(r"^(?:#{1,6}\s+|(?:[-*•]|\d{1,2}[.)])\s+)(.+)$", line)
        if not match:
            # Also accept a bold step heading such as **Paso 1: Preparar...**.
            bold = re.match(r"^\*\*(.+?)\*\*\s*:?[ ]*(.*)$", line)
            if not bold:
                continue
            title = (bold.group(1) + " " + bold.group(2)).strip()
        else:
            title = match.group(1).strip()
        title = re.sub(r"\s+", " ", title)
        title = re.sub(r"[`*_#]", "", title).strip(" .;:")
        title = re.sub(r"(?i)^(?:paso\s+\d+\s*[:.-]?\s*)", "", title).strip()
        if len(title) < 4 or len(title) > 200:
            continue
        if re.match(r"(?i)^(objetivo|riesgos?|dependencias?|verificación|verificacion|resultado|nota)\b", title):
            continue
        normalized = title.casefold()
        if normalized not in seen:
            seen.add(normalized)
            candidates.append(title)
        if len(candidates) >= 20:
            break
    return candidates


def _requested_desktop_action(message: str) -> tuple[str, dict[str, Any]] | None:
    """Recognize only an unquoted, unnegated command that ends after its coordinates."""
    text = str(message).strip()
    if not text or re.search(r"(?i)\b(no|nunca|jamás|jamas|evita|detente|cancel[a-záéíóúñ]*)\b", text):
        return None
    if any(char in text for char in ('"', "'", "«", "»", "“", "”", "‘", "’", "‹", "›")):
        return None
    suffix = r"\s*[.!?。！？]*\s*$"
    prefix = r"(?i)^(?:jarvis[, ]*)?(?:por favor[, ]*)?(?:please[, ]*)?"
    move = re.fullmatch(prefix + r"(?:mueve|move)\s+(?:el\s+)?cursor\s+(?:a|hasta|to)\s+(\d{1,5})\s*[,;]\s*(\d{1,5})" + suffix, text)
    if move:
        return "move_cursor", {"x": int(move.group(1)), "y": int(move.group(2)), "duration": 0.25}
    click = re.fullmatch(prefix + r"(?:haz|do)\s+(?:un\s+)?(?:clic|click)\s+(?:en|at)\s+(\d{1,5})\s*[,;]\s*(\d{1,5})" + suffix, text)
    if click:
        return "click", {"x": int(click.group(1)), "y": int(click.group(2)), "button": "left"}
    return None


def _validate_bounded_json(value: Any, *, max_depth: int = 10, max_nodes: int = 2000,
                           max_string: int = 120_000) -> None:
    """Iteratively validate an already-parsed JSON tree without recursive traversal."""
    stack = [(value, 0)]
    nodes = 0
    while stack:
        current, depth = stack.pop()
        nodes += 1
        if nodes > max_nodes:
            raise HTTPException(status_code=413, detail="Los argumentos contienen demasiados elementos.")
        if depth > max_depth:
            raise HTTPException(status_code=413, detail="Los argumentos superan la profundidad permitida.")
        if isinstance(current, dict):
            if len(current) > 200:
                raise HTTPException(status_code=413, detail="Un objeto contiene demasiadas claves.")
            for key, item in current.items():
                if not isinstance(key, str) or len(key) > 128:
                    raise HTTPException(status_code=422, detail="Las claves deben ser textos breves.")
                stack.append((item, depth + 1))
        elif isinstance(current, list):
            if len(current) > 1000:
                raise HTTPException(status_code=413, detail="Una lista supera el límite de elementos.")
            stack.extend((item, depth + 1) for item in current)
        elif isinstance(current, str) and len(current) > max_string:
            raise HTTPException(status_code=413, detail="Un texto de argumentos supera el límite permitido.")
        elif isinstance(current, float) and not math.isfinite(current):
            raise HTTPException(status_code=422, detail="Los números deben ser finitos.")


def _prepare_desktop_intent(runtime: Runtime, message: str) -> dict[str, Any] | None:
    """Shared non-LLM handler for narrowly recognized cursor actions on both chat endpoints."""
    intent = _requested_desktop_action(message)
    if not intent:
        return None
    tool_name, arguments = intent
    request_data = runtime.actions.prepare(tool_name, arguments)
    verb = "mover el cursor" if tool_name == "move_cursor" else "hacer clic"
    if request_data.get("status") == "approval_required":
        text = (f"Entendido. Puedo {verb} en ({arguments['x']}, {arguments['y']}), "
                "dentro de una zona que autorizaste. Revisa la solicitud y confirma para ejecutar.")
    else:
        text = "No puedo realizar esa acción: " + str(request_data.get("error", "permiso no disponible"))
    return {"tool": tool_name, "arguments": arguments, "request": request_data, "text": text}


async def _persist_desktop_intent(runtime: Runtime, req: "ChatRequest", desktop_result: dict[str, Any]) -> dict[str, Any]:
    """Persist the same effects for a direct desktop intent in JSON and SSE modes."""
    tool = str(desktop_result["tool"])
    action_request = desktop_result["request"]
    response_text = str(desktop_result["text"])
    await run_in_threadpool(runtime.memory.add_message, req.session_id, "user", req.message, req.profile_id)
    await run_in_threadpool(runtime.memory.add_message, req.session_id, "assistant", response_text, req.profile_id)
    await run_in_threadpool(
        runtime.memory.log_experience, req.message[:300], tool,
        str(action_request)[:1500], action_request.get("status") == "approval_required", 0,
    )
    trace = [{"tool": tool, "ok": False,
              "approval_required": action_request.get("status") == "approval_required",
              "status": action_request.get("status")}]
    return {"response": response_text, "action_request": action_request, "tool_trace": trace}


class RequestBodyLimitMiddleware:
    """ASGI request-body cap; buffers only bounded JSON bodies and rejects oversized streams."""
    def __init__(self, app, default_limit: int = 2 * 1024 * 1024):
        self.app = app
        self.default_limit = default_limit
        self.max_concurrent_bodies = 16
        self._body_slots = threading.BoundedSemaphore(self.max_concurrent_bodies)
        # Large binary uploads have a separate, much smaller concurrency budget.
        # This bounds peak body-buffer memory without reducing normal chat concurrency.
        self._large_upload_paths = {"/api/projects/import", "/api/files/upload"}
        self._large_upload_slots = threading.BoundedSemaphore(2)
        self.path_limits = {
            "/api/actions/prepare": 512 * 1024,
            "/api/actions/confirm": 512 * 1024,
            "/api/voice/transcribe": 4 * 1024 * 1024,
            "/api/knowledge/ingest": 16 * 1024,
            "/api/knowledge/upload": 10 * 1024 * 1024,
            "/api/projects/import": 15 * 1024 * 1024,
            "/api/files/upload": 30 * 1024 * 1024,
        }

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        limit = self.path_limits.get(path, self.default_limit)
        headers = dict(scope.get("headers", []))
        method = str(scope.get("method", "GET")).upper()
        # Do not consume a body slot for ordinary body-less reads.
        if method in {"GET", "HEAD", "OPTIONS"} and b"content-length" not in headers \
                and b"transfer-encoding" not in headers:
            await self.app(scope, receive, send)
            return
        raw_length = headers.get(b"content-length")
        if raw_length:
            try:
                declared = int(raw_length)
            except ValueError:
                await JSONResponse({"detail": "Content-Length no válido."}, status_code=400)(scope, receive, send)
                return
            if declared < 0 or declared > limit:
                await JSONResponse({"detail": "El cuerpo de la solicitud supera el límite permitido."}, status_code=413)(scope, receive, send)
                return
        is_large_upload = path in self._large_upload_paths
        upload_slot_acquired = False
        if is_large_upload:
            upload_slot_acquired = self._large_upload_slots.acquire(blocking=False)
            if not upload_slot_acquired:
                await JSONResponse({"detail": "Ya hay dos importaciones grandes en curso. Inténtalo de nuevo."}, status_code=429)(scope, receive, send)
                return
        if not self._body_slots.acquire(blocking=False):
            if upload_slot_acquired:
                self._large_upload_slots.release()
            await JSONResponse({"detail": "Demasiadas solicitudes con cuerpo simultáneas."}, status_code=503)(scope, receive, send)
            return
        try:
            messages = []
            total = 0
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                if message["type"] != "http.request":
                    continue
                body = message.get("body", b"")
                total += len(body)
                if total > limit:
                    await JSONResponse({"detail": "El cuerpo de la solicitud supera el límite permitido."}, status_code=413)(scope, receive, send)
                    return
                messages.append({"type": "http.request", "body": body, "more_body": message.get("more_body", False)})
                if not message.get("more_body", False):
                    break
            index = 0
            async def replay_receive():
                nonlocal index
                if index < len(messages):
                    item = messages[index]
                    index += 1
                    return item
                return await receive()
            await self.app(scope, replay_receive, send)
        finally:
            self._body_slots.release()
            if upload_slot_acquired:
                self._large_upload_slots.release()


class SecurityHeadersMiddleware:
    def __init__(self, app):
        self.app = app
        # Live-preview proxies (Arena) embed this UI in an iframe on their
        # subdomain. ONLY with the explicit opt-in JARVIS_ALLOW_PREVIEW_HOSTS=1
        # do we relax framing to SAMEORIGIN/'self'; the default stays DENY.
        self._preview_ok = os.environ.get("JARVIS_ALLOW_PREVIEW_HOSTS") == "1"

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        async def secured_send(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                if self._preview_ok:
                    frame_options = b"SAMEORIGIN"
                    frame_ancestors = b"frame-ancestors 'self'"
                else:
                    frame_options = b"DENY"
                    frame_ancestors = b"frame-ancestors 'none'"
                additions = {
                    b"x-frame-options": frame_options,
                    b"x-content-type-options": b"nosniff",
                    b"referrer-policy": b"no-referrer",
                    b"content-security-policy": (b"default-src 'self'; script-src 'self'; style-src 'self' https://fonts.googleapis.com 'unsafe-inline'; "
                        b"img-src 'self' data: blob:; media-src 'self' blob: data:; connect-src 'self'; "
                        b"font-src 'self' https://fonts.gstatic.com data:; object-src 'none'; base-uri 'self'; " + frame_ancestors),
                }
                existing = {k.lower() for k, _ in headers}
                headers.extend((k, v) for k, v in additions.items() if k not in existing)
                message["headers"] = headers
            await send(message)
        await self.app(scope, receive, secured_send)


class SessionRateLimiter:
    def __init__(self, max_per_minute: int = 40, window_seconds: int = 60, max_sessions: int = 2000):
        self.max_per_minute = max_per_minute
        self.window_seconds = window_seconds
        self.max_sessions = max_sessions
        self.calls = defaultdict(deque)
        self.lock = threading.Lock()

    def check(self, session_id: str) -> None:
        now = time.monotonic()
        key = str(session_id)[:128] or "default"
        with self.lock:
            while len(self.calls) >= self.max_sessions and key not in self.calls:
                self.calls.pop(next(iter(self.calls)))
            bucket = self.calls[key]
            while bucket and bucket[0] <= now - self.window_seconds:
                bucket.popleft()
            if len(bucket) >= self.max_per_minute:
                raise HTTPException(status_code=429, detail="Demasiadas solicitudes al agente. Inténtalo de nuevo más tarde.")
            bucket.append(now)

    def status(self, session_id: str) -> tuple[int, int, float]:
        """v63: (límite, restantes, segundos al reset) sin consumir cupo."""
        now = time.monotonic()
        key = str(session_id)[:128] or "default"
        with self.lock:
            bucket = self.calls.get(key)
            if not bucket:
                return self.max_per_minute, self.max_per_minute, 0.0
            while bucket and bucket[0] <= now - self.window_seconds:
                bucket.popleft()
            remaining = max(0, self.max_per_minute - len(bucket))
            reset = max(0.0, (bucket[0] + self.window_seconds) - now) if bucket else 0.0
            return self.max_per_minute, remaining, reset


CHAT_RATE_LIMITER = SessionRateLimiter()
# The per-IP bucket prevents trivial bypass by generating unlimited new session IDs.
CHAT_IP_RATE_LIMITER = SessionRateLimiter(max_per_minute=80, max_sessions=256)
USAGE_RATE_LIMITER = SessionRateLimiter(max_per_minute=30, max_sessions=1)
INGEST_RATE_LIMITER = SessionRateLimiter(max_per_minute=5, max_sessions=1)
IMAGE_RATE_LIMITER = SessionRateLimiter(max_per_minute=3, window_seconds=60, max_sessions=128)
# La síntesis RVC es pesada (GPU): presupuesto propio y pequeño por IP.
VOICE_SYNTH_RATE_LIMITER = SessionRateLimiter(max_per_minute=6, window_seconds=60, max_sessions=256)


try:
    APP_VERSION = (PROJECT_ROOT / "VERSION").read_text(encoding="utf-8").strip() or "unknown"
except OSError:  # empaquetados sin la raíz del proyecto (p. ej. PyInstaller)
    APP_VERSION = "unknown"
# En producción la documentación interactiva (OpenAPI) queda cerrada salvo
# que el operador la abra a propósito con JARVIS_ENABLE_DOCS=1.
_IS_PRODUCTION = environment_name() == "production"
_DOCS_ENABLED = not _IS_PRODUCTION or os.environ.get("JARVIS_ENABLE_DOCS") == "1"
app = FastAPI(
    title="JARVIS-H",
    description="Agente IA local de un solo usuario (edición producción): "
                "conversación, 272 herramientas locales y memoria propia.",
    version=APP_VERSION,
    openapi_tags=[
        {"name": "API pública v1",
         "description": "API propia versionada con claves dedicadas X-API-Key "
                              "(JARVIS_API_KEYS): chat, capacidades, salud y trabajos "
                              "pesados asíncronos con pool de workers."},
        {"name": "Sesión web",
         "description": "API interna de la interfaz (token X-Jarvis-Api-Token + CSRF)."},
    ],
    lifespan=lifespan,
    docs_url="/docs" if _DOCS_ENABLED else None,
    redoc_url="/redoc" if _DOCS_ENABLED else None,
    openapi_url="/openapi.json" if _DOCS_ENABLED else None,
)
# Por defecto solo loopback. JARVIS_ALLOWED_HOSTS (separado por comas) permite
# añadir hosts explícitos, p. ej. el dominio de una vista previa desplegada.
def _build_trusted_hosts(environ: Any = None) -> list[str]:
    """Allowed Host headers: loopback by default, explicit extras by env.

    JARVIS_ALLOWED_HOSTS adds comma-separated hosts. JARVIS_ALLOW_PREVIEW_HOSTS=1
    additionally allows the sandbox preview subdomains (*.e2b.app) used by the
    Arena live-preview proxy — opt-in only, never the default.
    """
    env = os.environ if environ is None else environ
    hosts = ["127.0.0.1", "localhost"]
    for _extra_host in str(env.get("JARVIS_ALLOWED_HOSTS", "")).split(","):
        _extra_host = _extra_host.strip()
        if _extra_host and _extra_host not in hosts:
            hosts.append(_extra_host)
    if str(env.get("JARVIS_ALLOW_PREVIEW_HOSTS", "")).strip() == "1" and "*.e2b.app" not in hosts:
        hosts.append("*.e2b.app")
    return hosts


_trusted_hosts = _build_trusted_hosts()
app.add_middleware(TrustedHostMiddleware, allowed_hosts=_trusted_hosts)
app.add_middleware(RequestBodyLimitMiddleware, default_limit=2 * 1024 * 1024)
app.add_middleware(SecurityHeadersMiddleware)
# v25 producción: token de API solo si JARVIS_API_TOKEN está configurado
# (sin token = comportamiento local histórico intacto) y correlación de
# peticiones con log de acceso sin cuerpos (RequestId queda el más externo).
app.add_middleware(ApiTokenMiddleware, token=configured_api_token())
app.add_middleware(RequestIdMiddleware)
app.include_router(api_v1_router)  # v62: claves X-API-Key (ver backend/api_v1.py)


@app.get("/api/system/capabilities")
async def system_capabilities(runtime: Runtime = Depends(get_runtime)):
    import importlib.util
    return {
        "version": APP_VERSION,
        "edition": APP_EDITION,
        "environment": environment_name(),
        "api_token_configured": bool(configured_api_token()),
        "projects": True,
        "office_formats": {name: importlib.util.find_spec(module) is not None for name, module in {
            "docx": "docx", "xlsx": "openpyxl", "pptx": "pptx", "pdf": "reportlab"}.items()},
        "media": runtime.media.status(),
        "pc_control_enabled": runtime.app_control.enabled,
        "background_voice": runtime.background_voice.status(),
        "background_observer": runtime.background_observer.status(),
        "web_search_configured": bool(os.environ.get("BRAVE_SEARCH_API_KEY", "").strip()),
        "image_generation_configured": bool(os.environ.get("OPENAI_API_KEY", "").strip()),
        "voice_local": runtime.local_voice.status(),
        "voice_profiles": runtime.authorized_voice_profiles.status(),
        "mr_puzzles_voice": _mr_puzzles_voice(runtime).status(),
        "background_backend": True,
    }


@app.get("/api/agents/specialists")
async def list_specialists():
    return {"specialists": [{"id": key, **value} for key, value in SPECIALISTS.items()]}


@app.post("/api/agents/route")
async def preview_specialist_route(req: PlanRequest, runtime: Runtime = Depends(require_csrf)):
    return {"routing": route_specialists(req.objective)}


@app.get("/api/agent-workspaces")
async def list_agent_workspaces(runtime: Runtime = Depends(get_runtime)):
    try: return agent_method.list_workspaces()
    except OSError as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/agent-workspaces/ensure", status_code=201)
async def ensure_agent_workspace(req: AgentWorkspaceEnsureRequest, runtime: Runtime = Depends(require_csrf)):
    try: return {"workspace": agent_method.ensure_workspace(req.slug or "general")}
    except (ValueError, OSError) as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/agent-workspaces/{slug}")
async def get_agent_workspace(slug: str, runtime: Runtime = Depends(get_runtime)):
    return {"workspace": agent_method.workspace_summary(slug)}


@app.get("/api/agent-workspaces/{slug}/manual")
async def get_agent_manual(slug: str, runtime: Runtime = Depends(get_runtime)):
    manual = agent_method.read_manual(slug)
    return {"slug": agent_method.slugify(slug), "exists": manual is not None,
            "manual": manual or "", "chars": len(manual or "")}


@app.put("/api/agent-workspaces/{slug}/manual")
async def save_agent_manual(slug: str, req: AgentManualSaveRequest, runtime: Runtime = Depends(require_csrf)):
    try: return {"manual": agent_method.save_manual(slug, req.content)}
    except (ValueError, OSError) as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/agent-workspaces/{slug}/learn")
async def learn_agent_correction(slug: str, req: AgentLearnRequest, runtime: Runtime = Depends(require_csrf)):
    try:
        return {"learning": agent_method.learn_correction(
            slug, req.correction, skill_name=req.skill_name, objective=req.objective)}
    except (ValueError, OSError) as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/agent-workspaces/{slug}/skills", status_code=201)
async def create_agent_skill(slug: str, req: AgentSkillRequest, runtime: Runtime = Depends(require_csrf)):
    try:
        return {"skill": agent_method.consolidate_skill(
            slug, req.name, objective=req.objective, criteria=req.criteria, steps=req.steps)}
    except (ValueError, OSError) as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/studios")
async def list_creator_studios(runtime: Runtime = Depends(get_runtime)):
    return {"studios": runtime.studios.catalog()}


@app.post("/api/studios/plan")
async def create_studio_plan(req: StudioPlanRequest, runtime: Runtime = Depends(require_csrf)):
    try:
        plan = await run_in_threadpool(runtime.studios.build_brief, req.studio, req.goal,
                                       req.platform, req.engine, req.scope)
        return {"plan": plan}
    except StudioError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/projects")
async def list_projects(status: str | None = Query(default=None), runtime: Runtime = Depends(get_runtime)):
    try: return {"projects": runtime.projects.list(status=status)}
    except ValueError as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/projects", status_code=201)
async def create_project(req: ProjectCreateRequest, runtime: Runtime = Depends(require_csrf)):
    try: return {"project": runtime.projects.create(req.name, req.goal, req.tags)}
    except (ValueError, OSError) as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/projects/{project_id}")
async def get_project(project_id: str, runtime: Runtime = Depends(get_runtime)):
    try: return {"project": runtime.projects.get(project_id)}
    except KeyError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.patch("/api/projects/{project_id}")
async def update_project(project_id: str, req: ProjectUpdateRequest, runtime: Runtime = Depends(require_csrf)):
    try: return {"project": runtime.projects.update(project_id, name=req.name, goal=req.goal, status=req.status, tags=req.tags)}
    except KeyError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ValueError, PermissionError) as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/projects/{project_id}/tasks", status_code=201)
async def create_project_task(project_id: str, req: ProjectTaskCreateRequest, runtime: Runtime = Depends(require_csrf)):
    try: return {"task": runtime.projects.add_task(project_id, req.title, req.description, req.priority, req.due_at)}
    except KeyError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.patch("/api/projects/{project_id}/tasks/{task_id}")
async def update_project_task(project_id: str, task_id: str, req: ProjectTaskUpdateRequest,
                              runtime: Runtime = Depends(require_csrf)):
    try: return {"task": runtime.projects.update_task(project_id, task_id, status=req.status, priority=req.priority)}
    except KeyError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/project-templates")
async def list_project_templates(runtime: Runtime = Depends(get_runtime)):
    return {"templates": runtime.project_templates.catalog()}


@app.post("/api/projects/{project_id}/templates", status_code=201)
async def apply_project_template(project_id: str, req: ProjectTemplateRequest,
                                 runtime: Runtime = Depends(require_csrf)):
    try:
        result = await run_in_threadpool(runtime.project_templates.apply, project_id, req.template_id)
        return {"template": result}
    except KeyError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc
    except TemplateError as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc


@app.get("/api/projects/{project_id}/game-audit")
async def audit_project_game(project_id: str, runtime: Runtime = Depends(get_runtime)):
    """Read-only bounded static audit of game source inside the selected project."""
    try:
        project_dir = runtime.projects.project_dir(project_id)
        report = await run_in_threadpool(GameCodeAuditor.audit_project, project_dir)
        return {"project_id": project_id, "audit": report}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Identificador o ruta de proyecto inválidos.") from exc
    except GameAuditError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/projects/{project_id}/studio-audit")
async def audit_studio_project(project_id: str, studio: Literal["game", "app_web", "creative"] = Query(default="game"),
                               runtime: Runtime = Depends(get_runtime)):
    try:
        report = await run_in_threadpool(runtime.studios.audit_project, project_id, studio)
        return report
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except (StudioError, GameAuditError) as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/projects/{project_id}/artifacts", status_code=201)
async def create_project_artifact(project_id: str, req: ArtifactCreateRequest, runtime: Runtime = Depends(require_csrf)):
    try:
        artifact = await run_in_threadpool(runtime.artifacts.create, project_id, req.format, req.title,
                                           req.content, req.rows, req.slides)
        return {"artifact": artifact}
    except KeyError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ArtifactError, ValueError) as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc


@app.get("/api/projects/{project_id}/artifacts/{filename}/download")
async def download_project_artifact(project_id: str, filename: str, runtime: Runtime = Depends(get_runtime)):
    try: directory = runtime.projects.project_dir(project_id) / "artifacts"
    except ValueError as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc
    if Path(filename).name != filename or not re.fullmatch(r"[\w áéíóúÁÉÍÓÚñÑ.-]{1,180}", filename):
        raise HTTPException(status_code=400, detail="Nombre de archivo inválido.")
    target = directory / filename
    if target.is_symlink() or not target.is_file() or directory.resolve() not in target.resolve().parents:
        raise HTTPException(status_code=404, detail="Artefacto no encontrado.")
    return FileResponse(target, filename=filename)


@app.post("/api/projects/import", status_code=201)
async def import_project_archive(request: Request, name: str = Query(min_length=1, max_length=100),
                                 goal: str = Query(default="", max_length=4000),
                                 runtime: Runtime = Depends(require_csrf)):
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type not in {"application/zip", "application/octet-stream"}:
        raise HTTPException(status_code=415, detail="Envía un archivo ZIP como application/zip.")
    raw = await request.body()
    try:
        project = await run_in_threadpool(runtime.projects.import_zip_bytes, name, goal, raw)
        return {"project": project, "imported_as_data": True, "executed_files": False}
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/projects/{project_id}/export")
async def export_project(project_id: str, runtime: Runtime = Depends(get_runtime)):
    try: target = await run_in_threadpool(runtime.projects.export_zip, project_id)
    except KeyError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ValueError, PermissionError) as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc
    return FileResponse(target, filename=target.name, media_type="application/zip")


@app.get("/api/system/apps")
async def list_pc_apps(runtime: Runtime = Depends(get_runtime)):
    return {"enabled": runtime.app_control.enabled, "applications": runtime.app_control.list_apps(),
            "allowed_web_hosts": sorted(runtime.app_control.allowed_hosts)}


@app.post("/api/system/apps/{app_id}/launch")
async def launch_pc_app(app_id: str, runtime: Runtime = Depends(require_csrf)):
    try: return await run_in_threadpool(runtime.app_control.launch, app_id)
    except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
    except AppControlError as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OSError as exc: raise HTTPException(status_code=500, detail="No se pudo iniciar la aplicación autorizada.") from exc


@app.post("/api/system/open-url")
async def open_pc_url(req: OpenUrlRequest, runtime: Runtime = Depends(require_csrf)):
    try: return await run_in_threadpool(runtime.app_control.open_url, req.url)
    except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
    except AppControlError as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/files/uploads")
async def list_imported_files(runtime: Runtime = Depends(get_runtime)):
    try: return {"files": runtime.file_imports.list_uploads()}
    except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc


@app.post("/api/files/upload", status_code=201)
async def upload_workspace_file(request: Request, filename: str = Query(min_length=1, max_length=180),
                                runtime: Runtime = Depends(require_csrf)):
    raw = await request.body()
    try: return await run_in_threadpool(runtime.file_imports.upload, filename, raw)
    except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FileImportError as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/files/uploads/{filename}/download")
async def download_workspace_file(filename: str, runtime: Runtime = Depends(get_runtime)):
    try: target = runtime.file_imports.path_for_download(filename)
    except FileImportError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
    return FileResponse(target, filename=filename, content_disposition_type="attachment")


@app.post("/api/packages/apk/inspect")
async def inspect_apk_package(filename: str = Query(min_length=1, max_length=180),
                              runtime: Runtime = Depends(require_csrf)):
    try: return {"inspection": await run_in_threadpool(runtime.file_imports.inspect_apk, filename)}
    except FileImportError as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/media/status")
async def media_status(runtime: Runtime = Depends(get_runtime)):
    return runtime.media.status()


@app.post("/api/media/inspect")
async def inspect_media(req: MediaInspectRequest, runtime: Runtime = Depends(require_csrf)):
    try: return {"media": await run_in_threadpool(runtime.media.inspect, req.filename)}
    except RuntimeError as exc: raise HTTPException(status_code=503, detail=str(exc)) from exc
    except MediaError as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/media/convert", status_code=201)
async def convert_media(req: MediaConvertRequest, runtime: Runtime = Depends(require_csrf)):
    try: return {"media": await run_in_threadpool(runtime.media.convert, req.filename, req.output_format)}
    except RuntimeError as exc: raise HTTPException(status_code=503, detail=str(exc)) from exc
    except MediaError as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/media/extract-audio", status_code=201)
async def extract_audio_from_media(req: MediaInspectRequest, runtime: Runtime = Depends(require_csrf)):
    try: return {"media": await run_in_threadpool(runtime.media.extract_audio, req.filename)}
    except RuntimeError as exc: raise HTTPException(status_code=503, detail=str(exc)) from exc
    except MediaError as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/media/exports/{filename}")
async def download_media_export(filename: str):
    from core.settings import PROJECT_ROOT
    root = PROJECT_ROOT / "workspace" / "exports" / "media"
    if Path(filename).name != filename or len(filename) > 180:
        raise HTTPException(status_code=400, detail="Nombre de archivo inválido.")
    try:
        if root.is_symlink() or (root / filename).is_symlink():
            raise HTTPException(status_code=404, detail="Exportación no encontrada.")
        safe_root = root.resolve(strict=True)
        target = (safe_root / filename).resolve(strict=True)
        target.relative_to(safe_root)
        if not target.is_file():
            raise HTTPException(status_code=404, detail="Exportación no encontrada.")
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=404, detail="Exportación no encontrada.") from exc
    return FileResponse(target, filename=filename)


@app.get("/api/voice/background/status")
async def background_voice_status(runtime: Runtime = Depends(get_runtime)):
    return runtime.background_voice.status()


@app.post("/api/voice/background/start")
async def start_background_voice(req: BackgroundVoiceRequest, runtime: Runtime = Depends(require_csrf)):
    def process_utterance(text: str) -> str:
        reply = runtime.agent.respond(text, session_id=req.session_id, task_type="conversation",
                                      thinking_mode="auto", response_style="adaptive", initiative_level="proactive")
        try:
            runtime.notifications.create("JARVIS respondió por voz", reply.response[:260], severity="info",
                                         category="voice", source_key=None)
        except Exception:
            logger.debug("No se pudo crear notificación de voz.", exc_info=True)
        return reply.response
    try: return runtime.background_voice.start(process_utterance)
    except RuntimeError as exc: raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/voice/background/stop")
async def stop_background_voice(runtime: Runtime = Depends(require_csrf)):
    return runtime.background_voice.stop()


# Observador en segundo plano (v40): opt-in doble (config + botón con CSRF).
# Anota solo la app activa en local; sin capturas, teclas ni audio.
@app.get("/api/observer/status")
async def observer_status(runtime: Runtime = Depends(get_runtime)):
    return runtime.background_observer.status()


@app.post("/api/observer/start")
async def start_observer(runtime: Runtime = Depends(require_csrf)):
    try: return runtime.background_observer.start()
    except RuntimeError as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/observer/stop")
async def stop_observer(runtime: Runtime = Depends(require_csrf)):
    result = runtime.background_observer.stop()
    total = int(result.get("observations") or 0)
    if total:
        try:
            runtime.notifications.create(
                "Observador detenido",
                f"JARVIS recopiló {total} muestras de patrones de uso en este equipo. "
                "Revisa los patrones en SISTEMA antes de guardarlos como recuerdo.",
                severity="info", category="observer", source_key=None)
        except Exception:
            logger.debug("No se pudo crear la notificación del observador.", exc_info=True)
    return result


@app.post("/api/observer/options")
async def update_observer_options(req: ObserverOptionsRequest, runtime: Runtime = Depends(require_csrf)):
    try:
        return runtime.background_observer.update_options(
            interval_seconds=req.interval_seconds, retention_days=req.retention_days,
            max_rows=req.max_rows, system_metrics=req.system_metrics)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/observer/insights")
async def observer_insights(runtime: Runtime = Depends(get_runtime)):
    return runtime.background_observer.insights()


@app.post("/api/observer/purge")
async def purge_observer(runtime: Runtime = Depends(require_csrf)):
    return runtime.background_observer.purge()


@app.get("/api/jobs")
async def list_jobs(status: str | None = Query(default=None), limit: int = Query(default=50, ge=1, le=100),
                    runtime: Runtime = Depends(get_runtime)):
    try:
        return {"jobs": runtime.job_queue.list(status=status, limit=limit),
                "worker_alive": runtime.job_worker.alive}
    except JobError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/jobs/audit")
async def verify_job_audit(runtime: Runtime = Depends(get_runtime)):
    return runtime.job_queue.verify_events()


@app.post("/api/jobs", status_code=202)
async def enqueue_job(req: JobEnqueueRequest, runtime: Runtime = Depends(require_csrf)):
    try:
        job = runtime.job_queue.enqueue(req.skill_id, req.arguments)
        runtime.job_worker.notify()
        return {"job": job, "worker_alive": runtime.job_worker.alive}
    except JobError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except SkillError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/jobs/{job_id}")
async def get_job(job_id: str, runtime: Runtime = Depends(get_runtime)):
    try:
        return {"job": runtime.job_queue.get(job_id),
                "events": runtime.job_queue.events(job_id)}
    except JobError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/jobs/{job_id}/cancel")
async def cancel_job(job_id: str, runtime: Runtime = Depends(require_csrf)):
    try:
        return {"job": runtime.job_queue.cancel(job_id)}
    except JobError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/notifications")
async def list_notifications(unread_only: bool = False, limit: int = Query(default=50, ge=1, le=200),
                             runtime: Runtime = Depends(get_runtime)):
    return {"notifications": runtime.notifications.list(unread_only=unread_only, limit=limit),
            "unread": runtime.notifications.unread_count()}


@app.post("/api/notifications/{notification_id}/read")
async def read_notification(notification_id: int, runtime: Runtime = Depends(require_csrf)):
    try:
        return {"notification": runtime.notifications.mark_read(notification_id),
                "unread": runtime.notifications.unread_count()}
    except NotificationError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/notifications/read-all")
async def read_all_notifications(runtime: Runtime = Depends(require_csrf)):
    return {"marked_read": runtime.notifications.mark_all_read(), "unread": runtime.notifications.unread_count()}


@app.delete("/api/notifications/read")
async def delete_read_notifications(runtime: Runtime = Depends(require_csrf)):
    return {"deleted": runtime.notifications.delete_read()}


@app.get("/api/reminders")
async def list_reminders(include_disabled: bool = True, runtime: Runtime = Depends(get_runtime)):
    return {"reminders": runtime.reminders.list(include_disabled=include_disabled),
            "scheduler_alive": runtime.reminder_scheduler.alive}


@app.post("/api/reminders", status_code=201)
async def create_reminder(req: ReminderCreateRequest, runtime: Runtime = Depends(require_csrf)):
    if req.due_at.tzinfo is None or req.due_at.utcoffset() is None:
        raise HTTPException(status_code=422, detail="due_at debe incluir zona horaria, por ejemplo -05:00.")
    try:
        reminder = runtime.reminders.create(req.title, req.message, req.due_at.timestamp(), req.interval_seconds)
        return {"reminder": reminder}
    except ReminderError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.patch("/api/reminders/{reminder_id}")
async def set_reminder_enabled(reminder_id: str, req: ReminderEnableRequest,
                               runtime: Runtime = Depends(require_csrf)):
    try:
        return {"reminder": runtime.reminders.set_enabled(reminder_id, req.enabled)}
    except ReminderError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.delete("/api/reminders/{reminder_id}")
async def delete_reminder(reminder_id: str, runtime: Runtime = Depends(require_csrf)):
    if not runtime.reminders.delete(reminder_id):
        raise HTTPException(status_code=404, detail="Recordatorio no encontrado.")
    return {"deleted": True}


@app.get("/api/knowledge")
async def list_knowledge(limit: int = Query(default=100, ge=1, le=200), runtime: Runtime = Depends(get_runtime)):
    return {"notes": runtime.knowledge.list(limit=limit), "fts5": runtime.knowledge.fts_available}


@app.get("/api/knowledge/search")
async def search_knowledge(q: str = Query(min_length=1, max_length=1000),
                           limit: int = Query(default=20, ge=1, le=100),
                           runtime: Runtime = Depends(get_runtime)):
    try:
        return {"results": runtime.knowledge.search(q, limit=limit), "fts5": runtime.knowledge.fts_available}
    except KnowledgeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class ResearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=300)
    count: int = Field(default=5, ge=1, le=8)


@app.post("/api/research")
async def research_query(req: ResearchRequest, runtime: Runtime = Depends(require_csrf)):
    """Laboratorio de investigación: web configurada + conocimiento/memoria locales.

    La búsqueda web reutiliza el ejecutor de la habilidad `web_search`
    (Brave, requiere BRAVE_SEARCH_API_KEY). Sin clave no se inventan
    resultados: `web.available` queda en false con el motivo, y siempre
    se acompaña de lo que haya en la base de conocimiento y la memoria.
    """
    web: dict[str, Any] = {"available": False, "provider": "Brave Search",
                           "results": [], "note": "", "error": ""}
    try:
        found = await run_in_threadpool(runtime.skills._web_search,
                                        {"query": req.query, "count": req.count})
        web = {"available": True, "provider": found.get("provider", "Brave Search"),
               "results": found.get("results", []), "note": found.get("note", ""), "error": ""}
    except SkillError as exc:
        web["error"] = str(exc)
    except Exception:
        web["error"] = "La búsqueda web no está disponible ahora mismo."
    try:
        knowledge = runtime.knowledge.search(req.query, limit=10)
    except KnowledgeError:
        knowledge = []
    try:
        memory = await run_in_threadpool(runtime.memory.search_relevant_memories, req.query, 8)
    except Exception:
        memory = []
    return {"query": req.query, "web": web, "knowledge": knowledge, "memory": memory}


@app.post("/api/knowledge", status_code=201)
async def create_knowledge(req: KnowledgeNoteRequest, runtime: Runtime = Depends(require_csrf)):
    try:
        return {"note": runtime.knowledge.create(req.title, req.body, req.tags)}
    except KnowledgeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/knowledge/{note_id}")
async def get_knowledge(note_id: int, runtime: Runtime = Depends(get_runtime)):
    try:
        return {"note": runtime.knowledge.get(note_id)}
    except KnowledgeError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.put("/api/knowledge/{note_id}")
async def update_knowledge(note_id: int, req: KnowledgeNoteRequest, runtime: Runtime = Depends(require_csrf)):
    try:
        return {"note": runtime.knowledge.update(note_id, req.title, req.body, req.tags)}
    except KnowledgeError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.delete("/api/knowledge/{note_id}")
async def delete_knowledge(note_id: int, runtime: Runtime = Depends(require_csrf)):
    if not runtime.knowledge.delete(note_id):
        raise HTTPException(status_code=404, detail="Nota no encontrada.")
    return {"deleted": True}


@app.get("/api/workflows")
async def list_workflows(runtime: Runtime = Depends(get_runtime)):
    return {"workflows": runtime.workflows.list(), "allowed_skills": sorted(runtime.job_queue.allowed_skills)}


@app.post("/api/workflows", status_code=201)
async def create_workflow(req: WorkflowCreateRequest, runtime: Runtime = Depends(require_csrf)):
    try:
        return {"workflow": runtime.workflows.create(req.name, req.description, req.steps)}
    except WorkflowError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/workflows/{workflow_id}")
async def delete_workflow(workflow_id: str, runtime: Runtime = Depends(require_csrf)):
    if not runtime.workflows.delete(workflow_id):
        raise HTTPException(status_code=404, detail="Flujo no encontrado.")
    return {"deleted": True}


@app.post("/api/workflows/{workflow_id}/run")
async def run_workflow(workflow_id: str, req: WorkflowRunRequest | None = None,
                       runtime: Runtime = Depends(require_csrf)):
    try:
        payload = req.input if req else {}
        result = await run_in_threadpool(runtime.workflows.run, workflow_id, payload)
        return {"run": result}
    except WorkflowError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/workflows/runs")
async def list_workflow_runs(limit: int = Query(default=30, ge=1, le=100), runtime: Runtime = Depends(get_runtime)):
    return {"runs": runtime.workflows.recent_runs(limit=limit)}


@app.post("/api/agent/stream")
async def stream_agent(req: ChatRequest, request: Request, runtime: Runtime = Depends(require_csrf)):
    CHAT_RATE_LIMITER.check(req.session_id)
    CHAT_IP_RATE_LIMITER.check(request.client.host if request.client else "unknown")
    if not runtime.profiles.exists(req.profile_id):
        raise HTTPException(status_code=404, detail="Perfil no encontrado.")
    runtime.profiles.touch(req.profile_id)
    saved_fact = None
    try:
        saved_fact = await run_in_threadpool(runtime.memory.remember_explicit_message, req.message)
    except ValueError:
        saved_fact = None
    if not saved_fact:  # v65: aprendizaje declarativo si no hubo orden explícita
        try:
            _learned = await run_in_threadpool(runtime.memory.learn_from_message, req.message)
            if _learned:
                saved_fact = "; ".join(_learned)
        except (ValueError, AttributeError):
            pass
    desktop_result = await run_in_threadpool(_prepare_desktop_intent, runtime, req.message)
    if desktop_result:
        persisted = await _persist_desktop_intent(runtime, req, desktop_result)
        action_request = persisted["action_request"]
        text = persisted["response"]
        cognitive_data = runtime.agent.cognition.analyze(
            req.message, req.task_type, req.thinking_mode
        ).to_dict()
        cognitive_data.update({"response_style": req.response_style, "initiative_level": req.initiative_level})
        def action_events():
            yield sse_event("start", {"session_id": req.session_id, "profile_id": req.profile_id})
            yield sse_event("cognition", cognitive_data)
            yield sse_event("phase", {"stage": "analysis", "label": "INTENCIÓN DE ESCRITORIO ANALIZADA"})
            if action_request.get("status") == "approval_required":
                yield sse_event("approval", {"request": action_request})
            yield sse_event("phase", {"stage": "response", "label": "SOLICITUD PREPARADA · ESPERA AUTORIZACIÓN"})
            yield sse_event("chunk", {"text": text})
            yield sse_event("end", {"text": text, "duration_ms": 0,
                                     "tool_trace": persisted["tool_trace"],
                                     "action_request": action_request,
                                     "cognitive_profile": cognitive_data,
                                     "review_performed": False, "review_changed": False,
                                     "review_status": "not_required"})
        return StreamingResponse(action_events(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})
    # Preserve compatibility with external 6.3/6.4 agent adapters while the
    # built-in agent receives the richer interaction contract.
    stream_method = runtime.agent.respond_stream
    try:
        stream_parameters = inspect.signature(stream_method).parameters
    except (TypeError, ValueError):
        stream_parameters = {}
    stream_kwargs = {"thinking_mode": req.thinking_mode}
    if "response_style" in stream_parameters:
        stream_kwargs["response_style"] = req.response_style
    if "initiative_level" in stream_parameters:
        stream_kwargs["initiative_level"] = req.initiative_level
    generator = stream_method(
        req.message, req.session_id, req.task_type, req.model, req.profile_id, saved_fact,
        **stream_kwargs,
    )
    def _next_event(iterator):
        try:
            return True, next(iterator)
        except StopIteration:
            return False, None
    async def events():
        try:
            while True:
                if await request.is_disconnected():
                    break
                has_item, item = await run_in_threadpool(_next_event, generator)
                if not has_item:
                    break
                event = str(item.get("event", "message"))
                data = item.get("data", {})
                yield sse_event(event, data if isinstance(data, dict) else {"value": data})
        except Exception as exc:
            logger.exception("Fallo en el flujo agéntico")
            yield sse_event("error", {"message": f"Error interno ({type(exc).__name__})."})
        finally:
            close = getattr(generator, "close", None)
            if callable(close):
                close()
    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache, no-transform",
                                      "X-Accel-Buffering": "no", "Connection": "keep-alive"})


@app.get("/api/profiles")
async def list_profiles(runtime: Runtime = Depends(get_runtime)):
    return {"profiles": runtime.profiles.list()}


@app.post("/api/profiles", status_code=201)
async def create_profile(req: ProfileCreateRequest, runtime: Runtime = Depends(require_csrf)):
    try:
        return {"profile": await run_in_threadpool(runtime.profiles.create, req.name)}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.delete("/api/profiles/{profile_id}")
async def delete_profile(profile_id: str, runtime: Runtime = Depends(require_csrf)):
    if profile_id == "default":
        raise HTTPException(status_code=400, detail="No se puede eliminar el perfil predeterminado.")
    if not runtime.profiles.exists(profile_id):
        raise HTTPException(status_code=404, detail="Perfil no encontrado.")
    try:
        messages_deleted = await run_in_threadpool(runtime.memory.delete_profile_messages, profile_id)
        deleted = await run_in_threadpool(runtime.profiles.delete, profile_id)
        return {"deleted": deleted, "messages_deleted": messages_deleted}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _authorized_ingest_path(raw_path: str) -> Path:
    candidate = Path(raw_path).expanduser()
    uploads_root = PROJECT_ROOT / "workspace" / "uploads"
    workspace_root = PROJECT_ROOT / "workspace"
    if workspace_root.is_symlink() or uploads_root.is_symlink():
        raise HTTPException(status_code=403, detail="La carpeta de ingesta no puede ser un enlace simbólico.")
    if not candidate.is_absolute():
        candidate = PROJECT_ROOT / candidate
    candidate = Path(os.path.abspath(candidate))
    root_abs = Path(os.path.abspath(uploads_root))
    try:
        candidate.relative_to(root_abs)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail="La ingesta solo admite archivos dentro de workspace/uploads/.") from exc
    relative = candidate.relative_to(root_abs)
    uploads_root.mkdir(parents=True, exist_ok=True)
    current = root_abs
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise HTTPException(status_code=403, detail="No se admiten enlaces simbólicos en la ruta de ingesta.")
    try:
        resolved_root = root_abs.resolve(strict=True)
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(resolved_root)
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=403, detail="No se pudo validar la ruta autorizada.") from exc
    if not resolved.is_file():
        raise HTTPException(status_code=404, detail="No se encontró un archivo normal.")
    if resolved.stat().st_size <= 0 or resolved.stat().st_size > 20 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="El documento debe ocupar como máximo 20 MB.")
    return resolved


def _stage_ingest_file(source: Path, target: Path) -> str:
    """Copy a validated regular file into a private temporary snapshot and hash exact bytes."""
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(str(source), flags)
    except OSError as exc:
        raise IngestError("No se pudo abrir el documento sin seguir enlaces simbólicos.") from exc
    digest = hashlib.sha256()
    try:
        file_stat = os.fstat(descriptor)
        if not stat.S_ISREG(file_stat.st_mode) or file_stat.st_size <= 0 or file_stat.st_size > 20 * 1024 * 1024:
            raise IngestError("El archivo temporal no es normal o supera el tamaño permitido.")
        with os.fdopen(descriptor, "rb", closefd=False) as reader, target.open("xb") as writer:
            for block in iter(lambda: reader.read(1024 * 1024), b""):
                digest.update(block)
                writer.write(block)
            writer.flush()
            os.fsync(writer.fileno())
    finally:
        os.close(descriptor)
    return digest.hexdigest()


@app.post("/api/knowledge/ingest", status_code=201)
async def ingest_knowledge(req: IngestRequest, runtime: Runtime = Depends(require_csrf)):
    INGEST_RATE_LIMITER.check("local-ingestion")
    path = _authorized_ingest_path(req.path)
    try:
        with tempfile.TemporaryDirectory(prefix="jarvis-ingest-") as staging_dir:
            staged_path = Path(staging_dir) / path.name
            file_hash = await run_in_threadpool(_stage_ingest_file, path, staged_path)
            existing = await run_in_threadpool(runtime.knowledge.document_status, file_hash)
            if existing:
                return {"created": 0, "already_ingested": True, "chunks": int(existing["chunk_count"]),
                        "source": path.name, "sha256": file_hash}
            chunks = await run_in_threadpool(ingest_extract_isolated, staged_path, 30.0)
            tags = list(dict.fromkeys([*req.tags, "ingestado", path.suffix.lower().lstrip(".")]))[:20]
            result = await run_in_threadpool(runtime.knowledge.ingest_document, file_hash, str(path), chunks, tags)
    except (IngestError, KnowledgeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Fallo inesperado en ingesta")
        raise HTTPException(status_code=500, detail=f"La ingesta falló ({type(exc).__name__}).") from exc
    return {"created": result["chunks"], "already_ingested": result["already_ingested"],
            "source": path.name, "format": path.suffix.lower(), "sha256": file_hash}


@app.post("/api/knowledge/upload", status_code=201)
async def upload_knowledge_file(request: Request, filename: str = Query(min_length=1, max_length=240),
                                runtime: Runtime = Depends(require_csrf)):
    """Upload an explicit user-selected document and ingest it into the local knowledge vault."""
    INGEST_RATE_LIMITER.check("local-file-upload")
    allowed_suffixes = {".txt", ".md", ".markdown", ".csv", ".pdf", ".docx"}
    clean_name = Path(filename.replace("\\", "/")).name.strip()
    suffix = Path(clean_name).suffix.lower()
    if not clean_name or suffix not in allowed_suffixes:
        raise HTTPException(status_code=415, detail="Formato no admitido. Usa TXT, Markdown, CSV, PDF o DOCX.")
    raw = await request.body()
    if not raw or len(raw) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="El archivo debe ocupar entre 1 byte y 10 MB.")
    uploads_root = PROJECT_ROOT / "workspace" / "uploads"
    if uploads_root.is_symlink():
        raise HTTPException(status_code=403, detail="La carpeta de carga no puede ser un enlace simbólico.")
    uploads_root.mkdir(parents=True, exist_ok=True)
    staged_name = f"browser_{secrets.token_hex(12)}{suffix}"
    source = uploads_root / staged_name
    try:
        with source.open("xb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        path = _authorized_ingest_path(str(source))
        with tempfile.TemporaryDirectory(prefix="jarvis-upload-ingest-") as staging_dir:
            staged_path = Path(staging_dir) / path.name
            file_hash = await run_in_threadpool(_stage_ingest_file, path, staged_path)
            existing = await run_in_threadpool(runtime.knowledge.document_status, file_hash)
            if existing:
                return {"created": 0, "already_ingested": True, "chunks": int(existing["chunk_count"]),
                        "source": clean_name, "sha256": file_hash}
            chunks = await run_in_threadpool(ingest_extract_isolated, staged_path, 30.0)
            tags = ["adjunto", "ingestado", suffix.lstrip(".")]
            result = await run_in_threadpool(runtime.knowledge.ingest_document, file_hash, clean_name, chunks, tags)
        return {"created": result["chunks"], "already_ingested": result["already_ingested"],
                "source": clean_name, "format": suffix, "sha256": file_hash,
                "message": "Documento indexado en la biblioteca local; JARVIS podrá recuperar fragmentos pertinentes en el chat."}
    except (IngestError, KnowledgeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Fallo inesperado al cargar un documento desde el HUD")
        raise HTTPException(status_code=500, detail=f"No se pudo procesar el adjunto ({type(exc).__name__}).") from exc
    finally:
        try:
            source.unlink(missing_ok=True)
        except OSError:
            logger.warning("No se pudo retirar el archivo temporal %s", source, exc_info=True)


@app.delete("/api/knowledge/document/{file_hash}")
async def delete_ingested_document(file_hash: str, runtime: Runtime = Depends(require_csrf)):
    if not re.fullmatch(r"[0-9a-f]{64}", file_hash):
        raise HTTPException(status_code=422, detail="La huella del documento no es válida.")
    deleted = await run_in_threadpool(runtime.knowledge.delete_document, file_hash)
    if not deleted:
        raise HTTPException(status_code=404, detail="Documento ingestado no encontrado.")
    return {"deleted_chunks": deleted, "sha256": file_hash}


@app.post("/api/backups", status_code=201)
async def create_full_backup(runtime: Runtime = Depends(require_csrf)):
    try:
        backup = await run_in_threadpool(runtime.backups.create)
        return {"backup": backup}
    except (BackupError, OSError, sqlite3.Error) as exc:
        raise HTTPException(status_code=500, detail=f"No se pudo crear el respaldo ({type(exc).__name__}).") from exc


@app.get("/api/backups")
async def list_full_backups(runtime: Runtime = Depends(get_runtime)):
    return {"backups": runtime.backups.list()}


@app.post("/api/backups/verify")
async def verify_full_backup(req: BackupVerifyRequest, runtime: Runtime = Depends(require_csrf)):
    if Path(req.name).name != req.name or not req.name.endswith(".zip"):
        raise HTTPException(status_code=422, detail="Nombre de backup no válido.")
    try:
        result = await run_in_threadpool(runtime.backups.verify, runtime.backups.backup_dir / req.name)
        return {"verification": result}
    except BackupError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/usage/summary")
async def usage_summary(profile_id: str | None = None, runtime: Runtime = Depends(require_csrf)):
    USAGE_RATE_LIMITER.check("local-usage-summary")
    if profile_id and not runtime.profiles.exists(profile_id):
        raise HTTPException(status_code=404, detail="Perfil no encontrado.")
    usage_store = getattr(runtime.llm, "usage", None)
    if usage_store is None:
        return {"available": False, "totals": {}, "models": [], "sessions": []}
    try:
        return await run_in_threadpool(usage_store.summary, profile_id=profile_id, limit=20)
    except Exception as exc:
        logger.warning("No se pudo consultar la telemetría: %s", type(exc).__name__)
        return {"available": False, "totals": {}, "models": [], "sessions": []}


@app.get("/api/face-assets/manifest")
async def get_face_asset_manifest(runtime: Runtime = Depends(get_runtime)):
    return runtime.face_assets.manifest()


@app.put("/api/face-assets/state-map/{state}")
async def map_face_asset(state: str, req: FaceMapRequest, runtime: Runtime = Depends(require_csrf)):
    try:
        result = await run_in_threadpool(runtime.face_assets.map_expression, state, req.asset)
        return {"mapping": result, "manifest": runtime.face_assets.manifest()}
    except FaceAssetError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/face-assets/{expression}")
async def get_face_asset(expression: str, runtime: Runtime = Depends(get_runtime)):
    try:
        resolved = runtime.face_assets.path_for(expression)
    except FaceAssetError as exc:
        raise HTTPException(404, "Expresión no disponible.") from exc
    if not resolved:
        raise HTTPException(404, "No hay un sprite importado para esa expresión.")
    path, content_type = resolved
    return FileResponse(path, media_type=content_type,
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600"})


@app.put("/api/face-assets/{expression}")
async def put_face_asset(expression: str, request: Request, runtime: Runtime = Depends(require_csrf)):
    content_length = request.headers.get("content-length", "")
    try:
        if content_length and int(content_length) > 5 * 1024 * 1024:
            raise HTTPException(413, "La imagen supera el límite de 5 MB.")
    except ValueError as exc:
        raise HTTPException(400, "Content-Length inválido.") from exc
    raw = await request.body()
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(413, "La imagen supera el límite de 5 MB.")
    try:
        result = await run_in_threadpool(runtime.face_assets.import_image, expression, raw,
                                          request.headers.get("content-type", ""))
        return {"asset": result, "manifest": runtime.face_assets.manifest()}
    except FaceAssetError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.delete("/api/face-assets/{expression}")
async def delete_face_asset(expression: str, runtime: Runtime = Depends(require_csrf)):
    try:
        deleted = await run_in_threadpool(runtime.face_assets.delete, expression)
        return {"deleted": deleted, "manifest": runtime.face_assets.manifest()}
    except FaceAssetError as exc:
        raise HTTPException(400, str(exc)) from exc


index_path = PROJECT_ROOT / "frontend" / "templates" / "index.html"


@app.api_route("/", methods=["GET", "HEAD"], response_class=HTMLResponse)  # v47: HEAD/ también
async def read_root(runtime: Runtime = Depends(get_runtime)):
    if not index_path.exists():
        return HTMLResponse("<h1>JARVIS-H</h1><p>No se encontró la interfaz.</p>", status_code=500, headers={"Cache-Control": "no-cache"})
    page = index_path.read_text(encoding="utf-8")
    page = page.replace("__JARVIS_CSRF_TOKEN__", html.escape(runtime.csrf_token, quote=True))
    # Token de API (solo si el operador lo configuró; vacío en el modo
    # local por defecto). Mismo nivel de confianza que el CSRF: la página
    # solo se sirve a hosts confiables (loopback/proxy del operador).
    page = page.replace("__JARVIS_API_TOKEN__",
                        html.escape(configured_api_token(), quote=True))
    return HTMLResponse(page, headers={"Cache-Control": "no-cache"})


async def _build_health_payload(runtime: Runtime) -> tuple[dict[str, Any], bool]:
    diagnostics = await run_in_threadpool(build_diagnostics, runtime)
    healthy = bool(diagnostics.get("healthy"))
    payload = {
        "status": "ok" if healthy else "degraded",
        "version": APP_VERSION,
        "edition": APP_EDITION,
        "environment": environment_name(),
        "pid": os.getpid(),
        "uptime_seconds": diagnostics.get("uptime_seconds", 0),
        "components": {
            "job_worker": bool(diagnostics.get("components", {}).get("job_worker")),
            "reminder_scheduler": bool(diagnostics.get("components", {}).get("reminder_scheduler")),
            "audit_integrity": bool(diagnostics.get("audit", {}).get("actions_intact"))
                and bool(diagnostics.get("audit", {}).get("jobs_intact")),
            "databases": all(item.get("status") == "ok"
                              for item in diagnostics.get("databases", {}).values()),
        },
    }
    return payload, healthy


@app.get("/healthz")
async def liveness_check():
    """Liveness estándar: el proceso responde. Sin dependencias ni runtime."""
    return {"status": "ok", "version": APP_VERSION, "edition": APP_EDITION}


@app.get("/readyz")
async def readiness_check(runtime: Runtime = Depends(get_runtime)):
    """Readiness estándar: núcleo listo y subsistemas íntegros (como /api/health)."""
    try:
        payload, healthy = await _build_health_payload(runtime)
        return JSONResponse(payload, status_code=200 if healthy else 503)
    except Exception as exc:
        logger.warning("Readiness degradado: %s", type(exc).__name__)
        return JSONResponse({"status": "degraded", "version": APP_VERSION,
                             "reason": "diagnostics_unavailable"}, status_code=503)


@app.get("/api/health")
async def health_check(runtime: Runtime = Depends(get_runtime)):
    """Public, low-disclosure health probe. Returns 503 when a core subsystem is degraded."""
    try:
        payload, healthy = await _build_health_payload(runtime)
        return JSONResponse(payload, status_code=200 if healthy else 503)
    except Exception as exc:
        logger.warning("Healthcheck degradado: %s", type(exc).__name__)
        return JSONResponse({"status": "degraded", "version": APP_VERSION,
                             "reason": "diagnostics_unavailable"}, status_code=503)


@app.get("/api/connectivity")
async def connectivity(runtime: Runtime = Depends(get_runtime)):
    """Online/offline mode mirroring web_search availability. No secrets returned."""
    return connectivity_status(runtime.config)


@app.get("/api/status")
async def get_status(runtime: Runtime = Depends(require_csrf)):
    usage_totals = {}
    usage_store = getattr(runtime.llm, "usage", None)
    if usage_store is not None:
        try:
            usage_totals = usage_store.summary(limit=5).get("totals", {})
        except Exception as exc:
            logger.warning("No se pudo leer la telemetría de uso: %s", type(exc).__name__)
    learning_status = {}
    try:
        learning_status = runtime.learning.stats()
    except Exception as exc:
        logger.warning("No se pudo leer el estado de aprendizaje: %s", type(exc).__name__)
    return {
        "name": "JARVIS-H",
        "version": str(runtime.config.get("app", {}).get("version", APP_VERSION)),
        "edition": APP_EDITION,
        "environment": environment_name(),
        "uptime_seconds": int(time.time() - runtime.started_at),
        "llm": runtime.llm.last_health_status,
        "llm_error": runtime.llm.last_health_error,
        "personality": {
            "profile": runtime.llm.personality.profile_name,
            "label": runtime.llm.personality.profile_label,
        },
        "memory": "online",
        "embeddings": {"enabled": runtime.embedder.enabled, "model": runtime.embedder.model,
                       "dimension": runtime.embedder.dimension, "last_error": runtime.embedder.last_error,
                       "local_only": runtime.embedder.require_local,
                       "cache": runtime.embedder.cache_stats()},
        "profiles": {"count": len(runtime.profiles.list())},
        "usage": usage_totals,
        "learning": learning_status,
        "actions": "online",
        "emergency_stop": runtime.actions.is_emergency_stopped(),
        "voice": {**runtime.voice.get_status(), "local": runtime.local_voice.status()},
        "desktop_control": {
            "enabled": runtime.actions.desktop.enabled,
            "allow_click": runtime.actions.desktop.allow_click,
            "regions": runtime.actions.desktop.list_regions(),
        },
        "evolution": "proposal_and_approval",
        "skills": {"count": len(runtime.skills.list_skills()), "registry": "online"},
        "awareness": "operational_state",
        "jobs": {
            "worker_alive": runtime.job_worker.alive,
            "audit_chain": runtime.job_queue.verify_events(),
        },
        "automation": {
            "scheduler_alive": runtime.reminder_scheduler.alive,
            "scheduler_last_tick": runtime.reminder_scheduler.last_tick,
            "scheduler_error": runtime.reminder_scheduler.last_error,
            "active_reminders": len([item for item in runtime.reminders.list(include_disabled=False)]),
        },
        "notifications": {
            "unread": runtime.notifications.unread_count(),
        },
        "knowledge": {
            "notes": runtime.knowledge.count(),
            "fts5": runtime.knowledge.fts_available,
        },
        "workflows": {
            "saved": len(runtime.workflows.list()),
        },
        "security": {
            "audit_chain": runtime.actions.verify_audit(),
            "pending_approvals": runtime.actions.ledger.pending_count(),
            "approval_ttl_seconds": runtime.actions.ledger.ttl_seconds,
        },
        "mode": "local",
    }


@app.get("/api/security/audit")
async def security_audit(limit: int = Query(default=50, ge=1, le=200),
                         runtime: Runtime = Depends(require_csrf)):
    return {"entries": runtime.actions.ledger.recent(limit),
            "integrity": runtime.actions.verify_audit(),
            "pending_approvals": runtime.actions.ledger.pending_count()}


@app.get("/api/security/audit/verify")
async def verify_security_audit(runtime: Runtime = Depends(require_csrf)):
    return runtime.actions.verify_audit()


@app.get("/api/security/audit/export")
async def export_security_audit(since: float | None = Query(default=None, ge=0),
                                runtime: Runtime = Depends(require_csrf)):
    ledger = runtime.actions.ledger
    try:
        entries = ledger.export_entries(since=since)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="No se pudo exportar la auditoría.") from exc
    def lines():
        import json as _json
        for entry in entries:
            yield _json.dumps(entry, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n"
    return StreamingResponse(lines(), media_type="application/x-ndjson",
                             headers={"Content-Disposition": 'attachment; filename="jarvis-security-audit.ndjson"'})


@app.get("/api/security/approvals")
async def pending_security_approvals(runtime: Runtime = Depends(require_csrf)):
    # Tokens are deliberately never exposed by a read endpoint.
    return {"pending": runtime.actions.ledger.pending_count(),
            "ttl_seconds": runtime.actions.ledger.ttl_seconds}


@app.post("/api/models/check")
async def check_models(runtime: Runtime = Depends(require_csrf)):
    return await run_in_threadpool(runtime.llm.health_check)


@app.post("/api/chat")
async def chat_endpoint(req: ChatRequest, request: Request, runtime: Runtime = Depends(require_csrf)):
    CHAT_RATE_LIMITER.check(req.session_id)
    CHAT_IP_RATE_LIMITER.check(request.client.host if request.client else "unknown")
    message = req.message.strip()
    if not message:
        raise HTTPException(status_code=422, detail="El mensaje no puede estar vacío.")
    max_chars = int(runtime.config.get("security", {}).get("max_request_chars", 12000))
    if len(message) > max_chars:
        raise HTTPException(status_code=413, detail="El mensaje supera el límite configurado.")

    if not runtime.profiles.exists(req.profile_id):
        raise HTTPException(status_code=404, detail="Perfil no encontrado.")
    runtime.profiles.touch(req.profile_id)
    started = time.perf_counter()
    # Solo se retienen automáticamente datos cuando el usuario lo pide con claridad.
    memory_saved = None
    try:
        memory_saved = await run_in_threadpool(runtime.memory.remember_explicit_message, message)
    except ValueError:
        memory_saved = None
    if not memory_saved:  # v65: aprende datos declarados (nombre, edad, ciudad…)
        try:
            _learned = await run_in_threadpool(runtime.memory.learn_from_message, message)
            if _learned:
                memory_saved = "; ".join(_learned)
        except (ValueError, AttributeError):
            pass

    desktop_result = await run_in_threadpool(_prepare_desktop_intent, runtime, message)
    if desktop_result:
        persisted = await _persist_desktop_intent(runtime, req, desktop_result)
        cognitive_data = runtime.agent.cognition.analyze(
            message, req.task_type, req.thinking_mode
        ).to_dict()
        cognitive_data.update({"response_style": req.response_style, "initiative_level": req.initiative_level})
        return {
            "response": persisted["response"], "session_id": req.session_id, "memory_used": False,
            "memory_saved": bool(memory_saved), "saved_fact": memory_saved,
            "duration_ms": int((time.perf_counter() - started) * 1000),
            "action_request": persisted["action_request"], "tool_trace": persisted["tool_trace"],
            "cognitive_profile": cognitive_data, "review_performed": False,
            "agent": {"tool_trace": persisted["tool_trace"], "cognitive_profile": cognitive_data},
        }

    try:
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
        agent_reply = await run_in_threadpool(
            respond, message, req.session_id, req.task_type, req.model, memory_saved, req.profile_id,
            **respond_kwargs,
        )
        response = agent_reply.response
        duration_ms = agent_reply.duration_ms
        memory_used = agent_reply.memory_used
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "response": response,
        "session_id": req.session_id,
        "memory_used": memory_used,
        "memory_saved": bool(memory_saved),
        "saved_fact": memory_saved,
        "duration_ms": duration_ms,
        "tool_trace": agent_reply.tool_trace,
        "agent": {"model": agent_reply.model, "retrieved_items": agent_reply.retrieved_items,
                  "skill_used": agent_reply.skill_used, "tool_trace": agent_reply.tool_trace,
                  "cognitive_profile": agent_reply.cognitive_profile,
                  "review_performed": agent_reply.review_performed,
                  "review_changed": agent_reply.review_changed},
        "cognitive_profile": agent_reply.cognitive_profile,
        "review_performed": agent_reply.review_performed,
        "review_changed": agent_reply.review_changed,
        "review_status": agent_reply.review_status,
    }


@app.post("/api/voice/transcribe")
async def transcribe_local_voice(req: VoiceTranscribeRequest, runtime: Runtime = Depends(require_csrf)):
    try:
        return await run_in_threadpool(runtime.local_voice.transcribe, req.audio_base64, req.language)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/voice/synthesize")
async def synthesize_local_voice(req: VoiceSynthesizeRequest, runtime: Runtime = Depends(require_csrf)):
    try:
        return await run_in_threadpool(runtime.local_voice.synthesize, req.text)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/voice/profiles")
async def list_authorized_voice_profiles(runtime: Runtime = Depends(get_runtime)):
    return {"status": runtime.authorized_voice_profiles.status(),
            "profiles": runtime.authorized_voice_profiles.list_profiles()}


@app.post("/api/voice/profiles", status_code=201)
async def register_authorized_voice_profile(req: VoiceProfileRegisterRequest,
                                             runtime: Runtime = Depends(require_csrf)):
    try:
        return await run_in_threadpool(
            runtime.authorized_voice_profiles.register,
            req.profile_id, req.label, req.sample_filename, req.consent_confirmed,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except VoiceProfileError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.delete("/api/voice/profiles/{profile_id}")
async def delete_authorized_voice_profile(profile_id: str, runtime: Runtime = Depends(require_csrf)):
    try:
        return await run_in_threadpool(runtime.authorized_voice_profiles.delete, profile_id)
    except VoiceProfileError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/voice/synthesize-profile")
async def synthesize_authorized_voice_profile(req: VoiceProfileSynthesizeRequest,
                                              runtime: Runtime = Depends(require_csrf)):
    try:
        return await run_in_threadpool(runtime.authorized_voice_profiles.synthesize,
                                       req.profile_id, req.text, req.language)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except VoiceProfileError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def _mr_puzzles_voice(runtime: Runtime) -> MrPuzzlesVoice:
    voice = getattr(runtime, "mr_puzzles", None)
    if voice is None:
        voice = MrPuzzlesVoice(getattr(runtime, "config", {}))
        runtime.mr_puzzles = voice  # type: ignore[attr-defined]
    return voice


@app.get("/api/voice/mr-puzzles/status")
async def mr_puzzles_voice_status(runtime: Runtime = Depends(get_runtime)):
    """Estado de la voz RVC: activación, piezas presentes y qué falta."""
    return {"status": _mr_puzzles_voice(runtime).status()}


@app.post("/api/voice/mr-puzzles/synthesize", status_code=201)
async def synthesize_mr_puzzles_voice(req: MrPuzzlesSynthesizeRequest, request: Request,
                                      runtime: Runtime = Depends(require_csrf)):
    """Texto → TTS local → RVC → WAV en runtime/voice (solo si está lista)."""
    VOICE_SYNTH_RATE_LIMITER.check(request.client.host if request.client else "unknown")
    voice = _mr_puzzles_voice(runtime)
    status = voice.status()
    if not status["enabled"]:
        raise HTTPException(
            status_code=503,
            detail="La voz Mr. Puzzles (RVC) no está activada. Habilítala con "
                   "voice.mr_puzzles.enabled: true o MR_PUZZLES_VOICE_ENABLED=1 "
                   "y coloca el motor RVC y tu modelo .pth (docs/V27_MR_PUZZLES_VOICE.md).")
    if not status["ready"]:
        raise HTTPException(
            status_code=503,
            detail="Falta para sintetizar: " + "; ".join(status["missing"]))
    try:
        output = await run_in_threadpool(
            voice.synthesize, req.text, None, req.emotion)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except VoiceEngineError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    filename = output.name
    return {"status": "generated", "filename": filename,
            "url": f"/api/voice/mr-puzzles/audio/{filename}",
            "emotion": req.emotion}


@app.get("/api/voice/mr-puzzles/audio/{filename}")
async def get_mr_puzzles_audio(filename: str, runtime: Runtime = Depends(get_runtime)):
    """Sirve un WAV generado, solo desde el directorio de trabajo RVC."""
    if not re.fullmatch(r"mr_puzzles_[A-Za-z0-9]+\.wav", filename):
        raise HTTPException(status_code=404, detail="Audio no encontrado.")
    work_dir = _mr_puzzles_voice(runtime).work_dir().resolve()
    target = (work_dir / filename).resolve()
    if target.parent != work_dir or not target.is_file():
        raise HTTPException(status_code=404, detail="Audio no encontrado.")
    return FileResponse(target, media_type="audio/wav")


@app.post("/api/plan")
async def create_plan(req: PlanRequest, runtime: Runtime = Depends(require_csrf)):
    started = time.perf_counter()
    try:
        plan = await run_in_threadpool(runtime.planner.create_plan, req.objective)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    duration_ms = int((time.perf_counter() - started) * 1000)
    await run_in_threadpool(
        runtime.memory.log_experience,
        req.objective[:300], "planner", plan.plan[:1500],
        plan.available, duration_ms,
    )
    return {"objective": plan.objective, "plan": plan.plan, "executed": False,
            "available": plan.available, "note": plan.note, "duration_ms": duration_ms,
            "steps": plan.steps, "risks": plan.risks,
            "success_criteria": plan.success_criteria, "assumptions": plan.assumptions,
            "structure_quality": plan.structure_quality,
            "dependency_graph": plan.dependency_graph,
            "verification_plan": plan.verification_plan,
            "work_assessment": plan.work_assessment}


@app.post("/api/plan/task-candidates")
async def preview_plan_task_candidates(req: PlanCandidatesRequest,
                                       runtime: Runtime = Depends(require_csrf)):
    candidates = _extract_plan_candidates(req.plan)
    return {"candidates": candidates, "count": len(candidates),
            "saved": False, "requires_confirmation": True}


@app.post("/api/plan/tasks-from-steps", status_code=201)
async def save_plan_steps_as_tasks(req: PlanTasksCommitRequest,
                                   runtime: Runtime = Depends(require_csrf)):
    titles: list[str] = []
    seen: set[str] = set()
    for raw in req.titles:
        title = raw.strip() if isinstance(raw, str) else ""
        if not title or len(title) > 200:
            raise HTTPException(status_code=422, detail="Cada paso debe tener entre 1 y 200 caracteres.")
        key = title.casefold()
        if key not in seen:
            seen.add(key)
            titles.append(title)
    if not titles:
        raise HTTPException(status_code=422, detail="No hay pasos válidos para guardar.")
    try:
        created = await run_in_threadpool(
            runtime.tasks.create_many, titles[:20],
            "Creada desde un plan revisado por el usuario.", "normal",
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "created", "count": len(created), "tasks": created,
            "executed": False}


@app.get("/api/system/metrics")
async def system_metrics(runtime: Runtime = Depends(get_runtime)):
    return await run_in_threadpool(runtime.system_monitor.snapshot)


@app.post("/api/images/generate", status_code=201)
async def generate_image(req: ImageGenerateRequest, request: Request,
                         runtime: Runtime = Depends(require_csrf)):
    """Generate one image through the optional OpenAI Images API; never runs autonomously."""
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(status_code=503,
                            detail="La generación de imágenes requiere OPENAI_API_KEY en el archivo .env.")
    client_host = request.client.host if request.client else "local"
    IMAGE_RATE_LIMITER.check(client_host)
    payload = {
        "model": req.model,
        "prompt": req.prompt.strip(),
        "size": req.size,
        "quality": req.quality,
        "output_format": "png",
        "n": 1,
    }

    def call_provider() -> bytes:
        provider_request = URLRequest(
            "https://api.openai.com/v1/images/generations",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Authorization": f"Bearer {api_key}",
                     "Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        try:
            with urlopen(provider_request, timeout=180) as response:
                raw = response.read(28 * 1024 * 1024 + 1)
        except HTTPError as exc:
            # Provider details are bounded and never include request headers/API key.
            detail = "El proveedor rechazó la generación de imagen."
            try:
                error_payload = json.loads(exc.read(4096).decode("utf-8", "replace"))
                detail = str(error_payload.get("error", {}).get("message", detail))[:500]
            except Exception:
                pass
            raise RuntimeError(detail) from exc
        except (URLError, TimeoutError) as exc:
            raise RuntimeError("No se pudo conectar con el proveedor de imágenes.") from exc
        if len(raw) > 28 * 1024 * 1024:
            raise RuntimeError("La respuesta de imagen supera el límite permitido.")
        try:
            data = json.loads(raw.decode("utf-8"))
            encoded = data["data"][0]["b64_json"]
            image_bytes = base64.b64decode(encoded, validate=True)
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise RuntimeError("El proveedor devolvió una imagen con formato no válido.") from exc
        if not image_bytes or len(image_bytes) > 20 * 1024 * 1024:
            raise RuntimeError("La imagen generada está vacía o supera 20 MB.")
        if not image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            raise RuntimeError("El proveedor no devolvió un PNG válido.")
        return image_bytes

    try:
        image_bytes = await run_in_threadpool(call_provider)
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Fallo inesperado en generación de imagen")
        raise HTTPException(status_code=502, detail=f"Generación de imagen falló ({type(exc).__name__}).") from exc

    output_dir = PROJECT_ROOT / "workspace" / "generated_images"
    output_dir.mkdir(parents=True, exist_ok=True)
    # Retention cleanup prevents the generated-image folder growing without bound.
    cutoff = time.time() - 7 * 24 * 60 * 60
    for old_file in output_dir.glob("jarvis_*.png"):
        try:
            if old_file.is_file() and old_file.stat().st_mtime < cutoff:
                old_file.unlink()
        except OSError:
            logger.debug("No se pudo limpiar una imagen antigua")
    filename = f"jarvis_{secrets.token_hex(12)}.png"
    final_path = output_dir / filename
    temporary_path = output_dir / f".{filename}.tmp"
    try:
        with temporary_path.open("xb") as handle:
            handle.write(image_bytes)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, final_path)
    finally:
        temporary_path.unlink(missing_ok=True)
    return {"status": "generated", "filename": filename,
            "url": f"/api/generated-images/{filename}", "bytes": len(image_bytes),
            "model": req.model, "size": req.size, "quality": req.quality}


@app.get("/api/generated-images/{filename}")
async def get_generated_image(filename: str):
    if not re.fullmatch(r"jarvis_[a-f0-9]{24}\.png", filename):
        raise HTTPException(status_code=404, detail="Imagen no encontrada.")
    output_dir = (PROJECT_ROOT / "workspace" / "generated_images").resolve()
    candidate = output_dir / filename
    try:
        if candidate.is_symlink():
            raise HTTPException(status_code=404, detail="Imagen no encontrada.")
        resolved = candidate.resolve(strict=True)
        if resolved.parent != output_dir or not resolved.is_file():
            raise HTTPException(status_code=404, detail="Imagen no encontrada.")
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Imagen no encontrada.") from exc
    return FileResponse(resolved, media_type="image/png",
                        headers={"Cache-Control": "private, max-age=3600",
                                  "X-Content-Type-Options": "nosniff"})


@app.get("/api/skills")
async def list_skills(runtime: Runtime = Depends(get_runtime)):
    return {"skills": runtime.skills.list_skills(), "count": len(runtime.skills.list_skills())}


@app.get("/api/skills/evolution")
async def skill_evolution(runtime: Runtime = Depends(get_runtime)):
    return await run_in_threadpool(runtime.skills.evolution_summary)


@app.get("/api/self/status")
async def self_status(runtime: Runtime = Depends(get_runtime)):
    """v42: autoinforme honesto (sin conciencia real): versión, catálogo,
    uso, memoria, observador y límites, con datos locales del momento."""
    return await run_in_threadpool(runtime.skills.self_awareness_report)


@app.post("/api/skills/run")
async def run_skill(req: SkillRunRequest, runtime: Runtime = Depends(require_csrf)):
    # Las habilidades mutables (por ejemplo, crear tareas) solo se ejecutan desde una
    # solicitud explícita del usuario protegida por CSRF. No existe ejecución libre de código.
    if len(str(req.arguments)) > 120_000:
        raise HTTPException(status_code=413, detail="Los argumentos superan el tamaño permitido.")
    try:
        result = await run_in_threadpool(runtime.skills.run, req.skill_id, req.arguments)
        await run_in_threadpool(
            runtime.memory.log_experience, f"Habilidad {req.skill_id}", f"skill:{req.skill_id}",
            str(result.get("result", {}))[:1500], True, 0,
        )
        return result
    except SkillError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/actions/prepare")
async def prepare_action(req: ActionPrepareRequest, runtime: Runtime = Depends(require_csrf)):
    _validate_bounded_json(req.arguments)
    max_json = min(512_000, int(runtime.config.get("security", {}).get("max_action_json_chars", 512_000)))
    try:
        import json as _json
        argument_size = len(_json.dumps(req.arguments, ensure_ascii=False, allow_nan=False).encode("utf-8"))
    except (TypeError, ValueError, RecursionError) as exc:
        raise HTTPException(status_code=422, detail="Los argumentos no forman un objeto JSON válido.") from exc
    if argument_size > max_json:
        raise HTTPException(status_code=413, detail="Los argumentos de la acción son demasiado grandes.")
    started = time.perf_counter()
    result = await run_in_threadpool(runtime.actions.prepare, req.tool, req.arguments)
    if result.get("status") == "executed":
        action_result = result.get("result", {})
        await run_in_threadpool(
            runtime.memory.log_experience,
            f"Acción {req.tool}", req.tool, str(action_result)[:1500],
            not _is_error(action_result), int((time.perf_counter() - started) * 1000),
        )
    return result


@app.post("/api/actions/confirm")
async def confirm_action(req: ActionConfirmRequest, runtime: Runtime = Depends(require_csrf)):
    _validate_bounded_json(req.arguments)
    started = time.perf_counter()
    result = await run_in_threadpool(
        runtime.actions.confirm, req.approval_token, req.tool, req.arguments
    )
    if result.get("status") == "executed":
        action_result = result.get("result", {})
        await run_in_threadpool(
            runtime.memory.log_experience,
            f"Acción {req.tool}", req.tool, str(action_result)[:1500],
            not _is_error(action_result), int((time.perf_counter() - started) * 1000),
        )
    return result


@app.get("/api/desktop/regions")
async def get_desktop_regions(runtime: Runtime = Depends(get_runtime)):
    return {
        "enabled": runtime.actions.desktop.enabled,
        "allow_click": runtime.actions.desktop.allow_click,
        "regions": runtime.actions.desktop.list_regions(),
    }


@app.post("/api/desktop/regions")
async def add_desktop_region(req: DesktopRegionRequest, runtime: Runtime = Depends(require_csrf)):
    try:
        region = await run_in_threadpool(
            runtime.actions.desktop.add_region, req.label, req.x, req.y, req.width, req.height
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "saved", "region": region}


@app.delete("/api/desktop/regions/{region_id}")
async def delete_desktop_region(region_id: str, runtime: Runtime = Depends(require_csrf)):
    deleted = await run_in_threadpool(runtime.actions.desktop.delete_region, region_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Zona autorizada no encontrada.")
    return {"status": "deleted"}


@app.post("/api/evolution/propose")
async def propose_self_improvement(req: EvolutionRequest, runtime: Runtime = Depends(require_csrf)):
    try:
        proposal = await run_in_threadpool(runtime.evolution.create_proposal, req.objective)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return proposal


@app.get("/api/evolution/proposals")
async def list_self_improvement_proposals(runtime: Runtime = Depends(get_runtime)):
    return {"proposals": runtime.evolution.list_pending()}


@app.post("/api/evolution/apply")
async def apply_self_improvement(req: EvolutionApplyRequest, runtime: Runtime = Depends(require_csrf)):
    result = await run_in_threadpool(
        runtime.evolution.apply_proposal, req.proposal_id, req.approval_token
    )
    if result.get("status") == "applied":
        await run_in_threadpool(
            runtime.memory.log_experience,
            "Mejora del propio código", "self_improvement",
            "; ".join(result.get("files", [])), True, 0,
        )
    return result


@app.post("/api/system/emergency-stop")
async def emergency_stop(runtime: Runtime = Depends(require_csrf)):
    await run_in_threadpool(runtime.actions.trigger_emergency_stop)
    cancelled_jobs = await run_in_threadpool(runtime.job_queue.cancel_pending, "emergency_stop")
    runtime.job_worker.notify()
    logger.warning("Parada de emergencia activada desde la interfaz")
    return {"status": "active", "message": "Parada de emergencia activada.",
            "jobs": cancelled_jobs}


@app.post("/api/system/emergency-stop/cancel")
async def clear_emergency_stop(runtime: Runtime = Depends(require_csrf)):
    await run_in_threadpool(runtime.actions.clear_emergency_stop)
    logger.warning("Parada de emergencia cancelada desde la interfaz")
    return {"status": "inactive", "message": "Parada de emergencia cancelada."}


@app.get("/api/memory/recent")
async def recent_memory(session_id: str = "default", runtime: Runtime = Depends(get_runtime)):
    messages = await run_in_threadpool(runtime.memory.list_recent_messages, session_id, 30)
    return {"messages": messages}


@app.get("/api/memory/facts")
async def list_facts(runtime: Runtime = Depends(get_runtime)):
    return {"facts": await run_in_threadpool(runtime.memory.list_facts, 100)}


@app.post("/api/memory/facts")
async def add_fact(req: FactRequest, runtime: Runtime = Depends(require_csrf)):
    try:
        await run_in_threadpool(runtime.memory.add_fact, req.fact, req.source, req.confidence)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "saved"}


@app.delete("/api/memory/facts/{fact_id}")
async def delete_fact(fact_id: int, runtime: Runtime = Depends(require_csrf)):
    deleted = await run_in_threadpool(runtime.memory.delete_fact, fact_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Recuerdo no encontrado.")
    return {"status": "deleted"}


@app.post("/api/memory/corrections")
async def save_correction(req: CorrectionRequest, runtime: Runtime = Depends(require_csrf)):
    try:
        await run_in_threadpool(runtime.memory.save_correction, req.contexto, req.error, req.correccion)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "saved"}


@app.get("/api/memory/experiences")
async def memory_experiences(runtime: Runtime = Depends(get_runtime)):
    return {"experiences": await run_in_threadpool(runtime.memory.list_experiences, 30)}


@app.get("/api/memory/search")
async def search_memory(q: str = Query(min_length=1, max_length=4000),
                        limit: int = 8, runtime: Runtime = Depends(get_runtime)):
    results = await run_in_threadpool(runtime.memory.search_relevant_memories, q, limit)
    return {"query": q, "results": results}


@app.get("/api/memory/learning-insights")
async def memory_learning_insights(limit: int = 8, runtime: Runtime = Depends(get_runtime)):
    return await run_in_threadpool(runtime.memory.learning_insights, limit)


@app.post("/api/memory/consolidate")
async def consolidate_memory(runtime: Runtime = Depends(require_csrf)):
    return await run_in_threadpool(runtime.memory.consolidate_memories)


@app.get("/api/preferences")
async def list_preferences(runtime: Runtime = Depends(get_runtime)):
    return {"preferences": await run_in_threadpool(runtime.memory.list_preferences)}


@app.post("/api/preferences/{key}")
async def set_preference(key: str, req: PreferenceRequest, runtime: Runtime = Depends(require_csrf)):
    try:
        await run_in_threadpool(runtime.memory.set_preference, key, req.value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "saved", "key": key}


@app.get("/api/learning/stats")
async def learning_stats(runtime: Runtime = Depends(require_csrf)):
    return await run_in_threadpool(runtime.learning.stats)


@app.get("/api/learning/examples")
async def learning_examples(limit: int = Query(default=50, ge=1, le=100),
                            runtime: Runtime = Depends(require_csrf)):
    return {"examples": await run_in_threadpool(runtime.learning.list_examples, limit)}


@app.post("/api/learning/feedback", status_code=201)
async def save_learning_feedback(req: LearningFeedbackRequest,
                                 runtime: Runtime = Depends(require_csrf)):
    try:
        example = await run_in_threadpool(
            runtime.learning.record_feedback,
            session_id=req.session_id, user_input=req.user_input,
            assistant_output=req.assistant_output, rating=req.rating,
            corrected_output=req.corrected_output, task_type=req.task_type, notes=req.notes,
        )
    except LearningError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    skill_feedback = await run_in_threadpool(runtime.skills.record_feedback, req.skill_ids, req.rating >= 4) if req.skill_ids else {"updated": [], "helpful": req.rating >= 4}
    return {"status": "saved", "example": example, "skill_feedback": skill_feedback,
            "learning_mode": "supervised_retrieval + skill_outcomes", "model_weights_changed": False}


@app.post("/api/learning/examples", status_code=201)
async def add_learning_example(req: LearningExampleRequest,
                               runtime: Runtime = Depends(require_csrf)):
    try:
        example = await run_in_threadpool(
            runtime.learning.add_training_example,
            user_input=req.user_input, ideal_output=req.ideal_output,
            task_type=req.task_type, notes=req.notes,
        )
    except LearningError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "saved", "example": example,
            "learning_mode": "supervised_retrieval", "model_weights_changed": False}


@app.patch("/api/learning/examples/{example_id}")
async def set_learning_example_active(example_id: str, req: LearningActiveRequest,
                                      runtime: Runtime = Depends(require_csrf)):
    try:
        result = await run_in_threadpool(runtime.learning.set_active, example_id, req.active)
    except LearningError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"example": result}


@app.delete("/api/learning/examples/{example_id}")
async def delete_learning_example(example_id: str, runtime: Runtime = Depends(require_csrf)):
    deleted = await run_in_threadpool(runtime.learning.delete, example_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Ejemplo de aprendizaje no encontrado.")
    return {"status": "deleted"}


@app.get("/api/learning/export")
async def export_learning_dataset(runtime: Runtime = Depends(require_csrf)):
    jsonl, count = await run_in_threadpool(runtime.learning.export_jsonl)
    return {"format": "chat_messages_jsonl", "examples": count, "jsonl": jsonl,
            "note": "Exportación de ejemplos supervisados; no equivale a reentrenamiento de pesos."}


@app.get("/api/system/diagnostics")
async def system_integrity_diagnostics(runtime: Runtime = Depends(require_csrf)):
    try:
        return await run_in_threadpool(build_diagnostics, runtime)
    except (OSError, sqlite3.Error, RuntimeError) as exc:
        logger.exception("No se pudo completar el diagnóstico integral")
        raise HTTPException(status_code=503, detail=f"Diagnóstico incompleto ({type(exc).__name__}).") from exc


@app.get("/api/sessions")
async def list_conversation_sessions(limit: int = Query(default=40, ge=1, le=100),
                                     profile_id: str = "default", runtime: Runtime = Depends(get_runtime)):
    if not runtime.profiles.exists(profile_id):
        raise HTTPException(status_code=404, detail="Perfil no encontrado.")
    return {"sessions": await run_in_threadpool(runtime.memory.list_sessions, limit, profile_id)}


@app.get("/api/sessions/{session_id}/export")
async def export_conversation_session(session_id: str, profile_id: str = "default",
                                      runtime: Runtime = Depends(get_runtime)):
    try:
        if not runtime.profiles.exists(profile_id):
            raise HTTPException(status_code=404, detail="Perfil no encontrado.")
        return await run_in_threadpool(runtime.memory.export_session, session_id, 1000, profile_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.delete("/api/sessions/{session_id}")
async def delete_conversation_session(session_id: str, profile_id: str = "default",
                                      runtime: Runtime = Depends(require_csrf)):
    try:
        if not runtime.profiles.exists(profile_id):
            raise HTTPException(status_code=404, detail="Perfil no encontrado.")
        deleted = await run_in_threadpool(runtime.memory.delete_session, session_id, profile_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    learning_deleted = await run_in_threadpool(runtime.learning.delete_session_examples, session_id)
    return {"status": "deleted", "messages_deleted": deleted,
            "learning_examples_deleted": learning_deleted}


@app.post("/api/sessions/{session_id}/pin")
async def pin_conversation_session(session_id: str, profile_id: str = "default",
                                   runtime: Runtime = Depends(require_csrf)):
    if not runtime.profiles.exists(profile_id):
        raise HTTPException(status_code=404, detail="Perfil no encontrado.")
    pinned = await run_in_threadpool(runtime.memory.pin_session, session_id, profile_id, True)
    if not pinned:
        raise HTTPException(status_code=404, detail="Sesión no encontrada.")
    return {"session_id": session_id, "profile_id": profile_id, "pinned": True}


@app.delete("/api/sessions/{session_id}/pin")
async def unpin_conversation_session(session_id: str, profile_id: str = "default",
                                     runtime: Runtime = Depends(require_csrf)):
    if not runtime.profiles.exists(profile_id):
        raise HTTPException(status_code=404, detail="Perfil no encontrado.")
    if not await run_in_threadpool(runtime.memory.pin_session, session_id, profile_id, False):
        raise HTTPException(status_code=404, detail="Sesión no encontrada.")
    return {"session_id": session_id, "profile_id": profile_id, "pinned": False}


@app.post("/api/sessions/cleanup")
async def cleanup_conversation_sessions(older_than_days: int = Query(ge=1, le=3650),
                                        runtime: Runtime = Depends(require_csrf)):
    return await run_in_threadpool(runtime.memory.cleanup_sessions, older_than_days)


@app.get("/api/tasks")
async def list_tasks(status: str | None = None, runtime: Runtime = Depends(get_runtime)):
    try:
        tasks = await run_in_threadpool(runtime.tasks.list, status, 100)
        return {"tasks": tasks}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/tasks")
async def create_task(req: TaskCreateRequest, runtime: Runtime = Depends(require_csrf)):
    try:
        task = await run_in_threadpool(runtime.tasks.create, req.title, req.description, req.priority)
        return {"task": task}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.patch("/api/tasks/{task_id}")
async def update_task(task_id: str, req: TaskStatusRequest, runtime: Runtime = Depends(require_csrf)):
    try:
        task = await run_in_threadpool(runtime.tasks.update_status, task_id, req.status)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not task:
        raise HTTPException(status_code=404, detail="Tarea no encontrada.")
    return {"task": task}


@app.delete("/api/tasks/{task_id}")
async def delete_task(task_id: str, runtime: Runtime = Depends(require_csrf)):
    deleted = await run_in_threadpool(runtime.tasks.delete, task_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Tarea no encontrada.")
    return {"status": "deleted"}


static_path = PROJECT_ROOT / "frontend" / "static"
app.mount("/static", StaticFiles(directory=str(static_path)), name="static")
