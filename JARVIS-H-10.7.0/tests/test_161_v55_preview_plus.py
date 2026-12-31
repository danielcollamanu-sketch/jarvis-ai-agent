"""v55 — la vista previa no se cae y mas mejoras con calma.

Arreglo de la vista previa: con JARVIS_ALLOW_PREVIEW_HOSTS=1 y sin
JARVIS_HOST explicito, resolve_bind enlaza a 0.0.0.0 (si el arranque de
reinicio no trae la variable, el proxy no conectaba con loopback y la
previsualizacion no podia reiniciar). Y la CSP deja cargar las fuentes
de Google que la v54 enlazo (Anton/DM Sans/Serif): antes style-src
'self' las bloqueaba en silencio y los titulares caian a Arial Narrow.

Mejoras extra de la tanda: cumpleaños en la memoria de bolsillo con
cuenta atras, deep-links por hash (#skills-view, #memoria...), aviso
sonoro y de titulo si la respuesta llega con la pestana oculta, fechas
relativas exactas, conteo de vocales, extraccion de numeros/correos/
URLs, SHA-256, contraseñas al momento y verificador con mes numerico y
fechas imposibles («32 de 12», «30 de febrero»).
"""
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")
JS = (ROOT / "frontend/static/app.js").read_text(encoding="utf-8")


def test_resolve_bind_preview_sin_host_explicito():
    from core.settings import resolve_bind
    assert resolve_bind({}, {"JARVIS_ALLOW_PREVIEW_HOSTS": "1"}) == ("0.0.0.0", 8000)
    assert resolve_bind({}, {}) == ("127.0.0.1", 8000)
    assert resolve_bind({}, {"JARVIS_ALLOW_PREVIEW_HOSTS": "1", "JARVIS_HOST": "127.0.0.1"}) == ("127.0.0.1", 8000)
    assert resolve_bind({"app": {"host": "127.0.0.1"}}, {"JARVIS_ALLOW_PREVIEW_HOSTS": "1"}) == ("127.0.0.1", 8000)


def test_csp_permite_fuentes_de_google():
    from core.brain.tools import SAFE_AGENT_SKILLS  # noqa: F401 (import ligero de sanidad)
    from backend.main import app
    from fastapi.testclient import TestClient
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.get("/api/health")
        assert response.status_code == 200
        csp = response.headers["content-security-policy"]
        assert "style-src 'self' https://fonts.googleapis.com 'unsafe-inline'" in csp
        assert "font-src 'self' https://fonts.gstatic.com data:" in csp
        assert "object-src 'none'" in csp  # el endurecimiento sigue


def test_verifier_mes_numerico_y_fechas_imposibles():
    from core.brain.verification import ResponseVerifier
    v = ResponseVerifier()
    bad = v.audit("que dia es hoy", "Hoy es 32 de 12 de 2026.")
    assert "date_claim_mismatch" in bad["issues"]
    bad2 = v.audit("que dia es hoy", "Hoy es 30 de febrero de 2026.")
    assert "date_claim_mismatch" in bad2["issues"]
    now = datetime.now()
    good = v.audit("que dia es hoy", f"Hoy es {now.day} de {now.month} de {now.year}.")
    assert "date_claim_mismatch" not in good["issues"]


def test_offline_fechas_relativas():
    from core.brain.offline_fallback import offline_response as off, _date_phrase
    now = datetime.now()
    assert off("que fecha sera dentro de 10 dias") == f"Será el {_date_phrase(now + timedelta(days=10))}."
    assert off("suma 5 dias a hoy") == f"Será el {_date_phrase(now + timedelta(days=5))}."
    assert off("que fecha era hace 3 dias") == f"Era el {_date_phrase(now - timedelta(days=3))}."
    # El reloj de «dentro de N horas» no fue secuestrado por las fechas.
    reloj = off("que hora sera dentro de 3 horas")
    assert reloj and "Serán las" in reloj


def test_offline_extracciones_y_vocales():
    from core.brain.offline_fallback import offline_response as off
    assert off("cuenta las vocales de hola mundo") == "«hola mundo» tiene 4 vocal(es)."
    assert off("extrae los numeros de tengo 3 perros y 42 gatos") == "Números encontrados: 3, 42."
    assert off("extrae los correos de ana@example.com o luis@test.org") == (
        "Correos encontrados: ana@example.com, luis@test.org.")
    urls = off("extrae las urls de visita www.ejemplo.com o https://x.y/z")
    assert urls and "www.ejemplo.com" in urls and "https://x.y/z" in urls
    assert off("extrae los numeros de sin nada") == "No he encontrado numeros en ese texto."


def test_offline_sha256_y_contrasena():
    import hashlib
    import re
    from core.brain.offline_fallback import offline_response as off
    expected = hashlib.sha256("hola".encode("utf-8")).hexdigest()
    assert off("sha256 de hola") == f"SHA-256 de «hola»: {expected}"
    pw = off("genera una contrasena segura") or ""
    m = re.search(r": ([A-Za-z0-9!@#$%^&*()\-_=+]{16})$", pw)
    assert m, pw
    assert re.search(r"[a-z]", m.group(1)) and re.search(r"[A-Z]", m.group(1))
    assert re.search(r"\d", m.group(1)) and re.search(r"[!@#$%^&*()\-_=+]", m.group(1))
    pw20 = off("genera una contrasena de 20 caracteres") or ""
    assert re.search(r": ([A-Za-z0-9!@#$%^&*()\-_=+]{20})$", pw20), pw20


def test_frontend_hash_cumpleanos_y_aviso():
    assert "function applyHashRoute" in JS and "hashViewAliases" in JS
    assert "function birthdayHandle" in JS and "jarvisH.pocket.birthday" in JS
    assert "function estudioOnReplyDone" in JS and "document.hidden" in JS
    assert "birthdayHandle(visibleMessage) || pocketHandle" in JS
    historial = JS.count('history.replaceState')
    assert historial >= 1
    # Assets cache-busted a ?v=55 en las 4 referencias.
    assert HTML.count("?v=59") == 4 and "?v=56" not in HTML
