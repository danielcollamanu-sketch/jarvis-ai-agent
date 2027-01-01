"""v69 — potencia IA: aprendizaje declarativo ampliado (mascotas, familia,
estudios, gustos, cumpleaños, correo, medidas…), clasificación cognitiva
con señales nuevas (poemas a creative, ecuaciones a study, «explica cómo
funciona» a study), parseo de planes tolerante a prosa envolvente y comas
finales (sin relajar duplicados/NaN), y nuevas familias offline (álgebra
lineal, propina, IVA incluido, trabajo inverso, meta, meses con año y la
corrección de «días y medio»).
"""
import pytest

from core.brain.cognition import CognitiveEngine
from core.brain.llm_manager import LLMManager
from core.brain.offline_fallback import offline_response as off
from core.memory.memory_engine import MemoryEngine


def _memory(tmp_path):
    return MemoryEngine(str(tmp_path / "memory.db"))


# ------------------------------------------------------- aprendizaje v69
def test_v69_learns_pet_and_relative_names(tmp_path):
    memory = _memory(tmp_path)
    assert memory.learn_from_message("mi perro se llama Rocky") == [
        "La mascota del usuario (perro) se llama Rocky"]
    assert memory.learn_from_message("mi hermana se llama Marta") == [
        "La hermana del usuario se llama Marta"]


def test_v69_learns_work_studies_and_birthday(tmp_path):
    memory = _memory(tmp_path)
    learned = memory.learn_from_message(
        "trabajo en una municipalidad de Lima y estudio medicina")
    assert "El usuario trabaja en una municipalidad de Lima" in learned
    assert "El usuario estudia medicina" in learned
    assert memory.learn_from_message("mi cumpleaños es el 12 de agosto") == [
        "El cumpleaños del usuario es el 12 de agosto"]
    assert memory.learn_from_message("soy estudiante de derecho") == [
        "El usuario es estudiante de derecho"]


def test_v69_learns_likes_dislikes_and_negation_guard(tmp_path):
    memory = _memory(tmp_path)
    assert memory.learn_from_message("me gusta mucho el fútbol") == [
        "Al usuario le gusta el fútbol"]
    assert memory.learn_from_message("odio las arañas") == [
        "El usuario detesta las arañas"]
    # «no me gusta…» NO debe registrarse como gusto.
    assert memory.learn_from_message("no me gusta el reguetón") == []


def test_v69_learns_contact_and_body_measurements(tmp_path):
    memory = _memory(tmp_path)
    learned = memory.learn_from_message(
        "mi correo es ana.trabajo@example.com y mido 1.80 y peso 70 kilos")
    assert "El correo del usuario es ana.trabajo@example.com" in learned
    assert "El usuario mide 1.80 m" in learned
    assert "El usuario pesa 70 kilos" in learned


def test_v69_learns_family_marital_and_goals(tmp_path):
    memory = _memory(tmp_path)
    assert memory.learn_from_message("tengo una hija de 8 años") == [
        "El usuario tiene una hija de 8 años"]
    assert "El usuario está casado" in memory.learn_from_message(
        "estoy casado y tengo dos hijos")
    assert memory.learn_from_message("quiero aprender japonés") == [
        "El usuario quiere aprender japonés"]


def test_v69_origin_cut_at_pero_and_nearby_city(tmp_path):
    memory = _memory(tmp_path)
    learned = memory.learn_from_message("soy de Arequipa pero vivo en Lima")
    assert "El usuario es de Arequipa" in learned
    assert "El usuario vive en Lima" in learned
    assert not any("pero vivo" in fact for fact in learned)
    assert memory.learn_from_message("vivo cerca de Miraflores") == [
        "El usuario vive cerca de Miraflores"]


def test_v69_learning_still_ignores_episodes_and_secrets(tmp_path):
    memory = _memory(tmp_path)
    assert memory.learn_from_message("hoy fui al mercado y compré frutas") == []
    learned = memory.learn_from_message("me llamo Ana y mi api_key=abc123456")
    assert learned == ["El usuario se llama Ana"]
    assert not any("api_key" in f for f in memory.get_facts("api_key"))


# ---------------------------------------------------------- clasificación
def test_v69_classifies_poems_and_jokes_as_creative():
    engine = CognitiveEngine()
    assert engine.analyze("escribe un poema sobre la luna").task_type == "creative"
    assert engine.analyze("write a poem about the moon").task_type == "creative"
    assert engine.analyze("cuéntame un chiste").task_type == "creative"


def test_v69_classifies_equations_as_study():
    engine = CognitiveEngine()
    profile = engine.analyze("resuelve la ecuación 2x + 3 = 11")
    assert profile.task_type == "study"


def test_v69_explain_how_it_works_is_study_not_planning():
    engine = CognitiveEngine()
    profile = engine.analyze("Explica cómo funciona la fotosíntesis paso a paso")
    assert profile.task_type == "study"


def test_v69_classification_regressions_stay():
    engine = CognitiveEngine()
    assert engine.analyze("¿cómo recorro una lista en Python?").task_type == "coding"
    assert engine.analyze("¿cuál es la capital de Japón?").task_type == "quick"
    assert engine.analyze("haz un plan de viaje de 5 días a Cusco con itinerario").task_type == "planning"
    assert engine.analyze("hola, ¿cómo estás?").task_type == "quick"


# --------------------------------------------------------- planes JSON
_PLAN = ('{"tasks":[{"id":"a","title":"Primera","minutes":30},'
         '{"id":"b","title":"Segunda","minutes":15,"depends_on":["a"]}]}')


@pytest.mark.parametrize("raw", [
    _PLAN,
    f"```json\n{_PLAN}\n```",
    f"¡Claro! Aquí tienes el plan:\n{_PLAN}\nEspero que sirva.",
    f"Aquí va:\n```json\n{_PLAN}\n```\n¿algo más?",
    '{"tasks":[{"id":"a","title":"Primera","minutes":30,},],}',
])
def test_v69_plan_parser_accepts_tolerant_variants(raw):
    graph = LLMManager._parse_plan_json(raw)
    assert graph is not None
    assert len(graph["tasks"]) >= 1


@pytest.mark.parametrize("raw", [
    '{"tasks":[],"tasks":[]}',                       # claves duplicadas: nunca
    '{"tasks":[{"id":"a","title":"X","minutes":NaN}]}',  # constante inválida
    '{"tasks":[{"id":"a","title":"Prim',             # truncado
    "{'tasks':[{'id':'a','title':'Primera','minutes':30}]}",  # comillas simples
])
def test_v69_plan_parser_keeps_hard_guards(raw):
    assert LLMManager._parse_plan_json(raw) is None


# ------------------------------------------------------------- offline
def test_v69_offline_linear_equation_and_inequality():
    assert "x = 4" in off("despeja x: 2x + 3 = 11")
    assert "x > 5" in off("resuelve la inecuación 3x - 5 > 10")


def test_v69_offline_tip_and_vat():
    tip = off("si la cuenta es 250 y dejo el 15% de propina, ¿cuánto dejo?")
    assert tip is not None and "37.5" in tip and "287.5" in tip
    vat = off("calcula el precio con IVA 18% incluido de 200")
    assert vat is not None and "impuesto" in vat


def test_v69_offline_work_inverse_and_missing_to_target():
    work = off("si 4 trabajadores tardan 6 días, ¿cuánto tardan 8 trabajadores?")
    assert work is not None and "3 días" in work
    missing = off("¿cuánto falta para los 100 si tengo 67?")
    assert missing is not None and "33" in missing


def test_v69_offline_months_with_years_and_future_age():
    months = off("¿cuántos meses hay entre enero de 2020 y marzo de 2022?")
    assert months is not None and "26" in months
    age = off("¿qué edad tendré en 2035 si nací en 1998?")
    assert age is not None and "37 años" in age


def test_v69_offline_half_day_conversion_is_correct():
    reply = off("¿cuántas horas son 2 días y medio?")
    assert reply == "2.5 dias = 60 horas."
