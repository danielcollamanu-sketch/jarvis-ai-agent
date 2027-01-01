"""v25 Edición Producción: validación de arranque, logging rotativo/JSON,
request-id, token de API opcional, healthz/readyz, doctor/preflight y
artefactos de despliegue (Docker/systemd/CI). Por defecto (sin env) el
comportamiento local histórico queda intacto."""
import asyncio
import json
import logging
import sqlite3
import subprocess
import sys
from pathlib import Path

import yaml

from core.ops.logging_config import (
    JsonFormatter,
    configure_logging,
    log_settings_from_env,
    request_id_var,
)
from core.ops.middleware import ApiTokenMiddleware, RequestIdMiddleware
from core.settings import (
    environment_name,
    is_loopback_host,
    resolve_bind,
    validate_runtime_config,
)

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")
APP_JS = (ROOT / "frontend/static/app.js").read_text(encoding="utf-8")

VALID_CFG = {"app": {"host": "127.0.0.1", "port": 8000, "log_level": "INFO",
                      "version": "10.7.0"}}


# ------------------------------------------------------------- config validation

def test_validate_default_config_passes():
    assert validate_runtime_config(VALID_CFG, {}) == []
    assert validate_runtime_config({}, {}) == []
    assert environment_name({}) == "development"
    assert environment_name({"JARVIS_ENV": "production"}) == "production"
    assert environment_name({"JARVIS_ENV": "prod"}) == "production"


def test_validate_rejects_bad_port_and_log_level():
    for bad_port in ("abc", "0", "65536", "-1"):
        issues = validate_runtime_config(VALID_CFG, {"JARVIS_PORT": bad_port})
        assert any("puerto" in i.lower() for i in issues), bad_port
    issues = validate_runtime_config(VALID_CFG, {"JARVIS_LOG_LEVEL": "CHATTY"})
    assert any("nivel de log" in i for i in issues)
    issues = validate_runtime_config(VALID_CFG, {"JARVIS_LOG_FORMAT": "xml"})
    assert any("JARVIS_LOG_FORMAT" in i for i in issues)
    issues = validate_runtime_config(VALID_CFG, {"JARVIS_ENV": "staging"})
    assert any("JARVIS_ENV" in i for i in issues)
    issues = validate_runtime_config(VALID_CFG, {"JARVIS_LOG_MAX_MB": "9999"})
    assert any("JARVIS_LOG_MAX_MB" in i for i in issues)


def test_validate_production_guards():
    # Producción + preview: prohibido.
    issues = validate_runtime_config(
        VALID_CFG, {"JARVIS_ENV": "production", "JARVIS_ALLOW_PREVIEW_HOSTS": "1"})
    assert any("preview" in i.lower() for i in issues)
    # Producción + enlace externo sin token: prohibido.
    issues = validate_runtime_config(
        VALID_CFG, {"JARVIS_ENV": "production", "JARVIS_HOST": "0.0.0.0"})
    assert any("JARVIS_API_TOKEN" in i for i in issues)
    # Producción + externo + token: válido.
    assert validate_runtime_config(
        VALID_CFG, {"JARVIS_ENV": "production", "JARVIS_HOST": "0.0.0.0",
                    "JARVIS_API_TOKEN": "secreto"}) == []
    # Producción en loopback sin token: válido (despliegue tras proxy).
    assert validate_runtime_config(
        VALID_CFG, {"JARVIS_ENV": "production"}) == []
    # Desarrollo conserva el enlace externo histórico (preview del sandbox).
    assert validate_runtime_config(
        VALID_CFG, {"JARVIS_HOST": "0.0.0.0", "JARVIS_ALLOW_PREVIEW_HOSTS": "1"}) == []


def test_loopback_and_bind_resolution():
    for host in ("127.0.0.1", "localhost", "::1", "[::1]", ""):
        assert is_loopback_host(host)
    assert not is_loopback_host("0.0.0.0")
    assert not is_loopback_host("jarvis.example.com")
    assert resolve_bind(VALID_CFG, {}) == ("127.0.0.1", 8000)
    assert resolve_bind(VALID_CFG, {"JARVIS_HOST": "0.0.0.0", "JARVIS_PORT": "9000"}) == ("0.0.0.0", 9000)
    assert resolve_bind({}, {}) == ("127.0.0.1", 8000)


# -------------------------------------------------------------------- logging

def test_logging_rotation_and_json_format(tmp_path):
    log_file = tmp_path / "logs" / "jarvis.log"
    try:
        configure_logging(level="INFO", fmt="text", log_file=log_file,
                          max_bytes=2048, backups=3)
        root = logging.getLogger()
        file_handlers = [h for h in root.handlers
                         if getattr(h, "_jarvis_managed", False) and hasattr(h, "maxBytes")]
        assert len(file_handlers) == 1
        assert file_handlers[0].maxBytes == 2048
        assert file_handlers[0].backupCount == 3
        logging.getLogger("jarvis.test").info("rotación lista")
        assert log_file.exists()
        assert "rotación lista" in log_file.read_text(encoding="utf-8")

        configure_logging(level="INFO", fmt="json", log_file=log_file)
        token = request_id_var.set("req-test-1")
        try:
            record = logging.LogRecord("jarvis.test", logging.INFO, __file__, 1,
                                       "mensaje json", (), None)
            payload = json.loads(JsonFormatter().format(record))
        finally:
            request_id_var.reset(token)
        assert payload["message"] == "mensaje json"
        assert payload["request_id"] == "req-test-1"
        assert payload["logger"] == "jarvis.test"

        settings = log_settings_from_env({"JARVIS_LOG_MAX_MB": "9", "JARVIS_LOG_BACKUPS": "2"})
        assert settings["max_bytes"] == 9 * 1024 * 1024
        assert settings["backups"] == 2
    finally:
        # Restaura el comportamiento normal del proceso de tests.
        configure_logging(level="INFO", fmt="text",
                          log_file=ROOT / "data" / "logs" / "jarvis.log")


# ------------------------------------------------------------------ middleware

def _dummy_asgi(status: int = 201):
    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"text/plain")]})
        await send({"type": "http.response.body", "body": b"ok"})
    return app


async def _call_asgi(app, path="/api/skills", headers=()):
    scope = {"type": "http", "method": "GET", "path": path,
             "headers": list(headers)}
    sent = []

    async def receive():
        return {"type": "http.request", "body": b""}

    async def send(message):
        sent.append(message)

    await app(scope, receive, send)
    return scope, sent


def _sent_status(sent):
    for message in sent:
        if message["type"] == "http.response.start":
            return message["status"]
    return None


def _sent_header(sent, name: bytes):
    for message in sent:
        if message["type"] == "http.response.start":
            for key, value in message.get("headers", []):
                if key.lower() == name:
                    return value.decode("latin-1")
    return None


def test_request_id_middleware_generates_and_echoes():
    app = RequestIdMiddleware(_dummy_asgi())
    scope, sent = asyncio.run(_call_asgi(app))
    assert _sent_status(sent) == 201
    request_id = _sent_header(sent, b"x-request-id")
    assert request_id and len(request_id) == 32
    assert scope["jarvis_request_id"] == request_id

    scope, sent = asyncio.run(_call_asgi(
        app, headers=[(b"x-request-id", b"trace-abc_123")]))
    assert _sent_header(sent, b"x-request-id") == "trace-abc_123"

    scope, sent = asyncio.run(_call_asgi(
        app, headers=[(b"x-request-id", b"malo con espacios y muy largo " * 4)]))
    replaced = _sent_header(sent, b"x-request-id")
    assert replaced != "malo con espacios y muy largo " * 4
    assert len(replaced) == 32


def test_api_token_middleware():
    protected = ApiTokenMiddleware(_dummy_asgi(200), token="s3cr3to")

    _, no_header = asyncio.run(_call_asgi(protected))
    assert _sent_status(no_header) == 401

    _, wrong = asyncio.run(_call_asgi(
        protected, headers=[(b"x-jarvis-api-token", b"otro")]))
    assert _sent_status(wrong) == 401

    _, right = asyncio.run(_call_asgi(
        protected, headers=[(b"x-jarvis-api-token", b"s3cr3to")]))
    assert _sent_status(right) == 200

    # El probe público de salud no exige token.
    _, health = asyncio.run(_call_asgi(protected, path="/api/health"))
    assert _sent_status(health) == 200

    # Sin token configurado: passthrough completo (modo local histórico).
    open_app = ApiTokenMiddleware(_dummy_asgi(200), token="")
    _, sent = asyncio.run(_call_asgi(open_app))
    assert _sent_status(sent) == 200


# ----------------------------------------------------------------------- doctor

def _minimal_project(tmp_path: Path) -> Path:
    (tmp_path / "VERSION").write_text("10.7.0\n", encoding="utf-8")
    (tmp_path / "data").mkdir()
    (tmp_path / "workspace").mkdir()
    conn = sqlite3.connect(tmp_path / "data" / "memory.db")
    conn.execute("CREATE TABLE t (id INTEGER)")
    conn.commit()
    conn.close()
    return tmp_path


def _doctor_cfg(**app_overrides):
    cfg = json.loads(json.dumps(VALID_CFG))
    cfg["app"].update(app_overrides)
    cfg["ollama"] = {"base_url": "http://127.0.0.1:1/v1"}
    return cfg


def test_doctor_ok_on_minimal_project(tmp_path):
    from core.ops.doctor import run_doctor
    root = _minimal_project(tmp_path)
    report = run_doctor(project_root=root, config=_doctor_cfg(), environ={})
    ids = {c["id"]: c for c in report["checks"]}
    assert report["ok"] is True
    assert report["summary"]["error"] == 0
    assert ids["python_version"]["status"] == "ok"
    assert ids["dependencies"]["status"] == "ok"
    assert ids["config"]["status"] == "ok"
    assert ids["databases"]["status"] == "ok"
    assert ids["llm_endpoint"]["status"] == "skip"
    assert ids["environment"]["status"] == "warn"  # desarrollo avisa


def test_doctor_detects_bad_config_and_corrupt_db(tmp_path):
    from core.ops.doctor import run_doctor
    root = _minimal_project(tmp_path)
    (root / "data" / "rota.db").write_bytes(b"esto no es una base sqlite")
    report = run_doctor(project_root=root, config=_doctor_cfg(port=99999), environ={})
    ids = {c["id"]: c for c in report["checks"]}
    assert report["ok"] is False
    assert ids["config"]["status"] == "error"
    assert ids["databases"]["status"] == "error"


def test_doctor_llm_unreachable_is_warn_not_error(tmp_path):
    from core.ops.doctor import run_doctor
    root = _minimal_project(tmp_path)
    report = run_doctor(project_root=root, config=_doctor_cfg(), environ={},
                        check_llm=True, llm_timeout=0.5)
    ids = {c["id"]: c for c in report["checks"]}
    assert ids["llm_endpoint"]["status"] in ("warn", "ok")
    assert report["summary"]["error"] == 0


def test_main_doctor_and_version_cli():
    version = subprocess.run([sys.executable, "main.py", "--version"],
                             cwd=ROOT, capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=60)
    assert version.returncode == 0, version.stderr
    assert "10.7.0" in version.stdout

    doctor = subprocess.run([sys.executable, "main.py", "--doctor", "--json"],
                            cwd=ROOT, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=120)
    assert doctor.returncode == 0, doctor.stderr
    report = json.loads(doctor.stdout)
    assert report["ok"] is True
    assert {c["id"] for c in report["checks"]} >= {"config", "databases", "dependencies"}


def test_main_refuses_invalid_config_without_starting():
    import os
    env = dict(os.environ, JARVIS_PORT="no-es-numero")
    result = subprocess.run([sys.executable, "main.py"], cwd=ROOT, env=env,
                            capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=60)
    assert result.returncode == 2
    assert "puerto" in result.stderr.lower()


# --------------------------------------------------------------- HTTP endpoints

def test_healthz_readyz_and_request_id_header():
    from fastapi.testclient import TestClient
    from backend.main import app

    with TestClient(app, base_url="http://127.0.0.1") as client:
        live = client.get("/healthz")
        assert live.status_code == 200
        assert live.json()["status"] == "ok"
        assert live.json()["edition"] == "production"

        ready = client.get("/readyz")
        assert ready.status_code == 200
        assert ready.json()["components"]["databases"] is True

        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["edition"] == "production"
        assert health.json()["environment"] in ("development", "production")
        assert health.headers.get("x-request-id")

        echoed = client.get("/healthz", headers={"X-Request-ID": "trace-cliente-1"})
        assert echoed.headers.get("x-request-id") == "trace-cliente-1"

        caps = client.get("/api/system/capabilities")
        assert caps.status_code == 200
        assert caps.json()["edition"] == "production"
        assert caps.json()["api_token_configured"] is False


# ------------------------------------------------------------------ despliegue

def test_deployment_artifacts():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM python:3.11-slim" in dockerfile
    assert "USER jarvis" in dockerfile
    assert "HEALTHCHECK" in dockerfile and "/healthz" in dockerfile
    assert 'CMD ["python", "main.py"]' in dockerfile

    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    service = compose["services"]["jarvis"]
    assert service["ports"] == ["127.0.0.1:8000:8000"]
    assert service["restart"] == "unless-stopped"

    unit = (ROOT / "deploy" / "jarvis-h.service").read_text(encoding="utf-8")
    assert "ExecStartPre=" in unit and "--doctor" in unit
    assert "Restart=on-failure" in unit
    assert "ProtectSystem=strict" in unit

    proxy = (ROOT / "deploy" / "nginx-jarvis-h.conf.example").read_text(encoding="utf-8")
    assert "proxy_pass" in proxy and "127.0.0.1:8000" in proxy

    ci = yaml.safe_load(
        (ROOT.parent / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    steps_text = json.dumps(ci)
    assert "pytest" in steps_text and "main.py --doctor" in steps_text

    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'name = "jarvis-h"' in pyproject

    env_example = (ROOT / ".env.example").read_text(encoding="utf-8")
    for key in ("JARVIS_ENV=", "JARVIS_API_TOKEN=", "JARVIS_LOG_FORMAT="):
        assert key in env_example


def test_frontend_production_pins():
    assert "__JARVIS_API_TOKEN__" in HTML  # placeholder que el backend rellena
    assert 'name="jarvis-api-token"' in HTML
    assert "EDICIÓN PRODUCCIÓN" in HTML
    assert "BUILD 10.7.0" in HTML
    assert "jarvis-api-token" in APP_JS
    assert "X-Jarvis-Api-Token" in APP_JS
