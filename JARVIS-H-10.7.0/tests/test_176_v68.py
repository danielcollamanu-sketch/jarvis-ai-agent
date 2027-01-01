"""v68 — más potencia de IA y nada más: memoria con plegado de acentos,
stemming compartido, densidad IDF y recall sin ventana; verificador con
7 familias nuevas de claims recomputados; multi-intención offline con « y ».
"""
import pytest

from core.brain.offline_fallback import offline_response as off
from core.brain.verification import ResponseVerifier
from core.memory.memory_engine import MemoryEngine


def _seeded_memory(tmp_path):
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    memory.add_fact("El usuario se llama Ana García y vive en Lima, Perú")
    memory.add_fact("La mascota del usuario es un perro llamado Rocky")
    memory.add_fact("Le gusta la música criolla y el piano")
    memory.add_fact("Tiene dos hermanos menores, Luis y Marta")
    return memory


# ------------------------------------------------------------------ memoria
def test_v68_memory_accent_folding_and_stemmed_recall(tmp_path):
    memory = _seeded_memory(tmp_path)
    # Sin tilde en la consulta encuentra el hecho con tilde.
    assert any("música" in f for f in memory.get_facts("qué musica le gusta"))
    # «llamado» ya no secuestra a «se llama» (stem, no substring).
    assert memory.get_facts("¿cómo se llama el usuario?")[0].startswith(
        "El usuario se llama Ana García")
    # Singular encuentra plural y viceversa.
    assert any("hermanos menores" in f for f in memory.get_facts("su hermano mayor"))


def test_v68_memory_relevance_beats_raw_confidence(tmp_path):
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    memory.add_fact("el gato duerme mucho en el sofá", confidence=0.5)
    memory.add_fact("el gato come pescado todos los días", confidence=0.99)
    # Antes ganaba la confianza (0.99); ahora manda la relevancia (2 términos).
    assert memory.get_facts("gato duerme")[0].startswith("el gato duerme")


def test_v68_memory_unrelated_query_returns_nothing(tmp_path):
    memory = _seeded_memory(tmp_path)
    assert memory.get_facts("qué opina el usuario de la política") == []
    assert memory.search_relevant_memories("qué opina el usuario de la política") == []


def test_v68_memory_old_facts_outside_old_window_still_found(tmp_path):
    memory = _seeded_memory(tmp_path)
    with memory._connection() as conn:
        conn.executemany(
            "INSERT INTO long_term_facts(fact, source, confidence) VALUES(?,?,?)",
            [(f"Hecho de relleno {i} sobre temas varios {i}", "relleno", 0.99)
             for i in range(400)])
    # Con la ventana antigua (300) este hecho era invisible para la búsqueda.
    assert any("Ana García" in f for f in memory.get_facts("¿dónde vive Ana García?"))
    hits = memory.search_relevant_memories("¿dónde vive Ana García?", limit=3)
    assert any("Ana García" in r["text"] for r in hits)


# -------------------------------------------------------------- verificador
def _issues(draft):
    return ResponseVerifier().audit("pregunta de prueba", draft)["issues"]


@pytest.mark.parametrize("draft,issue", [
    ("El resultado es 5! = 100.", "factorial_claim_mismatch"),
    ("El factorial de 5 es 100.", "factorial_claim_mismatch"),
    ("5 km son 500 metros.", "unit_claim_mismatch"),
    ("100 °C equivalen a 200 °F.", "temperature_claim_mismatch"),
    ("XIV en números romanos es 15.", "roman_claim_mismatch"),
    ("18 es un número primo.", "prime_claim_mismatch"),
    ("17 no es primo.", "prime_claim_mismatch"),
    ("El máximo común divisor de 12 y 18 es 9.", "gcd_claim_mismatch"),
    ("El mínimo común múltiplo de 12 y 18 es 30.", "gcd_claim_mismatch"),
    ("Entre el 1 y el 10 de enero hay 5 días.", "date_interval_claim_mismatch"),
    ("El perímetro de un cuadrado de lado 5 es 15.", "geometry_claim_mismatch"),
    ("El área de un círculo de radio 2 es 10.", "geometry_claim_mismatch"),
    ("El perímetro de un rectángulo de base 3 y altura 4 es 13.", "geometry_claim_mismatch"),
])
def test_v68_verifier_catches_false_claims(draft, issue):
    assert issue in _issues(draft)


@pytest.mark.parametrize("draft", [
    "El resultado es 5! = 120.",
    "5 km son 5000 metros.",
    "100 °C equivalen a 212 °F.",
    "XIV en números romanos es 14.",
    "17 es un número primo.",
    "El máximo común divisor de 12 y 18 es 6.",
    "El mínimo común múltiplo de 12 y 18 es 36.",
    "Entre el 1 y el 28 de febrero hay 27 días.",
    "El perímetro de un cuadrado de lado 5 es 20.",
    "El área de un círculo de radio 2 es 12.57.",
    "El perímetro de un rectángulo de base 3 y altura 4 es 14.",
])
def test_v68_verifier_true_claims_stay_clean(draft):
    assert _issues(draft) == []


# ----------------------------------------------------------- multi-intención
def test_v68_multi_intent_with_y_conjunction():
    assert off("¿cuánto es 6 por 7 y cuál es la raíz cuadrada de 81?") \
        == "6×7 = 42.\n\nLa raíz cuadrada de 81 es 9."
    assert off("calcula el doble de 21 y el triple de 7") \
        == "El doble de 21 es 42.\n\nEl triple de 7 es 21."
    assert off("convierte 2 horas a minutos y 3 km a metros") \
        == "2 horas = 120 minutos.\n\n3 km = 3000 metros."
    both = off("¿qué hora es y qué día es hoy?")
    assert both is not None and "Son las" in both and "Hoy es" in both


def test_v68_multi_intent_guard_keeps_single_intents_intact():
    # «suma 5 y 3» es UNA intención: la guarda (todas las partes deben
    # responderse solas) evita partirla.
    assert off("suma 5 y 3") == "5 + 3 = 8."
    assert off("suma 5 y 3 y multiplica 4 por 2") is None
