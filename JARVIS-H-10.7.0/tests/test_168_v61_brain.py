"""v61: cerebro offline potenciado — 19 familias nuevas + multi-intención.

Conocimiento verificable (capitales, elementos, planetas, sinónimos,
conjugación, historia, sílabas, IMC, semana ISO, recuperación de
hechos), matemáticas nuevas (cuadráticas con palabras, sistemas,
varianza, combinatoria, logaritmos, progresiones, volúmenes, ángulos),
conversiones de velocidad/presión/energía/datos, respuesta en dos
partes con separadores explícitos y verificador de conocimiento y de
unidades nuevas (falsos marcados, verdaderos limpios).
"""

from core.brain.offline_fallback import offline_response as off
from core.brain.verification import ResponseVerifier


def test_knowledge_families():
    assert off("¿Cuál es la capital de Perú?") == "La capital de Perú es Lima."
    assert "Seúl" in off("¿Cuál es la capital de Corea del Sur?")
    assert "Asia" in off("¿En qué continente está Japón?")
    assert "portugués" in off("¿Qué idioma hablan en Brasil?")
    assert "Au" in off("¿Cuál es el símbolo del oro?")
    assert "es 26" in off("¿Cuál es el número atómico del hierro?")
    assert "hierro" in off("¿Qué elemento es el Fe?")
    assert "95 lunas" in off("¿Cuántas lunas tiene Júpiter?")
    assert "0 lunas" in off("¿Cuántas lunas tiene Mercurio?")
    assert "1 luna conocida" in off("¿Cuántas lunas tiene la Tierra?")
    assert "Tierra" in off("¿Qué planeta es el tercero desde el Sol?")
    assert "alegre" in off("Sinónimo de feliz")
    assert "Antónimos de «alto»: bajo" in off("Antónimo de alto")
    assert "yo canto" in off("Conjuga cantar en presente")
    assert "tendré" in off("¿Cómo se conjuga tener en futuro?")
    assert "Apolo 11" in off("¿Qué pasó en 1969?")
    assert "Colón" in off("¿Qué pasó en 1492?")
    assert "4 sílabas" in off("¿Cuántas sílabas tiene la palabra murciélago?")
    assert "semana ISO 33" in off("¿Qué semana del año es el 15 de agosto de 2026?")
    assert "10 años" in off("¿Qué edad tenía en 2000 si nací en 1990?")
    imc = off("¿Cuál es mi IMC si peso 70 kg y mido 175 cm?")
    assert "22.9" in imc and "normal" in imc
    assert "satélite natural" in off("Háblame de la Luna")
    assert "tres corazones" in off("Cuéntame algo sobre el pulpo")
    assert "Olimpo" in off("Qué sabes de Marte")


def test_math_families():
    quad = off("Resuelve x^2 - 5x + 6 = 0")
    assert "3" in quad and "2" in quad and "discriminante 1" in quad
    worded = off("Resuelve la ecuación x al cuadrado menos 5x más 6 igual a 0")
    assert worded == quad
    system = off("Resuelve el sistema 2x + 3y = 7; x - y = 1")
    assert "x = 2" in system and "y = 1" in system
    assert "es 5" in off("Varianza de 2 4 6 8")
    assert "2.236068" in off("Desviación típica de 2 4 6 8")
    assert "120" in off("Combinaciones de 10 en 3")
    assert "30" in off("Permutaciones de 6 en 2")
    assert "es 3" in off("Logaritmo de 1000")
    assert "es 6" in off("Logaritmo en base 2 de 64")
    assert "2.995732" in off("Ln de 20")
    assert "29" in off("Término 10 de la sucesión 2 5 8 11")
    assert "113.097336" in off("Volumen de una esfera de radio 3")
    assert "62.831853" in off("Volumen de un cilindro de radio 2 y altura 5")
    assert "1.570796" in off("90 grados en radianes")
    assert "85.943669" in off("1.5 radianes en grados")


def test_new_unit_families_and_counts():
    assert "27.777778" in off("100 km/h en m/s")
    assert "14.503774" in off("1 bar en psi")
    assert "7200" in off("2 kwh en kj")
    assert "500000" in off("500 mb en kb")
    caps = off("¿Cuántas herramientas tienes?")
    assert "268 habilidades" in caps and "266 seguras" in caps


def test_multi_intent():
    both = off("¿Cuál es la capital de España?; ¿cuántas lunas tiene Saturno?")
    assert "Madrid" in both and "274" in both
    mixed = off("cuánto es 18% de 2450 y también qué hora es")
    assert "441" in mixed and "Son las" in mixed
    hist = off("¿Qué pasó en 1492? y además conjuga vivir en presente")
    assert "Colón" in hist and "yo vivo" in hist
    # el sistema con «;» no se parte: las partes sueltas no tienen respuesta
    system = off("Resuelve el sistema 2x + 3y = 7; x - y = 1")
    assert "solución del sistema" in system


def test_verifier_knowledge_and_units():
    v = ResponseVerifier()

    def flagged(text):
        audit = v.audit("pregunta", text)
        return any("mismatch" in issue for issue in audit["issues"])

    assert flagged("La capital de Francia es Londres.")
    assert flagged("El símbolo del oro es Ag.")
    assert flagged("El número atómico del hierro es 30.")
    assert flagged("100 km/h son 50 m/s.")
    assert flagged("La capital de México es Guadalajara.")
    assert not flagged("La capital de Francia es París.")
    assert not flagged("El símbolo del oro es Au (elemento 79).")
    assert not flagged("El número atómico del hierro es 26 (Fe).")
    assert not flagged("100 km/h son 27,78 m/s.")
    assert not flagged("1 bar es 14,5 psi.")
    assert not flagged("2 kwh son 7200 kj.")
    assert not flagged("La capital de España es Madrid y el símbolo del oro es Au.")
    assert not flagged("La capital de Estados Unidos es Washington D. C.")


def test_regressions_stay():
    assert off("cuánto es 6 por 7") == "6×7 = 42."
    assert off("media de 2 4 6 8") == "La media de 2, 4, 6, 8 es 5."
    assert off("La capital de Francia es") is None or "capital" in (off("La capital de Francia es") or "")


def test_decimal_desambiguado():
    from core.brain.offline_fallback import offline_response as off
    # «1010 en decimal» admite dos lecturas: se responden ambas.
    assert off("1010 en decimal") == ("1010 en binario es 10 en decimal; "
                                      "y 1010 en decimal es 1111110010 en binario.")
    # Decimal con dígitos 2-9: antes caía en silencio; ahora convierte a binario.
    assert off("255 en decimal") == "255 en decimal es 11111111 en binario."
    assert off("255 en binario") == "255 en binario es 11111111."
