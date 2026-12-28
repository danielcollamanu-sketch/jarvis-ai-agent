"""v40: observador en segundo plano SUPERVISADO.

Pedido: «mientras minimizo, que observe y aprenda, que se auto-mejore
y que controle partes de la PC si se lo pido». Implementado con las
reglas del propio proyecto (opt-in doble, local, sin espiar):

- Exige ``background_observer.enabled`` en config Y botón explícito
  con CSRF (como el listener de voz). Nunca autoarranca.
- Anota solo el nombre del proceso en primer plano + consumo, en
  ``data/background_observer.db`` (local, con retención acotada).
- Nunca: capturas de pantalla, teclas, títulos de ventana, audio,
  red, ni autoeditar código. La auto-mejora sigue el flujo de
  AUTOEVOLUCIÓN con aprobación humana (sin cambios); el control del
  PC sigue limitado a zonas autorizadas con confirmación por acción.
"""
import re
import time
from pathlib import Path

from core.ops.background_observer import BackgroundObserver, ObserverStore

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend" / "templates" / "index.html").read_text(encoding="utf-8")
JS = (ROOT / "frontend" / "static" / "app.js").read_text(encoding="utf-8")
OBSERVER_SRC = (ROOT / "core" / "ops" / "background_observer.py").read_text(encoding="utf-8")


def _fake_sampler():
    return {"process": "fake-app.exe", "cpu_percent": 12.5, "mem_mb": 320.0}


def test_store_records_insights_and_purges(tmp_path):
    store = ObserverStore(tmp_path / "obs.db")
    now = time.time()
    for _ in range(3):
        store.record(now, "chrome.exe", 10, 500)
    store.record(now + 60, "code.exe", 20, 800)
    insights = store.insights()
    assert insights["total"] == 4
    assert insights["top_apps"][0]["process"] == "chrome.exe"
    assert insights["top_apps"][0]["samples"] == 3
    assert insights["first_seen"] <= now
    assert store.purge() == 4
    assert store.count() == 0
    assert store.insights()["total"] == 0


def test_store_retention_days_and_max_rows(tmp_path):
    store = ObserverStore(tmp_path / "obs.db")
    store.record(0, "viejo.exe", retention_days=0, max_rows=0)
    store.record(time.time(), "nuevo.exe", retention_days=1, max_rows=0)
    assert store.count() == 1  # el de hace días se purgó al insertar
    for i in range(5):
        store.record(time.time() + i, f"app{i}.exe", retention_days=0, max_rows=3)
    assert store.count() == 3  # nunca pasa del máximo


def test_observer_needs_config_and_explicit_start(tmp_path):
    off = BackgroundObserver({"background_observer": {"enabled": False}},
                               db_path=tmp_path / "o.db", sampler=_fake_sampler)
    status = off.status()
    assert status["enabled_by_config"] is False
    assert status["requires_explicit_start"] is True
    assert status["auto_starts"] is False
    assert status["state"] == "stopped"
    try:
        off.start()
        raise AssertionError("sin config ON no debe arrancar")
    except RuntimeError as exc:
        assert "background_observer.enabled" in str(exc)


def test_observer_privacy_invariants_fixed_in_status(tmp_path):
    obs = BackgroundObserver({"background_observer": {"enabled": True}},
                               db_path=tmp_path / "o.db", sampler=_fake_sampler)
    status = obs.status()
    assert status["screen_capture"] is False
    assert status["keystrokes"] is False
    assert status["window_titles"] is False
    assert status["audio"] is False
    assert status["network_upload"] is False
    assert status["self_edits_code"] is False


def test_observer_source_has_no_spy_apis():
    for forbidden in ("GetAsyncKeyState", "ImageGrab", "pynput", "mss",
                      "screenshot", "GetWindowText", "requests.post",
                      "urlopen", "socket"):
        assert forbidden not in OBSERVER_SRC, forbidden


def test_observer_collect_once_and_thread_lifecycle(tmp_path):
    obs = BackgroundObserver(
        {"background_observer": {"enabled": True, "interval_seconds": 10}},
        db_path=tmp_path / "o.db", sampler=_fake_sampler)
    record = obs.collect_once()
    assert record["process"] == "fake-app.exe"
    assert obs.store.count() == 1
    obs.start()
    deadline = time.time() + 4
    while time.time() < deadline and obs.store.count() < 2:
        time.sleep(0.05)
    assert obs.store.count() >= 2
    assert obs.status()["running"] is True
    obs.stop()
    assert obs.status()["state"] == "stopped"
    purged = obs.purge()
    assert purged["purged"] >= 2
    assert obs.store.count() == 0


def _headers(client):
    page = client.get("/")
    token = re.search(r'<meta name="jarvis-token" content="([^"]+)"', page.text).group(1)
    return {"X-Jarvis-Token": token}


def test_observer_api_requires_config_and_csrf():
    from fastapi.testclient import TestClient
    from backend.main import app
    with TestClient(app, base_url="http://127.0.0.1") as client:
        status = client.get("/api/observer/status")
        assert status.status_code == 200
        body = status.json()
        assert body["enabled_by_config"] is False  # config del repo: apagado
        assert body["state"] == "stopped"
        assert body["screen_capture"] is False and body["keystrokes"] is False
        # sin token CSRF no se inicia nada
        assert client.post("/api/observer/start").status_code == 403
        # con token pero con la config apagada: error claro, no arranca
        denied = client.post("/api/observer/start", headers=_headers(client))
        assert denied.status_code == 400
        assert "background_observer.enabled" in denied.json()["detail"]
        # purgar sí funciona con token y deja el almacén a cero
        purged = client.post("/api/observer/purge", headers=_headers(client))
        assert purged.status_code == 200
        assert client.get("/api/observer/insights").json()["total"] == 0


def test_observer_frontend_panel_wired_and_honest():
    for element_id in ("observer-status", "observer-insights", "btn-observer-start",
                       "btn-observer-stop", "btn-observer-refresh", "btn-observer-purge"):
        assert f'id="{element_id}"' in HTML, element_id
        assert f"$('{element_id}')" in JS, element_id
    for endpoint in ("/api/observer/status", "/api/observer/start",
                     "/api/observer/stop", "/api/observer/insights", "/api/observer/purge"):
        assert endpoint in JS
    # el panel dice la verdad: opt-in, local, sin pantallas/teclas/audio
    assert "OPT-IN" in HTML
    assert "background_observer.enabled: true" in HTML
    assert "Sin capturas de pantalla, sin teclas, sin micrófono" in HTML
    # la auto-mejora sigue exigiendo aprobación humana
    assert "nunca se reescribe solo" in HTML
    assert "solo se aplican tras tu aprobación" in HTML
    # el arranque pide confirmación (nada silencioso)
    assert "app que tengas en primer plano" in JS
    # la documentación de guardarraíles existe
    assert (ROOT / "docs" / "BACKGROUND_OBSERVER_V40.md").is_file()
