"""v47 — segunda pasada integral («mejoralo» otra vez): hora en ciudades,
geometría y descuentos offline, afirmaciones temporales recomputadas por el
verificador, búsqueda de memoria sin ruido, skip-link accesible, HEAD en la
raíz y CHANGELOG al día."""
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEEKDAYS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio",
          "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def _off(text):
    from core.brain.offline_fallback import offline_response
    return offline_response(text)


def test_city_time_uses_the_requested_city():
    from zoneinfo import ZoneInfo
    london = _off("que hora es en Londres")
    assert london and london.startswith("En Londres son las ")
    assert re.search(r"son las \d{2}:\d{2}", london)
    expected = datetime.now(ZoneInfo("Asia/Tokyo")).strftime("%H:%M")
    tokyo = _off("que hora es en Tokio")
    assert tokyo and f"son las {expected}" in tokyo


def test_city_time_unknown_city_is_honest_and_future_time_intact():
    unknown = _off("que hora es en Marte")
    assert unknown and "No tengo la zona horaria" in unknown
    future = _off("hora en 5 horas")
    assert future and "Serán las" in future


def test_geometry_offline():
    assert _off("area de un circulo de radio 5") == "El área del círculo de radio 5 es 78.539816."
    assert _off("circunferencia de un circulo de radio 1") == \
        "La circunferencia del círculo de radio 1 es 6.283185."
    assert _off("area de un cuadrado de lado 6") == "El área del cuadrado de lado 6 es 36."
    assert _off("perimetro de un cuadrado de lado 6") == "El perímetro del cuadrado de lado 6 es 24."
    assert _off("diagonal de un cuadrado de lado 2") == "La diagonal del cuadrado de lado 2 es 2.828427."
    assert _off("area de un rectangulo de base 4 y altura 3") == \
        "El área del rectángulo de base 4 y altura 3 es 12."
    assert _off("area de un triangulo de base 4 y altura 3") == \
        "El área del triángulo de base 4 y altura 3 es 6."
    assert _off("volumen de un cubo de lado 3") == "El volumen del cubo de lado 3 es 27."


def test_discount_phrases_offline():
    expected = "El 20% de descuento de 150 es 30; el precio final sería 120."
    assert _off("cuanto es el 20% de descuento de 150") == expected
    assert _off("descuento del 20% en 150") == expected
    assert _off("precio con 15% de descuento de 200") == \
        "El 15% de descuento de 200 es 30; el precio final sería 170."
    assert _off("el 15% de 200") == "El 15% de 200 es 30."  # sin regresión


def test_verifier_recomputes_weekday_claims():
    from core.brain.verification import ResponseVerifier
    verifier = ResponseVerifier()
    wrong = WEEKDAYS[(datetime.now().weekday() + 2) % 7]
    right = WEEKDAYS[datetime.now().weekday()]
    bad = verifier.audit("que dia es hoy", f"Hoy es {wrong}")
    assert "weekday_claim_mismatch" in bad["issues"]
    assert "temporal_recompute" in bad["independent_checks"]
    good = verifier.audit("que dia es hoy", f"Hoy es {right}")
    assert "weekday_claim_mismatch" not in good["issues"]


def test_verifier_recomputes_date_and_time_claims():
    from core.brain.verification import ResponseVerifier
    verifier = ResponseVerifier()
    bad_date = verifier.audit("fecha", "Hoy es 1 de enero de 1999")
    assert "date_claim_mismatch" in bad_date["issues"]
    now = datetime.now()
    good_date = verifier.audit("fecha", f"Hoy es {now.day} de {MONTHS[now.month - 1]} de {now.year}")
    assert "date_claim_mismatch" not in good_date["issues"]
    bad_time = (now.replace(tzinfo=timezone.utc) + timedelta(hours=5)).strftime("%H:%M")
    assert "time_claim_mismatch" in verifier.audit("hora", f"Son las {bad_time}")["issues"]
    assert "time_claim_mismatch" not in verifier.audit("hora", f"Son las {now:%H:%M}")["issues"]


def test_memory_get_facts_ignores_stopword_noise(tmp_path):
    from core.memory.memory_engine import MemoryEngine
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    memory.add_fact("el cielo es azul y sereno", confidence=0.9)
    memory.add_fact("hablamos sobre recetas de cocina", confidence=0.95)
    results = memory.get_facts("que sabes sobre el cielo")
    assert results == ["el cielo es azul y sereno"]


def test_memory_remember_deduplicates_normalized_variants(tmp_path):
    from core.memory.memory_engine import MemoryEngine
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    first = memory.remember_explicit_message("Prefiero que me expliques paso a paso.")
    assert first
    again = memory.remember_explicit_message("prefiero que me expliques paso a paso")
    assert again  # devuelve el texto como siempre…
    saved = [f for f in memory.list_facts(10) if "paso a paso" in f["fact"]]
    assert len(saved) == 1  # …pero sin duplicar la fila


def test_root_route_accepts_head():
    from backend.main import app
    root_routes = [r for r in app.routes if getattr(r, "path", None) == "/"]
    assert root_routes and any("HEAD" in getattr(r, "methods", set()) for r in root_routes)


def test_skip_link_present_and_styled():
    html = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")
    assert 'class="skip-link" href="#user-input"' in html
    css = (ROOT / "frontend/static/style.css").read_text(encoding="utf-8")
    assert ".skip-link" in css and ".skip-link:focus" in css


def test_changelog_covers_recent_versions():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "v47" in changelog and "v46" in changelog and "v45" in changelog
    assert "VALIDATION.txt" in changelog
