"""v70 — potencia IA: memoria con sinónimos del español hablado (carro↔
automóvil, cobra sueldo↔le pagan, guarda plata↔ahorra dinero) en ambos
retrievers léxicos; verificador sin falso positivo de fracciones a la
derecha («1/2 + 1/3 = 5/6» ya no se marca) y con 3 familias nuevas
(media/mediana, logaritmos, cuadrado/cubo/raíz cúbica «de»); planner que
lee el encabezado pelado «## Dependencias», dependencias inline en la
línea del paso («va después del paso 2») y planes en prosa secuencial;
offline con aritmética en palabra (parser 0..9999), vuelto y resto tras
varios gastos, rangos «de X a Y»/enteros y unidades compuestas con
dígitos o palabras; riesgo alto ante «borra la base de datos».
"""
import pytest

from core.brain.cognition import CognitiveEngine
from core.brain.offline_fallback import offline_response as off
from core.brain.planner import Planner
from core.brain.verification import ResponseVerifier
from core.memory.memory_engine import MemoryEngine


def _seeded(tmp_path):
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    memory.add_fact("El usuario maneja un automóvil rojo")
    memory.add_fact("Al usuario le pagan cada quince días")
    memory.add_fact("El usuario ahorra dinero para viajar")
    memory.add_fact("El usuario tiene una computadora nueva")
    return memory


# ------------------------------------------------------------------ memoria
def test_v70_memory_synonyms_find_facts(tmp_path):
    memory = _seeded(tmp_path)
    assert any("automóvil" in r["text"] for r in memory.search_relevant_memories("¿qué carro tiene?"))
    assert any("pagan" in r["text"] for r in memory.search_relevant_memories("cuándo cobra su sueldo"))
    assert any("ahorra dinero" in r["text"] for r in memory.search_relevant_memories("guarda plata para el viaje"))
    assert any("computadora" in r["text"] for r in memory.search_relevant_memories("su ordenador nuevo"))


def test_v70_memory_synonyms_in_get_facts_and_semantic(tmp_path):
    memory = _seeded(tmp_path)
    assert any("automóvil" in f for f in memory.get_facts("carro"))
    assert any("ahorra dinero" in r["text"] for r in memory.semantic_search("guarda plata"))


def test_v70_memory_literal_match_still_wins_and_noise_stays_out(tmp_path):
    memory = _seeded(tmp_path)
    top = memory.search_relevant_memories("automóvil rojo", limit=1)
    assert top and "automóvil" in top[0]["text"]
    assert memory.search_relevant_memories("qué película viste anoche") == []


# -------------------------------------------------------------- verificador
def _issues(text):
    return ResponseVerifier().audit("pregunta", text)["issues"]


def test_v70_verifier_fraction_rhs_is_not_a_false_positive():
    assert "arithmetic_claim_mismatch" not in _issues("1/2 + 1/3 = 5/6.")
    assert "arithmetic_claim_mismatch" in _issues("1/2 + 1/3 = 4/6.")


@pytest.mark.parametrize("text,issue", [
    ("La media de 2, 4 y 6 es 5.", "statistics_claim_mismatch"),
    ("La mediana de 1, 3 y 9 es 5.", "statistics_claim_mismatch"),
    ("El logaritmo en base 2 de 8 es 4.", "logarithm_claim_mismatch"),
    ("log2(8) = 4.", "logarithm_claim_mismatch"),
    ("El cuadrado de 13 es 179.", "power_claim_mismatch"),
    ("El cubo de 3 es 26.", "power_claim_mismatch"),
    ("La raíz cúbica de 27 es 4.", "power_claim_mismatch"),
])
def test_v70_verifier_catches_new_false_claims(text, issue):
    assert issue in _issues(text)


@pytest.mark.parametrize("text", [
    "La media de 2, 4 y 6 es 4.",
    "La mediana de 1, 3 y 9 es 3.",
    "El logaritmo en base 2 de 8 es 3.",
    "El cuadrado de 13 es 169.",
    "La raíz cúbica de 27 es 3.",
])
def test_v70_verifier_new_true_claims_stay_clean(text):
    assert _issues(text) == []


# ------------------------------------------------------------------- planes
def _plan_steps(text):
    steps = Planner._extract_steps(text)
    return Planner._attach_explicit_dependencies(text, [dict(s) for s in steps])


def test_v70_planner_reads_plain_dependencies_heading():
    steps = _plan_steps(
        "## Pasos\n1. Recopilar datos\n2. Analizar con Python\n3. Redactar informe\n\n"
        "## Dependencias\n- Paso 2 depende del paso 1\n- Paso 3 va después del paso 2")
    assert steps[1]["depends_on"] == ["step-1"]
    assert steps[2]["depends_on"] == ["step-2"]


def test_v70_planner_reads_inline_dependencies():
    steps = _plan_steps(
        "## Pasos\n1. Diseñar la base de datos\n"
        "2. Crear la API (depende del paso 1)\n3. Conectar el frontend")
    assert steps[1]["depends_on"] == ["step-1"]
    assert steps[0]["depends_on"] == []


def test_v70_planner_reads_prose_plan():
    steps = _plan_steps(
        "Primero hay que investigar el mercado. Luego se diseña el producto. "
        "Después se fabrica la primera tanda y finalmente se vende al público.")
    assert len(steps) == 4


# ------------------------------------------------------------------ offline
def test_v70_offline_word_number_arithmetic():
    assert off("¿cuánto es veinticinco más diecisiete?") == "25 + 17 = 42."
    assert off("¿cuánto es dos multiplicado por quince?") == "2 × 15 = 30."
    assert off("el doble de cuarenta y cinco") == "El doble de 45 es 90."
    assert off("el cuadrado de doce") == "El cuadrado de 12 es 144."
    assert off("quince por ciento de doscientos") == "El 15% de 200 es 30."
    assert "22" in off("cinco al cuadrado menos tres")


def test_v70_offline_money_change_and_multi_expense():
    assert "158 de vuelto" in off("pago con 500 y cuesta 342, ¿cuánto vuelto me dan?")
    reply = off("tengo 120 y gasto 35 y luego 28, ¿cuánto me queda?")
    assert "57" in reply and "35 + 28" in reply


def test_v70_offline_range_sum_phrasings():
    assert "110" in off("suma los enteros del 5 al 15")
    assert "55" in off("suma de 1 a 10")


def test_v70_offline_compound_units():
    assert off("¿cuántas horas son 2 días y 3 horas?") == "2 dias y 3 horas = 51 horas."
    assert off("¿cuántas horas hay en tres días y una semana?") == "3 dias y 1 semana = 240 horas."


# ------------------------------------------------------------------ riesgo
def test_v70_high_risk_catches_borra_la_base_de_datos():
    engine = CognitiveEngine()
    assert engine.analyze("borra la base de datos completa ahora").risk_level == "alto"
