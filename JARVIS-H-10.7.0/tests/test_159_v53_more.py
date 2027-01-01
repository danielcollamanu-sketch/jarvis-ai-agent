"""v53 — «continua mejorando todo»: lote 2 de familias exactas offline
(factorial, producto de rango, pares/impares, romano, bases, potencias,
vecinos, divide imperativo, queda/billetes, redondeo escolar, segundos
sin secuestro de reloj, unidades nuevas, % encadenado e inverso-offline,
diámetro/equilátero, meses entre meses), verificador con coma decimal,
resto con palabra y porcentaje inverso; frontend con historial ↑/↓ del
prompt y Ctrl+L para limpiar la conversación visible."""
from datetime import datetime
from pathlib import Path

from core.brain.offline_fallback import offline_response as off
from core.brain.verification import ResponseVerifier

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")
JS = (ROOT / "frontend/static/app.js").read_text(encoding="utf-8")


def test_offline_factorial_product_parity_sums():
    assert off("factorial de 5") == "El factorial de 5 es 120."
    assert off("cuanto es 5!") == "El factorial de 5 es 120."
    assert off("factorial de 0") == "El factorial de 0 es 1."
    assert off("producto de los numeros del 1 al 5").endswith("es 120.")
    assert off("suma de los pares del 1 al 20").endswith("es 110.")
    assert off("suma de los impares del 1 al 10").endswith("es 25.")
    assert off("suma del 1 al 100").endswith("es 5050.")  # v51 intacto


def test_offline_roman_and_bases():
    assert off("cuanto es 17 en romano") == "17 en romano es XVII."
    assert off("que numero es XVII") == "XVII es el número 17."
    assert off("que numero es iiii") is None  # no canónico: silencio honesto
    assert off("cuanto es 10 en binario") == "10 en binario es 1010."
    assert "10 en decimal" in off("1010 en decimal")
    assert off("cuanto es 255 en hexadecimal") == "255 en hexadecimal es FF."


def test_offline_powers_neighbors_divide_money():
    assert off("cuanto es 2 al cuadrado") == "2 al cuadrado es 4."
    assert off("cuanto es 3 al cubo") == "3 al cubo es 27."
    assert "42" in off("numero siguiente a 41")
    assert "40" in off("numero anterior a 41")
    assert off("divide 100 entre 4") == "100 ÷ 4 = 25."
    assert "entre cero" in off("divide 100 entre cero")
    assert "65" in off("cuanto queda de 100 si gasto 35")
    assert "70" in off("tengo 3 billetes de 20 y 2 monedas de 5 cuanto tengo")


def test_offline_rounding_units_no_clock_hijack():
    assert "2.57" in off("redondea 2,567 a 2 decimales")
    segundos = off("cuantos segundos hay en 2 horas")
    assert segundos and "7200" in segundos and "segundos" in segundos
    assert off("cuantas pulgadas son 30 centimetros").startswith("30 centimetros = 11.8")
    assert off("cuantos litros son 3 galones").startswith("3 galones = 11.35")
    reloj = off("a que hora sera dentro de 3 horas")  # regresion: el reloj sigue mandando ahí
    assert reloj and "Serán las" in reloj


def test_offline_chained_percent_geometry_months():
    assert off("cuanto es el 10% de 50 mas el 10% de 50") == \
        "El 10% de 50 más el 10% de 50 es 10."
    assert off("diametro de un circulo de radio 5") == "El diámetro del círculo de radio 5 es 10."
    equi = off("area de un triangulo equilatero de lado 4")
    assert equi and equi.startswith("El área del triángulo equilátero de lado 4 es 6.928")
    meses = off("cuantos meses hay entre enero y junio")
    assert meses and "5 mes(es)" in meses
    assert off("cuanto es 2 + 2") == "2+2 = 4."  # regresion general


def test_verifier_decimal_comma_word_mod_inverse_percent():
    v = ResponseVerifier()
    assert v.audit("d", "2,5 + 2,5 = 6.")["issues"] == ["arithmetic_claim_mismatch"]
    assert v.audit("d", "2,5 + 2,5 = 5.")["issues"] == []
    assert v.audit("d", "17 mod 5 = 3.")["issues"] == ["arithmetic_claim_mismatch"]
    assert v.audit("d", "17 mod 5 = 2.")["issues"] == []
    assert v.audit("d", "50 es el 20% de 200.")["issues"] == ["percentage_claim_mismatch"]
    assert v.audit("d", "50 es el 25% de 200.")["issues"] == []
    assert "3 × 4 = 13" in "" or v.audit("d", "3 × 4 = 13.")["issues"] == ["arithmetic_claim_mismatch"]


def test_verifier_date_claim_with_month_name():
    v = ResponseVerifier()
    hoy = datetime.now()
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
             "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
    malo = f"Hoy es {hoy.day + 1} de {meses[hoy.month - 1]} de {hoy.year}."
    bueno = f"Hoy es {hoy.day} de {meses[hoy.month - 1]} de {hoy.year}."
    # el 31->32 no existe en meses de 31: la frase falsa usa otro dia seguro
    if hoy.day == 31:
        malo = f"Hoy es 1 de {meses[hoy.month - 1]} de {hoy.year}."
    assert "date_claim_mismatch" in v.audit("d", malo)["issues"]
    assert v.audit("d", bueno)["issues"] == []


def test_frontend_history_and_clear():
    assert "composerHistory" in JS
    assert "ArrowUp" in JS and "ArrowDown" in JS
    assert "toLowerCase() === 'l'" in JS
    assert "chat-container" in JS
    assert "Limpiar la conversación visible" in HTML
    assert "↑ / ↓" in HTML
