"""v58 — lote exacto 4: el arreglo de «entre» y los huecos de las sondas.

La sonda destapó un bug con años: «100 entre 4 mas 5» respondía
«100%4+5 = 5» porque «entre» se traducía a módulo. Ahora «entre» es
dividir (100÷4+5 = 30) y el resto conserva su familia propia
(«resto de 10 entre 3»). Además: imperativos suma/resta/multiplica,
mcd/mcm, primo en más frases, aumentar/reducir en %, porcentaje
inverso, valor absoluto, perímetros de triángulo, fechas «en N días»,
extraer dominios y cuenta atrás con «queda». El verificador suma:
«por ciento» escrito, «% más/menos que», raíz cúbica, «√», «²/³»,
«10 mod 3 es…» y números hablados («dos mas dos es cinco»).
"""
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")

_WEEKDAYS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
_MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio",
           "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def _date_phrase(moment):
    return (f"{_WEEKDAYS[moment.weekday()]} {moment.day} de "
            f"{_MONTHS[moment.month - 1]} de {moment.year}")


def test_entre_es_dividir_no_modulo():
    from core.brain.offline_fallback import offline_response as off
    assert off("100 entre 4") == "100÷4 = 25."
    assert off("100 entre 4 mas 5") == "100÷4+5 = 30."
    assert off("resto de 10 entre 3") == "El resto de dividir 10 entre 3 es 1."
    assert off("resto de dividir 10 entre 3") == "El resto de dividir 10 entre 3 es 1."
    assert off("divide 100 entre 4") == "100 ÷ 4 = 25."
    assert off("10 mod 3") == "10%3 = 1."  # el módulo sigue siendo %


def test_offline_imperativos_y_valor_absoluto():
    from core.brain.offline_fallback import offline_response as off
    assert off("suma 12 y 18") == "12 + 18 = 30."
    assert off("resta 50 menos 20") == "50 - 20 = 30."
    assert off("multiplica 6 por 7") == "6 × 7 = 42."
    assert off("valor absoluto de menos 5") == "El valor absoluto de -5 es 5."
    assert off("valor absoluto de -5") == "El valor absoluto de -5 es 5."


def test_offline_mcd_mcm_y_primo():
    from core.brain.offline_fallback import offline_response as off
    assert off("saca el mcd de 12 y 18") == "El máximo común divisor de 12 y 18 es 6."
    assert off("cual es el mcm de 4 y 6") == "El mínimo común múltiplo de 4 y 6 es 12."
    assert off("es 17 un numero primo") == "El 17 es primo."
    assert "no es primo" in off("es 15 un numero primo")
    assert off("es primo el 17") == "El 17 es primo."  # forma v54 intacta


def test_offline_porcentajes_geometria():
    from core.brain.offline_fallback import offline_response as off
    assert off("aumenta 200 en un 15 por ciento") == "200 aumentado en un 15% es 230."
    assert off("reduce 50 en un 10 por ciento") == "50 reducido en un 10% es 45."
    assert off("50 de 200 es que porcentaje") == "50 es el 25% de 200."
    assert off("perimetro de un triangulo equilatero de lado 6") == (
        "El perímetro del triángulo equilátero de lado 6 es 18.")
    assert off("perimetro de un triangulo de lados 3, 4 y 5") == (
        "El perímetro del triángulo de lados 3, 4 y 5 es 12.")


def test_offline_fechas_dominios_y_cuenta_atras():
    from core.brain.offline_fallback import offline_response as off
    now = datetime.now()
    assert off("en 5 dias que fecha sera") == f"Será el {_date_phrase(now + timedelta(days=5))}."
    assert off("que fecha sera en 3 dias") == f"Será el {_date_phrase(now + timedelta(days=3))}."
    assert off("extrae el dominio de www.google.com") == "Dominios encontrados: google.com."
    assert off("extrae el dominio de https://www.ejemplo.com/ruta?x=1") == "Dominios encontrados: ejemplo.com."
    # Cuenta atrás con «queda» (misma convención que «falta» en v57).
    target = now.replace(hour=23, minute=59, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    delta_min = int((target - now).total_seconds() // 60)
    hours, minutes = divmod(delta_min, 60)
    parts = []
    if hours:
        parts.append(f"{hours} hora(s)")
    if minutes:
        parts.append(f"{minutes} minuto(s)")
    assert off("cuanto queda para las 23:59") == f"Faltan {' y '.join(parts)} para las 23:59."
    assert HTML.count("?v=65") == 4


def test_verifier_v58_claims():
    from core.brain.verification import ResponseVerifier
    v = ResponseVerifier()
    flagged = {
        "El 15 por ciento de 200 es 31.": "percentage_claim_mismatch",
        "El 15% mas que 200 es 240.": "percentage_claim_mismatch",
        "El 10% menos que 50 es 44.": "percentage_claim_mismatch",
        "10 mod 3 es 2.": "arithmetic_claim_mismatch",
        "√16 = 5.": "arithmetic_claim_mismatch",
        "2² = 5.": "arithmetic_claim_mismatch",
        "3³ es 28.": "arithmetic_claim_mismatch",
        "La raiz cubica de 27 es 4.": "arithmetic_claim_mismatch",
        "Dos mas dos es cinco.": "arithmetic_claim_mismatch",
        "Tres por cuatro es once.": "arithmetic_claim_mismatch",
    }
    for claim, issue in flagged.items():
        r = v.audit("pregunta", claim)
        assert issue in r["issues"], claim
    clean = [
        "El 15 por ciento de 200 es 30.",
        "10 mod 3 es 1.",
        "√16 = 4.",
        "2² = 4.",
        "3³ es 27.",
        "Dos mas dos es cuatro.",
        "Cinco menos tres es dos.",
        "El 15% mas que 200 es 230.",
        "La raiz cubica de 27 es 3.",
        "La raiz cubica de 2 es 1,26.",
        "Diez entre dos es cinco.",
    ]
    for claim in clean:
        r = v.audit("pregunta", claim)
        assert "arithmetic_claim_mismatch" not in r["issues"], claim
        assert "percentage_claim_mismatch" not in r["issues"], claim
