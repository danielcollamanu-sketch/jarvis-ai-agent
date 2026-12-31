"""v61: lote pesado — 47 skills nuevas (238/236), datasets y extensiones.

El catálogo crece de 191 a 238 habilidades (236 seguras): matemáticas
profundas, conocimiento verificable, texto avanzado, finanzas, fechas
ISO, razonamiento formal y seguridad. Las extensiones a skills
existentes (conversor con 5 grupos nuevos, analizador extended,
divisores, foco en resúmenes, pago extra en préstamos, IMC prime y
alias ln) se pinan aquí.
"""

import math

import pytest

from core.brain.tools import AGENT_EXCLUDED_SKILLS, SAFE_AGENT_SKILLS
from core.knowledge import datasets
from core.skills import v61_tools as v61
from core.skills.registry import SkillRegistry

NEW_IDS = {
    "quadratic_solver", "linear_system_2x2", "statistics_lab", "probability_tools",
    "geometry_solver", "ecuaciones_tools", "logarithm_tools", "fraction_tools", "matrix_ops",
    "country_info", "element_info", "planet_info", "historical_events", "knowledge_search",
    "syllable_counter", "verb_conjugator", "synonym_dictionary", "rhyme_finder",
    "json_summarizer", "data_histogram", "sequence_predictor",
    "iso_week", "calendar_month", "birthday_countdown",
    "port_info", "user_agent_parse",
    "ean_upc_check", "fuel_cost", "aspect_ratio_calc", "temperature_feels_like", "tip_split",
    "pomodoro_plan", "habit_streak",
    "correlation_analysis", "trend_analyzer",
    "truth_table", "bayes_calculator", "fallacy_detector",
    "flashcard_generator", "study_plan", "mental_math_drills",
    "password_generator", "password_entropy",
    "compound_growth", "savings_goal", "discount_stack",
    "tmb_calculator",
}


def _executor(skill_id):
    return SkillRegistry()._skills[skill_id].executor


def test_catalog_238_236_with_new_safe_ids():
    ids = {s["id"] for s in SkillRegistry().list_skills()}
    assert len(ids) == 268
    assert len(ids & SAFE_AGENT_SKILLS) == 266
    assert ids - SAFE_AGENT_SKILLS == set(AGENT_EXCLUDED_SKILLS)
    assert NEW_IDS <= ids
    assert NEW_IDS <= SAFE_AGENT_SKILLS
    assert len(NEW_IDS) == 47


def test_datasets_sizes_and_spot_values():
    assert len(datasets.countries()) == 113
    assert len(datasets.elements()) == 118
    assert len(datasets.planets()) == 8
    assert len(datasets.synonym_index()) == 147
    assert len(datasets.events()) == 63
    assert len(datasets.facts()) == 115
    assert datasets.find_country("peru")["capital"] == "Lima"
    assert datasets.element_by_symbol("AU")["n"] == 79
    assert datasets.element_by_name("hierro")["symbol"] == "Fe"
    assert datasets.planet_by_order(3)["name"] == "Tierra"
    assert datasets.events_by_year(1969)[0]["event"].startswith("El Apolo 11")
    assert "alegre" in datasets.find_synonyms("feliz")[1]["syn"]


def test_syllable_heuristic():
    for word, expected in [("casa", 2), ("murciélago", 4), ("poesía", 4), ("canción", 2),
                           ("biblioteca", 4), ("agua", 2), ("pingüino", 3), ("rey", 1)]:
        assert datasets.count_syllables(word) == expected, word


def test_math_skills():
    quad = v61.quadratic_solver({"a": 1, "b": -5, "c": 6})
    assert quad["roots"] == [3.0, 2.0] and quad["discriminant"] == 1.0
    system = v61.linear_system_2x2({"a1": 2, "b1": 3, "c1": 7, "a2": 1, "b2": -1, "c2": 1})
    assert system["x"] == 2.0 and system["y"] == 1.0
    stats = v61.statistics_lab({"values": [2, 4, 6, 8]})
    assert stats["mean"] == 5.0 and stats["variance_population"] == 5.0
    assert v61.probability_tools({"operation": "combinations", "n": 10, "r": 3})["result"] == 120
    sphere = v61.geometry_solver({"shape": "esfera", "radio": 3})
    assert math.isclose(sphere["measures"]["volumen"], 4 / 3 * math.pi * 27, rel_tol=1e-6)
    prog = v61.algebra_tools({"operation": "progression_term", "kind": "aritmetica",
                               "first": 2, "ratio_or_difference": 3, "n": 10})
    assert prog["term"] == 29.0
    log = v61.logarithm_tools({"operation": "log", "value": 1000, "base": 10})
    assert log["result"] == 3.0
    frac = v61.fraction_tools({"operation": "add", "first_numerator": 1, "first_denominator": 2,
                                "second_numerator": 1, "second_denominator": 3})
    assert (frac["numerator"], frac["denominator"]) == (5, 6)
    det = v61.matrix_ops({"operation": "determinant", "matrix": [[1, 2], [3, 4]]})
    assert det["determinant"] == -2.0
    with pytest.raises(ValueError):
        v61.matrix_ops({"operation": "inverse", "matrix": [[1, 2], [2, 4]]})


def test_knowledge_skills():
    assert v61.country_info({"query": "Japón"})["capital"] == "Tokio"
    assert v61.element_info({"query": "Au"})["number"] == 79
    assert v61.element_info({"query": "26"})["name"] == "hierro"
    planet = v61.planet_info({"query": "Júpiter"})
    assert planet["moons_known"] == 95
    assert v61.planet_info({"query": "3"})["name"] == "Tierra"
    hist = v61.historical_events({"year": 1492})
    assert "Colón" in hist["events"][0]
    found = v61.knowledge_search({"query": "pulpo"})
    assert "tres corazones" in found["text"]
    with pytest.raises(ValueError):
        v61.country_info({"query": "Narnia"})


def test_text_skills():
    syl = v61.syllable_counter({"text": "El murciélago duerme"})
    assert syl["total_syllables"] == 1 + 4 + 2  # el(1) + murciélago(4) + duerme(2)
    conj = v61.verb_conjugator({"verb": "tener", "tense": "futuro"})
    assert conj["forms"][0]["form"] == "tendré"
    conj2 = v61.verb_conjugator({"verb": "cantar", "tense": "presente"})
    assert conj2["forms"][3]["form"] == "cantamos"
    syn = v61.synonym_dictionary({"word": "feliz"})
    assert "alegre" in syn["synonyms"] and "triste" in syn["antonyms"]
    rhymes = v61.rhyme_finder({"word": "casa", "type": "asonante",
                                "candidates": ["plaza", "rana", "perro", "mesa"]})
    assert set(rhymes["matches"]) == {"plaza", "rana"}


def test_data_date_network_skills():
    summ = v61.json_summarizer({"text": "{\"a\": [1, 2, {\"b\": true}]}"})
    assert summ["root_type"] == "dict" and summ["largest_list"] == 3
    hist = v61.data_histogram({"values": [1, 2, 2, 3], "bins": 2})
    assert sum(b["count"] for b in hist["bins"]) == 4
    seq = v61.sequence_predictor({"values": [3, 5, 7, 11, 13]})
    assert seq["next_terms"][:1] == [17]
    week = v61.iso_week({"date": "2026-08-15"})
    assert week["iso_week"] == 33 and week["weekday"] == "sábado"
    cal = v61.calendar_month({"year": 2026, "month": 8})
    assert "Agosto" in cal["calendar"]
    bday = v61.birthday_countdown({"month": 8, "day": 15, "reference_date": "2026-08-01"})
    assert bday["days_until"] == 14
    assert v61.port_info({"port": 443})["service"] == "https"
    assert v61.port_info({"service": "ssh"})["port"] == 22
    ua = v61.user_agent_parse({"user_agent": "Mozilla/5.0 (Windows NT 10.0) AppleWebKit/537.36 Chrome/120 Safari/537.36 Edg/120"})
    assert ua["browser_hint"] == "Edge" and ua["os_hint"] == "Windows"


def test_util_productivity_analysis_skills():
    ean = v61.ean_upc_check({"code": "4006381333931"})
    assert ean["valid"] is True and ean["format"] == "EAN-13"
    bad = v61.ean_upc_check({"code": "4006381333932"})
    assert bad["valid"] is False
    assert v61.aspect_ratio_calc({"width": 1920, "height": 1080})["simplified"] == "16:9"
    chill = v61.temperature_feels_like({"temperature_c": -5, "wind_kmh": 30})
    assert chill["feels_like_c"] < -5
    tip = v61.tip_split({"bill": 90, "tip_percent": 10, "people": 3})
    assert tip["per_person"] == 33.0
    pomo = v61.pomodoro_plan({"tasks": [{"name": "Informe", "minutos": 30}],
                               "focus_minutes": 25, "break_minutes": 5, "start_time": "09:00"})
    assert pomo["blocks"][0]["end"] == "09:25" and len(pomo["blocks"]) == 3
    streak = v61.habit_streak({"dates": ["2026-08-01", "2026-08-02", "2026-08-03"], "today": "2026-08-04"})
    assert streak["current_streak"] == 3 and streak["longest_streak"] == 3
    corr = v61.correlation_analysis({"x_values": [1, 2, 3], "y_values": [2, 4, 6]})
    assert corr["pearson_r"] == 1.0
    trend = v61.trend_analyzer({"values": [10, 12, 14]})
    assert trend["slope"] == 2.0 and trend["next_prediction"] == 16.0


def test_reasoning_education_security_finance_health():
    table = v61.truth_table({"expression": "(p ∧ q) → r"})
    assert len(table["rows"]) == 8 and table["is_tautology"] is False
    taut = v61.truth_table({"expression": "p → p"})
    assert taut["is_tautology"] is True
    bayes = v61.bayes_calculator({"prior_a": 0.01, "likelihood_b_given_a": 0.95,
                                   "likelihood_b_given_not_a": 0.05})
    assert bayes["posterior_a_given_b"] == pytest.approx(0.161017, abs=1e-5)
    fall = v61.fallacy_detector({"text": "Todo el mundo sabe que eso funciona, no necesitas pruebas"})
    assert any(f["fallacy"] == "apelación al pueblo" for f in fall["possible_fallacies"])
    cards = v61.flashcard_generator({"items": [{"question": "¿Capital de Perú?", "answer": "Lima"}]})
    assert cards["count"] == 1
    plan = v61.study_plan({"subject": "Historia", "exam_date": "2026-09-01", "hours_per_day": 2,
                            "topics": ["Tema 1", "Tema 2"], "today": "2026-08-01"})
    assert plan["days_available"] == 31
    drills1 = v61.mental_math_drills({"operation": "suma", "count": 3, "seed": 7})
    drills2 = v61.mental_math_drills({"operation": "suma", "count": 3, "seed": 7})
    assert drills1 == drills2
    gen = v61.password_generator({"length": 20})
    assert len(gen["password"]) == 20
    pron = v61.password_generator({"length": 12, "pronounceable": True})
    assert len(pron["password"]) == 12
    weak = v61.password_entropy({"password": "abc"})
    assert weak["strength"] == "muy débil"
    growth = v61.compound_growth({"principal": 1000, "annual_rate_percent": 6,
                                   "years": 10, "monthly_contribution": 100})
    assert growth["final"] > growth["contributed"] and growth["interest_earned"] > 0
    goal = v61.savings_goal({"target": 5000, "current": 1200, "monthly_contribution": 250})
    assert goal["months_needed"] == 16
    stack = v61.discount_stack({"price": 200, "discounts_percent": [20, 10], "tax_percent": 21})
    assert stack["final_price"] == 174.24  # 200 → 160 → 144 → +21 % = 174,24
    tmb = v61.tmb_calculator({"weight_kg": 70, "height_cm": 175, "age": 35,
                               "sex": "hombre", "activity": "moderado"})
    assert tmb["bmr_kcal"] == 1624.0 and tmb["tdee_kcal"] == 2517.0


def test_extended_existing_skills():
    unit = _executor("unit_converter")
    out = unit({"value": 100, "from": "km/h", "to": "m/s"})
    assert out["category"] == "speed" and abs(out["converted"] - 27.777778) < 1e-5
    out2 = unit({"value": 1, "from": "bar", "to": "psi"})
    assert out2["category"] == "pressure" and abs(out2["converted"] - 14.503774) < 1e-4
    out3 = unit({"value": 90, "from": "grados", "to": "radianes"})
    assert out3["category"] == "angle" and abs(out3["converted"] - math.pi / 2) < 1e-9

    analyzer = _executor("text_analyzer")
    ext = analyzer({"text": "La casa es grande. La casa tiene un jardín grande.",
                    "mode": "extended"})
    assert ext["unique_words"] < ext["words"] and ext["syllables_estimate"] > 0

    calc = _executor("calculator")
    assert abs(calc({"expression": "ln(e)"})["value"] - 1.0) < 1e-9

    ints = _executor("integer_tools")
    divs = ints({"operation": "divisors", "value": 28})
    assert divs["divisors"] == [1, 2, 4, 7, 14, 28]

    summary = _executor("summarize_text")
    long_text = ("El gato duerme todo el día en el sofá. "
                 "La energía solar crece en la región cada año. "
                 "La energía solar es barata y limpia hoy. "
                 "El sofá del gato es viejo y blando.")
    foc = summary({"text": long_text, "sentences": 1, "focus": "energía solar"})
    assert "energía solar" in foc["summary"].lower()
    assert foc["focus_terms"] == ["energía", "solar"]

    loan = _executor("loan_schedule")
    with_extra = loan({"principal": 10000, "annual_rate_percent": 6, "months": 60,
                        "extra_monthly_payment": 100})
    assert with_extra["months_saved"] > 0 and with_extra["interest_saved"] > 0

    bmi = _executor("bmi_calculator")
    res = bmi({"weight_kg": 70, "height_m": 1.75})
    assert res["bmi_prime"] == round(res["bmi"] / 25, 2)
