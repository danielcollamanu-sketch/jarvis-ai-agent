"""v51 — mejora integral («mejoralo y corrige errores»): familias exactas
nuevas del modo local (media, suma de rango, MCD/mcm, raiz enesima,
fraccion de cantidad, factores encadenados, logaritmos, trig en grados,
esfera/cubo/hipotenusa, semanas con palabras, cuenta atras generica,
descuento con precio primero, alias de ciudades, negativa honesta de
divisas) y verificador que ya caza afirmaciones entre parentesis."""
from datetime import date

from core.brain.offline_fallback import offline_response as off
from core.brain.verification import ResponseVerifier


def test_offline_new_math_families():
    assert off("cual es la media de 4, 6 y 8") == "La media de 4, 6, 8 es 6."
    assert off("promedio de 10, 20 y 30") == "La media de 10, 20, 30 es 20."
    assert off("suma de los numeros del 1 al 10").endswith("es 55.")
    assert off("suma del 1 al 100").endswith("es 5050.")
    assert off("maximo comun divisor de 12 y 18").endswith("es 6.")
    assert off("minimo comun multiplo de 4 y 6").endswith("es 12.")
    assert off("cuanto es 1/3 de 90") == "1÷3 de 90 es 30."
    assert off("el doble de la mitad de 40") == "El doble de la mitad de 40 es 40."
    assert off("cuanto es 2 + 2") == "2+2 = 4."  # regresion: lo anterior sigue


def test_offline_roots_logs_trig():
    assert off("raiz cuarta de 16") == "La raíz cuarta de 16 es 2."
    assert off("raiz 5 de 32") == "La raíz 5 de 32 es 2."
    assert off("raiz cuadrada de 9") == "La raíz cuadrada de 9 es 3."  # v46 intacto
    assert "no es un número real" in off("raiz cuarta de -16")
    assert off("logaritmo de 100") == "El logaritmo de 100 es 2."
    assert off("seno de 90 grados") == "El seno de 90 grados es 1."
    assert "no está definida" in off("tangente de 90 grados")


def test_offline_geometry_new():
    assert off("area de una esfera de radio 3").startswith("El área de la esfera de radio 3 es 113.")
    assert off("volumen de una esfera de radio 3").startswith("El volumen de la esfera de radio 3 es 113.")
    assert off("area de un cubo de lado 4") == "El área del cubo de lado 4 es 96."
    assert off("volumen de un cubo de lado 4") == "El volumen del cubo de lado 4 es 64."  # v47 intacto
    assert off("hipotenusa de un triangulo rectangulo de lados 3 y 4").endswith("es 5.")


def test_offline_dates_weeks_and_countdown():
    semana = off("dentro de una semana que dia sera")
    assert semana and "semana" in semana
    dos = off("hace dos semanas que dia fue")
    assert dos and "Hace 2 semana" in dos
    hoy = date.today()
    fin = date(hoy.year, 12, 31)
    dias = (fin - hoy).days
    respuesta = off("cuantos dias faltan para el 31 de diciembre")
    assert respuesta and f"Faltan {dias} día(s)" in respuesta


def test_offline_discount_currency_and_city_aliases():
    esperado = "El 10% de descuento de 80 es 8; el precio final sería 72."
    assert off("cuanto cuesta algo de 80 con un 10% de descuento") == esperado
    assert off("cuesta 80 con un descuento del 10%") == esperado
    # divisas: jamás una tasa inventada (negativa honesta, sin números falsos)
    divisas = off("convierte 100 dolares a euros")
    assert divisas and "tipos de cambio" in divisas and "inventar" in divisas
    # alias de ciudades (v47: sin alias respondía que no conocía la zona)
    assert off("que hora es en Tokyo").startswith("En Tokio son las")
    assert off("que hora es en Pekin").startswith("En Pekín son las")
    assert off("que hora es en Beijing").startswith("En Pekín son las")


def test_verifier_parenthetical_arithmetic_claim():
    v = ResponseVerifier()
    assert v.audit("d", "La suma es 7 (3 + 4 = 8).")["issues"] == ["arithmetic_claim_mismatch"]
    assert v.audit("d", "La suma es 7 (3 + 4 = 7).")["issues"] == []
    assert v.audit("d", "2 + 2 = 5")["issues"] == ["arithmetic_claim_mismatch"]
    assert v.audit("d", "2 + 2 = 4")["issues"] == []
    assert v.audit("d", "En 2024 hubo 10 + 2 = 12 casos.")["issues"] == []
