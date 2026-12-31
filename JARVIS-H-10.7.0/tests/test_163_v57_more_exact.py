"""v57 — lote 3 exacto: lo que las sondas frescas encontraron en silencio.

Offline: repartos equitativos, perímetro del rectángulo, bases en
imperativo («pasa 13 a binario») y hexadecimal con letras a decimal
(«ff en decimal»), semanas/días/meses por año con convención declarada,
precio final «200 con un 15% de descuento», lados de polígonos y cuenta
atrás a una hora concreta («¿cuánto falta para las 18:00?»).
Verificador: las afirmaciones con palabras que antes se escapaban —
raíz cuadrada, potencias (2^10, «elevado a», «al cuadrado/cubo»),
«1/2 de 80 es…» y «el doble/mitad/triple de… es…»— ahora se recomputan.
Bolsillo: cancelar el próximo temporizador (con limpieza real del
setTimeout) y vaciar el bolsillo entero, más variantes de listado.
"""
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")
JS = (ROOT / "frontend/static/app.js").read_text(encoding="utf-8")


def test_offline_reparto_y_geometria():
    from core.brain.offline_fallback import offline_response as off
    assert off("reparte 100 entre 4 personas") == "Cada parte recibe 25 (reparto de 100 entre 4)."
    assert off("perimetro de un rectangulo de 5 por 3") == (
        "El perímetro del rectángulo de base 5 y altura 3 es 16.")
    # Lo que ya estaba en v47/v51/v53 sigue igual.
    assert off("perimetro de un cuadrado de lado 5") == "El perímetro del cuadrado de lado 5 es 20."
    assert off("circunferencia de un circulo de radio 2") is not None


def test_offline_bases_imperativo_y_hex():
    from core.brain.offline_fallback import offline_response as off
    assert off("pasa 13 a binario") == "13 en binario es 1101."
    assert off("13 en binario") == "13 en binario es 1101."
    assert off("ff en decimal") == "FF en hexadecimal es 255 en decimal."
    assert off("pasa FF a decimal") == "FF en hexadecimal es 255 en decimal."
    assert off("pasa 255 a hexadecimal") == "255 en hexadecimal es FF."
    assert off("1010 en decimal") == ("1010 en binario es 10 en decimal; "
                                      "y 1010 en decimal es 1111110010 en binario.")


def test_offline_ano_partes_descuento_poligonos():
    from core.brain.offline_fallback import offline_response as off
    assert off("cuantas semanas hay en 2 anos") == (
        "2 año(s) son 104 semanas (convención de 52 semanas por año).")
    assert off("cuantos dias hay en 2 anos") == (
        "2 año(s) son 730 días (convención de 365 días, sin contar bisiestos).")
    assert off("cuantos meses hay en 3 anos") == "3 año(s) son 36 meses."
    assert off("200 con 15 por ciento de descuento") == (
        "Con un 15% de descuento, 200 queda en 170 (ahorras 30).")
    assert off("cuantos lados tiene un octagono") == "Un octagono tiene 8 lados."
    assert off("cuantos lados tiene un triangulo") == "Un triangulo tiene 3 lados."
    assert off("cuantos lados tiene un romboide") is None  # fuera de tabla: no inventar


def test_offline_cuenta_atras_reloj():
    from core.brain.offline_fallback import offline_response as off
    now = datetime.now()
    target = now.replace(hour=23, minute=59, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    delta_min = int((target - now).total_seconds() // 60)
    hours, minutes = divmod(delta_min, 60)
    expected_parts = []
    if hours:
        expected_parts.append(f"{hours} hora(s)")
    if minutes:
        expected_parts.append(f"{minutes} minuto(s)")
    expected = f"Faltan {' y '.join(expected_parts)} para las 23:59."
    assert off("cuanto falta para las 23:59") == expected
    # El reloj de «dentro de N horas» sigue intacto.
    reloj = off("que hora sera dentro de 3 horas")
    assert reloj and "Serán las" in reloj


def test_verifier_palabras_matematicas():
    from core.brain.verification import ResponseVerifier
    v = ResponseVerifier()
    flagged = [
        "La raíz cuadrada de 16 es 5.",
        "2^10 = 1000.",
        "2 elevado a 3 es 9.",
        "3 al cuadrado es 6.",
        "3 al cubo es 28.",
        "1/2 de 80 es 41.",
        "El doble de 15 es 31.",
        "La mitad de 100 es 51.",
        "El triple de 7 es 22.",
    ]
    for claim in flagged:
        r = v.audit("pregunta", claim)
        assert "arithmetic_claim_mismatch" in r["issues"], claim
    clean = [
        "La raíz cuadrada de 16 es 4.",
        "La raíz cuadrada de 5 es 2,24.",
        "2^10 = 1024.",
        "2 elevado a 3 es 8.",
        "3 al cuadrado es 9.",
        "3 al cubo es 27.",
        "1/2 de 80 es 40.",
        "El doble de 15 es 30.",
        "La mitad de 100 es 50.",
    ]
    for claim in clean:
        r = v.audit("pregunta", claim)
        assert "arithmetic_claim_mismatch" not in r["issues"], claim


def test_bolsillo_cancelar_y_vaciar():
    assert "const pocketTimers = {};" in JS
    assert "pocketTimers[item.id] = setTimeout" in JS
    assert "clearTimeout(pocketTimers[item.id])" in JS
    assert "delete pocketTimers[item.id]" in JS
    assert "Bolsillo vaciado" in JS
    assert "qu[ée] tienes en el bolsillo" in JS
    # Los assets van en ?v=63.
    assert HTML.count("?v=63") == 4
