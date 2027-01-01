"""v67 — potencia y procesamiento de la IA (nada más): ranking ponderado
por campo + IDF con stemming español, familias offline nuevas (listas,
divisores, primos, palíndromos, media ponderada, duraciones, años,
residuo explícito, semana con palabra, vocales, resumen extractivo),
temperatura a 2 decimales y complejidad con preguntas profundas.
"""
import pytest

from core.brain.llm_manager import LLMManager
from core.brain.offline_fallback import offline_response as off
from core.brain.tools import SAFE_AGENT_SKILLS
from core.skills.registry import SkillRegistry


def _top(query_variable, allowed=True, limit=5):
    registry = SkillRegistry()
    ranked = registry.rank_skills(query_variable,
                                  allowed_ids=SAFE_AGENT_SKILLS if allowed else None,
                                  limit=limit)
    return [row["skill_id"] for row in ranked]


# ------------------------------------------------------------------ ranking
def test_v67_ranking_pins_still_hold():
    assert _top("investiga las novedades actuales de Japón")[0] == "web_search"
    assert _top("calcula el área y suma estos números")[0] == "calculator"
    assert _top("audita los estados y transiciones de un videojuego")[0] \
        == "game_state_machine_audit"


def test_v67_ranking_measured_misses_fixed():
    # Cada consulta fallaba top-1 en la sonda previa a v67 (272 skills).
    assert _top("crea una contraseña segura de 16 caracteres")[0] == "password_generator"
    assert _top("programa un temporizador de 5 minutos")[0] == "interval_timer"
    assert _top("cuáles son mis habilidades más usadas")[0] == "usage_insights"
    assert _top("qué hora es en Tokio ahora mismo")[0] == "timezone_convert"
    assert _top("genera el índice de este documento markdown")[0] == "markdown_toc"
    assert _top("convierte el número 255 a hexadecimal")[0] == "base_convert"
    assert _top("audita la seguridad de este proyecto")[0] == "project_integrity_audit"
    assert _top("extrae el dominio de esta URL https://www.ejemplo.com/ruta")[0] == "url_inspector"
    assert _top("detecta si este texto contiene datos personales")[0] == "text_redact"


def test_v67_stemming_and_accent_folding():
    tokens = SkillRegistry._tokens
    assert "password" in tokens("contraseña")
    # «usadas» y «uso» canonicalizan al mismo token (expansión → usage → stem).
    assert tokens("usadas") == tokens("uso")
    assert "skill" in tokens("habilidades usadas")
    assert tokens("dirección") == tokens("direccion") == {"direccion"}
    assert tokens("calcula el área") == {"calculator"}
    # Determinismo: misma consulta, mismo orden (pin de caché v15).
    assert _top("investiga novedades de la luna") == _top("investiga novedades de la luna")


def test_v67_web_search_beats_local_knowledge_for_news_intent():
    ranked = _top("busca información reciente sobre Marte", limit=3)
    assert ranked[0] == "web_search"
    assert ranked.index("web_search") < ranked.index("knowledge_search")


# ------------------------------------------------------- offline: listas
def test_v67_offline_list_operations():
    assert off("ordena estos números de menor a mayor: 5, 2, 9, 1, 7") \
        == "Ordenados de menor a mayor: 1, 2, 5, 7, 9."
    assert off("ordena de mayor a menor: 3, 1, 4") == "Ordenados de mayor a menor: 4, 3, 1."
    assert off("ordena alfabéticamente: casa, mesa, zorro") \
        == "Ordenadas alfabéticamente: casa, mesa, zorro."
    assert off("¿cuál es el mayor número de esta lista: 4, 19, 2, 33?") == "El mayor es 33."
    assert off("elimina los duplicados de esta lista: 1, 2, 2, 3, 3, 4") \
        == "Sin duplicados: 1, 2, 3, 4 (quedan 4 de 6 elementos)."
    # Sin lista explícita no se inventa nada.
    assert off("ordena alfabéticamente esta lista de palabras") is None


# ------------------------------------------------------- offline: números
def test_v67_offline_number_families():
    assert off("¿cuántos divisores tiene el número 36?") \
        == "36 tiene 9 divisor(es): 1, 2, 3, 4, 6, 9, 12, 18, 36."
    assert off("¿cuántos divisores tiene el 0?") \
        == "El 0 tiene infinitos divisores: todo entero distinto de cero lo divide."
    assert off("¿cuál es el siguiente número primo después del 100?") \
        == "El siguiente número primo después de 100 es 101."
    assert off("¿cuál es el primo siguiente a 100?") \
        == "El siguiente número primo después de 100 es 101."
    assert off("calcula la media ponderada de 8 con peso 2 y 10 con peso 3") \
        == "La media ponderada es 9.2 (8×2 + 10×3 = 46 / 5)."
    assert off("media ponderada de 5 con peso 0 y 7 con peso 0") \
        == "No se puede calcular: la suma de los pesos es cero."
    assert off("divide 100 entre 8 y dime el residuo") == "100 entre 8 = 12 con residuo 4."
    assert off("¿cuál es el residuo de dividir 100 entre 8?") == "100 entre 8 = 12 con residuo 4."
    assert off("divide 100 entre 0 y dime el residuo").startswith(
        "No se puede calcular el resto al dividir entre cero")
    assert off("¿cuántos segundos hay en una semana?") == "1 semana = 604800 segundos."


def test_v67_offline_words_time_years_and_money():
    assert off("¿cuántas letras tiene la palabra murciélago?") \
        == "«murcielago» tiene 10 letras."
    assert off("¿la palabra reconocer es un palíndromo?") \
        == "Sí: «reconocer» es un palíndromo (se lee igual al revés)."
    assert off("¿cuánto tiempo hay entre las 9:15 y las 17:45?") \
        == "Hay 8 hora(s) y 30 minuto(s) entre las 9:15 y las 17:45."
    assert off("¿cuánto tiempo hay entre las 23:00 y las 1:30?") \
        == "Hay 2 hora(s) y 30 minuto(s) entre las 23:00 y las 1:30 (contado hasta el día siguiente)."
    assert off("¿cuántos años hay entre 1990 y 2026?") == "Entre 1990 y 2026 hay 36 años."
    assert off("si compro 3 cuadernos a 4 soles cada uno, ¿cuánto pago en total?") \
        == "3 × 4 = 12 soles («cuadernos» a 4 soles cada uno)."
    assert off("¿cuántas vocales tiene la frase hola mundo cruel?") \
        == "«hola mundo cruel» tiene 6 vocal(es)."


# ------------------------------------------------------- offline: resumen
def test_v67_offline_summary_is_extractive_and_honest():
    text = ("La ciudad amaneció con niebla. Los pájaros cantaban en los tejados mojados. "
            "La ciudad siguió dormida bajo la niebla hasta el mediodía.")
    assert off(f"resume este texto: {text}") \
        == "Resumen extractivo (1 frase): «La ciudad siguió dormida bajo la niebla hasta el mediodía.»"
    one = "el gato dormía en el tejado mientras la lluvia caía sobre la ciudad durante toda la noche sin parar ni un minuto"
    assert off(f"resume en una frase: {one}") == f"El texto ya es una sola frase: «{one}»"
    # Sin payload suficiente: silencio honesto, nunca relleno.
    assert off("resumen de: uno dos tres") is None


# ------------------------------------------------------- regresiones pin
def test_v67_offline_regressions_unchanged():
    assert off("el resto de 10 entre 3") == "El resto de dividir 10 entre 3 es 1."
    assert off("resto de dividir 17 entre 5") == "El resto de dividir 17 entre 5 es 2."
    assert off("divide 100 entre 4") == "100 ÷ 4 = 25."
    assert off("¿Cuántos segundos hay en 2 horas?") == "2 horas = 7200 segundos."
    assert off("cuenta las vocales de hola mundo") == "«hola mundo» tiene 4 vocal(es)."
    assert off("la media de 2, 4, 6") == "La media de 2, 4, 6 es 4."
    assert off("cuanto son 100 grados celsius en fahrenheit") == "100 °C = 212 °F."
    # v67: decimales de temperatura a 2 cifras (antes 22.222222).
    assert off("convierte 72 grados Fahrenheit a Celsius") == "72 °F = 22.22 °C."


# ------------------------------------------------------- complejidad
def test_v67_complexity_deep_short_questions_score_higher():
    manager = object.__new__(LLMManager)
    assert manager.estimate_complexity("") == 0.0
    assert manager.estimate_complexity("hola") < 0.05
    deep = manager.estimate_complexity("Explica cómo funciona la computación cuántica")
    assert deep > 0.20
    why = manager.estimate_complexity("¿Por qué el cielo es azul?")
    assert why > manager.estimate_complexity("hola")
    complex_ = ("analiza y compara la arquitectura paso a paso con ventajas y "
                "desventajas detalladamente " * 3)
    assert manager.estimate_complexity(complex_) > 0.35
