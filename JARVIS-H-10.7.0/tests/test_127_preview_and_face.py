"""v21: live-preview enablement without weakening defaults.

- _build_trusted_hosts: loopback only by default; env extras explicit;
  *.e2b.app preview subdomains only with JARVIS_ALLOW_PREVIEW_HOSTS=1.
- SecurityHeadersMiddleware: DENY/'none' by default; SAMEORIGIN/'self'
  only under the same explicit opt-in (Arena embeds the UI in an iframe).
- Sketch fidelity: AI icon (favicon + TV face), face caption explaining
  autonomous expressions, SEGUNDO PLANO in the top bar, herramientas first.
- main.py: loopback default preserved (JARVIS_HOST overrides).
"""
from pathlib import Path

from fastapi import FastAPI
from starlette.testclient import TestClient

from backend.main import SecurityHeadersMiddleware, _build_trusted_hosts

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")
MAIN_PY = (ROOT / "main.py").read_text(encoding="utf-8")


def _mini_app() -> FastAPI:
    app = FastAPI()

    @app.get("/")
    def root():
        return {"ok": True}

    return app


# ------------------------------------------------------------------ trusted hosts

def test_trusted_hosts_default_loopback_only():
    assert _build_trusted_hosts({}) == ["127.0.0.1", "localhost"]
    assert _build_trusted_hosts({"JARVIS_ALLOW_PREVIEW_HOSTS": "0"}) == ["127.0.0.1", "localhost"]


def test_trusted_hosts_env_extras_and_preview_opt_in():
    hosts = _build_trusted_hosts({"JARVIS_ALLOWED_HOSTS": "mi-pc.local, 10.0.0.5"})
    assert hosts == ["127.0.0.1", "localhost", "mi-pc.local", "10.0.0.5"]
    preview = _build_trusted_hosts({"JARVIS_ALLOW_PREVIEW_HOSTS": "1"})
    assert preview[-1] == "*.e2b.app"


def test_trusted_host_middleware_accepts_preview_subdomain_only_when_enabled():
    from starlette.middleware.trustedhost import TrustedHostMiddleware

    preview_app = TrustedHostMiddleware(_mini_app(), allowed_hosts=_build_trusted_hosts({"JARVIS_ALLOW_PREVIEW_HOSTS": "1"}))
    ok = TestClient(preview_app, base_url="http://8000-abc123.e2b.app", raise_server_exceptions=False)
    assert ok.get("/").status_code == 200

    strict_app = TrustedHostMiddleware(_mini_app(), allowed_hosts=_build_trusted_hosts({}))
    blocked = TestClient(strict_app, base_url="http://8000-abc123.e2b.app", raise_server_exceptions=False)
    assert blocked.get("/").status_code == 400


# ------------------------------------------------------------------ framing headers

def test_framing_denied_by_default(monkeypatch):
    monkeypatch.delenv("JARVIS_ALLOW_PREVIEW_HOSTS", raising=False)
    client = TestClient(SecurityHeadersMiddleware(_mini_app()), raise_server_exceptions=False)
    response = client.get("/")
    assert response.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]


def test_framing_sameorigin_only_with_preview_opt_in(monkeypatch):
    monkeypatch.setenv("JARVIS_ALLOW_PREVIEW_HOSTS", "1")
    client = TestClient(SecurityHeadersMiddleware(_mini_app()), raise_server_exceptions=False)
    response = client.get("/")
    assert response.headers["x-frame-options"] == "SAMEORIGIN"
    assert "frame-ancestors 'self'" in response.headers["content-security-policy"]
    assert "object-src 'none'" in response.headers["content-security-policy"]


# ------------------------------------------------------------------ sketch fidelity

def test_ai_icon_and_face_caption_present():
    assert 'href="/static/jarvis_h_icon.png"' in HTML  # favicon / AI icon
    assert "Expresión según su emoción y personalidad" in HTML  # sketch annotation
    assert 'id="showrunner-face"' in HTML


def test_top_bar_herramientas_and_segundo_plano():
    # Boceto: barra superior con herramientas a la izquierda y el botón de
    # segundo plano en la esquina superior derecha (antes de la vista chat).
    assert HTML.index('id="btn-goto-background"') < HTML.index('id="chat-view"')
    assert HTML.index("tool-launcher") < HTML.index('id="chat-container"')


def test_main_py_loopback_by_default_env_override():
    # v25: host/puerto se resuelven en core.settings.resolve_bind (env >
    # YAML > 127.0.0.1:8000) y la validación de producción vive allí;
    # main.py solo consume esas piezas y añade --doctor/--version.
    settings_py = (ROOT / "core" / "settings.py").read_text(encoding="utf-8")
    assert "resolve_bind" in MAIN_PY
    assert 'os.environ.get("JARVIS_HOST")' not in MAIN_PY
    assert '"127.0.0.1:8000"' in settings_py or '127.0.0.1' in settings_py
    assert "validate_runtime_config" in MAIN_PY
    assert "--doctor" in MAIN_PY
