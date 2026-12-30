"""v41: tu idea + supervisión — opciones y procesamiento mejores.

Pedido: «agarra mi idea + la tuya y mejora más las opciones, el
procesamiento de la IA y todas las herramientas». Cambios:

- Procesamiento sin modelo (offline): porcentajes, días entre dos
  fechas (también escritas), edad calculada y hora futura/pasada;
  aritmética en lenguaje natural («6 x 7», «12 por 3 más 5»).
- Observador v41: opciones en caliente (intervalo, retención,
  máximo de muestras, consumo total del sistema como opción
  separada) y patrones guardados como RECUERDO solo con tu
  aprobación (fuente «observador»); al detenerlo avisa en
  NOTIFICACIONES si recopiló muestras.
- Barrido real de las 190 herramientas: todas responden con su
  ejemplo (186 directas + monitor/tareas con dependencias +
  web_search degradando con mensaje claro sin clave).
"""
import re
import time
from datetime import date
from pathlib import Path

from core.brain.offline_fallback import offline_response
from core.ops.background_observer import BackgroundObserver, ObserverStore

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend" / "templates" / "index.html").read_text(encoding="utf-8")
JS = (ROOT / "frontend" / "static" / "app.js").read_text(encoding="utf-8")


# ------------------------------------------------------------------ offline

def test_offline_percentages_without_model():
    assert offline_response("cuánto es el 15% de 200") == "El 15% de 200 es 30."
    assert offline_response("200 más el 10 por ciento") == "200 + el 10% = 220."
    assert offline_response("200 menos el 10%") == "200 − el 10% = 180."
    assert offline_response("qué porcentaje es 50 de 200") == "50 es el 25% de 200."


def test_offline_days_between_dates():
    iso = offline_response("cuántos días hay entre 2026-01-01 y 2026-01-15")
    assert iso and "14 día(s)" in iso
    written = offline_response("cuántos días hay entre el 1 de enero y el 15 de enero de 2026")
    assert written and "14 día(s)" in written
    assert offline_response("días entre el 5 de marzo de 1990 y el 6 de marzo de 1990") \
        and "1 día(s)" in offline_response("días entre el 5 de marzo de 1990 y el 6 de marzo de 1990")


def test_offline_age_and_future_time():
    today = date.today()
    born = date(1990, 3, 5)
    years = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
    reply = offline_response("cuántos años tengo si nací el 5 de marzo de 1990")
    assert reply and f"Tienes {years} años" in reply
    future = offline_response("qué hora será dentro de 90 minutos")
    assert future and re.search(r"Serán las \d{2}:\d{2}", future)
    past = offline_response("qué hora era hace 2 horas")
    assert past and re.search(r"las \d{2}:\d{2}", past)


def test_offline_natural_arithmetic_and_current_counts():
    assert offline_response("cuánto es 6 x 7") == "6×7 = 42."
    assert offline_response("cuánto es 6 por 7") == "6×7 = 42."
    assert offline_response("calcula 12 por 3 más 5") == "12×3+5 = 41."
    tools = offline_response("¿cuántas herramientas tienes?")
    assert tools and "191 habilidades" in tools and "189 seguras" in tools
    assert "186" not in tools and "(v28)" not in (tools or "")
    version = offline_response("qué versión eres") or ""
    assert "10.7.0" in version and "(v41)" in version and "(v28)" not in version


# ----------------------------------------------------------------- observador

def test_observer_system_metrics_and_hot_options(tmp_path):
    store = ObserverStore(tmp_path / "obs.db")
    now = time.time()
    store.record(now, "code.exe", 10, 500, system_cpu_percent=40.0, system_mem_percent=55.0)
    store.record(now + 30, "code.exe", 10, 500, system_cpu_percent=60.0, system_mem_percent=65.0)
    insights = store.insights()
    assert insights["system"]["samples"] == 2
    assert insights["system"]["avg_cpu_percent"] == 50.0
    assert insights["system"]["avg_mem_percent"] == 60.0

    obs = BackgroundObserver({"background_observer": {"enabled": True, "interval_seconds": 30}},
                             db_path=tmp_path / "o.db", sampler=lambda: {"process": "x.exe"})
    status = obs.update_options(interval_seconds=5, retention_days=9999,
                                max_rows=50, system_metrics=True)
    assert status["interval_seconds"] == 10          # mínimo acotado
    assert status["retention_days"] == 365           # máximo acotado
    assert status["max_rows"] == 100                 # mínimo acotado
    assert status["system_metrics_enabled"] is True
    obs.update_options(system_metrics=False)
    assert obs.status()["system_metrics_enabled"] is False  # apagar = no se anota más


def test_observer_options_api_csrf_and_clamps():
    from fastapi.testclient import TestClient
    from backend.main import app
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.post("/api/observer/options", json={"interval_seconds": 45}).status_code == 403
        page = client.get("/")
        token = re.search(r'<meta name="jarvis-token" content="([^"]+)"', page.text).group(1)
        headers = {"X-Jarvis-Token": token}
        ok = client.post("/api/observer/options", headers=headers, json={
            "interval_seconds": 45, "retention_days": 365, "max_rows": 100000,
            "system_metrics": True})
        assert ok.status_code == 200
        body = ok.json()
        assert body["interval_seconds"] == 45
        assert body["system_metrics_enabled"] is True
        # restaurar valores del config (los tests no deben alterar tu equipo)
        client.post("/api/observer/options", headers=headers, json={
            "interval_seconds": 30, "retention_days": 30, "max_rows": 5000,
            "system_metrics": False})


def test_observer_frontend_v41_wired():
    assert 'id="observer-options"' in HTML  # contenedor (sin handler propio)
    for element_id in ("opt-observer-interval", "opt-observer-retention",
                       "opt-observer-maxrows", "opt-observer-sysmetrics", "btn-observer-options",
                       "observer-learn-select", "btn-observer-learn", "observer-learn-status"):
        assert f'id="{element_id}"' in HTML, element_id
        assert f"$('{element_id}')" in JS, element_id
    assert "/api/observer/options" in JS
    # el recuerdo se guarda SOLO tras tu botón, con fuente «observador»
    assert "/api/memory/facts" in JS and "source: 'observador'" in JS
    assert "GUARDAR COMO RECUERDO" in HTML
    assert "/api/memory/facts" in JS
