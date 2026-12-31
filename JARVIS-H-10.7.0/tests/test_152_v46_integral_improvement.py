"""v46 — mejora integral («mejoralo»): offline con palabras, verificador con
JSON/porcentajes, memoria sin duplicados y con decaimiento en la búsqueda,
frontend sin innerHTML interpolado, foco visible y LEEME de instalación."""
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEEKDAYS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def _off(text):
    from core.brain.offline_fallback import offline_response
    return offline_response(text)


def test_offline_division_by_zero_is_explained_not_silent():
    for phrase in ("100 dividido entre 0", "100/0", "10 mod 0", "100 dividido entre cero"):
        result = _off(phrase)
        assert result and "entre cero" in result, phrase


def test_offline_word_operators():
    assert _off("10 modulo 3") == "10%3 = 1."
    assert _off("10 mod 3") == "10%3 = 1."
    assert _off("resto de 10 entre 3") == "El resto de dividir 10 entre 3 es 1."  # v58: formato resto (ya no depende de entre->%)
    assert _off("2 elevado a 10") == "2^10 = 1024."
    assert _off("3 a la potencia 3") == "3^3 = 27."
    assert _off("20 dividido entre 4") == "20÷4 = 5."


def test_offline_verbal_fractions_and_roots():
    assert _off("la mitad de 84") == "La mitad de 84 es 42."
    assert _off("el doble de 21") == "El doble de 21 es 42."
    assert _off("el triple de 7") == "El triple de 7 es 21."
    assert _off("un tercio de 90") == "Un tercio de 90 es 30."
    assert _off("un cuarto de 100") == "Un cuarto de 100 es 25."
    assert _off("raiz cuadrada de 144") == "La raíz cuadrada de 144 es 12."
    assert _off("raiz cubica de 27") == "La raíz cúbica de 27 es 3."
    assert "no es un número real" in _off("raiz cuadrada de -4")


def test_offline_relative_days():
    ahead = _off("dentro de 3 dias que dia es")
    expected = (datetime.now() + timedelta(days=3))
    assert ahead and WEEKDAYS[expected.weekday()] in ahead and str(expected.year) in ahead
    behind = _off("hace 2 dias que dia fue")
    past = (datetime.now() - timedelta(days=2))
    assert behind and WEEKDAYS[past.weekday()] in behind
    assert _off("que dia sera dentro de 5 dias")
    assert _off("que dia fue hace 4 dias")


def test_offline_days_between_not_hijacked_by_word_operators():
    result = _off("cuantos dias hay entre el 2024-01-01 y el 2024-01-10")
    assert result and "hay 9 día(s)" in result


def test_verifier_parses_json_fences():
    from core.brain.verification import ResponseVerifier
    verifier = ResponseVerifier()
    broken = verifier.audit("datos", "```json\n{\"a\": 1,}\n```")
    assert "generated_json_invalid" in broken["issues"]
    assert "json_parse" in broken["independent_checks"]
    valid = verifier.audit("datos", "```json\n{\"a\": 1}\n```")
    assert "generated_json_invalid" not in valid["issues"]
    assert "json_parse" in valid["independent_checks"]


def test_verifier_recomputes_percentage_claims():
    from core.brain.verification import ResponseVerifier
    verifier = ResponseVerifier()
    wrong = verifier.audit("cuanto es el 20% de 150", "El 20% de 150 es 28")
    assert "percentage_claim_mismatch" in wrong["issues"]
    assert "percentage_recompute" in wrong["independent_checks"]
    right = verifier.audit("cuanto es el 20% de 150", "El 20% de 150 es 30")
    assert "percentage_claim_mismatch" not in right["issues"]


def test_memory_add_fact_deduplicates_and_keeps_max_confidence(tmp_path):
    from core.memory.memory_engine import MemoryEngine
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    memory.add_fact("el cielo es azul", confidence=0.7)
    memory.add_fact("el cielo es azul", confidence=0.9)
    memory.add_fact("El cielo es azul.", confidence=0.8)
    memory.add_fact("el mar es verde", confidence=0.6)
    facts = memory.list_facts(10)
    assert len(facts) == 2
    cielo = [f for f in facts if "cielo" in f["fact"]]
    assert len(cielo) == 1 and cielo[0]["confidence"] == 0.9


def test_memory_dedup_refreshes_recency(tmp_path):
    from core.memory.memory_engine import MemoryEngine
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    memory.add_fact("la puerta esta cerrada", confidence=0.8)
    with memory._connection() as conn:
        conn.execute("UPDATE long_term_facts SET created_at=datetime('now','-800 days')")
    before = memory.list_facts(1)[0]["created_at"]
    memory.add_fact("La puerta esta cerrada.", confidence=0.8)
    after = memory.list_facts(1)[0]
    assert after["created_at"] > before
    assert len(memory.list_facts(10)) == 1


def test_memory_search_applies_age_decay(tmp_path):
    from core.memory.memory_engine import MemoryEngine
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    assert memory._age_decay(None) == 0.0
    assert memory._age_decay("2999-01-01T00:00:00Z") == 0.0
    assert memory._age_decay("2000-01-01T00:00:00Z") == 0.3
    memory.add_fact("la ventana vieja estaba abierta", confidence=0.99)
    with memory._connection() as conn:
        conn.execute(
            "UPDATE long_term_facts SET created_at=datetime('now','-800 days') "
            "WHERE fact LIKE '%ventana vieja%'")
    memory.add_fact("la ventana nueva esta abierta", confidence=0.85)
    results = memory.search_relevant_memories("ventana abierta")
    assert results[0]["text"].startswith("la ventana nueva")


def test_frontend_observer_options_built_via_dom():
    js = (ROOT / "frontend/static/app.js").read_text(encoding="utf-8")
    assert "document.createElement('option')" in js
    assert "o.texto}</option>" not in js
    assert "o.valor.replace" not in js


def test_frontend_focus_visible_covers_data_cards():
    css = (ROOT / "frontend/static/style.css").read_text(encoding="utf-8")
    assert "[data-view]:focus-visible" in css
    assert "[data-tool]:focus-visible" in css
    assert "[data-lab]:focus-visible" in css


def test_installation_readme_exists_and_is_accurate():
    leeme = ROOT / "LEEME_INSTALACION.txt"
    assert leeme.is_file()
    content = leeme.read_text(encoding="utf-8")
    assert "pip install -r requirements.txt" in content
    assert "127.0.0.1:8000" in content
    assert "--doctor" in content
