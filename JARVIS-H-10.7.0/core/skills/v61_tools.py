"""v61: lote pesado de herramientas (47 skills nuevas, todas puras y locales).

Matemáticas profundas, conocimiento verificable (países, elementos,
planetas, historia), texto avanzado (sílabas, conjugación, rimas),
fechas ISO, red, finanzas, productividad, razonamiento formal y
seguridad. Ninguna ejecuta comandos, red ni disco: calculan y
devuelven datos. Los errores se explican en español y sin inventar.
"""

from __future__ import annotations

import calendar as _calendar
import math
import random
import re
import secrets
import string
from datetime import date, timedelta
from typing import Any

from core.knowledge import datasets


# ----------------------------------------------------------------- helpers
def _num(args: dict[str, Any], key: str) -> float:
    raw = args.get(key)
    if isinstance(raw, bool) or raw is None:
        raise ValueError(f"«{key}» es obligatoria y debe ser numérica.")
    try:
        value = float(str(raw).replace(",", ".")) if isinstance(raw, str) else float(raw)
    except (TypeError, ValueError):
        raise ValueError(f"«{key}» debe ser numérica.") from None
    if not math.isfinite(value):
        raise ValueError(f"«{key}» debe ser un número finito.")
    return value


def _int(args: dict[str, Any], key: str) -> int:
    value = _num(args, key)
    if abs(value - round(value)) > 1e-9 or abs(value) > 10**15:
        raise ValueError(f"«{key}» debe ser un entero razonable.")
    return int(round(value))


def _str(args: dict[str, Any], key: str, default: str = "") -> str:
    raw = args.get(key, default)
    return str(raw if raw is not None else default).strip()


def _r(value: float, digits: int = 6) -> float:
    return round(float(value), digits)


def _numbers(args: dict[str, Any], key: str = "values") -> list[float]:
    raw = args.get(key)
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"«{key}» debe ser una lista no vacía de números.")
    out: list[float] = []
    for item in raw:
        if isinstance(item, bool):
            raise ValueError(f"«{key}» solo admite números.")
        try:
            out.append(float(str(item).replace(",", ".")) if isinstance(item, str) else float(item))
        except (TypeError, ValueError):
            raise ValueError(f"«{key}» solo admite números.") from None
    if any(not math.isfinite(v) for v in out):
        raise ValueError(f"«{key}» solo admite números finitos.")
    return out


def _parse_iso_date(text: str, key: str = "date") -> date:
    try:
        return date.fromisoformat(str(text).strip())
    except (TypeError, ValueError):
        raise ValueError(f"«{key}» debe tener formato AAAA-MM-DD.") from None


# --------------------------------------------------------------- matemáticas
def quadratic_solver(args: dict[str, Any]) -> dict[str, Any]:
    a, b, c = _num(args, "a"), _num(args, "b"), _num(args, "c")
    if a == 0:
        raise ValueError("«a» no puede ser 0 en una cuadrática.")
    disc = b * b - 4 * a * c
    vertex_x = -b / (2 * a)
    vertex_y = a * vertex_x * vertex_x + b * vertex_x + c
    if disc >= 0:
        root = math.sqrt(disc)
        roots: list[Any] = [_r((-b + root) / (2 * a)), _r((-b - root) / (2 * a))]
        kind = "real"
    else:
        root = math.sqrt(-disc)
        roots = [
            {"real": _r(-b / (2 * a)), "imag": _r(root / (2 * a))},
            {"real": _r(-b / (2 * a)), "imag": _r(-root / (2 * a))},
        ]
        kind = "complejas"
    return {"a": a, "b": b, "c": c, "discriminant": _r(disc), "roots": roots,
            "root_kind": kind, "vertex": [_r(vertex_x), _r(vertex_y)]}


def linear_system_2x2(args: dict[str, Any]) -> dict[str, Any]:
    a1, b1, c1 = _num(args, "a1"), _num(args, "b1"), _num(args, "c1")
    a2, b2, c2 = _num(args, "a2"), _num(args, "b2"), _num(args, "c2")
    det = a1 * b2 - a2 * b1
    if abs(det) < 1e-12:
        consistent = abs(a1 * c2 - a2 * c1) < 1e-9 and abs(b1 * c2 - b2 * c1) < 1e-9
        return {"singular": True, "consistent": consistent, "determinant": _r(det),
                "note": ("Sistema compatible: infinitas soluciones (rectas coincidentes)."
                         if consistent else
                         "Sistema incompatible: rectas paralelas, sin solución.")}
    x = (c1 * b2 - c2 * b1) / det
    y = (a1 * c2 - a2 * c1) / det
    return {"singular": False, "x": _r(x), "y": _r(y), "determinant": _r(det)}


def _quantile(sorted_values: list[float], q: float) -> float:
    if len(sorted_values) == 1:
        return sorted_values[0]
    pos = q * (len(sorted_values) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_values[lo]
    return sorted_values[lo] * (hi - pos) + sorted_values[hi] * (pos - lo)


def statistics_lab(args: dict[str, Any]) -> dict[str, Any]:
    values = _numbers(args)
    ordered = sorted(values)
    n = len(values)
    mean = sum(values) / n
    mid = n // 2
    median = ordered[mid] if n % 2 else (ordered[mid - 1] + ordered[mid]) / 2
    counts: dict[float, int] = {}
    for v in values:
        counts[v] = counts.get(v, 0) + 1
    top = max(counts.values())
    modes = sorted(v for v, c in counts.items() if c == top) if top > 1 else []
    ss = sum((v - mean) ** 2 for v in values)
    q1, q3 = _quantile(ordered, 0.25), _quantile(ordered, 0.75)
    return {
        "count": n, "mean": _r(mean), "median": _r(median), "modes": modes,
        "variance_population": _r(ss / n),
        "variance_sample": _r(ss / (n - 1)) if n > 1 else None,
        "stdev_population": _r(math.sqrt(ss / n)),
        "stdev_sample": _r(math.sqrt(ss / (n - 1))) if n > 1 else None,
        "min": _r(ordered[0]), "max": _r(ordered[-1]), "range": _r(ordered[-1] - ordered[0]),
        "q1": _r(q1), "q3": _r(q3), "iqr": _r(q3 - q1),
        "note": "Cuartiles por interpolación lineal menor-más-cerca (posición q·(n−1)).",
    }


def probability_tools(args: dict[str, Any]) -> dict[str, Any]:
    operation = _str(args, "operation").lower()
    if operation in ("combinations", "combinaciones"):
        n, r = _int(args, "n"), _int(args, "r")
        if n < 0 or r < 0 or r > n:
            raise ValueError("«combinaciones» requiere 0 ≤ r ≤ n.")
        return {"operation": operation, "n": n, "r": r, "result": math.comb(n, r)}
    if operation in ("permutations", "permutaciones"):
        n, r = _int(args, "n"), _int(args, "r")
        if n < 0 or r < 0 or r > n:
            raise ValueError("«permutaciones» requiere 0 ≤ r ≤ n.")
        return {"operation": operation, "n": n, "r": r, "result": math.perm(n, r)}
    if operation in ("classic_probability", "probabilidad_clasica"):
        favorable, total = _num(args, "favorable_cases"), _num(args, "total_cases")
        if total <= 0 or favorable < 0 or favorable > total:
            raise ValueError("Casos favorables deben estar entre 0 y el total (> 0).")
        return {"operation": operation, "probability": _r(favorable / total),
                "percent": _r(100 * favorable / total, 4)}
    if operation in ("binomial_probability", "probabilidad_binomial"):
        n, k = _int(args, "n"), _int(args, "k")
        p = _num(args, "p")
        if n < 0 or k < 0 or k > n or not 0 <= p <= 1:
            raise ValueError("Probabilidad binomial: 0 ≤ k ≤ n y 0 ≤ p ≤ 1.")
        prob = math.comb(n, k) * (p ** k) * ((1 - p) ** (n - k))
        return {"operation": operation, "n": n, "k": k, "p": p, "probability": _r(prob, 10)}
    raise ValueError("«operation» debe ser: combinations, permutations, classic_probability o binomial_probability.")


def geometry_solver(args: dict[str, Any]) -> dict[str, Any]:
    shape = _str(args, "shape").lower()
    measures: dict[str, float] = {}
    if shape == "circulo":
        r = _num(args, "radio")
        if r <= 0:
            raise ValueError("El radio debe ser positivo.")
        measures = {"area": math.pi * r * r, "circunferencia": 2 * math.pi * r, "diametro": 2 * r}
    elif shape == "cuadrado":
        side = _num(args, "lado")
        if side <= 0:
            raise ValueError("El lado debe ser positivo.")
        measures = {"area": side * side, "perimetro": 4 * side, "diagonal": side * math.sqrt(2)}
    elif shape == "rectangulo":
        base, height = _num(args, "base"), _num(args, "altura")
        if base <= 0 or height <= 0:
            raise ValueError("Base y altura deben ser positivas.")
        measures = {"area": base * height, "perimetro": 2 * (base + height),
                    "diagonal": math.hypot(base, height)}
    elif shape == "triangulo":
        if args.get("lados") is not None:
            lados = _numbers(args, "lados")
            if len(lados) != 3 or any(s <= 0 for s in lados):
                raise ValueError("«lados» debe tener 3 longitudes positivas.")
            a, b, c = lados
            if a + b <= c or a + c <= b or b + c <= a:
                raise ValueError("Esos lados no pueden formar un triángulo (desigualdad triangular).")
            semi = (a + b + c) / 2
            measures = {"perimetro": a + b + c, "area_heron": math.sqrt(semi * (semi - a) * (semi - b) * (semi - c))}
        else:
            base, height = _num(args, "base"), _num(args, "altura")
            if base <= 0 or height <= 0:
                raise ValueError("Base y altura deben ser positivas.")
            measures = {"area": base * height / 2}
    elif shape == "cilindro":
        r, h = _num(args, "radio"), _num(args, "altura")
        if r <= 0 or h <= 0:
            raise ValueError("Radio y altura deben ser positivos.")
        measures = {"volumen": math.pi * r * r * h, "area_lateral": 2 * math.pi * r * h,
                    "area_total": 2 * math.pi * r * (r + h)}
    elif shape == "esfera":
        r = _num(args, "radio")
        if r <= 0:
            raise ValueError("El radio debe ser positivo.")
        measures = {"volumen": 4 / 3 * math.pi * r ** 3, "superficie": 4 * math.pi * r * r}
    elif shape == "cono":
        r, h = _num(args, "radio"), _num(args, "altura")
        if r <= 0 or h <= 0:
            raise ValueError("Radio y altura deben ser positivos.")
        slant = math.hypot(r, h)
        measures = {"volumen": math.pi * r * r * h / 3, "area_lateral": math.pi * r * slant,
                    "generatriz": slant}
    elif shape == "cubo":
        side = _num(args, "arista")
        if side <= 0:
            raise ValueError("La arista debe ser positiva.")
        measures = {"volumen": side ** 3, "superficie": 6 * side * side}
    else:
        raise ValueError("«shape» debe ser: circulo, cuadrado, rectangulo, triangulo, cilindro, esfera, cono o cubo.")
    return {"shape": shape, "measures": {k: _r(v) for k, v in measures.items()}}


def algebra_tools(args: dict[str, Any]) -> dict[str, Any]:
    operation = _str(args, "operation").lower()
    if operation == "linear_equation":
        a, b = _num(args, "a"), _num(args, "b")
        if a == 0:
            raise ValueError("«a» no puede ser 0: no sería una ecuación lineal con incógnita.")
        return {"operation": operation, "x": _r(-b / a)}
    if operation in ("progression_term", "progression_sum"):
        kind = _str(args, "kind").lower()
        first, step = _num(args, "first"), _num(args, "ratio_or_difference")
        n = _int(args, "n")
        if n < 1:
            raise ValueError("«n» debe ser ≥ 1.")
        if kind == "aritmetica":
            term = first + (n - 1) * step
            total = n * (first + term) / 2
        elif kind == "geometrica":
            if step == 0:
                raise ValueError("La razón geométrica no puede ser 0.")
            term = first * (step ** (n - 1))
            total = first * (step ** n - 1) / (step - 1) if step != 1 else first * n
        else:
            raise ValueError("«kind» debe ser aritmetica o geometrica.")
        result = {"operation": operation, "kind": kind, "n": n, "term": _r(term)}
        if operation == "progression_sum":
            result["sum"] = _r(total)
        return result
    raise ValueError("«operation» debe ser: linear_equation, progression_term o progression_sum.")


def logarithm_tools(args: dict[str, Any]) -> dict[str, Any]:
    operation = _str(args, "operation").lower()
    value = _num(args, "value")
    if operation == "log":
        base = _num(args, "base") if args.get("base") is not None else 10.0
        if value <= 0 or base <= 0 or base == 1:
            raise ValueError("Logaritmo: valor > 0 y base > 0 distinta de 1.")
        return {"operation": operation, "value": value, "base": base, "result": _r(math.log(value, base))}
    if operation == "ln":
        if value <= 0:
            raise ValueError("El logaritmo natural exige valor > 0.")
        return {"operation": operation, "value": value, "result": _r(math.log(value))}
    if operation in ("log10", "log2"):
        if value <= 0:
            raise ValueError("El logaritmo exige valor > 0.")
        fn = math.log10 if operation == "log10" else math.log2
        return {"operation": operation, "value": value, "result": _r(fn(value))}
    if operation == "exp":
        return {"operation": operation, "value": value, "result": _r(math.exp(value))}
    if operation == "nth_root":
        n = _num(args, "n")
        if n == 0:
            raise ValueError("«n» no puede ser 0.")
        if value < 0 and abs(n - round(n)) < 1e-12 and int(round(n)) % 2 == 0:
            raise ValueError("Raíz par de un número negativo: no existe en los reales.")
        sign = -1.0 if value < 0 else 1.0
        return {"operation": operation, "value": value, "n": n,
                "result": _r(sign * (abs(value) ** (1.0 / n)))}
    raise ValueError("«operation» debe ser: log, ln, log10, log2, exp o nth_root.")


def fraction_tools(args: dict[str, Any]) -> dict[str, Any]:
    operation = _str(args, "operation").lower()

    def pair(prefix: str) -> tuple[int, int]:
        num = _int(args, f"{prefix}_numerator") if prefix else _int(args, "numerator")
        den = _int(args, f"{prefix}_denominator") if prefix else _int(args, "denominator")
        if den == 0:
            raise ValueError("El denominador no puede ser 0.")
        return num, den

    def simplified(num: int, den: int) -> dict[str, Any]:
        g = math.gcd(abs(num), abs(den)) or 1
        num //= g
        den //= g
        if den < 0:
            num, den = -num, -den
        return {"numerator": num, "denominator": den, "decimal": _r(num / den, 10)}

    if operation == "simplify":
        num, den = pair("")
        return {"operation": operation, **simplified(num, den)}
    n1, d1 = pair("first")
    n2, d2 = pair("second")
    if operation == "add":
        num, den = n1 * d2 + n2 * d1, d1 * d2
    elif operation == "subtract":
        num, den = n1 * d2 - n2 * d1, d1 * d2
    elif operation == "multiply":
        num, den = n1 * n2, d1 * d2
    elif operation == "divide":
        if n2 == 0:
            raise ValueError("No se puede dividir entre una fracción nula.")
        num, den = n1 * d2, d1 * n2
    else:
        raise ValueError("«operation» debe ser: simplify, add, subtract, multiply o divide.")
    return {"operation": operation, **simplified(num, den)}


def matrix_ops(args: dict[str, Any]) -> dict[str, Any]:
    operation = _str(args, "operation").lower()

    def matrix(key: str) -> list[list[float]]:
        raw = args.get(key)
        ok = (isinstance(raw, list) and len(raw) == 2
              and all(isinstance(row, list) and len(row) == 2 for row in raw))
        if not ok:
            raise ValueError(f"«{key}» debe ser una matriz 2×2 de números.")
        return [[_num({"v": cell}, "v") for cell in row] for row in raw]

    m = matrix("matrix")
    (a, b), (c, d) = m
    det = a * d - b * c
    if operation == "determinant":
        return {"operation": operation, "determinant": _r(det)}
    if operation == "inverse":
        if abs(det) < 1e-12:
            raise ValueError("La matriz es singular (determinante 0): no tiene inversa.")
        return {"operation": operation,
                "inverse": [[_r(d / det), _r(-b / det)], [_r(-c / det), _r(a / det)]]}
    if operation == "multiply":
        other = matrix("second_matrix")
        (e, f), (g, h) = other
        return {"operation": operation,
                "product": [[_r(a * e + b * g), _r(a * f + b * h)],
                            [_r(c * e + d * g), _r(c * f + d * h)]]}
    raise ValueError("«operation» debe ser: determinant, inverse o multiply.")


# -------------------------------------------------------------- conocimiento
def country_info(args: dict[str, Any]) -> dict[str, Any]:
    query = _str(args, "query") or _str(args, "country")
    if not query:
        raise ValueError("Indica «query» con el nombre del país.")
    found = datasets.find_country(query)
    if not found:
        raise ValueError(f"No tengo «{query}» en mi base de {len(datasets.countries())} países; prueba con el nombre en español (p. ej. Perú, Japón, Canadá).")
    return {"country": found["name"], "capital": found["capital"],
            "continent": found["continent"], "language": found["language"],
            "dataset_size": len(datasets.countries())}


def element_info(args: dict[str, Any]) -> dict[str, Any]:
    query = _str(args, "query") or _str(args, "element")
    if not query:
        raise ValueError("Indica «query»: símbolo (Fe), nombre (hierro) o número atómico (26).")
    el = None
    if query.isdigit():
        el = datasets.element_by_number(int(query))
    else:
        el = datasets.element_by_symbol(query) or datasets.element_by_name(query)
    if not el:
        raise ValueError(f"No reconozco «{query}» como elemento; prueba con el símbolo (Au), el nombre (oro) o el número (79).")
    return {"number": el["n"], "symbol": el["symbol"], "name": el["name"]}


def planet_info(args: dict[str, Any]) -> dict[str, Any]:
    query = _str(args, "query") or _str(args, "planet")
    if not query:
        raise ValueError("Indica «query» con el nombre del planeta o su orden (1–8).")
    planet = None
    words = {"primero": 1, "segundo": 2, "tercero": 3, "cuarto": 4, "quinto": 5,
             "sexto": 6, "septimo": 7, "octavo": 8}
    norm = datasets.normalize_key(query)
    if query.strip().isdigit() or norm in words:
        planet = datasets.planet_by_order(int(query) if query.strip().isdigit() else words[norm])
    else:
        planet = datasets.find_planet(re.sub(r"^(el|la) ", "", datasets.normalize_key(query)))
    if not planet:
        raise ValueError(f"No reconozco «{query}»; prueba con un planeta (Marte) o su orden (3).")
    return {"name": planet["name"], "order": planet["order"], "type": planet["type"],
            "moons_known": planet["moons_known"], "diameter_km": planet["diameter_km"],
            "fact": planet["fact"]}


def historical_events(args: dict[str, Any]) -> dict[str, Any]:
    if args.get("year") is not None:
        year = _int(args, "year")
        found = datasets.events_by_year(year)
        if not found:
            raise ValueError(f"Mi base no registra un evento destacado en {year}; sé de {len(datasets.events())} hitos entre el año −44 y 2022.")
        return {"year": year, "events": [e["event"] for e in found]}
    term = _str(args, "search") or _str(args, "query")
    if not term:
        raise ValueError("Indica «year» (un año) o «search» (un término, p. ej. «luna»).")
    found = datasets.search_events(term)
    if not found:
        raise ValueError(f"Ningún evento de mi base menciona «{term}».")
    return {"search": term, "count": len(found),
            "events": [{"year": e["year"], "event": e["event"]} for e in found[:20]]}


def knowledge_search(args: dict[str, Any]) -> dict[str, Any]:
    query = _str(args, "query")
    if not query:
        raise ValueError("Indica «query» con el tema a buscar en mi base local.")
    planet = datasets.find_planet(query)
    if planet:
        return {"kind": "planeta", "name": planet["name"], "text": planet["fact"],
                "moons_known": planet["moons_known"]}
    country = datasets.find_country(query)
    if country:
        return {"kind": "pais", "name": country["name"],
                "text": f"La capital de {country['name']} es {country['capital']}; está en {country['continent']} y su idioma principal es el {country['language']}."}
    element = datasets.element_by_name(query) or datasets.element_by_symbol(query)
    if element:
        return {"kind": "elemento", "name": element["name"],
                "text": f"El {element['name']} es el elemento {element['n']}, de símbolo {element['symbol']}."}
    fact = datasets.search_facts(query)
    if fact:
        return {"kind": "hecho", "topics": fact.get("topics", []), "text": fact["text"]}
    raise ValueError("Mi base local no tiene un hecho claro sobre ese tema; reformúlalo con una palabra clave (p. ej. «luna», «pulpo», «volcán»).")


# ---------------------------------------------------------------------- texto
def syllable_counter(args: dict[str, Any]) -> dict[str, Any]:
    text = _str(args, "text")
    if not text:
        raise ValueError("«text» es obligatoria.")
    if len(text) > 20000:
        raise ValueError("«text» admite hasta 20 000 caracteres.")
    words = re.findall(r"[a-záéíóúüñ]+", text.lower())
    detail = [{"word": w, "syllables": datasets.count_syllables(w)} for w in words]
    return {"words": len(words),
            "total_syllables": sum(d["syllables"] for d in detail),
            "detail": detail[:200],
            "note": "Estimación heurística (grupos vocálicos, diptongos e hiatos)."}


_PRESENT_IRREGULAR: dict[str, list[str]] = {
    "ser": ["soy", "eres", "es", "somos", "sois", "son"],
    "estar": ["estoy", "estás", "está", "estamos", "estáis", "están"],
    "ir": ["voy", "vas", "va", "vamos", "vais", "van"],
    "haber": ["he", "has", "ha", "hemos", "habéis", "han"],
    "tener": ["tengo", "tienes", "tiene", "tenemos", "tenéis", "tienen"],
    "venir": ["vengo", "vienes", "viene", "venimos", "venís", "vienen"],
    "hacer": ["hago", "haces", "hace", "hacemos", "hacéis", "hacen"],
    "decir": ["digo", "dices", "dice", "decimos", "decís", "dicen"],
    "poder": ["puedo", "puedes", "puede", "podemos", "podéis", "pueden"],
    "querer": ["quiero", "quieres", "quiere", "queremos", "queréis", "quieren"],
    "poner": ["pongo", "pones", "pone", "ponemos", "ponéis", "ponen"],
    "salir": ["salgo", "sales", "sale", "salimos", "salís", "salen"],
    "saber": ["sé", "sabes", "sabe", "sabemos", "sabéis", "saben"],
    "ver": ["veo", "ves", "ve", "vemos", "veis", "ven"],
    "dar": ["doy", "das", "da", "damos", "dais", "dan"],
    "oír": ["oigo", "oyes", "oye", "oímos", "oís", "oyen"],
    "caer": ["caigo", "caes", "cae", "caemos", "caéis", "caen"],
    "traer": ["traigo", "traes", "trae", "traemos", "traéis", "traen"],
    "conocer": ["conozco", "conoces", "conoce", "conocemos", "conocéis", "conocen"],
    "nacer": ["nazco", "naces", "nace", "nacemos", "nacéis", "nacen"],
    "conducir": ["conduzco", "conduces", "conduce", "conducimos", "conducís", "conducen"],
    "producir": ["produzco", "produces", "produce", "producimos", "producís", "producen"],
    "pensar": ["pienso", "piensas", "piensa", "pensamos", "pensáis", "piensan"],
    "contar": ["cuento", "cuentas", "cuenta", "contamos", "contáis", "cuentan"],
    "dormir": ["duermo", "duermes", "duerme", "dormimos", "dormís", "duermen"],
    "pedir": ["pido", "pides", "pide", "pedimos", "pedís", "piden"],
    "seguir": ["sigo", "sigues", "sigue", "seguimos", "seguís", "siguen"],
    "empezar": ["empiezo", "empiezas", "empieza", "empezamos", "empezáis", "empiezan"],
    "encontrar": ["encuentro", "encuentras", "encuentra", "encontramos", "encontráis", "encuentran"],
    "perder": ["pierdo", "pierdes", "pierde", "perdemos", "perdéis", "pierden"],
    "entender": ["entiendo", "entiendes", "entiende", "entendemos", "entendéis", "entienden"],
    "volver": ["vuelvo", "vuelves", "vuelve", "volvemos", "volvéis", "vuelven"],
    "jugar": ["juego", "juegas", "juega", "jugamos", "jugáis", "juegan"],
    "sentir": ["siento", "sientes", "siente", "sentimos", "sentís", "sienten"],
    "preferir": ["prefiero", "prefieres", "prefiere", "preferimos", "preferís", "prefieren"],
}
_PRETERITE_IRREGULAR: dict[str, list[str]] = {
    "ser": ["fui", "fuiste", "fue", "fuimos", "fuisteis", "fueron"],
    "ir": ["fui", "fuiste", "fue", "fuimos", "fuisteis", "fueron"],
    "estar": ["estuve", "estuviste", "estuvo", "estuvimos", "estuvisteis", "estuvieron"],
    "tener": ["tuve", "tuviste", "tuvo", "tuvimos", "tuvisteis", "tuvieron"],
    "hacer": ["hice", "hiciste", "hizo", "hicimos", "hicisteis", "hicieron"],
    "poder": ["pude", "pudiste", "pudo", "pudimos", "pudisteis", "pudieron"],
    "poner": ["puse", "pusiste", "puso", "pusimos", "pusisteis", "pusieron"],
    "saber": ["supe", "supiste", "supo", "supimos", "supisteis", "supieron"],
    "decir": ["dije", "dijiste", "dijo", "dijimos", "dijisteis", "dijeron"],
    "venir": ["vine", "viniste", "vino", "vinimos", "vinisteis", "vinieron"],
    "querer": ["quise", "quisiste", "quiso", "quisimos", "quisisteis", "quisieron"],
    "ver": ["vi", "viste", "vio", "vimos", "visteis", "vieron"],
    "dar": ["di", "diste", "dio", "dimos", "disteis", "dieron"],
    "traer": ["traje", "trajiste", "trajo", "trajimos", "trajisteis", "trajeron"],
    "conducir": ["conduje", "condujiste", "condujo", "condujimos", "condujisteis", "condujeron"],
    "producir": ["produje", "produjiste", "produjo", "produjimos", "produjisteis", "produjeron"],
}
_FUTURE_STEMS = {"tener": "tendr", "poder": "podr", "salir": "saldr", "venir": "vendr",
                 "poner": "pondr", "hacer": "har", "decir": "dir", "querer": "querr",
                 "saber": "sabr", "haber": "habr", "caber": "cabr", "valer": "valdr"}
_PERSONS = ["yo", "tú", "él/ella/usted", "nosotros/as", "vosotros/as", "ellos/as"]


def verb_conjugator(args: dict[str, Any]) -> dict[str, Any]:
    verb = datasets.normalize_key(_str(args, "verb"))
    # normalizar quita acentos: «oír» llega como «oir»; la tabla usa «oír».
    verb = {"oir": "oír"}.get(verb, verb)
    tense = datasets.normalize_key(_str(args, "tense", "presente")) or "presente"
    if not re.fullmatch(r"[a-záéíóúñ]+", verb) or not verb.endswith(("ar", "er", "ir")):
        raise ValueError("«verb» debe ser un infinitivo español terminado en -ar, -er o -ir.")
    if tense == "presente":
        if verb in _PRESENT_IRREGULAR:
            forms, model = _PRESENT_IRREGULAR[verb], "irregular frecuente (tabla)"
        else:
            stem = verb[:-2]
            if verb.endswith("ar"):
                endings = ["o", "as", "a", "amos", "áis", "an"]
            elif verb.endswith("er"):
                endings = ["o", "es", "e", "emos", "éis", "en"]
            else:
                endings = ["o", "es", "e", "imos", "ís", "en"]
            forms, model = [stem + e for e in endings], "regular"
    elif tense == "futuro":
        stem = _FUTURE_STEMS.get(verb, verb)
        forms = [stem + e for e in ["é", "ás", "á", "emos", "éis", "án"]]
        model = "futuro irregular (tema especial)" if verb in _FUTURE_STEMS else "regular"
    elif tense in ("preterito",):
        if verb in _PRETERITE_IRREGULAR:
            forms, model = _PRETERITE_IRREGULAR[verb], "irregular frecuente (tabla)"
        else:
            stem = verb[:-2]
            if verb.endswith("ar"):
                endings = ["é", "aste", "ó", "amos", "asteis", "aron"]
            else:
                endings = ["í", "iste", "ió", "imos", "isteis", "ieron"]
            forms, model = [stem + e for e in endings], "regular"
    else:
        raise ValueError("«tense» debe ser: presente, futuro o preterito.")
    return {"verb": verb, "tense": tense, "model": model,
            "forms": [{"person": p, "form": f} for p, f in zip(_PERSONS, forms)],
            "note": "Modelo regular salvo irregulares frecuentes tablados; los cambios de raíz no tabulados no se aplican."}


def synonym_dictionary(args: dict[str, Any]) -> dict[str, Any]:
    word = _str(args, "word")
    if not word:
        raise ValueError("«word» es obligatoria.")
    found = datasets.find_synonyms(word)
    if not found:
        raise ValueError(f"«{word}» no está en mi tesoro de {len(datasets.synonym_index())} entradas; prueba con feliz, grande, rápido o luz.")
    key, entry = found
    return {"word": key, "synonyms": entry.get("syn", []), "antonyms": entry.get("ant", [])}


def _stress_index(word: str) -> int:
    """Índice de la vocal tónica según acento escrito y reglas por defecto."""
    accent_at = next((i for i, ch in enumerate(word) if ch in "áéíóú"), None)
    if accent_at is not None:
        return accent_at
    vowel_idx = [i for i, ch in enumerate(word) if ch in "aeiouáéíóúü"]
    if not vowel_idx:
        return 0
    # grupos vocálicos: la tónica por defecto es la penúltima sílaba
    groups: list[int] = []
    prev = -2
    for idx in vowel_idx:
        if idx > prev + 1:
            groups.append(idx)
        prev = idx
    if len(groups) >= 2 and re.search(r"[aeiouáéíóúüñns]$", word):
        return groups[-2]
    return groups[-1]


def _rhyme_key(word: str, kind: str) -> str:
    plain = datasets.normalize_key(word)
    accented = word.lower()
    start = _stress_index(accented)
    tail = plain[start:] if start < len(plain) else plain
    if kind == "consonante":
        return tail
    # asonante: solo las vocales desde la tónica (grupos colapsados)
    vowels = re.sub(r"[^aeiou]", "", tail)
    collapsed: list[str] = []
    for ch in vowels:
        if not collapsed or collapsed[-1] != ch:
            collapsed.append(ch)
    # un diptongo cuenta como su vocal fuerte si la hay
    return "".join(collapsed)


def rhyme_finder(args: dict[str, Any]) -> dict[str, Any]:
    word = _str(args, "word")
    if not word:
        raise ValueError("«word» es obligatoria.")
    kind = datasets.normalize_key(_str(args, "type", "asonante")) or "asonante"
    if kind not in ("asonante", "consonante"):
        raise ValueError("«type» debe ser asonante o consonante.")
    candidates = args.get("candidates")
    if isinstance(candidates, list) and candidates:
        vocab = [str(c).strip() for c in candidates if str(c).strip()]
    else:
        vocab = list(datasets.vocabulary())
    target = _rhyme_key(word, kind)
    matches = [w for w in vocab
               if datasets.normalize_key(w) != datasets.normalize_key(word)
               and _rhyme_key(w, kind) == target]
    return {"word": word, "type": kind, "key": target, "matches": matches[:50],
            "in_built_in_vocabulary": not (isinstance(candidates, list) and candidates)}


# ---------------------------------------------------------------------- datos
def json_summarizer(args: dict[str, Any]) -> dict[str, Any]:
    import json as _json

    text = _str(args, "text")
    if not text:
        raise ValueError("«text» es obligatoria (el JSON a resumir).")
    if len(text) > 100000:
        raise ValueError("«text» admite hasta 100 000 caracteres.")
    try:
        data = _json.loads(text)
    except ValueError as exc:
        raise ValueError(f"JSON inválido: {exc}") from None
    type_counts: dict[str, int] = {}
    list_sizes: list[int] = []
    max_depth = 0

    def walk(node: Any, depth: int) -> None:
        nonlocal max_depth
        max_depth = max(max_depth, depth)
        type_counts[type(node).__name__] = type_counts.get(type(node).__name__, 0) + 1
        if isinstance(node, dict):
            for value in node.values():
                walk(value, depth + 1)
        elif isinstance(node, list):
            list_sizes.append(len(node))
            for value in node:
                walk(value, depth + 1)

    walk(data, 0)
    result: dict[str, Any] = {"root_type": type(data).__name__, "node_types": type_counts,
                              "max_depth": max_depth,
                              "largest_list": max(list_sizes) if list_sizes else 0}
    if isinstance(data, dict):
        result["top_level_keys"] = list(data.keys())[:50]
        result["key_count"] = len(data)
    if isinstance(data, list):
        result["root_length"] = len(data)
    return result


def data_histogram(args: dict[str, Any]) -> dict[str, Any]:
    values = _numbers(args)
    bins = _int(args, "bins") if args.get("bins") is not None else 10
    if bins < 1 or bins > 50:
        raise ValueError("«bins» debe estar entre 1 y 50.")
    lo, hi = min(values), max(values)
    if lo == hi:
        return {"bins": [{"from": lo, "to": hi, "count": len(values)}], "note": "Todos los valores son iguales."}
    width = (hi - lo) / bins
    counts = [0] * bins
    for v in values:
        idx = min(int((v - lo) / width), bins - 1)
        counts[idx] += 1
    top = max(counts)
    rows = []
    for i, count in enumerate(counts):
        start = _r(lo + i * width, 4)
        end = _r(hi if i == bins - 1 else lo + (i + 1) * width, 4)
        bar_len = int(round(40 * count / top)) if top else 0
        rows.append({"from": start, "to": end, "count": count, "bar": "█" * bar_len})
    return {"bins": rows, "min": _r(lo), "max": _r(hi), "count": len(values)}


def sequence_predictor(args: dict[str, Any]) -> dict[str, Any]:
    values = _numbers(args)
    if len(values) < 3:
        raise ValueError("Necesito al menos 3 números para buscar un patrón.")
    diffs = [values[i + 1] - values[i] for i in range(len(values) - 1)]
    if len(set(diffs)) == 1:
        d = diffs[0]
        return {"pattern": "aritmética", "difference": _r(d),
                "next_terms": [_r(values[-1] + d * k) for k in (1, 2, 3)]}
    if all(v != 0 for v in values):
        ratios = [values[i + 1] / values[i] for i in range(len(values) - 1)]
        if len(set(round(r, 9) for r in ratios)) == 1:
            r = ratios[0]
            return {"pattern": "geométrica", "ratio": _r(r),
                    "next_terms": [_r(values[-1] * (r ** k)) for k in (1, 2, 3)]}
    second_diffs = [diffs[i + 1] - diffs[i] for i in range(len(diffs) - 1)]
    if len(second_diffs) >= 2 and len(set(second_diffs)) == 1:
        d2 = second_diffs[0]
        nxt, out = values[-1], []
        step = diffs[-1]
        for _ in range(3):
            step = step + d2
            nxt = nxt + step
            out.append(_r(nxt))
        return {"pattern": "cuadrática (segundas diferencias constantes)",
                "second_difference": _r(d2), "next_terms": out}
    if all(float(v).is_integer() and v >= 2 for v in values):
        ints = [int(v) for v in values]
        def is_prime(n: int) -> bool:
            if n < 2:
                return False
            f = 2
            while f * f <= n:
                if n % f == 0:
                    return False
                f += 1 if f == 2 else 2
            return True
        if all(is_prime(v) for v in ints):
            nxts = []
            candidate = ints[-1] + 1
            while len(nxts) < 3:
                if is_prime(candidate):
                    nxts.append(candidate)
                candidate += 1
            return {"pattern": "sucesión de primos", "next_terms": nxts}
    raise ValueError("No detecto un patrón aritmético, geométrico, cuadrático ni de primos claro en esa secuencia.")


# --------------------------------------------------------------------- fechas
_WEEKDAYS_ES = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


def iso_week(args: dict[str, Any]) -> dict[str, Any]:
    day = _parse_iso_date(_str(args, "date") or _str(args, "day"))
    iso = day.isocalendar()
    return {"date": day.isoformat(), "iso_year": iso[0], "iso_week": iso[1],
            "weekday": _WEEKDAYS_ES[iso[2] - 1]}


def calendar_month(args: dict[str, Any]) -> dict[str, Any]:
    year = _int(args, "year")
    month = _int(args, "month")
    if not 1 <= month <= 12 or not 1 <= year <= 9999:
        raise ValueError("Indica año (1–9999) y mes (1–12).")
    weeks = _calendar.monthcalendar(year, month)  # lunes primero
    month_names = ("Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
                   "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre")
    lines = [month_names[month - 1] + f" de {year}", " L  M  X  J  V  S  D"]
    for week in weeks:
        lines.append(" ".join(f"{d:2d}" if d else "  " for d in week))
    return {"year": year, "month": month, "calendar": "\n".join(lines)}


def birthday_countdown(args: dict[str, Any]) -> dict[str, Any]:
    month, day = _int(args, "month"), _int(args, "day")
    if not 1 <= month <= 12 or not 1 <= day <= 31:
        raise ValueError("Indica mes (1–12) y día (1–31).")
    ref_raw = _str(args, "reference_date") or _str(args, "today")
    ref = _parse_iso_date(ref_raw, "reference_date") if ref_raw else date.today()

    def next_birthday(start: date) -> date:
        for year in (start.year, start.year + 1):
            try:
                candidate = date(year, month, day)
            except ValueError:
                candidate = date(year, month, 28) if month == 2 and day == 29 else None
                if candidate is None:
                    raise ValueError("Esa fecha no existe (revisa mes y día).") from None
                if year % 4 != 0:  # 29-feb en año no bisiesto: se celebra el 1 de marzo
                    candidate = date(year, 3, 1)
            if candidate >= start:
                return candidate
        return date(start.year + 1, month, day)

    upcoming = next_birthday(ref)
    result: dict[str, Any] = {"next_birthday": upcoming.isoformat(),
                              "weekday": _WEEKDAYS_ES[upcoming.weekday()],
                              "days_until": (upcoming - ref).days}
    if args.get("birth_year") is not None:
        result["turning_age"] = upcoming.year - _int(args, "birth_year")
    return result


# ------------------------------------------------------------------------ red
_PORTS: dict[int, tuple[str, str, str]] = {
    20: ("ftp-data", "tcp", "Transferencia de datos FTP"), 21: ("ftp", "tcp", "Transferencia de archivos FTP"),
    22: ("ssh", "tcp", "Shell seguro"), 23: ("telnet", "tcp", "Terminal remoto (sin cifrar)"),
    25: ("smtp", "tcp", "Envío de correo"), 53: ("dns", "tcp/udp", "Sistema de nombres de dominio"),
    67: ("dhcp-server", "udp", "Asignación de IP (servidor)"), 68: ("dhcp-client", "udp", "Asignación de IP (cliente)"),
    80: ("http", "tcp", "Web sin cifrar"), 110: ("pop3", "tcp", "Correo POP3"), 123: ("ntp", "udp", "Hora de red"),
    143: ("imap", "tcp", "Correo IMAP"), 161: ("snmp", "udp", "Monitoreo de red"), 389: ("ldap", "tcp", "Directorio LDAP"),
    443: ("https", "tcp", "Web cifrada TLS"), 445: ("smb", "tcp", "Archivos compartidos Windows"),
    993: ("imaps", "tcp", "IMAP cifrado"), 995: ("pop3s", "tcp", "POP3 cifrado"), 1080: ("socks", "tcp", "Proxy SOCKS"),
    1433: ("mssql", "tcp", "Microsoft SQL Server"), 1521: ("oracle", "tcp", "Oracle Database"),
    2049: ("nfs", "tcp/udp", "Sistema de archivos en red"), 2181: ("zookeeper", "tcp", "Apache ZooKeeper"),
    3306: ("mysql", "tcp", "MySQL / MariaDB"), 3389: ("rdp", "tcp", "Escritorio remoto Windows"),
    5432: ("postgresql", "tcp", "PostgreSQL"), 5900: ("vnc", "tcp", "Escritorio remoto VNC"),
    6379: ("redis", "tcp", "Redis"), 8080: ("http-alt", "tcp", "HTTP alternativo"), 8443: ("https-alt", "tcp", "HTTPS alternativo"),
    9200: ("elasticsearch", "tcp", "Elasticsearch HTTP"), 11211: ("memcached", "tcp/udp", "Memcached"),
    27017: ("mongodb", "tcp", "MongoDB"), 5060: ("sip", "tcp/udp", "Telefonía SIP"),
}


def port_info(args: dict[str, Any]) -> dict[str, Any]:
    query = args.get("port", args.get("service", args.get("query")))
    if query is None or (isinstance(query, str) and not query.strip()):
        raise ValueError("Indica «port» (número) o «service» (nombre, p. ej. https).")
    if isinstance(query, str) and query.strip().isdigit():
        query = int(query.strip())
    if isinstance(query, int):
        entry = _PORTS.get(query)
        if not entry:
            raise ValueError(f"El puerto {query} no está en mi tabla de {len(_PORTS)} servicios habituales.")
        service, transport, desc = entry
        return {"port": query, "service": service, "transport": transport, "description": desc}
    name = str(query).strip().lower()
    for port, (service, transport, desc) in _PORTS.items():
        if service == name:
            return {"port": port, "service": service, "transport": transport, "description": desc}
    raise ValueError(f"No conozco el servicio «{query}» en mi tabla; prueba con ssh, https, mysql o un puerto.")


def user_agent_parse(args: dict[str, Any]) -> dict[str, Any]:
    ua = _str(args, "user_agent") or _str(args, "ua")
    if not ua:
        raise ValueError("«user_agent» es obligatoria.")
    low = ua.lower()
    browser = ("Edge" if "edg/" in low else "Opera" if "opr/" in low or "opera" in low
               else "Chrome" if "chrome/" in low else "Firefox" if "firefox/" in low
               else "Safari" if "safari/" in low else "Otro")
    windows = "windows" in low
    os_name = ("Windows" if windows else "Android" if "android" in low
               else "iOS" if any(t in low for t in ("iphone", "ipad", "ipod"))
               else "macOS" if "mac os" in low or "macintosh" in low
               else "Linux" if "linux" in low else "Otro")
    device = ("tablet" if "ipad" in low or ("android" in low and "mobile" not in low)
              else "móvil" if any(t in low for t in ("mobile", "iphone", "android"))
              else "escritorio")
    return {"browser_hint": browser, "os_hint": os_name, "device_hint": device,
            "raw_length": len(ua),
            "note": "Heurística por subcadenas: la cabecera puede falsearse; no es una identificación fiable."}


# ------------------------------------------------------------------ utilidades
def ean_upc_check(args: dict[str, Any]) -> dict[str, Any]:
    code = re.sub(r"[\s\-]", "", _str(args, "code"))
    if not code.isdigit() or len(code) not in (8, 12, 13):
        raise ValueError("«code» debe tener 8 (EAN-8), 12 (UPC-A) o 13 (EAN-13) dígitos.")
    body, check = code[:-1], int(code[-1])
    # EAN-13: desde la derecha del cuerpo, pesos 3,1,3,1…; UPC-A/EAN-8: 3,1…
    total = 0
    for i, digit in enumerate(reversed(body)):
        total += int(digit) * (3 if i % 2 == 0 else 1)
    expected = (10 - (total % 10)) % 10
    return {"code": code, "format": {8: "EAN-8", 12: "UPC-A", 13: "EAN-13"}[len(code)],
            "provided_check_digit": check, "expected_check_digit": expected,
            "valid": check == expected}


def fuel_cost(args: dict[str, Any]) -> dict[str, Any]:
    distance = _num(args, "distance_km")
    consumption = _num(args, "consumption_l_per_100km")
    price = _num(args, "price_per_liter")
    passengers = _int(args, "passengers") if args.get("passengers") is not None else 1
    if distance < 0 or consumption < 0 or price < 0 or passengers < 1:
        raise ValueError("Distancia, consumo y precio deben ser ≥ 0; pasajeros ≥ 1.")
    litres = distance * consumption / 100
    cost = litres * price
    return {"litres": _r(litres, 3), "total_cost": _r(cost, 2),
            "cost_per_person": _r(cost / passengers, 2)}


def aspect_ratio_calc(args: dict[str, Any]) -> dict[str, Any]:
    width = _int(args, "width")
    height = _int(args, "height")
    if width <= 0 or height <= 0:
        raise ValueError("Ancho y alto deben ser positivos.")
    g = math.gcd(width, height)
    ratio = width / height
    standards = [(16, 9), (16, 10), (4, 3), (3, 2), (21, 9), (5, 4), (1, 1), (9, 16)]
    nearest = min(standards, key=lambda s: abs(s[0] / s[1] - ratio))
    return {"width": width, "height": height, "simplified": f"{width // g}:{height // g}",
            "decimal": _r(ratio, 4),
            "nearest_standard": f"{nearest[0]}:{nearest[1]}",
            "is_exact_standard": abs(nearest[0] / nearest[1] - ratio) < 1e-9}


def temperature_feels_like(args: dict[str, Any]) -> dict[str, Any]:
    temp = _num(args, "temperature_c")
    wind = _num(args, "wind_kmh") if args.get("wind_kmh") is not None else None
    humidity = _num(args, "humidity_percent") if args.get("humidity_percent") is not None else None
    if wind is not None and temp <= 10 and wind >= 4.8:
        v = wind ** 0.16
        feels = 13.12 + 0.6215 * temp - 11.37 * v + 0.3965 * temp * v
        return {"temperature_c": temp, "feels_like_c": _r(feels, 1), "method": "viento frío (Environment Canada)"}
    if humidity is not None and temp >= 27 and humidity >= 40:
        t, r = temp, humidity
        # Rothfusz (1948), forma habitual:
        feels = (-8.78469475556 + 1.61139411 * t + 2.33854883889 * r - 0.14611605 * t * r
                 - 0.012308094 * t * t - 0.01642482636 * r * r + 0.002211732 * t * t * r
                 + 0.000725664 * t * r * r - 0.000003582 * t * t * r * r)
        return {"temperature_c": temp, "feels_like_c": _r(feels, 1), "method": "índice de calor (Rothfusz)"}
    return {"temperature_c": temp, "feels_like_c": temp,
            "method": "sin corrección aplicable (ni viento frío ni calor húmedo extremo)"}


def tip_split(args: dict[str, Any]) -> dict[str, Any]:
    bill = _num(args, "bill")
    tip_pct = _num(args, "tip_percent") if args.get("tip_percent") is not None else 10.0
    people = _int(args, "people") if args.get("people") is not None else 1
    if bill < 0 or tip_pct < 0 or people < 1:
        raise ValueError("Cuenta y propina deben ser ≥ 0; personas ≥ 1.")
    tip = bill * tip_pct / 100
    total = bill + tip
    return {"tip": _r(tip, 2), "total": _r(total, 2), "per_person": _r(total / people, 2)}


# -------------------------------------------------------------- productividad
def pomodoro_plan(args: dict[str, Any]) -> dict[str, Any]:
    tasks = args.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("«tasks» debe ser una lista no vacía de {nombre, minutos}.")
    focus = _int(args, "focus_minutes") if args.get("focus_minutes") is not None else 25
    brk = _int(args, "break_minutes") if args.get("break_minutes") is not None else 5
    if focus < 1 or brk < 0:
        raise ValueError("«focus_minutes» ≥ 1 y «break_minutes» ≥ 0.")
    start_raw = _str(args, "start_time", "09:00") or "09:00"
    match = re.fullmatch(r"([01]\d|2[0-3]):([0-5]\d)", start_raw)
    if not match:
        raise ValueError("«start_time» debe tener formato HH:MM.")
    cursor = int(match.group(1)) * 60 + int(match.group(2))
    blocks: list[dict[str, Any]] = []

    def fmt(minutes: int) -> str:
        return f"{minutes // 60 % 24:02d}:{minutes % 60:02d}"

    for task in tasks:
        if not isinstance(task, dict):
            raise ValueError("Cada tarea debe ser un objeto con nombre y minutos.")
        name = str(task.get("name") or task.get("nombre") or "Tarea").strip()
        minutes = task.get("minutes", task.get("minutos"))
        if isinstance(minutes, bool) or minutes is None:
            raise ValueError(f"La tarea «{name}» no indica minutos.")
        try:
            minutes = float(minutes)
        except (TypeError, ValueError):
            raise ValueError(f"Los minutos de «{name}» deben ser numéricos.") from None
        if minutes <= 0:
            raise ValueError(f"«{name}» debe durar más de 0 minutos.")
        remaining = minutes
        session = 1
        while remaining > 0:
            block_len = min(focus, remaining)
            blocks.append({"type": "enfoque", "task": name, "session": session,
                           "start": fmt(cursor), "end": fmt(cursor + int(round(block_len))),
                           "minutes": int(round(block_len))})
            cursor += int(round(block_len))
            remaining -= block_len
            session += 1
            if remaining > 0 and brk > 0:
                blocks.append({"type": "descanso", "start": fmt(cursor),
                               "end": fmt(cursor + brk), "minutes": brk})
                cursor += brk
    return {"blocks": blocks, "total_minutes": cursor - (int(match.group(1)) * 60 + int(match.group(2))),
            "end_time": fmt(cursor)}


def habit_streak(args: dict[str, Any]) -> dict[str, Any]:
    raw_dates = args.get("dates")
    if not isinstance(raw_dates, list) or not raw_dates:
        raise ValueError("«dates» debe ser una lista no vacía de fechas AAAA-MM-DD.")
    days = sorted({_parse_iso_date(str(d), "dates") for d in raw_dates})
    ref_raw = _str(args, "today") or _str(args, "reference_date")
    ref = _parse_iso_date(ref_raw, "today") if ref_raw else date.today()
    day_set = set(days)
    anchor = ref if ref in day_set else ref - timedelta(days=1)
    current = 0
    cursor = anchor
    while cursor in day_set:
        current += 1
        cursor -= timedelta(days=1)
    longest = run = 1
    for prev, cur in zip(days, days[1:]):
        run = run + 1 if (cur - prev).days == 1 else 1
        longest = max(longest, run)
    return {"total_days": len(days), "current_streak": current, "longest_streak": longest,
            "first": days[0].isoformat(), "last": days[-1].isoformat()}


# ------------------------------------------------------------------- análisis
def correlation_analysis(args: dict[str, Any]) -> dict[str, Any]:
    xs = _numbers(args, "x_values")
    ys = _numbers(args, "y_values")
    if len(xs) != len(ys) or len(xs) < 2:
        raise ValueError("«x_values» e «y_values» deben tener la misma longitud (≥ 2).")
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx == 0 or syy == 0:
        raise ValueError("Una de las series es constante: la correlación no está definida.")
    r = sxy / math.sqrt(sxx * syy)
    strength = ("muy fuerte" if abs(r) >= 0.9 else "fuerte" if abs(r) >= 0.7
                else "moderada" if abs(r) >= 0.4 else "débil" if abs(r) >= 0.2 else "muy débil")
    direction = "positiva" if r > 0 else "negativa" if r < 0 else "nula"
    return {"points": n, "pearson_r": _r(r, 6), "strength": strength, "direction": direction,
            "note": "Correlación lineal de Pearson; correlación no implica causalidad."}


def trend_analyzer(args: dict[str, Any]) -> dict[str, Any]:
    values = _numbers(args, "values")
    if len(values) < 2:
        raise ValueError("Necesito al menos 2 valores para ajustar una tendencia.")
    n = len(values)
    xs = list(range(n))
    mx, my = sum(xs) / n, sum(values) / n
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, values)) / sum((x - mx) ** 2 for x in xs)
    intercept = my - slope * mx
    yhat = [intercept + slope * x for x in xs]
    ss_res = sum((y - yh) ** 2 for y, yh in zip(values, yhat))
    ss_tot = sum((y - my) ** 2 for y in values)
    r2 = 1 - ss_res / ss_tot if ss_tot else 0.0
    return {"points": n, "slope": _r(slope, 6), "intercept": _r(intercept, 6),
            "r_squared": _r(r2, 6), "next_prediction": _r(intercept + slope * n, 6),
            "note": "Regresión lineal con x = 0..n−1; extrapolar con cautela."}


# -------------------------------------------------------------- razonamiento
class _LogicParser:
    def __init__(self, text: str) -> None:
        self.tokens = self._tokenize(text)
        self.pos = 0

    @staticmethod
    def _tokenize(text: str) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        i = 0
        while i < len(text):
            ch = text[i]
            if ch.isspace():
                i += 1
            elif ch.isalpha():
                out.append(("var", ch.lower()))
                i += 1
            elif ch in "¬~!":
                out.append(("not", ch)); i += 1
            elif ch in "∧&":
                out.append(("and", ch)); i += 1
            elif ch in "∨|":
                out.append(("or", ch)); i += 1
            elif text.startswith("<->", i) or ch == "↔":
                out.append(("iff", "↔")); i += 3 if text.startswith("<->", i) else 1
            elif text.startswith("->", i) or ch == "→":
                out.append(("implies", "→")); i += 2 if text.startswith("->", i) else 1
            elif ch in "()":
                out.append((ch, ch)); i += 1
            else:
                raise ValueError(f"Carácter lógico no reconocido: «{ch}». Usa variables de una letra y ¬ ∧ ∨ → ↔.")
        return out

    def peek(self) -> str | None:
        return self.tokens[self.pos][0] if self.pos < len(self.tokens) else None

    def next(self) -> tuple[str, str]:
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def parse(self) -> tuple:
        node = self._equiv()
        if self.pos != len(self.tokens):
            raise ValueError("La expresión lógica tiene símbolos de más o una paréntesis desbalanceado.")
        return node

    def _equiv(self) -> tuple:
        node = self._impl()
        while self.peek() == "iff":
            self.next()
            node = ("iff", node, self._impl())
        return node

    def _impl(self) -> tuple:
        node = self._or()
        if self.peek() == "implies":
            self.next()
            node = ("implies", node, self._impl())
        return node

    def _or(self) -> tuple:
        node = self._and()
        while self.peek() == "or":
            self.next()
            node = ("or", node, self._and())
        return node

    def _and(self) -> tuple:
        node = self._unary()
        while self.peek() == "and":
            self.next()
            node = ("and", node, self._unary())
        return node

    def _unary(self) -> tuple:
        if self.peek() == "not":
            self.next()
            return ("not", self._unary())
        return self._atom()

    def _atom(self) -> tuple:
        kind = self.peek()
        if kind == "var":
            return ("var", self.next()[1])
        if kind == "(":
            self.next()
            node = self._equiv()
            if self.peek() != ")":
                raise ValueError("Falta el paréntesis de cierre.")
            self.next()
            return node
        raise ValueError("Se esperaba una variable o «(» en la expresión.")


def _eval_logic(node: tuple, env: dict[str, bool]) -> bool:
    kind = node[0]
    if kind == "var":
        return env[node[1]]
    if kind == "not":
        return not _eval_logic(node[1], env)
    left = _eval_logic(node[1], env)
    right = _eval_logic(node[2], env)
    if kind == "and":
        return left and right
    if kind == "or":
        return left or right
    if kind == "implies":
        return (not left) or right
    return left == right  # iff


def truth_table(args: dict[str, Any]) -> dict[str, Any]:
    expression = _str(args, "expression")
    if not expression:
        raise ValueError("«expression» es obligatoria (p. ej. «(p ∧ q) → r»).")
    parser = _LogicParser(expression)
    tree = parser.parse()
    variables = sorted({tok[1] for tok in parser.tokens if tok[0] == "var"})
    if not variables:
        raise ValueError("La expresión no contiene variables.")
    if len(variables) > 6:
        raise ValueError("Máximo 6 variables distintas (64 filas).")
    rows: list[dict[str, Any]] = []
    for mask in range(2 ** len(variables)):
        env = {v: bool((mask >> (len(variables) - 1 - i)) & 1) for i, v in enumerate(variables)}
        rows.append({**env, "result": _eval_logic(tree, env)})
    return {"expression": expression, "variables": variables, "rows": rows,
            "is_tautology": all(r["result"] for r in rows),
            "is_contradiction": not any(r["result"] for r in rows)}


def bayes_calculator(args: dict[str, Any]) -> dict[str, Any]:
    prior = _num(args, "prior_a")
    sensitivity = _num(args, "likelihood_b_given_a")
    false_positive = _num(args, "likelihood_b_given_not_a")
    for name, value in (("prior_a", prior), ("likelihood_b_given_a", sensitivity),
                        ("likelihood_b_given_not_a", false_positive)):
        if not 0 <= value <= 1:
            raise ValueError(f"«{name}» debe estar entre 0 y 1.")
    numerator = sensitivity * prior
    denominator = numerator + false_positive * (1 - prior)
    if denominator == 0:
        raise ValueError("La evidencia es imposible con esos datos (denominador 0).")
    return {"prior_a": prior, "posterior_a_given_b": _r(numerator / denominator, 6),
            "likelihood_ratio": _r(sensitivity / false_positive, 4) if false_positive else None}


_FALLACIES: tuple[tuple[str, str, str], ...] = (
    ("ad hominem", r"(no (le )?creas|no puedes (decir|opinar)|eres (un|una) (tonto|idiota|imbécil)|tú no sabes nada|qué va a saber)", "Ataca a la persona en vez de su argumento."),
    ("apelación a la autoridad", r"(lo dice(n)? (un|el) (experto|premio nobel|cientifico)|según (mi|un) jefe|los expertos dicen que)", "Sustituye la evidencia por el prestigio de quien habla."),
    ("falso dilema", r"(o estás conmigo o|o (esto|aquello) o nada|solo hay dos opciones)", "Presenta dos opciones como únicas existiendo más."),
    ("pendiente resbaladiza", r"(si (permitimos|aceptamos|cedemos).{0,40}(termina|acaba|pronto)|acabará(n)? (todos|todo) )", "Encadena consecuencias sin demostrar cada paso."),
    ("anecdótica", r"(conozco a (alguien|uno)|a mi (primo|vecino|amigo) le pasó|mi abuela siempre)", "Generaliza desde un caso personal."),
    ("circular", r"(porque sí|es (así|verdad) porque|ya lo (dije|he dicho)|por definición es)", "La «prueba» repite la propia afirmación."),
    ("hombre de paja", r"(quieres decir que|entonces (según tú|pretendes que)|o sea que (quieres|defiendes))", "Deforma la postura ajena para atacarla más fácil."),
    ("apelación al pueblo", r"(todo el mundo (sabe|dice|piensa)|la mayoría (de la gente )?piensa que|nadie lo duda)", "Da por verdadero lo que muchos creen."),
)


def fallacy_detector(args: dict[str, Any]) -> dict[str, Any]:
    text = _str(args, "text")
    if not text:
        raise ValueError("«text» es obligatorio.")
    if len(text) > 20000:
        raise ValueError("«text» admite hasta 20 000 caracteres.")
    found = []
    for name, pattern, explanation in _FALLACIES:
        match = re.search(pattern, text, flags=re.I)
        if match:
            found.append({"fallacy": name, "fragment": match.group(0),
                          "explanation": explanation})
    return {"possible_fallacies": found,
            "note": "Detección heurística por patrones cerrados: señala posibles falacias, no sentencia el argumento."}


# ------------------------------------------------------------------ educación
def flashcard_generator(args: dict[str, Any]) -> dict[str, Any]:
    items_raw = args.get("items")
    cards: list[dict[str, str]] = []
    if isinstance(items_raw, list) and items_raw:
        for item in items_raw:
            if not isinstance(item, dict):
                raise ValueError("Cada «items» debe ser {question, answer}.")
            q = str(item.get("question") or item.get("pregunta") or "").strip()
            a = str(item.get("answer") or item.get("respuesta") or "").strip()
            if q and a:
                cards.append({"question": q, "answer": a})
    else:
        text = _str(args, "text")
        if not text:
            raise ValueError("Indica «items» ([{question, answer}]) o «text» con líneas «P: … | R: …».")
        for line in text.splitlines():
            match = re.match(r"\s*P:\s*(.+?)\s*\|\s*R:\s*(.+?)\s*$", line)
            if match:
                cards.append({"question": match.group(1), "answer": match.group(2)})
    if not cards:
        raise ValueError("No encontré tarjetas válidas; usa items o líneas «P: … | R: …».")
    seed = args.get("seed")
    if seed is not None:
        random.Random(str(seed)).shuffle(cards)
    return {"count": len(cards), "cards": cards}


def study_plan(args: dict[str, Any]) -> dict[str, Any]:
    subject = _str(args, "subject") or _str(args, "tema")
    topics = args.get("topics") or args.get("temas")
    hours = _num(args, "hours_per_day") if args.get("hours_per_day") is not None else 2.0
    if not isinstance(topics, list) or not topics:
        raise ValueError("«topics» debe ser una lista no vacía de temas.")
    exam_raw = _str(args, "exam_date")
    exam = _parse_iso_date(exam_raw, "exam_date") if exam_raw else None
    ref_raw = _str(args, "today") or _str(args, "reference_date")
    ref = _parse_iso_date(ref_raw, "today") if ref_raw else date.today()
    if exam is None:
        raise ValueError("Indica «exam_date» (AAAA-MM-DD).")
    if exam < ref:
        raise ValueError("La fecha del examen ya pasó respecto a la referencia.")
    if hours <= 0:
        raise ValueError("«hours_per_day» debe ser positiva.")
    days = (exam - ref).days
    clean_topics = [str(t).strip() for t in topics if str(t).strip()]
    if not clean_topics:
        raise ValueError("«topics» no contiene temas válidos.")
    if days == 0:
        schedule = [{"date": ref.isoformat(), "focus": clean_topics, "hours": _r(hours),
                     "note": "Examen hoy: repaso rápido de todo."}]
        return {"subject": subject, "exam_date": exam.isoformat(), "days_available": 0,
                "schedule": schedule}
    per_day: list[list[str]] = [[] for _ in range(days)]
    for idx, topic in enumerate(clean_topics):
        per_day[min(idx * days // len(clean_topics), days - 1)].append(topic)
    schedule = []
    for offset, day_topics in enumerate(per_day):
        day = ref + timedelta(days=offset)
        if day_topics:
            schedule.append({"date": day.isoformat(), "focus": day_topics, "hours": _r(hours)})
    schedule.append({"date": exam.isoformat(), "focus": ["Repaso general"],
                     "hours": _r(hours), "note": "Día del examen: repaso final ligero."})
    return {"subject": subject, "exam_date": exam.isoformat(), "days_available": days,
            "topics_total": len(clean_topics), "schedule": schedule}


def mental_math_drills(args: dict[str, Any]) -> dict[str, Any]:
    operation = datasets.normalize_key(_str(args, "operation", "suma")) or "suma"
    count = _int(args, "count") if args.get("count") is not None else 10
    ceiling = _int(args, "max_value") if args.get("max_value") is not None else 99
    if operation not in ("suma", "resta", "multiplicacion", "division"):
        raise ValueError("«operation» debe ser: suma, resta, multiplicacion o division.")
    if count < 1 or count > 100 or ceiling < 2:
        raise ValueError("«count» entre 1 y 100; «max_value» al menos 2.")
    seed = args.get("seed", 42)
    rng = random.Random(str(seed))
    drills = []
    for _ in range(count):
        if operation == "suma":
            a, b = rng.randint(2, ceiling), rng.randint(2, ceiling)
            drills.append({"prompt": f"{a} + {b}", "answer": a + b})
        elif operation == "resta":
            a, b = rng.randint(2, ceiling), rng.randint(2, ceiling)
            hi, lo = max(a, b), min(a, b)
            drills.append({"prompt": f"{hi} − {lo}", "answer": hi - lo})
        elif operation == "multiplicacion":
            a, b = rng.randint(2, max(2, ceiling // 10)), rng.randint(2, 12)
            drills.append({"prompt": f"{a} × {b}", "answer": a * b})
        else:
            b = rng.randint(2, 12)
            answer = rng.randint(2, max(2, ceiling // 10))
            drills.append({"prompt": f"{b * answer} ÷ {b}", "answer": answer})
    return {"operation": operation, "count": len(drills), "seed": str(seed), "drills": drills}


# ------------------------------------------------------------------ seguridad
def password_generator(args: dict[str, Any]) -> dict[str, Any]:
    length = _int(args, "length") if args.get("length") is not None else 16
    if length < 6 or length > 128:
        raise ValueError("«length» debe estar entre 6 y 128.")
    pronounceable = bool(args.get("pronounceable"))
    if pronounceable:
        consonants = "bcdfghjklmnpqrstvwxz"
        vowels = "aeiou"
        out = "".join(secrets.choice(consonants) + secrets.choice(vowels)
                      for _ in range((length + 1) // 2))
        return {"password": out[:length], "length": length, "mode": "pronunciable (sílabas CV)"}
    pools: list[str] = []
    if args.get("uppercase", True):
        pools.append(string.ascii_uppercase)
    if args.get("lowercase", True):
        pools.append(string.ascii_lowercase)
    if args.get("digits", True):
        pools.append(string.digits)
    if args.get("symbols", True):
        pools.append("!@#$%^&*()-_=+[]{}<>?")
    if not pools:
        raise ValueError("Activa al menos un tipo de carácter (uppercase, lowercase, digits, symbols).")
    alphabet = "".join(pools)
    for _ in range(100):
        candidate = "".join(secrets.choice(alphabet) for _ in range(length))
        if all(any(ch in pool for ch in candidate) for pool in pools):
            break
    return {"password": candidate, "length": length,
            "classes": len(pools), "mode": "aleatorio con al menos uno de cada clase"}


def password_entropy(args: dict[str, Any]) -> dict[str, Any]:
    password = _str(args, "password")
    if not password:
        raise ValueError("«password» es obligatoria (no se guarda ni se envía a ningún sitio).")
    pool = 0
    if any(c.islower() for c in password):
        pool += 26
    if any(c.isupper() for c in password):
        pool += 26
    if any(c.isdigit() for c in password):
        pool += 10
    if any(not c.isalnum() for c in password):
        pool += 33
    if pool == 0:
        pool = 1
    bits = len(password) * math.log2(pool)
    lowered = password.lower()
    penalties = []
    if re.search(r"(.)\1\1", password):
        penalties.append("repeticiones (triple letra seguida)")
        bits -= 8
    if re.search(r"abcd|bcd|xyz|123|234|345|456|567|678|789|qwerty|asdf|zxcv", lowered):
        penalties.append("secuencia común de teclado/alfabeto")
        bits -= 12
    if re.search(r"\b(19|20)\d\d\b", password) or re.fullmatch(r".*(19|20)\d\d.*", password):
        penalties.append("año reconocible")
        bits -= 6
    bits = max(0.0, bits)
    label = ("muy débil" if bits < 28 else "débil" if bits < 40 else "moderada"
             if bits < 60 else "fuerte" if bits < 90 else "excelente")
    return {"length": len(password), "pool_size": pool, "estimated_bits": round(bits, 1),
            "strength": label, "penalties": penalties,
            "note": "Estimación heurística: un atacante con diccionarios puede tardar menos de lo que sugiere si la contraseña es una palabra común."}


# ------------------------------------------------------------------- finanzas
def compound_growth(args: dict[str, Any]) -> dict[str, Any]:
    principal = _num(args, "principal")
    rate = _num(args, "annual_rate_percent")
    years = _num(args, "years")
    monthly = _num(args, "monthly_contribution") if args.get("monthly_contribution") is not None else 0.0
    if principal < 0 or rate < 0 or years < 0 or monthly < 0 or years > 100:
        raise ValueError("Valores válidos: capital ≥ 0, tasa ≥ 0, años entre 0 y 100, aporte ≥ 0.")
    months = int(round(years * 12))
    monthly_rate = rate / 1200
    balance = principal
    contributed = principal
    for _ in range(months):
        balance = balance * (1 + monthly_rate) + monthly
        contributed += monthly
    return {"initial": _r(principal, 2), "final": _r(balance, 2),
            "contributed": _r(contributed, 2), "interest_earned": _r(balance - contributed, 2),
            "months": months, "note": "Capitalización mensual."}


def savings_goal(args: dict[str, Any]) -> dict[str, Any]:
    target = _num(args, "target")
    current = _num(args, "current") if args.get("current") is not None else 0.0
    monthly = _num(args, "monthly_contribution")
    if target <= 0 or current < 0 or monthly <= 0:
        raise ValueError("Objetivo > 0, ahorro actual ≥ 0 y aporte mensual > 0.")
    if current >= target:
        return {"already_reached": True, "months_needed": 0}
    months = math.ceil((target - current) / monthly)
    result: dict[str, Any] = {"already_reached": False, "months_needed": months}
    start_raw = _str(args, "start_date")
    if start_raw:
        start = _parse_iso_date(start_raw, "start_date")
        total = start.month - 1 + months
        result["target_date"] = date(start.year + total // 12, total % 12 + 1, min(start.day, 28)).isoformat()
    return result


def discount_stack(args: dict[str, Any]) -> dict[str, Any]:
    price = _num(args, "price")
    discounts = args.get("discounts_percent") or args.get("discounts")
    tax = _num(args, "tax_percent") if args.get("tax_percent") is not None else 0.0
    if price < 0 or tax < 0:
        raise ValueError("Precio e impuestos deben ser ≥ 0.")
    steps: list[dict[str, Any]] = []
    current = price
    if isinstance(discounts, list):
        for pct_raw in discounts:
            try:
                pct = float(str(pct_raw).replace(",", "."))
            except (TypeError, ValueError):
                raise ValueError("Cada descuento debe ser un porcentaje numérico.") from None
            if not 0 <= pct <= 100:
                raise ValueError("Cada descuento debe estar entre 0 y 100.")
            new_value = current * (1 - pct / 100)
            steps.append({"discount_percent": pct, "before": _r(current, 2), "after": _r(new_value, 2)})
            current = new_value
    elif discounts is not None:
        raise ValueError("«discounts_percent» debe ser una lista de porcentajes.")
    final = current * (1 + tax / 100) if tax else current
    return {"initial_price": _r(price, 2), "steps": steps,
            "after_discounts": _r(current, 2), "tax_percent": tax,
            "final_price": _r(final, 2), "total_saved": _r(price - current, 2)}


# ---------------------------------------------------------------------- salud
_ACTIVITY_FACTORS = {"sedentario": 1.2, "ligero": 1.375, "moderado": 1.55,
                     "alto": 1.725, "muy_alto": 1.9}


def tmb_calculator(args: dict[str, Any]) -> dict[str, Any]:
    weight = _num(args, "weight_kg")
    height_cm = _num(args, "height_cm")
    age = _num(args, "age")
    sex = datasets.normalize_key(_str(args, "sex"))
    if weight <= 0 or height_cm <= 0 or age < 0:
        raise ValueError("Peso, altura y edad deben ser positivos.")
    if sex in ("hombre", "masculino", "h", "m"):
        bmr = 10 * weight + 6.25 * height_cm - 5 * age + 5
    elif sex in ("mujer", "femenino", "f"):
        bmr = 10 * weight + 6.25 * height_cm - 5 * age - 161
    else:
        raise ValueError("«sex» debe ser hombre o mujer (fórmula de Mifflin-St Jeor).")
    factor_raw = args.get("activity_factor", args.get("activity", "sedentario"))
    if isinstance(factor_raw, str):
        factor = _ACTIVITY_FACTORS.get(datasets.normalize_key(factor_raw))
        if factor is None:
            raise ValueError("«activity» debe ser: sedentario, ligero, moderado, alto o muy_alto (o un número).")
    else:
        try:
            factor = float(factor_raw)
        except (TypeError, ValueError):
            raise ValueError("«activity_factor» debe ser numérico o un nivel conocido.") from None
        if not 1.0 <= factor <= 2.5:
            raise ValueError("El factor de actividad debe estar entre 1.0 y 2.5.")
    return {"bmr_kcal": _r(bmr, 0), "tdee_kcal": _r(bmr * factor, 0),
            "activity_factor": factor, "formula": "Mifflin-St Jeor",
            "note": "Estimación general para adultos; no es consejo médico."}


# ----------------------------------------------------------------------- specs
V61_SKILL_SPECS: tuple[tuple[str, str, str, str, dict[str, Any], Any], ...] = (
    ("quadratic_solver", "Resolutor de cuadráticas", "Matemáticas",
     "Resuelve ax²+bx+c=0: discriminante, raíces (reales o complejas) y vértice de la parábola.",
     {"a": 1, "b": -5, "c": 6}, quadratic_solver),
    ("linear_system_2x2", "Sistemas de ecuaciones 2×2", "Matemáticas",
     "Resuelve un sistema de dos ecuaciones con dos incógnitas y declara si es único, compatible indeterminado o incompatible.",
     {"a1": 2, "b1": 3, "c1": 7, "a2": 1, "b2": -1, "c2": 1}, linear_system_2x2),
    ("statistics_lab", "Laboratorio de estadística", "Matemáticas",
     "Estadística completa de una lista: media, mediana, modas, varianzas poblacional y muestral, desviaciones, cuartiles y rango intercuartílico.",
     {"values": [2, 4, 4, 4, 5, 5, 7, 9]}, statistics_lab),
    ("probability_tools", "Herramientas de probabilidad", "Matemáticas",
     "Combinaciones, permutaciones, probabilidad clásica (favorables/total) y probabilidad binomial puntual.",
     {"operation": "combinations", "n": 10, "r": 3}, probability_tools),
    ("geometry_solver", "Geometría completa", "Matemáticas",
     "Áreas, perímetros y volúmenes de círculo, cuadrado, rectángulo, triángulo (base×altura o Herón), cilindro, esfera, cono y cubo.",
     {"shape": "esfera", "radio": 3}, geometry_solver),
    ("ecuaciones_tools", "Álgebra y progresiones", "Matemáticas",
     "Ecuaciones lineales ax+b=0 y progresiones aritméticas/geométricas: término n-ésimo y suma.",
     {"operation": "progression_term", "kind": "aritmetica", "first": 2, "ratio_or_difference": 3, "n": 10}, algebra_tools),
    ("logarithm_tools", "Logaritmos y raíces", "Matemáticas",
     "Logaritmos en cualquier base, ln, log10, log2, exponencial y raíces n-ésimas, con dominio validado.",
     {"operation": "log", "value": 1000, "base": 10}, logarithm_tools),
    ("fraction_tools", "Operaciones con fracciones", "Matemáticas",
     "Simplifica fracciones y suma, resta, multiplica o divide pares de fracciones, con resultado y decimal.",
     {"operation": "add", "first_numerator": 1, "first_denominator": 2, "second_numerator": 1, "second_denominator": 3}, fraction_tools),
    ("matrix_ops", "Matrices 2×2", "Matemáticas",
     "Determinante, inversa (o aviso de singularidad) y producto de matrices 2×2.",
     {"operation": "determinant", "matrix": [[1, 2], [3, 4]]}, matrix_ops),
    ("country_info", "Países y capitales", "Conocimiento",
     "Capital, continente e idioma principal de 113 países desde la base local, sin red.",
     {"query": "Perú"}, country_info),
    ("element_info", "Elementos químicos", "Conocimiento",
     "Los 118 elementos por símbolo, nombre en español o número atómico.",
     {"query": "Au"}, element_info),
    ("planet_info", "Planetas del sistema solar", "Conocimiento",
     "Los 8 planetas por nombre u orden: tipo, lunas conocidas, diámetro y un dato clave.",
     {"query": "Marte"}, planet_info),
    ("historical_events", "Hechos históricos", "Conocimiento",
     "Hitos por año o por tema en una cronología local de 63 eventos (−44 a 2022).",
     {"year": 1969}, historical_events),
    ("knowledge_search", "Buscador de conocimiento local", "Conocimiento",
     "Recupera el mejor hecho de la base local (planetas, países, elementos y 115 hechos) por relevancia léxica.",
     {"query": "pulpo"}, knowledge_search),
    ("syllable_counter", "Contador de sílabas", "Texto",
     "Sílabas por palabra y totales de un texto (heurística del español: diptongos e hiatos).",
     {"text": "El murciélago duerme en la biblioteca"}, syllable_counter),
    ("verb_conjugator", "Conjugador de verbos", "Texto",
     "Conjuga en presente, futuro o pretérito: patrones regulares y tablas de irregulares frecuentes del español.",
     {"verb": "tener", "tense": "presente"}, verb_conjugator),
    ("synonym_dictionary", "Tesoro de sinónimos", "Texto",
     "Sinónimos y antónimos de 147 entradas comunes en español, desde la base local.",
     {"word": "feliz"}, synonym_dictionary),
    ("rhyme_finder", "Buscador de rimas", "Texto",
     "Rimas asonantes o consonantes de una palabra entre el vocabulario integrado (o tus candidatas).",
     {"word": "casa", "type": "asonante"}, rhyme_finder),
    ("json_summarizer", "Resumen estructural JSON", "Datos",
     "Tipo raíz, conteo de nodos por tipo, profundidad máxima, tamaños de lista y claves de primer nivel.",
     {"text": "{\"a\": [1, 2, {\"b\": true}]}"}, json_summarizer),
    ("data_histogram", "Histograma de datos", "Datos",
     "Histograma textual de una lista numérica en intervalos iguales, con barras proporcionales.",
     {"values": [1, 2, 2, 3, 3, 3, 4, 5, 8, 13], "bins": 5}, data_histogram),
    ("sequence_predictor", "Predictor de sucesiones", "Datos",
     "Detecta sucesiones aritméticas, geométricas, cuadráticas o de primos y predice los tres términos siguientes.",
     {"values": [2, 5, 8, 11, 14]}, sequence_predictor),
    ("iso_week", "Semana ISO del año", "Fechas",
     "Año ISO, número de semana y día de la semana de una fecha (calendario ISO 8601).",
     {"date": "2026-08-15"}, iso_week),
    ("calendar_month", "Calendario del mes", "Fechas",
     "Genera el calendario textual de un mes (semana empezando en lunes).",
     {"year": 2026, "month": 8}, calendar_month),
    ("birthday_countdown", "Cuenta atrás de cumpleaños", "Fechas",
     "Días hasta el próximo cumpleaños (con edad que se cumplirá si das el año de nacimiento); maneja el 29 de febrero con honestidad.",
     {"month": 8, "day": 15, "birth_year": 1990, "reference_date": "2026-08-01"}, birthday_countdown),
    ("port_info", "Puertos y servicios", "Red",
     "Identifica servicios habituales por puerto o por nombre (ssh, https, mysql…) con transporte y descripción.",
     {"port": 443}, port_info),
    ("user_agent_parse", "Analizador de User-Agent", "Red",
     "Estima navegador, sistema y tipo de dispositivo desde una cabecera User-Agent, declarando que es heurístico.",
     {"user_agent": "Mozilla/5.0 (Windows NT 10.0) AppleWebKit/537.36 Chrome/120 Safari/537.36 Edg/120"}, user_agent_parse),
    ("ean_upc_check", "Verificador EAN/UPC", "Utilidades",
     "Valida códigos EAN-8, UPC-A y EAN-13 calculando el dígito de control esperado.",
     {"code": "4006381333931"}, ean_upc_check),
    ("fuel_cost", "Coste de combustible", "Utilidades",
     "Litros y coste de un viaje desde distancia, consumo (l/100 km), precio y pasajeros.",
     {"distance_km": 420, "consumption_l_per_100km": 6.5, "price_per_liter": 1.55, "passengers": 2}, fuel_cost),
    ("aspect_ratio_calc", "Relación de aspecto", "Utilidades",
     "Simplifica ancho:alto, da el decimal y el estándar conocido más cercano (16:9, 4:3…).",
     {"width": 1920, "height": 1080}, aspect_ratio_calc),
    ("temperature_feels_like", "Sensación térmica", "Utilidades",
     "Sensación térmica por viento frío (Environment Canada) o índice de calor (Rothfusz) según condiciones.",
     {"temperature_c": -5, "wind_kmh": 30}, temperature_feels_like),
    ("tip_split", "Cuenta con propina", "Utilidades",
     "Reparte una cuenta con propina en porcentaje entre varias personas.",
     {"bill": 64.50, "tip_percent": 10, "people": 3}, tip_split),
    ("pomodoro_plan", "Plan Pomodoro", "Productividad",
     "Convierte tareas con minutos en bloques de enfoque y descanso con horario (desde una hora de inicio).",
     {"tasks": [{"name": "Redactar informe", "minutos": 70}], "focus_minutes": 25, "break_minutes": 5, "start_time": "09:00"}, pomodoro_plan),
    ("habit_streak", "Rachas de hábitos", "Productividad",
     "Racha actual, mejor racha y total de días desde una lista de fechas de cumplimiento.",
     {"dates": ["2026-08-01", "2026-08-02", "2026-08-03"], "today": "2026-08-03"}, habit_streak),
    ("correlation_analysis", "Correlación de Pearson", "Análisis",
     "Coeficiente de correlación lineal entre dos series, con fuerza y dirección; recuerda que correlación no es causalidad.",
     {"x_values": [1, 2, 3, 4, 5], "y_values": [2, 4, 6, 8, 10]}, correlation_analysis),
    ("trend_analyzer", "Análisis de tendencia", "Análisis",
     "Regresión lineal sobre una serie: pendiente, intercepto, R² y predicción del siguiente valor.",
     {"values": [10, 12, 15, 19, 24]}, trend_analyzer),
    ("truth_table", "Tablas de verdad", "Razonamiento",
     "Tabla de verdad completa de una proposición (¬ ∧ ∨ → ↔, hasta 6 variables), con tautología/contradicción.",
     {"expression": "(p ∧ q) → r"}, truth_table),
    ("bayes_calculator", "Teorema de Bayes", "Razonamiento",
     "Probabilidad posterior P(A|B) desde la prevalencia y las verosimilitudes, con razón de verosimilitud.",
     {"prior_a": 0.01, "likelihood_b_given_a": 0.95, "likelihood_b_given_not_a": 0.05}, bayes_calculator),
    ("fallacy_detector", "Detector de falacias", "Razonamiento",
     "Señala posibles falacias (ad hominem, hombre de paja, falsa autoridad…) por patrones cerrados, con la explicación de cada una.",
     {"text": "Todo el mundo sabe que eso funciona, no necesitas pruebas"}, fallacy_detector),
    ("flashcard_generator", "Generador de tarjetas", "Educación",
     "Crea un mazo de tarjetas pregunta/respuesta desde items o líneas «P: … | R: …», con barajado por semilla.",
     {"items": [{"question": "¿Capital de Perú?", "answer": "Lima"}]}, flashcard_generator),
    ("study_plan", "Plan de estudio", "Educación",
     "Reparte temas por días hasta la fecha del examen y añade un repaso final el día del examen.",
     {"subject": "Historia", "exam_date": "2026-09-01", "hours_per_day": 2, "topics": ["Tema 1", "Tema 2"], "today": "2026-08-01"}, study_plan),
    ("mental_math_drills", "Ejercicios de cálculo mental", "Educación",
     "Genera ejercicios de suma, resta, multiplicación o división exacta con respuestas; reproducible por semilla.",
     {"operation": "multiplicacion", "count": 5, "max_value": 99, "seed": 7}, mental_math_drills),
    ("password_generator", "Generador de contraseñas", "Seguridad",
     "Contraseñas aleatorias con clases configurables (o modo pronunciable por sílabas), generadas con secrets.",
     {"length": 16, "pronounceable": False}, password_generator),
    ("password_entropy", "Entropía de contraseña", "Seguridad",
     "Estima los bits de una contraseña (tamaño del alfabeto × longitud) con penalizaciones declaradas por patrones.",
     {"password": "M3rca-do!2024"}, password_entropy),
    ("compound_growth", "Crecimiento compuesto", "Finanzas",
     "Proyecta un capital con capitalización mensual y aportaciones mensuales: saldo final e interés ganado.",
     {"principal": 1000, "annual_rate_percent": 6, "years": 10, "monthly_contribution": 100}, compound_growth),
    ("savings_goal", "Meta de ahorro", "Finanzas",
     "Calcula en cuántos meses alcanzas un objetivo ahorrando una cantidad mensual, con fecha estimada.",
     {"target": 5000, "current": 1200, "monthly_contribution": 250, "start_date": "2026-08-01"}, savings_goal),
    ("discount_stack", "Descuentos encadenados", "Finanzas",
     "Aplica varios descuentos sucesivos (y el impuesto final si lo hay) paso a paso, sin sumarlos como si fueran uno solo.",
     {"price": 200, "discounts_percent": [20, 10], "tax_percent": 21}, discount_stack),
    ("tmb_calculator", "Tasa metabólica basal", "Salud",
     "TMB (Mifflin-St Jeor) y gasto diario estimado según factor de actividad; estimación general, no consejo médico.",
     {"weight_kg": 70, "height_cm": 175, "age": 35, "sex": "hombre", "activity": "moderado"}, tmb_calculator),
)
