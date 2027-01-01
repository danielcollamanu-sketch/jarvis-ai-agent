"""Degradación elegante sin modelo: respuestas locales deterministas.

Cuando el proveedor LLM no responde (Ollama apagado, URL incorrecta o
entornos sin modelo como una vista previa), JARVIS-H no debe limitarse a
mostrar un error técnico: debe seguir siendo útil. Este módulo responde
sin red ni modelo los casos simples y frecuentes —saludos, identidad,
capacidades, hora/fecha, aritmética acotada, agradecimientos y estado— y
para el resto ofrece una guía accionable para reactivar el modelo.

Es puro y acotado: normaliza acentos, solo acepta saludos breves como
saludo completo, y la aritmética se evalúa con un AST con operadores y
funciones permitidas (sin eval/exec). Nunca finge conversación abierta:
si no reconoce la intención devuelve None y el gestor muestra la guía
de reconexión.
"""
from __future__ import annotations

import ast
import math
import re
import unicodedata
from datetime import datetime

from core.knowledge import datasets  # v61: base local (países, elementos, hechos…)

_MAX_MESSAGE = 600
_WEEKDAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
_MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
           "agosto", "septiembre", "octubre", "noviembre", "diciembre")

_MODO_LOCAL = ("Ahora mismo estoy en modo local: mi modelo de lenguaje "
               "(Ollama) no responde desde aquí —el telón de mi modelo está "
               "cerrado, pero yo sigo en escena—, así que te contesto lo "
               "básico sin él. En tu PC, con Ollama abierto, converso de todo.")


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", str(text or ""))
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    cleaned = plain.lower().strip()
    cleaned = re.sub(r"[¿¡?]+", "", cleaned)
    cleaned = re.sub(r"(?<!\d)!", "", cleaned)  # v53: «5!» es factorial, no puntuacion
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip(" ")


def _bounded(message: str) -> str:
    return message.strip()[:_MAX_MESSAGE] if isinstance(message, str) else ""


# ------------------------------------------------------------------- arithmetic

_MATH_CHARS_RE = re.compile(r"[0-9\s+\-*/().,%a-z]+")
_MATH_FUNCS = {"sqrt": math.sqrt, "abs": abs, "round": round, "min": min, "max": max, "pow": pow}
_MATH_NAMES = {"pi": math.pi, "e": math.e}
_MATH_OPS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow,
             ast.USub, ast.UAdd)


def _eval_math(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_math(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) \
            and not isinstance(node.value, bool):
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value = _eval_math(node.operand)
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.BinOp) and isinstance(node.op, _MATH_OPS):
        left, right = _eval_math(node.left), _eval_math(node.right)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if isinstance(node.op, ast.FloorDiv):
            return left // right
        if isinstance(node.op, ast.Mod):
            return left % right
        return left ** right
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
            and node.func.id in _MATH_FUNCS and not node.keywords:
        args = [_eval_math(arg) for arg in node.args]
        result = _MATH_FUNCS[node.func.id](*args)
        return float(result)
    if isinstance(node, ast.Name) and node.id in _MATH_NAMES:
        return float(_MATH_NAMES[node.id])
    raise ValueError("Expresión no permitida")


def _format_number(value: float) -> str:
    if not math.isfinite(value) or abs(value) >= 1e15:
        raise ValueError("Resultado fuera de rango")
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return f"{value:.6f}".rstrip("0").rstrip(".")


def _try_arithmetic(normalized: str) -> str | None:
    text = normalized
    for prefix in ("cuanto es ", "cuanto da ", "calcula ", "calcular ", "resuelve ",
                   "dime cuanto es ", "cual es el resultado de "):
        if text.startswith(prefix):
            text = text[len(prefix):]
            break
    # v53: «el resto de dividir 17 entre 5» (con infinitivo) antes de que los reemplazos lo deformen.
    resto_m = re.fullmatch(r"(?:el )?resto de dividir (-?\d+(?:[.,]\d+)?) entre (-?\d+(?:[.,]\d+)?)", text)
    if resto_m:
        _ra = float(resto_m.group(1).replace(",", "."))
        _rb = float(resto_m.group(2).replace(",", "."))
        if _rb == 0:
            return ("No se puede calcular el resto al dividir entre cero: "
                    "no existe un número que, multiplicado por 0, dé el dividendo.")
        return f"El resto de dividir {_format_number(_ra)} entre {_format_number(_rb)} es {_format_number(_ra % _rb)}."
    # v58: «el resto de 10 entre 3» sin infinitivo (antes dependía de que «entre» fuera %).
    resto2_m = re.fullmatch(r"(?:el )?resto de (-?\d+(?:[.,]\d+)?) entre (-?\d+(?:[.,]\d+)?)", text)
    if resto2_m:
        _ra = float(resto2_m.group(1).replace(",", "."))
        _rb = float(resto2_m.group(2).replace(",", "."))
        if _rb == 0:
            return ("No se puede calcular el resto al dividir entre cero: "
                    "no existe un número que, multiplicado por 0, dé el dividendo.")
        return f"El resto de dividir {_format_number(_ra)} entre {_format_number(_rb)} es {_format_number(_ra % _rb)}."
    # v67: «divide 100 entre 8 y dime el residuo» / «residuo de dividir 100 entre 8»
    # (enteros; el cociente también se dice porque la pregunta lo implica).
    residuo_m = (re.fullmatch(r"(?:divide|dividir) (-?\d+) entre (-?\d+) (?:y )?(?:dime |calcula |muestrame )?(?:el )?(?:residuo|resto)", text)
                 or re.fullmatch(r"(?:cual es )?(?:el )?(?:residuo|resto)(?: de dividir| de) (-?\d+) entre (-?\d+)", text))
    if residuo_m:
        _ra = int(residuo_m.group(1))
        _rb = int(residuo_m.group(2))
        if _rb == 0:
            return ("No se puede calcular el resto al dividir entre cero: "
                    "no existe un número que, multiplicado por 0, dé el dividendo.")
        return f"{_ra} entre {_rb} = {_ra // _rb} con residuo {_ra % _rb}."
    # v58: imperativos «suma 12 y 18», «resta 50 menos 20», «multiplica 6 por 7»
    # (sobre el texto sin transformar; «divide» lo cubre div_m tras los reemplazos).
    imp_suma = re.fullmatch(r"(?:suma|sumar|anade|anadir) (-?\d+(?:[.,]\d+)?) (?:y|con) (-?\d+(?:[.,]\d+)?)", text)
    imp_resta = re.fullmatch(r"(?:resta|restar) (-?\d+(?:[.,]\d+)?) (?:menos|y) (-?\d+(?:[.,]\d+)?)", text)
    imp_mult = re.fullmatch(r"(?:multiplica|multiplicar) (-?\d+(?:[.,]\d+)?) (?:por|x) (-?\d+(?:[.,]\d+)?)", text)
    for _imp, _sign in ((imp_suma, "+"), (imp_resta, "-"), (imp_mult, "×")):
        if _imp:
            _ia = float(_imp.group(1).replace(",", "."))
            _ib = float(_imp.group(2).replace(",", "."))
            _res = _ia + _ib if _sign == "+" else (_ia - _ib if _sign == "-" else _ia * _ib)
            return f"{_format_number(_ia)} {_sign} {_format_number(_ib)} = {_format_number(_res)}."
    cero_word = bool(re.search(r"\b(entre|por) cero\b", text))  # v46: «entre cero» con palabras
    text = (text.replace("×", "*").replace("÷", "/").replace("^", "**")
            .replace(" x ", " * ").replace(" por ", " * ")
            .replace(" mas ", " + ").replace(" menos ", " - ")  # v41: lenguaje natural
            .replace(" dividido entre ", " / ").replace(" dividido por ", " / ")
            .replace(" modulo ", " % ").replace(" mod ", " % ")
            .replace(" elevado a ", " ** ").replace(" a la potencia de ", " ** ")
            .replace(" a la potencia ", " ** ")
            .replace("resto de ", "").replace(" entre ", " / "))  # v46: operadores con palabras; v58: «entre» divide (el resto ya se resolvió arriba)
    # v46: fracciones y raíces expresadas con palabras.
    word = re.fullmatch(
        r"(la mitad|el doble|el triple|un tercio|la tercera parte|un cuarto|la cuarta parte)"
        r" de (-?\d+(?:[.,]\d+)?)", text)
    if word:
        factors = {"la mitad": (0.5, "La mitad"), "el doble": (2.0, "El doble"),
                   "el triple": (3.0, "El triple"), "un tercio": (1 / 3, "Un tercio"),
                   "la tercera parte": (1 / 3, "La tercera parte"),
                   "un cuarto": (0.25, "Un cuarto"), "la cuarta parte": (0.25, "La cuarta parte")}
        factor, label = factors[word.group(1)]
        base = float(word.group(2).replace(",", "."))
        try:
            return f"{label} de {_format_number(base)} es {_format_number(base * factor)}."
        except (ValueError, OverflowError):
            return None
    root = re.fullmatch(r"(?:cual es )?(?:la )?raiz (cuadrada|cubica) de (-?\d+(?:[.,]\d+)?)", text)
    if root:
        base = float(root.group(2).replace(",", "."))
        try:
            if root.group(1) == "cuadrada":
                if base < 0:
                    return "La raíz cuadrada de un número negativo no es un número real."
                return (f"La raíz cuadrada de {_format_number(base)} es "
                        f"{_format_number(math.sqrt(base))}.")
            value = math.copysign(abs(base) ** (1 / 3), base) if base else 0.0
            return f"La raíz cúbica de {_format_number(base)} es {_format_number(value)}."
        except (ValueError, OverflowError):
            return None
    # v51: media/promedio de una lista («la media de 4, 6 y 8»).
    _NP = r"-?\d+(?:[.,]\d+)?"
    media_m = re.fullmatch(
        r"(?:cual es )?(?:la )?(?:media|promedio)(?: aritmetica)? de ("
        + _NP + r"(?:(?:\s*,\s*|\s+y\s+|\s+e\s+)" + _NP + r")+)", text)
    if media_m:
        vals = [float(x.replace(",", ".")) for x in re.findall(_NP, media_m.group(1))]
        if len(vals) >= 2:
            return (f"La media de {', '.join(_format_number(v) for v in vals)} "
                    f"es {_format_number(sum(vals) / len(vals))}.")
    # v51: suma de un rango («suma de los números del 1 al 10»).
    suma_m = re.fullmatch(r"(?:la )?suma(?: de los (?:numeros|enteros)| los (?:numeros|enteros))? (?:del|de) (\d+) (?:al|a) (\d+)", text)
    if suma_m:
        lo, hi = sorted((int(suma_m.group(1)), int(suma_m.group(2))))
        total = (lo + hi) * (hi - lo + 1) // 2
        return f"La suma de los números del {lo} al {hi} es {total}."
    # v51: máximo común divisor y mínimo común múltiplo.
    mcd_m = re.fullmatch(r"(?:maximo comun divisor|mcd) de (\d+) y (\d+)", text)
    if mcd_m:
        a, b = int(mcd_m.group(1)), int(mcd_m.group(2))
        return f"El máximo común divisor de {a} y {b} es {math.gcd(a, b)}."
    mcm_m = re.fullmatch(r"(?:minimo comun multiplo|mcm) de (\d+) y (\d+)", text)
    if mcm_m:
        a, b = int(mcm_m.group(1)), int(mcm_m.group(2))
        return f"El mínimo común múltiplo de {a} y {b} es {math.lcm(a, b)}."
    # v51: raíz enésima con ordinal («raíz cuarta de 16», «raíz 5 de 32»).
    _ROOTN = {"cuarta": 4, "quinta": 5, "sexta": 6, "septima": 7,
              "octava": 8, "novena": 9, "decima": 10}
    rootn = re.fullmatch(
        r"(?:cual es )?(?:la )?raiz (cuarta|quinta|sexta|septima|octava|novena|decima|\d+)"
        r" de (-?\d+(?:[.,]\d+)?)", text)
    if rootn:
        kind = rootn.group(1)
        n_root = int(kind) if kind.isdigit() else _ROOTN[kind]
        base_n = float(rootn.group(2).replace(",", "."))
        try:
            if base_n < 0 and n_root % 2 == 0:
                return f"La raíz {kind} de un número negativo no es un número real."
            value_n = math.copysign(abs(base_n) ** (1.0 / n_root), base_n) if base_n else 0.0
            return f"La raíz {kind} de {_format_number(base_n)} es {_format_number(value_n)}."
        except (ValueError, OverflowError):
            return None
    # v51: fracción de una cantidad («1/3 de 90»).
    frac_m = re.fullmatch(
        r"(-?\d+(?:[.,]\d+)?)\s*/\s*(\d+(?:[.,]\d+)?) de (-?\d+(?:[.,]\d+)?)", text)
    if frac_m:
        fa, fb, fc = (float(frac_m.group(i).replace(",", ".")) for i in (1, 2, 3))
        if fb:
            return (f"{_format_number(fa)}÷{_format_number(fb)} de {_format_number(fc)} "
                    f"es {_format_number(fa * fc / fb)}.")
    # v51: factores con palabras encadenados («el doble de la mitad de 40»).
    _FACT = {"la mitad": 0.5, "el doble": 2.0, "el triple": 3.0,
             "un tercio": 1 / 3, "la tercera parte": 1 / 3,
             "un cuarto": 0.25, "la cuarta parte": 0.25}
    chain_m = re.fullmatch(
        r"((?:(?:la mitad|el doble|el triple|un tercio|la tercera parte|un cuarto|la cuarta parte) de )+)"
        r"(-?\d+(?:[.,]\d+)?)", text)
    if chain_m and chain_m.group(1).count(" de ") >= 2:
        chained = float(chain_m.group(2).replace(",", "."))
        for _name in re.findall(
                r"la mitad|el doble|el triple|un tercio|la tercera parte|un cuarto|la cuarta parte",
                chain_m.group(1)):
            chained *= _FACT[_name]
        _label = chain_m.group(1) + chain_m.group(2)
        return f"{_label[0].upper()}{_label[1:]} es {_format_number(chained)}."
    # v51: logaritmos («logaritmo de 100», «logaritmo natural de 2.7», «en base 2»).
    log_m = re.fullmatch(
        r"(?:cual es )?(?:el )?logaritmo(?: (natural)|(?: en base| base) (\d+(?:[.,]\d+)?))?"
        r" de (-?\d+(?:[.,]\d+)?)", text)
    if log_m:
        base_l = float(log_m.group(3).replace(",", "."))
        if base_l <= 0:
            return "El logaritmo de un número menor o igual que cero no es un número real."
        try:
            if log_m.group(1):
                return (f"El logaritmo natural de {_format_number(base_l)} es "
                        f"{_format_number(math.log(base_l))}.")
            if log_m.group(2):
                nb = float(log_m.group(2).replace(",", "."))
                if nb <= 0 or nb == 1:
                    return "La base de un logaritmo debe ser positiva y distinta de 1."
                return (f"El logaritmo en base {_format_number(nb)} de "
                        f"{_format_number(base_l)} es {_format_number(math.log(base_l, nb))}.")
            return (f"El logaritmo de {_format_number(base_l)} es "
                    f"{_format_number(math.log10(base_l))}.")
        except (ValueError, OverflowError):
            return None
    # v51: trigonometría en grados («seno de 90 grados»).
    trig_m = re.fullmatch(
        r"(?:cual es )?(?:el )?(seno|coseno|tangente)(?: de)? (-?\d+(?:[.,]\d+)?)(?: grados)?", text)
    if trig_m:
        _fn, _raw = trig_m.group(1), trig_m.group(2)
        _ang = float(_raw.replace(",", "."))
        _rad = math.radians(_ang)
        try:
            if _fn == "seno":
                _val = math.sin(_rad)
            elif _fn == "coseno":
                _val = math.cos(_rad)
            elif abs(math.cos(_rad)) < 1e-12:
                return f"La tangente de {_format_number(_ang)} grados no está definida (el coseno es cero)."
            else:
                _val = math.tan(_rad)
        except (ValueError, OverflowError):
            return None
        return f"El {_fn} de {_format_number(_ang)} grados es {_format_number(_val)}."
    # v53: factorial («factorial de 5», «5!»).
    fact_m = re.fullmatch(r"(?:el )?factorial de (\d+)|(\d+)!", text)
    if fact_m:
        _n = int(fact_m.group(1) or fact_m.group(2))
        if _n <= 1000:
            return f"El factorial de {_n} es {math.factorial(_n)}."
    # v53: producto de un rango de números.
    prod_m = re.fullmatch(r"(?:el )?producto de los numeros del (\d+) al (\d+)", text)
    if prod_m:
        _lo, _hi = sorted((int(prod_m.group(1)), int(prod_m.group(2))))
        if _hi - _lo <= 2000 and _hi <= 100000:
            _prod = 1
            for _k in range(_lo, _hi + 1):
                _prod *= _k
            return f"El producto de los números del {_lo} al {_hi} es {_prod}."
        return "El producto es enorme (miles de dígitos): no lo escribo entero de memoria."
    # v53: suma de pares/impares de un rango (serie aritmética).
    par_m = re.fullmatch(r"(?:la )?suma de los (pares|impares) (?:del|de) (\d+) (?:al|a) (\d+)", text)
    if par_m:
        _want_par = par_m.group(1) == "pares"
        _lo, _hi = sorted((int(par_m.group(2)), int(par_m.group(3))))
        _first = _lo if (_lo % 2 == 0) == _want_par else _lo + 1
        _last = _hi if (_hi % 2 == 0) == _want_par else _hi - 1
        if _first <= _last:
            _count = (_last - _first) // 2 + 1
            _total_par = _count * (_first + _last) // 2
            return f"La suma de los {par_m.group(1)} del {_lo} al {_hi} es {_total_par}."
    # v53: números romanos en ambas direcciones (solo forma canónica: otra cosa, silencio honesto).
    _ROMAN_TABLE = ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
                    (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"))

    def _to_roman(_v: int) -> str:
        _out = []
        for _val, _sym in _ROMAN_TABLE:
            while _v >= _val:
                _out.append(_sym)
                _v -= _val
        return "".join(_out)

    def _from_roman(_tok: str) -> int | None:
        _vals = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100, "d": 500, "m": 1000}
        _total_f, _prev = 0, 0
        for _ch in reversed(_tok):
            _cur = _vals.get(_ch)
            if _cur is None:
                return None
            _total_f += -_cur if _cur < _prev else _cur
            _prev = max(_prev, _cur)
        return _total_f

    roman_m = re.fullmatch(r"(?:cual es )?(?:el )?(?:numero )?(\d+) en romano", text)
    if roman_m:
        _rv = int(roman_m.group(1))
        if 1 <= _rv <= 3999:
            return f"{_rv} en romano es {_to_roman(_rv)}."
        return "Solo convierto números romanos entre 1 y 3999."
    roman_from = re.fullmatch(r"que numero es ([ivxlcdm]+)", text)
    if roman_from:
        _rv = _from_roman(roman_from.group(1))
        if _rv is not None and 1 <= _rv <= 3999 and _to_roman(_rv).lower() == roman_from.group(1):
            return f"{roman_from.group(1).upper()} es el número {_rv}."
        return None
    # v53: bases numéricas (binario/hexadecimal desde decimal; binario → decimal).
    bin_m = re.fullmatch(r"(?:cual es )?(?:pasa |convierte )?(-?\d+) (?:en binario|a binario)", text)
    if bin_m:
        _bv = int(bin_m.group(1))
        return f"{_bv} en binario es {'-' if _bv < 0 else ''}{bin(abs(_bv))[2:]}."
    dec_m = re.fullmatch(r"([01]{1,1024}) en decimal", text)
    if dec_m:
        _db = dec_m.group(1)
        return (f"{_db} en binario es {int(_db, 2)} en decimal; "
                f"y {_db} en decimal es {bin(int(_db))[2:]} en binario.")
    decany_m = re.fullmatch(r"(-?\d{1,400}) en decimal", text)
    if decany_m:
        _dv = int(decany_m.group(1))
        return f"{_dv} en decimal es {'-' if _dv < 0 else ''}{bin(abs(_dv))[2:]} en binario."
    # v57: hexadecimal con letras a decimal («ff en decimal», «pasa FF a decimal»).
    hexdec_m = re.fullmatch(r"(?:cual es )?(?:pasa |convierte )?([0-9a-fA-F]*[a-fA-F][0-9a-fA-F]*) (?:en decimal|a decimal)", text)
    if hexdec_m:
        return f"{hexdec_m.group(1).upper()} en hexadecimal es {int(hexdec_m.group(1), 16)} en decimal."
    hex_m = re.fullmatch(r"(?:cual es )?(?:pasa |convierte )?(-?\d+) (?:en hexadecimal|a hexadecimal)", text)
    if hex_m:
        _hv = int(hex_m.group(1))
        return f"{_hv} en hexadecimal es {'-' if _hv < 0 else ''}{format(abs(_hv), 'X')}."
    # v53: potencias con nombre y vecinos («2 al cuadrado», «número siguiente a 41»).
    pow_m = re.fullmatch(r"(?:cual es )?(-?\d+(?:[.,]\d+)?) al (cuadrado|cubo)", text)
    if pow_m:
        _pv = float(pow_m.group(1).replace(",", "."))
        _exp = 2 if pow_m.group(2) == "cuadrado" else 3
        return f"{_format_number(_pv)} al {pow_m.group(2)} es {_format_number(_pv ** _exp)}."
    neigh_m = re.fullmatch(r"(?:numero )?(siguiente|anterior)(?: numero)? a (-?\d+)", text)
    if neigh_m:
        _nv = int(neigh_m.group(2)) + (1 if neigh_m.group(1) == "siguiente" else -1)
        return f"El número {neigh_m.group(1)} a {neigh_m.group(2)} es {_nv}."
    # v53: imperativo «divide 100 entre 4» (v58: «entre» ya llega como «/», no como «%» — se
    # aceptan ambos; el infinitivo «dividir» queda para el resto-de-dividir, que ya evaluó %).
    div_m = re.fullmatch(r"(?:divide) (-?\d+(?:[.,]\d+)?) (?:%|/) (-?\d+(?:[.,]\d+)?)", text)
    if div_m:
        _da = float(div_m.group(1).replace(",", "."))
        _db = float(div_m.group(2).replace(",", "."))
        if _db == 0:
            return ("No se puede dividir entre cero: no existe un número que, "
                    "multiplicado por 0, dé el dividendo.")
        return f"{_format_number(_da)} ÷ {_format_number(_db)} = {_format_number(_da / _db)}."
    # v53: «¿cuánto queda de 100 si gasto 35?» y conteo con billetes/monedas.
    queda_m = re.fullmatch(
        r"(?:cuanto )?(?:me )?queda(?:n)? de (-?\d+(?:[.,]\d+)?) si (?:gasto|pierdo|retiro|quito) (-?\d+(?:[.,]\d+)?)", text)
    if queda_m:
        _qa = float(queda_m.group(1).replace(",", "."))
        _qb = float(queda_m.group(2).replace(",", "."))
        return f"Te quedan {_format_number(_qa - _qb)} de {_format_number(_qa)}."
    bil_m = re.fullmatch(
        r"(?:tengo )?(\d+) billetes? de (-?\d+(?:[.,]\d+)?) y (\d+) monedas? de (-?\d+(?:[.,]\d+)?)(?: cuanto tengo)?", text)
    if bil_m:
        _tb = int(bil_m.group(1)) * float(bil_m.group(2).replace(",", "."))             + int(bil_m.group(3)) * float(bil_m.group(4).replace(",", "."))
        return (f"Tienes {_format_number(_tb)} en total "
                f"({bil_m.group(1)}×{_format_number(float(bil_m.group(2).replace(',', '.')))}"
                f" + {bil_m.group(3)}×{_format_number(float(bil_m.group(4).replace(',', '.')))}).")
    # v53: redondeo escolar (mitad hacia arriba, no bancario de Python).
    red_m = re.fullmatch(r"(?:redondea|redondear) (-?\d+(?:[.,]\d+)?) a (\d+) decimales?", text)
    if red_m:
        from decimal import ROUND_HALF_UP, Decimal
        _d = min(int(red_m.group(2)), 10)
        _orig = float(red_m.group(1).replace(",", "."))
        _rounded = float(Decimal(red_m.group(1).replace(",", ".")).quantize(
            Decimal(1).scaleb(-_d), rounding=ROUND_HALF_UP))
        return f"{_format_number(_orig)} redondeado a {_d} decimales es {_format_number(_rounded)}."
    match = _MATH_CHARS_RE.fullmatch(text)
    if not match:
        return None
    candidate = re.sub(r"(?<=\d),(?=\d)", ".", text)
    candidate = candidate.replace(" ", "")
    # v46: dividir (o el resto) entre cero merece respuesta honesta, no silencio.
    if cero_word or re.search(r"[/%]-?0+(?:\.0+)?$", candidate):
        return ("No se puede dividir entre cero (ni calcular el resto al dividir "
                "entre cero): no existe un número que, multiplicado por 0, dé el dividendo.")
    if not re.search(r"\d", candidate) or not re.search(r"[+\-*/%]", candidate):
        return None
    if len(candidate) > 80 or candidate.count("(") != candidate.count(")"):
        return None
    try:
        tree = ast.parse(candidate, mode="eval")
        result = _eval_math(tree)
        formatted = _format_number(result)
    except (ValueError, TypeError, ZeroDivisionError, OverflowError, SyntaxError, MemoryError):
        return None
    pretty = candidate.replace("**", "^").replace("*", "×").replace("/","÷")
    return f"{pretty} = {formatted}."


# ---------------------------------------------------------------------- intents

_GREETING_RE = re.compile(
    r"^(hola|buenas|buenos dias|buenas tardes|buenas noches|buen dia|hey|hello|hi)"
    r"(\s*,?\s+jarvis)?(\s*,?\s*(que tal|como estas|como estas hoy))?[. ]*$")


def _greeting_reply(hour: int, seed: int = 0) -> str:
    if 6 <= hour < 13:
        opening = "¡Buenas! Buenos días."
    elif 13 <= hour < 21:
        opening = "¡Buenas tardes!"
    else:
        opening = "¡Buenas noches!"
    tails = (
        "¿En qué te ayudo? Puedo darte la hora, hacer cálculos simples "
        "y mostrarte mis herramientas locales mientras tanto — todo en modo local.",
        "¿Por dónde empezamos? La hora, los cálculos y el panel de "
        "herramientas están a mano aunque esté en modo local.",
        "Cuéntame qué necesitas: sin modelo igual te ayudo con la hora, "
        "los cálculos y mis 272 herramientas, todo en modo local.",
    )
    return f"{opening} Soy JARVIS-H. {_MODO_LOCAL} {tails[seed % len(tails)]}"


# ------------------------------------------------------------- v28: más local

_UNIT_FACTORS: dict[str, tuple[str, float]] = {
    "km": ("m", 1000.0), "metros": ("m", 1.0),
    "kilometros": ("m", 1000.0), "kilometro": ("m", 1000.0), "milla": ("m", 1609.344),
    "kilos": ("g", 1000.0), "kilo": ("g", 1000.0), "gramo": ("g", 1.0),
    "millas": ("m", 1609.344),
    "centimetros": ("m", 0.01), "centimetro": ("m", 0.01),
    "milimetros": ("m", 0.001), "milimetro": ("m", 0.001),
    "pulgadas": ("m", 0.0254), "pulgada": ("m", 0.0254),
    "pies": ("m", 0.3048), "pie": ("m", 0.3048),
    "galones": ("ml", 3785.41), "galon": ("ml", 3785.41),
    "segundos": ("min", 1 / 60), "segundo": ("min", 1 / 60),
    "centimetros": ("m", 0.01), "centimetro": ("m", 0.01),
    "milimetros": ("m", 0.001), "milimetro": ("m", 0.001),
    "pulgadas": ("m", 0.0254), "pulgada": ("m", 0.0254),
    "pies": ("m", 0.3048), "pie": ("m", 0.3048),
    "galones": ("ml", 3785.41), "galon": ("ml", 3785.41),
    "segundos": ("min", 1 / 60), "segundo": ("min", 1 / 60),
    "centimetros": ("m", 0.01), "centimetro": ("m", 0.01),
    "milimetros": ("m", 0.001), "milimetro": ("m", 0.001),
    "pulgadas": ("m", 0.0254), "pulgada": ("m", 0.0254),
    "pies": ("m", 0.3048), "pie": ("m", 0.3048),
    "galones": ("ml", 3785.41), "galon": ("ml", 3785.41),
    "segundos": ("min", 1 / 60), "segundo": ("min", 1 / 60),
    "horas": ("min", 60.0), "hora": ("min", 60.0),
    "minutos": ("min", 1.0), "min": ("min", 1.0),
    "dias": ("min", 1440.0), "dia": ("min", 1440.0),
    "semanas": ("min", 10080.0), "semana": ("min", 10080.0),  # v67
    "kg": ("g", 1000.0), "gramos": ("g", 1.0), "g": ("g", 1.0),
    "litros": ("ml", 1000.0), "litro": ("ml", 1000.0), "ml": ("ml", 1.0),
    # v61: velocidad, presión, energía y datos (bases m/s, pa, j, b).
    "m/s": ("m/s", 1.0), "km/h": ("m/s", 1000 / 3600), "mph": ("m/s", 0.44704),
    "nudos": ("m/s", 0.514444), "pa": ("pa", 1.0), "kpa": ("pa", 1000.0),
    "bar": ("pa", 100000.0), "atm": ("pa", 101325.0), "psi": ("pa", 6894.757293168),
    "j": ("j", 1.0), "julios": ("j", 1.0), "kj": ("j", 1000.0),
    "cal": ("j", 4.184), "kcal": ("j", 4184.0), "kwh": ("j", 3600000.0),
    "bit": ("b", 0.125), "bits": ("b", 0.125), "b": ("b", 1.0),
    "byte": ("b", 1.0), "bytes": ("b", 1.0), "kb": ("b", 1000.0),
    "mb": ("b", 1000000.0), "gb": ("b", 1000000000.0), "tb": ("b", 1000000000000.0),
}
_UNIT_RE = r"(km/h|m/s|kilometros?|centimetros?|milimetros?|pulgadas?|galones?|metros?|millas?|pies|pie|horas?|segundos?|minutos|min|dias|dia|semanas?|kg|kilos?|gramos?|litros?|ml|mph|nudos|kpa|psi|bar|atm|pa|julios?|kj|kcal|kwh|cal|bits?|bytes?|kb|mb|gb|tb|km|g)"


def _date_phrase(moment: datetime) -> str:
    return (f"{_WEEKDAYS[moment.weekday()]} {moment.day} de "
            f"{_MONTHS[moment.month - 1]} de {moment.year}")


def _try_date_math(text: str, now: datetime) -> str | None:
    from datetime import timedelta
    if text in ("manana", "y manana") or re.fullmatch(r"(que dia sera|que dia es) manana", text):
        return f"Mañana es {_date_phrase(now + timedelta(days=1))}."
    if text in ("ayer", "y ayer") or re.fullmatch(r"(que dia fue|que dia era) ayer", text):
        return f"Ayer fue {_date_phrase(now - timedelta(days=1))}."
    if "cuantos dias faltan" in text and "fin de ano" in text:
        target = now.replace(month=12, day=31).date()
        days = (target - now.date()).days
        return f"Faltan {days} día(s) para que termine el año ({_date_phrase(now.replace(month=12, day=31))})."
    if "cuantos dias faltan" in text and "navidad" in text:
        from datetime import date
        target = date(now.year, 12, 25)
        if target < now.date():
            target = date(now.year + 1, 12, 25)
        days = (target - now.date()).days
        if days == 0:
            return "¡Hoy es Navidad! ¡Felices fiestas!"
        return f"Faltan {days} día(s) para Navidad ({_date_phrase(datetime(target.year, target.month, target.day))})."
    # v46: «dentro de N días» (futuro) y «hace N días» (pasado).
    ahead = re.fullmatch(
        r"(?:que dia (?:es|sera) )?(?:dentro de |en )(\d+) dias?(?: que dia (?:es|sera))?", text)
    if ahead:
        n = int(ahead.group(1))
        if n <= 36500:
            return f"Dentro de {n} día(s) será {_date_phrase(now + timedelta(days=n))}."
    behind = re.fullmatch(
        r"(?:que dia (?:fue|era) )?hace (\d+) dias?(?: que dia (?:fue|era))?", text)
    if behind:
        n = int(behind.group(1))
        if n <= 36500:
            return f"Hace {n} día(s) fue {_date_phrase(now - timedelta(days=n))}."
    # v51: «dentro de una semana» / «hace dos semanas» (palabras y número).
    ahead_w = re.fullmatch(
        r"(?:que dia (?:es|sera) )?(?:dentro de |en )(una|uno|dos|tres|cuatro|cinco|\d+) semanas?(?: que dia (?:es|sera))?", text)
    if ahead_w:
        raw_w = ahead_w.group(1)
        nw = {"una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5}.get(raw_w) or int(raw_w)
        if nw <= 5200:
            return f"Dentro de {nw} semana(s) será {_date_phrase(now + timedelta(days=7 * nw))}."
    behind_w = re.fullmatch(
        r"(?:que dia (?:fue|era) )?hace (una|uno|dos|tres|cuatro|cinco|\d+) semanas?(?: que dia (?:fue|era))?", text)
    if behind_w:
        raw_w = behind_w.group(1)
        nw = {"una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5}.get(raw_w) or int(raw_w)
        if nw <= 5200:
            return f"Hace {nw} semana(s) fue {_date_phrase(now - timedelta(days=7 * nw))}."
    # v53: «¿cuántos meses hay entre enero y junio?» (diferencia de meses con nombre).
    meses_m = re.search(r"cuantos meses hay entre (\w+) y (\w+)", text)
    if meses_m and meses_m.group(1) in _MONTHS and meses_m.group(2) in _MONTHS:
        _diff = abs(_MONTHS.index(meses_m.group(1)) - _MONTHS.index(meses_m.group(2)))
        return f"Entre {meses_m.group(1)} y {meses_m.group(2)} hay {_diff} mes(es)."
    # v51: cuenta atrás genérica («¿cuántos días faltan para el 31 de diciembre?»).
    if "cuantos dias faltan" in text:
        fechas = _find_dates(text, now.year)
        if fechas:
            target = fechas[0]
            hoy = now.date()
            if target < hoy:
                try:
                    target = target.replace(year=target.year + 1)
                except ValueError:
                    return None
            days = (target - hoy).days
            return (f"Faltan {days} día(s) para el {target.day} de "
                    f"{_MONTHS[target.month - 1]} "
                    f"({_date_phrase(datetime(target.year, target.month, target.day))}).")
    return None


def _try_units(text: str) -> str | None:
    def fmt(value: float) -> str:
        return _format_number(value)

    # v69: «2 días y medio» convertía solo los días enteros (48 h ≠ 60 h).
    text = re.sub(
        r"(\d+(?:[.,]\d+)?)\s*(dias?|semanas?|horas?)\s+y\s+medio",
        lambda mm: f"{float(mm.group(1).replace(',', '.')) + 0.5:g} {mm.group(2)}",
        text,
    )

    def convert(value: float, from_unit: str, to_unit: str) -> float | None:
        src = _UNIT_FACTORS.get(from_unit)
        dst = _UNIT_FACTORS.get(to_unit)
        if not src or not dst or src[0] != dst[0]:
            return None
        return value * src[1] / dst[1]

    match = re.search(r"(\d+(?:[.,]\d+)?)\s*" + _UNIT_RE + r"\s+(?:a|en)\s+" + _UNIT_RE + r"\b", text)
    if match:
        try:
            value = float(match.group(1).replace(",", "."))
            result = convert(value, match.group(2), match.group(3))
            if result is not None:
                return f"{fmt(value)} {match.group(2)} = {fmt(result)} {match.group(3)}."
        except (ValueError, OverflowError):
            return None
    # v70: compuestos «¿cuántas horas son 2 días y 3 horas?» (antes se
    # convertía solo el primer término y el resto se perdía en silencio).
    compound = re.search(r"(?:cuantos|cuantas)\s+" + _UNIT_RE + r"\s+(?:son|es|hay en)\s+(\d+(?:[.,]\d+)?)\s*" + _UNIT_RE + r"\s+y\s+(\d+(?:[.,]\d+)?)\s*" + _UNIT_RE + r"\b", text)
    if compound:
        try:
            target_u = compound.group(1)
            n1 = float(compound.group(2).replace(",", "."))
            n2 = float(compound.group(4).replace(",", "."))
            r1 = convert(n1, compound.group(3), target_u)
            r2 = convert(n2, compound.group(5), target_u)
            if r1 is not None and r2 is not None:
                return (f"{fmt(n1)} {compound.group(3)} y {fmt(n2)} {compound.group(5)} "
                        f"= {fmt(r1 + r2)} {target_u}.")
        except (ValueError, OverflowError):
            return None
    # v70: compuesto con palabras («¿cuántas horas hay en tres días y una
    # semana?»): la rama v67 convertía solo el primer término.
    _num_word = r"(\d+(?:[.,]\d+)?|una|un|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|doce)"
    compound_w = re.search(r"(?:cuantos|cuantas)\s+" + _UNIT_RE + r"\s+(?:son|es|hay en)\s+" + _num_word + r"\s*" + _UNIT_RE + r"\s+y\s+" + _num_word + r"\s*" + _UNIT_RE + r"\b", text)
    if compound_w:
        def _nw(raw: str) -> float:
            return float(raw.replace(",", ".")) if raw[0].isdigit() else _V67_WORD_NUMBERS[raw]
        try:
            target_u = compound_w.group(1)
            n1, n2 = _nw(compound_w.group(2)), _nw(compound_w.group(4))
            r1 = convert(n1, compound_w.group(3), target_u)
            r2 = convert(n2, compound_w.group(5), target_u)
            if r1 is not None and r2 is not None:
                return (f"{fmt(n1)} {compound_w.group(3)} y {fmt(n2)} {compound_w.group(5)} "
                        f"= {fmt(r1 + r2)} {target_u}.")
        except (ValueError, OverflowError, KeyError):
            return None
    # v67: también con número en palabra («¿cuántos segundos hay en una semana?»).
    match = re.search(r"(?:cuantos|cuantas)\s+" + _UNIT_RE + r"\s+(?:son|es|hay en)\s+(\d+(?:[.,]\d+)?|una|un|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|doce)\s*" + _UNIT_RE + r"\b", text)
    if match:
        try:
            _raw_num = match.group(2)
            value = _V67_WORD_NUMBERS.get(_raw_num)
            if value is None:
                value = float(_raw_num.replace(",", "."))
            result = convert(value, match.group(3), match.group(1))
            if result is not None:
                return f"{fmt(value)} {match.group(3)} = {fmt(result)} {match.group(1)}."
        except (ValueError, OverflowError):
            return None
    return None


def _remainder_after(raw: str, prefix: str) -> str:
    if ":" in raw:
        return raw.split(":", 1)[1].strip()[:500]
    drop = len(prefix.split())
    parts = raw.strip().split(None, drop)
    return parts[-1].strip()[:500] if len(parts) > drop else ""


def _try_text_transform(raw: str, text: str) -> str | None:
    rules = (
        (("escribe al reves", "texto al reves", "al reves", "invierte el texto", "invierte"),
         lambda r: r[::-1]),
        (("todo en mayusculas", "escribe en mayusculas", "en mayusculas", "grita"),
         lambda r: r.upper()),
        (("todo en minusculas", "escribe en minusculas", "en minusculas"),
         lambda r: r.lower()),
    )
    for prefixes, transform in rules:
        for prefix in prefixes:
            if text.startswith(prefix):
                remainder = _remainder_after(raw, prefix)
                if prefixes[0] == "escribe al reves" and remainder:
                    remainder = re.sub(r"^(el texto|la frase|el mensaje|un texto|texto|frase)\s+", "", remainder, flags=re.IGNORECASE)
                return transform(remainder) if remainder else None
    for prefix in ("cuenta las palabras de", "cuantas palabras tiene", "cuenta las palabras"):
        if text.startswith(prefix):
            remainder = _remainder_after(raw, prefix)
            if remainder:
                return (f"«{remainder}» tiene {len(remainder.split())} palabra(s) "
                        f"y {len(remainder)} caracteres.")
            return None  # Prefijo reconocido sin texto: no caer al prefijo corto.
    for prefix in ("cuenta los caracteres de", "cuantos caracteres tiene", "cuenta los caracteres"):
        if text.startswith(prefix):
            remainder = _remainder_after(raw, prefix)
            if remainder:
                return f"«{remainder}» tiene {len(remainder)} caracteres."
            return None
    return None



# ------------------------------------------------------------- v41: más local

_NUM = r"(\d+(?:[.,]\d+)?)"


def _num_value(text: str) -> float:
    return float(text.replace(",", "."))


def _fmt_pct(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".") if abs(value - round(value, 2)) > 1e-9 else _format_number(value)


def _try_percent(text: str) -> str | None:
    """Porcentajes sin modelo: «el 15% de 200», «200 más el 10%», «qué porcentaje es 50 de 200»."""
    # v47: descuentos con precio final («20% de descuento de 150», «descuento del 20% en 150»).
    match = (re.search(_NUM + r"\s*%\s*de descuento\s+(?:de|en)\s+" + _NUM + r"\b", text)
             or re.search(r"descuento\s+(?:del\s+)?" + _NUM + r"\s*%\s+(?:en|de)\s+" + _NUM + r"\b", text))
    if match:
        pct, whole = _num_value(match.group(1)), _num_value(match.group(2))
        discount = pct * whole / 100
        return (f"El {_format_number(pct)}% de descuento de {_format_number(whole)} es "
                f"{_format_number(discount)}; el precio final sería {_format_number(whole - discount)}.")
    match = re.search(r"(?:que porcentaje|que por ciento|que %)\s*(?:es\s+)?" + _NUM + r"\s+(?:de|del)\s+" + _NUM + r"\b", text)
    if match:
        part, whole = _num_value(match.group(1)), _num_value(match.group(2))
        if whole:
            return f"{_format_number(part)} es el {_fmt_pct(part / whole * 100)}% de {_format_number(whole)}."
        return None
    # v58: forma inversa («50 de 200 es que porcentaje»); la directa ya estaba arriba.
    match = re.search(_NUM + r"\s+(?:de|del)\s+" + _NUM + r"\s+es\s+(?:que|cuanto)\s+(?:porcentaje|por ciento|%)", text)
    if match:
        part, whole = _num_value(match.group(1)), _num_value(match.group(2))
        if whole:
            return f"{_format_number(part)} es el {_fmt_pct(part / whole * 100)}% de {_format_number(whole)}."
        return None
    # v53: dos porcentajes encadenados («el 10% de 50 mas el 10% de 50» = 10; sin esto, el patrón
    # «50 mas el 10%» respondía 55 ignorando la primera cláusula).
    match = re.search(_NUM + r"\s*(?:%|por ciento)\s+(?:de|del)\s+" + _NUM + r"\s+(mas|menos)\s+(?:el\s+)?" + _NUM + r"\s*(?:%|por ciento)\s+(?:de|del)\s+" + _NUM + r"\b", text)
    if match:
        p1, b1 = _num_value(match.group(1)), _num_value(match.group(2))
        p2, b2 = _num_value(match.group(4)), _num_value(match.group(5))
        v1, v2 = p1 * b1 / 100, p2 * b2 / 100
        total = v1 + v2 if match.group(3) == "mas" else v1 - v2
        sign = "más" if match.group(3) == "mas" else "menos"
        return (f"El {_format_number(p1)}% de {_format_number(b1)} {sign} el "
                f"{_format_number(p2)}% de {_format_number(b2)} es {_format_number(total)}.")
    match = re.search(_NUM + r"\s+(mas|menos)\s+(?:el\s+)?" + _NUM + r"\s*(?:%|por ciento)(?!\w)", text)
    if match:
        base, pct = _num_value(match.group(1)), _num_value(match.group(3))
        result = base + (base * pct / 100 if match.group(2) == "mas" else -base * pct / 100)
        sign = "+" if match.group(2) == "mas" else "−"
        return f"{_format_number(base)} {sign} el {_format_number(pct)}% = {_format_number(result)}."
    match = re.search(_NUM + r"\s*(?:%|por ciento)\s+(?:de|del)\s+" + _NUM + r"\b", text)
    if match:
        pct, whole = _num_value(match.group(1)), _num_value(match.group(2))
        return f"El {_format_number(pct)}% de {_format_number(whole)} es {_format_number(pct * whole / 100)}."
    # v51: precio primero («cuesta 80 con un 10% de descuento», «de 80 con el 10% de descuento»).
    pct_m = (re.search(r"con\s+(?:un\s+|el\s+)?" + _NUM + r"\s*(?:%|por ciento)(?:\s+de)?\s*descuento", text)
             or re.search(r"con\s+(?:un\s+|el\s+)?descuento\s+(?:del\s+)?" + _NUM + r"\s*(?:%|por ciento)", text))
    if pct_m:
        price_m = re.search(r"(?:precio|cuesta|coste|vale|de|en)\s+" + _NUM + r"\b",
                            text[:pct_m.start()])
        if price_m:
            whole, pct = _num_value(price_m.group(1)), _num_value(pct_m.group(1))
            discount = pct * whole / 100
            return (f"El {_format_number(pct)}% de descuento de {_format_number(whole)} es "
                    f"{_format_number(discount)}; el precio final sería {_format_number(whole - discount)}.")
    return None


def _find_dates(text: str, default_year: int | None = None) -> list:
    """Fechas escritas en el mensaje: ISO, dd/mm/aaaa o «5 de marzo de 1990»."""
    from datetime import date as _date
    found: list[tuple[int, _date]] = []

    def add(start: int, year: int, month: int, day: int) -> None:
        try:
            found.append((start, _date(year, month, day)))
        except ValueError:
            pass

    for m in re.finditer(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", text):
        add(m.start(), int(m.group(1)), int(m.group(2)), int(m.group(3)))
    for m in re.finditer(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b", text):
        add(m.start(), int(m.group(3)), int(m.group(2)), int(m.group(1)))
    month_alt = "|".join(_MONTHS)
    for m in re.finditer(r"\b(\d{1,2})\s+(?:de\s+)?(" + month_alt + r")(?:\s+de\s+(\d{4})|\s+(\d{4}))?", text):
        year_text = m.group(3) or m.group(4)
        year = int(year_text) if year_text else default_year
        if year is not None:  # sin año y sin default: no se inventa (p. ej. edad)
            add(m.start(), year, _MONTHS.index(m.group(2)) + 1, int(m.group(1)))
    return [d for _pos, d in sorted(found)]


def _try_days_between(text: str, current_year: int | None = None) -> str | None:
    if "entre" not in text and "dias" not in text:
        return None
    from datetime import date as _date
    shared = re.search(r"\b(\d{1,2})\s+de\s+(" + "|".join(_MONTHS) + r")\s+(?:y|al)\s+(?:el\s+)?(\d{1,2})\s+de\s+(" + "|".join(_MONTHS) + r")\s+de\s+(\d{4})\b", text)
    if shared:
        try:
            year = int(shared.group(5))
            first = _date(year, _MONTHS.index(shared.group(2)) + 1, int(shared.group(1)))
            second = _date(year, _MONTHS.index(shared.group(4)) + 1, int(shared.group(3)))
        except ValueError:
            return None
        return (f"Entre el {_date_phrase(first)} y el {_date_phrase(second)} "
                f"hay {abs((second - first).days)} día(s).")
    dates = _find_dates(text, default_year=current_year)
    if len(dates) < 2:
        return None
    first, second = dates[0], dates[1]
    return (f"Entre el {_date_phrase(first)} y el {_date_phrase(second)} "
            f"hay {abs((second - first).days)} día(s).")


def _try_age(text: str, now: datetime) -> str | None:
    if not any(word in text for word in ("naci", "nacido", "nacio")):
        return None
    dates = _find_dates(text)
    if not dates:
        return None
    birth = dates[0]
    reference = dates[1] if len(dates) > 1 and ("tenia" in text or "cuando" in text) else now.date()
    years = reference.year - birth.year - ((reference.month, reference.day) < (birth.month, birth.day))
    if years < 0:
        if reference == now.date():  # v48: nacer en el futuro no es silencio, es imposible
            return f"Esa fecha ({_date_phrase(birth)}) aún no ha llegado: nadie nace en el futuro."
        return None
    if reference is not birth and len(dates) > 1 and reference is dates[1]:
        return f"Cumplía {years} años el {_date_phrase(reference)} (nació el {_date_phrase(birth)})."
    return f"Tienes {years} años (naciste el {_date_phrase(birth)})."


_TIME_UNITS = {"segundos": "seconds", "segundo": "seconds", "minutos": "minutes",
               "minuto": "minutes", "min": "minutes", "horas": "hours", "hora": "hours",
               "dias": "days", "dia": "days"}
_TIME_UNIT_RE = r"(segundos|segundo|minutos|minuto|min|horas|hora|dias|dia)"


_ZONE_BY_CITY = {  # v47: hora en ciudades (zoneinfo; sin ciudad inventada si falta la zona)
    "londres": ("Londres", "Europe/London"), "madrid": ("Madrid", "Europe/Madrid"),
    "paris": ("París", "Europe/Paris"), "roma": ("Roma", "Europe/Rome"),
    "nueva york": ("Nueva York", "America/New_York"),
    "los angeles": ("Los Ángeles", "America/Los_Angeles"),
    "chicago": ("Chicago", "America/Chicago"),
    "lima": ("Lima", "America/Lima"), "bogota": ("Bogotá", "America/Bogota"),
    "santiago": ("Santiago de Chile", "America/Santiago"),
    "buenos aires": ("Buenos Aires", "America/Argentina/Buenos_Aires"),
    "ciudad de mexico": ("Ciudad de México", "America/Mexico_City"),
    "mexico": ("Ciudad de México", "America/Mexico_City"),
    "tokio": ("Tokio", "Asia/Tokyo"), "tokyo": ("Tokio", "Asia/Tokyo"),
    "pekin": ("Pekín", "Asia/Shanghai"), "beijing": ("Pekín", "Asia/Shanghai"),
    "sidney": ("Sídney", "Australia/Sydney"),
    "utc": ("UTC", "UTC"),
}


def _try_currency_refusal(text: str) -> str | None:
    """v51: tipos de cambio jamás se inventan en modo local (sin red ni tasas)."""
    if not re.search(r"\b(convierte|convertir|convertir|cuanto (?:es|son|vale)|pasa)\b", text):
        return None
    monedas = ("dolares", "euros", "pesos", "yenes", "libras", "yuanes")
    presentes = [m for m in monedas if re.search(r"\b" + m + r"\b", text)]
    if presentes and re.search(r"\b(?:a|en) (?:euros|dolares|pesos|yenes|libras|yuanes)\b", text):
        return ("No puedo convertir monedas en modo local: no tengo tipos de cambio "
                "actualizados y no quiero inventarte una tasa. Escríbeme la cantidad "
                "exacta que quieres convertir cuando haya un motor conectado.")
    return None


def _try_city_time(text: str) -> str | None:
    """«¿Qué hora es en Tokio?» — con la ciudad pedida, no la hora local (v47)."""
    if "hora" not in text:
        return None
    for key in sorted(_ZONE_BY_CITY, key=len, reverse=True):
        if re.search(rf"\b{re.escape(key)}\b", text):
            label, zone = _ZONE_BY_CITY[key]
            try:
                from zoneinfo import ZoneInfo
                moment = datetime.now(ZoneInfo(zone))
            except Exception:
                return (f"No puedo calcular la hora en {label} en este equipo: "
                        "falta la base de zonas horarias del sistema.")
            return f"En {label} son las {moment:%H:%M} ({moment:%d/%m/%Y})."
    unknown = re.search(r"(?:que hora es|hora) en ([a-z][a-z ]{2,})$", text)
    if unknown and len(unknown.group(1).split()) <= 3:
        return (f"No tengo la zona horaria de «{unknown.group(1)}» en mi lista local; "
                "prueba con una ciudad conocida (Lima, Madrid, Londres, Tokio…).")
    return None


def _try_geometry(text: str) -> str | None:
    """Geometría básica sin modelo: áreas, perímetros, diagonal y volumen (v47)."""
    def num(fragment: str) -> float | None:
        try:
            value = float(fragment.replace(",", "."))
        except ValueError:
            return None
        return value if value >= 0 else None

    def sentence(label: str, value: float) -> str | None:
        try:
            return f"{label} es {_format_number(value)}."
        except (ValueError, OverflowError):
            return None

    n = r"(\d+(?:[.,]\d+)?)"
    m = re.search(r"(?:area|superficie) (?:de|del) (?:un )?circulo(?: de| con) radio " + n, text)
    if m and (v := num(m.group(1))) is not None:
        return sentence(f"El área del círculo de radio {_format_number(v)}", math.pi * v * v)
    m = re.search(r"(?:circunferencia|perimetro) (?:de|del) (?:un )?circulo(?: de| con) radio " + n, text)
    if m and (v := num(m.group(1))) is not None:
        return sentence(f"La circunferencia del círculo de radio {_format_number(v)}", 2 * math.pi * v)
    m = re.search(r"area (?:de|del) (?:un )?cuadrado(?: de| con) lado " + n, text)
    if m and (v := num(m.group(1))) is not None:
        return sentence(f"El área del cuadrado de lado {_format_number(v)}", v * v)
    m = re.search(r"perimetro (?:de|del) (?:un )?cuadrado(?: de| con) lado " + n, text)
    if m and (v := num(m.group(1))) is not None:
        return sentence(f"El perímetro del cuadrado de lado {_format_number(v)}", 4 * v)
    m = re.search(r"diagonal (?:de|del) (?:un )?cuadrado(?: de| con) lado " + n, text)
    if m and (v := num(m.group(1))) is not None:
        return sentence(f"La diagonal del cuadrado de lado {_format_number(v)}", v * math.sqrt(2))
    m = re.search(r"area (?:de|del) (?:un )?rectangulo(?: de| con) base " + n + r" (?:y|por) altura " + n, text) \
        or re.search(r"area (?:de|del) (?:un )?rectangulo(?: de| con) " + n + r"\s*(?:x|por)\s*" + n, text)
    if m and (b := num(m.group(1))) is not None and (h := num(m.group(2))) is not None:
        return sentence(f"El área del rectángulo de base {_format_number(b)} y altura {_format_number(h)}", b * h)
    m = re.search(r"perimetro (?:de|del) (?:un )?rectangulo(?: de| con) base " + n + r" (?:y|por) altura " + n, text)
    if m and (b := num(m.group(1))) is not None and (h := num(m.group(2))) is not None:
        return sentence(f"El perímetro del rectángulo de base {_format_number(b)} y altura {_format_number(h)}", 2 * (b + h))
    m = re.search(r"area (?:de|del) (?:un )?triangulo(?: de| con) base " + n + r" (?:y|por) altura " + n, text)
    if m and (b := num(m.group(1))) is not None and (h := num(m.group(2))) is not None:
        return sentence(f"El área del triángulo de base {_format_number(b)} y altura {_format_number(h)}", b * h / 2)
    m = re.search(r"volumen (?:de|del) (?:un )?cubo(?: de| con) lado " + n, text)
    if m and (v := num(m.group(1))) is not None:
        return sentence(f"El volumen del cubo de lado {_format_number(v)}", v ** 3)
    # v51: esfera, área del cubo e hipotenusa.
    m = re.search(r"(?:area|superficie) (?:de|del) (?:una )?esfera(?: de| con) radio " + n, text)
    if m and (v := num(m.group(1))) is not None:
        return sentence(f"El área de la esfera de radio {_format_number(v)}", 4 * math.pi * v * v)
    m = re.search(r"volumen (?:de|del) (?:una )?esfera(?: de| con) radio " + n, text)
    if m and (v := num(m.group(1))) is not None:
        return sentence(f"El volumen de la esfera de radio {_format_number(v)}", 4 * math.pi * v ** 3 / 3)
    m = re.search(r"area (?:de|del) (?:un )?cubo(?: de| con) lado " + n, text)
    if m and (v := num(m.group(1))) is not None:
        return sentence(f"El área del cubo de lado {_format_number(v)}", 6 * v * v)
    m = re.search(r"hipotenusa (?:de|del) (?:un )?triangulo(?: rectangulo)? (?:con|de) (?:lados?|catetos) " + n + r" (?:y|e) " + n, text)
    if m and (a := num(m.group(1))) is not None and (b := num(m.group(2))) is not None:
        return sentence(f"La hipotenusa del triángulo rectángulo de lados {_format_number(a)} y {_format_number(b)}", math.sqrt(a * a + b * b))
    m = re.search(r"diametro (?:de|del) (?:un )?circulo(?: de| con) radio " + n, text)
    if m and (v := num(m.group(1))) is not None:
        return sentence(f"El diámetro del círculo de radio {_format_number(v)}", 2 * v)
    m = re.search(r"(?:area|superficie) (?:de|del) (?:un )?triangulo equilatero(?: de| con) lado " + n, text)
    if m and (v := num(m.group(1))) is not None:
        return sentence(f"El área del triángulo equilátero de lado {_format_number(v)}", math.sqrt(3) / 4 * v * v)
    # v58: perímetros de triángulo (equilátero y tres lados cualesquiera, sin trigonometría falsa).
    m = re.search(r"perimetro (?:de|del) (?:un )?triangulo equilatero(?: de| con) lado " + n, text)
    if m and (v := num(m.group(1))) is not None:
        return sentence(f"El perímetro del triángulo equilátero de lado {_format_number(v)}", 3 * v)
    m = re.search(r"perimetro (?:de|del) (?:un )?triangulo(?: de| con) lados? " + n + r"(?:\s*,\s*|\s+y\s+)" + n + r"(?:\s*,\s*|\s+y\s+)" + n, text)
    if m and (a := num(m.group(1))) is not None and (b := num(m.group(2))) is not None and (c := num(m.group(3))) is not None:
        return sentence(f"El perímetro del triángulo de lados {_format_number(a)}, {_format_number(b)} y {_format_number(c)}", a + b + c)
    return None


def _try_future_time(text: str, now: datetime) -> str | None:
    """«¿qué hora será dentro de 90 minutos?» / «…hace 2 horas»."""
    from datetime import timedelta
    if "hora" not in text:
        return None
    # v53: «¿cuántos segundos hay en 2 horas?» es conversión de unidades, no reloj.
    if re.search(r"\bcuantos?\s+(segundos|minutos|horas)\s+(hay\s+)?en\b", text):
        return None
    match = re.search(r"(?:dentro de|en)\s+" + _NUM + r"\s*" + _TIME_UNIT_RE + r"\b", text)
    if match:
        delta = timedelta(**{_TIME_UNITS[match.group(2)]: _num_value(match.group(1))})
        target = now + delta
        verb = "Será la" if target.hour == 1 and target.minute == 0 else "Serán las"
        return f"{verb} {target:%H:%M} del {_date_phrase(target)}."
    match = re.search(r"\bhace\s+" + _NUM + r"\s*" + _TIME_UNIT_RE + r"\b", text)
    if match:
        delta = timedelta(**{_TIME_UNITS[match.group(2)]: _num_value(match.group(1))})
        target = now - delta
        return (f"Hace {_format_number(_num_value(match.group(1)))} {match.group(2)}, "
                f"la hora era aproximadamente las {target:%H:%M} ({_date_phrase(target)}).")
    return None


# ------------------------------------------------- v42: autoconciencia local

def _pick(pool, now: datetime) -> str:
    """Variante determinista por día: expresivo sin aleatoriedad entre pruebas."""
    return pool[now.timetuple().tm_yday % len(pool)]


def _feeling_state(now: datetime) -> str:
    if 6 <= now.hour < 13:
        states = ("despejado, como recién encendido",
                  "tranquilo y listo para empezar",
                  "con energía de mañana")
    elif 13 <= now.hour < 21:
        states = ("activo y tranquilo",
                  "en buena forma, con las herramientas listas",
                  "cómodo en mi modo local")
    else:
        states = ("despierto en la noche, como un búho digital",
                  "sereno y atento",
                  "tranquilo bajo la luz de la pantalla")
    return _pick(states, now)


def _try_statistics(text: str) -> str | None:
    # v54: media/mediana/moda de una lista de numeros.
    match = re.fullmatch(r"(?:cual es )?(?:la )?(media|promedio|mediana|moda)(?: aritmetica)? de (.+)", text)
    if not match:
        return None
    kind, rest = match.group(1), match.group(2)
    if not re.fullmatch(r"[0-9\s,.\-y]+", rest):
        return None
    values = [float(v.replace(",", ".")) for v in re.findall(r"-?\d+(?:[.,]\d+)?", rest)]
    if len(values) < 2:
        return None
    if kind in ("media", "promedio"):
        lista = ", ".join(_format_number(v) for v in values)
        return f"La media de {lista} es {_format_number(sum(values) / len(values))}."
    ordered = sorted(values)
    if kind == "mediana":
        n = len(ordered)
        mid = ordered[n // 2] if n % 2 else (ordered[n // 2 - 1] + ordered[n // 2]) / 2
        return f"La mediana es {_format_number(mid)}."
    counts: dict[float, int] = {}
    for v in values:
        counts[v] = counts.get(v, 0) + 1
    top = max(counts.values())
    if top == 1:
        return "No hay una moda única: todos los valores aparecen una sola vez."
    modes = sorted(v for v, c in counts.items() if c == top)
    return f"La moda es {', '.join(_format_number(v) for v in modes)} (aparece {top} veces)."


def _is_prime(n: int) -> bool:
    if n < 2:
        return False
    if n % 2 == 0:
        return n == 2
    r = int(n ** 0.5)
    f = 3
    while f <= r:
        if n % f == 0:
            return False
        f += 2
    return True


def _factorize_text(n: int) -> str:
    factors: list[int] = []
    x, p = n, 2
    while p * p <= x:
        while x % p == 0:
            factors.append(p)
            x //= p
        p += 1 if p == 2 else 2
    if x > 1:
        factors.append(x)
    parts = []
    for f in sorted(set(factors)):
        c = factors.count(f)
        parts.append(f"{f}^{c}" if c > 1 else str(f))
    return " x ".join(parts)


def _try_primes_factor(text: str) -> str | None:
    # v54: comprobacion de primos y factorización prima (limite honesto).
    m = (re.search(r"\bes (?:el |un )?(?:numero )?primo (?:el )?(\d{1,12})\b", text)
         or re.search(r"\bes (?:el |un )?(\d{1,12}) (?:un )?numero primo\b", text)
         or re.search(r"\b(\d{1,12}) es (?:un )?numero primo\b", text)
         or re.search(r"\b(\d{1,12}) es primo\b", text))
    if m:
        n = int(m.group(1))
        if _is_prime(n):
            return f"El {n} es primo."
        if n < 2:
            return f"El {n} no es primo: los números primos empiezan en 2."
        return f"El {n} no es primo: {n} = {_factorize_text(n)}."
    m2 = re.search(r"(?:factoriza(?:cion)? de |factoriza el |factores primos de |descompon de )(\d{1,12})\b", text)
    if m2:
        n = int(m2.group(1))
        if n <= 1:
            return f"El {n} no tiene factores primos."
        return f"La factorización prima de {n} es {_factorize_text(n)}."
    return None


def _try_rule_of_three(text: str) -> str | None:
    # v54: regla de tres directa y variante inversa de obreros/dias.
    obreros = re.search(
        r"si (\d+(?:[.,]\d+)?) obreros? tardan (\d+(?:[.,]\d+)?) dias?[^.]*?cuantos? dias? tardan (\d+(?:[.,]\d+)?) obreros?",
        text)
    if obreros:
        a, b, c = (float(v.replace(",", ".")) for v in obreros.groups())
        if a == 0 or c == 0:
            return "No puedo dividir entre cero en una regla de tres."
        return (f"Por regla de tres inversa (más obreros, menos días): "
                f"{_format_number(b)} x {_format_number(a)} / {_format_number(c)} = {_format_number(b * a / c)} días.")
    directa = re.search(
        r"si (\d+(?:[.,]\d+)?) [\w ]+? (?:cuestan|valen|son|cuesta|vale) (\d+(?:[.,]\d+)?)(?: \w+)?[,.]? (?:cuanto|cuanta) (?:cuestan|valen|son|cuesta|vale) (\d+(?:[.,]\d+)?)",
        text)
    if directa:
        a, b, c = (float(directa.group(i).replace(",", ".")) for i in (1, 2, 3))
        if a == 0:
            return "No puedo dividir entre cero en una regla de tres."
        return (f"Por regla de tres directa: {_format_number(b)} x {_format_number(c)} / "
                f"{_format_number(a)} = {_format_number(b * c / a)}.")
    return None


def _money2(value: float) -> str:
    from decimal import Decimal, ROUND_HALF_UP
    return format(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), "f")


def _try_compound_interest(text: str) -> str | None:
    # v54: interes compuesto y simple con redondeo escolar a centimos.
    m = re.search(
        r"interes (compuesto|simple) de (\d+(?:[.,]\d+)?)(?:\s*(?:euros?|dolares?))?\s+(?:al|a un interes del|con un interes del)\s*(\d+(?:[.,]\d+)?)\s*(?:por ciento|%)?(?: anual)?\s+(?:durante|por)\s+(\d+(?:[.,]\d+)?)\s*anos?",
        text)
    if not m:
        return None
    kind = m.group(1)
    capital = float(m.group(2).replace(",", "."))
    rate = float(m.group(3).replace(",", ".")) / 100
    years = float(m.group(4).replace(",", "."))
    if kind == "compuesto":
        total = capital * (1 + rate) ** years
    else:
        total = capital * (1 + rate * years)
    return (f"Interés {kind}: {_money2(capital)} al {_format_number(rate * 100)}% "
            f"durante {_format_number(years)} años da {_money2(total)}.")


def _try_v63_families(text: str) -> str | None:
    """v63: familias nuevas del cerebro offline (impuestos, DMS, pulso, MAC)."""
    m = re.search(r"cuantos grados (?:son|es)\s+(-?\d+(?:[.,]\d+)?)\s+radianes", text)
    if m:
        rad = float(m.group(1).replace(",", "."))
        return f"{_format_number(rad)} radianes = {_format_number(rad * 180 / 3.141592653589793)} grados."
    m = re.search(r"cuantos radianes (?:son|es)\s+(-?\d+(?:[.,]\d+)?)\s+grados", text)
    if m:
        deg = float(m.group(1).replace(",", "."))
        return f"{_format_number(deg)} grados = {_format_number(deg * 3.141592653589793 / 180)} radianes."
    m = re.search(r"percentil\s+(\d{1,3}(?:[.,]\d+)?)\s+de\s+(.+)$", text)
    if m:
        pct = float(m.group(1).replace(",", "."))
        values = [float(x.replace(",", ".")) for x in re.findall(r"-?\d+(?:[.,]\d+)?", m.group(2))]
        if values and 0 <= pct <= 100:
            ordered = sorted(values)
            rank = (pct / 100.0) * (len(ordered) - 1)
            low = int(rank)
            high = min(low + 1, len(ordered) - 1)
            value_at = ordered[low] + (rank - low) * (ordered[high] - ordered[low])
            return (f"El percentil {_format_number(pct)} de {len(values)} valores es "
                    f"{_format_number(value_at)} (mínimo {_format_number(ordered[0])}, "
                    f"máximo {_format_number(ordered[-1])}).")
    m = re.search(r"impuesto del (\d+(?:[.,]\d+)?)\s*(?:%|por ciento)\s+(?:de|a)\s+(-?\d+(?:[.,]\d+)?)", text)
    if m:
        rate = float(m.group(1).replace(",", "."))
        amount = float(m.group(2).replace(",", "."))
        tax = amount * rate / 100.0
        return (f"El impuesto del {_format_number(rate)}% sobre {_format_number(amount)} es "
                f"{_format_number(tax)}; con impuesto son {_format_number(amount + tax)} "
                f"y sin impuesto, {_format_number(amount - tax)}.")
    m = re.search(r"(-?\d{1,3}(?:[.,]\d+)?)\s+(?:a|en)\s+dms\b", text)
    if m:
        v = float(m.group(1).replace(",", "."))
        deg = int(abs(v))
        rem = (abs(v) - deg) * 60
        minutes = int(rem)
        seconds = round((rem - minutes) * 60, 2)
        if seconds >= 60:
            seconds -= 60
            minutes += 1
        if minutes >= 60:
            minutes -= 60
            deg += 1
        hemi = "N" if v >= 0 else "S"
        return f"{_format_number(v)}° equivalen a {deg}°{minutes:02d}′{seconds:05.2f}″ {hemi}."
    m = re.search(r"(\d{1,3})°\s*(\d{1,2})['′]\s*(\d{1,2}(?:[.,]\d+)?)\s*[\"″′']{1,2}?\s*(norte|sur|este|oeste|n|s|e|o)?\s*(?:a|en)\s+decimal", text)
    if m:
        deg = int(m.group(1))
        minutes = int(m.group(2))
        seconds = float(m.group(3).replace(",", "."))
        hemi = (m.group(4) or "n").lower()
        value = deg + minutes / 60 + seconds / 3600
        if hemi in ("s", "sur", "o", "oeste", "w"):
            value = -value
        return f"Equivale a {_format_number(value)} grados decimales."
    m = re.search(r"(?:frecuencia cardiaca|ritmo cardiaco|pulso)[^0-9]{0,24}?(\d{1,3})\s*anos", text) or \
        re.search(r"zonas[^0-9]{0,24}?(\d{1,3})\s*anos", text)
    if m:
        age = int(m.group(1))
        if 5 <= age <= 100:
            mx = 208 - 0.7 * age
            parts = []
            for label, lo, hi in (("Z1 recuperación", .5, .6), ("Z2 quema de grasa", .6, .7),
                                  ("Z3 aeróbica", .7, .8), ("Z4 umbral", .8, .9), ("Z5 máxima", .9, 1.0)):
                parts.append(f"{label} {int(mx * lo)}–{int(mx * hi)}")
            return (f"Con {age} años, tu frecuencia máxima estimada (Tanaka) es {int(mx)} lpm. "
                    f"Zonas: " + "; ".join(parts) + ".")
    if "mac" in text:
        m = re.search(r"\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b", text)
        if m:
            raw = re.sub(r"[^0-9a-f]", "", m.group(0))
            first = int(raw[:2], 16)
            if raw == "f" * 12:
                kinds = "es la dirección de difusión (broadcast)"
            elif first & 1:
                kinds = "es multicast"
            else:
                kinds = "es unicast"
            if first & 2:
                kinds += " y administrada localmente"
            return f"La MAC {m.group(0).upper()} {kinds}."
    return None


def _try_temperature(text: str) -> str | None:
    # v54: celsius/fahrenheit/kelvin (conversiones afines exactas).
    unit_re = r"(celsius|centigrados|fahrenheit|kelvin)"
    def to_celsius(v: float, u: str) -> float:
        if u in ("celsius", "centigrados"):
            return v
        if u == "fahrenheit":
            return (v - 32) * 5 / 9
        return v - 273.15
    def from_celsius(c: float, u: str) -> float:
        if u in ("celsius", "centigrados"):
            return c
        if u == "fahrenheit":
            return c * 9 / 5 + 32
        return c + 273.15
    def label(u: str) -> str:
        return {"celsius": "°C", "centigrados": "°C", "fahrenheit": "°F", "kelvin": "K"}[u]
    m = re.search(r"(-?\d+(?:[.,]\d+)?)\s*(?:grados?\s*)?" + unit_re + r"\s+(?:a|en)\s*(?:grados?\s*)?" + unit_re + r"\b", text)
    if m:
        value = float(m.group(1).replace(",", "."))
        src, dst = m.group(2), m.group(3)
        result = from_celsius(to_celsius(value, src), dst)
        return f"{_fmt_pct(value)} {label(src)} = {_fmt_pct(result)} {label(dst)}."
    m = re.search(r"cuantos?\s+(?:grados?\s*)?" + unit_re + r"\s+(?:son|es)?\s*(-?\d+(?:[.,]\d+)?)\s*(?:grados?\s*)?" + unit_re + r"\b", text)
    if m:
        dst = m.group(1)
        value = float(m.group(2).replace(",", "."))
        src = m.group(3)
        result = from_celsius(to_celsius(value, src), dst)
        return f"{_fmt_pct(value)} {label(src)} = {_fmt_pct(result)} {label(dst)}."
    # v63: «212 grados» a secas — se lee como Celsius, y se declara.
    m = re.search(r"cuantos?\s+(fahrenheit|celsius|centigrados)\s+(?:son|es)?\s*(-?\d+(?:[.,]\d+)?)\s+grados?\b", text)
    if m:
        dst = m.group(1)
        value = float(m.group(2).replace(",", "."))
        result = from_celsius(value, dst)
        return (f"{_fmt_pct(value)} °C = {_fmt_pct(result)} {label(dst)} "
                f"(leo «{_fmt_pct(value)} grados» como grados Celsius).")
    # v64: «212 fahrenheit a grados» — destino «grados» a secas = Celsius.
    m = re.search(r"(-?\d+(?:[.,]\d+)?)\s+(fahrenheit|celsius|centigrados|kelvin)\s+(?:a|en)\s+grados\b", text)
    if m:
        value = float(m.group(1).replace(",", "."))
        src = m.group(2)
        result = from_celsius(to_celsius(value, src), "celsius")
        return (f"{_fmt_pct(value)} {label(src)} = {_fmt_pct(result)} °C "
                f"(leo «grados» como grados Celsius).")
    return None


_MORSE_MAP = {
    "a": ".-", "b": "-...", "c": "-.-.", "d": "-..", "e": ".", "f": "..-.",
    "g": "--.", "h": "....", "i": "..", "j": ".---", "k": "-.-", "l": ".-..",
    "m": "--", "n": "-.", "o": "---", "p": ".--.", "q": "--.-", "r": ".-.",
    "s": "...", "t": "-", "u": "..-", "v": "...-", "w": ".--", "x": "-..-",
    "y": "-.--", "z": "--..", "1": ".----", "2": "..---", "3": "...--",
    "4": "....-", "5": ".....", "6": "-....", "7": "--...", "8": "---..",
    "9": "----.", "0": "-----", ".": ".-.-.-", ",": "--..--", "?": "..--..",
    "'": ".----.", "!": "-.-.--", "/": "-..-.", "(": "-.--.", ")": "-.--.-",
    "&": ".-...", ":": "---...", ";": "-.-.-.", "=": "-...-", "+": ".-.-.",
    "-": "-....-", "_": "..--.-", '"': ".-..-.", "$": "...-..-", "@": ".--.-.",
}


def _try_encoding(text: str, raw: str = "") -> str | None:
    # v54: base64 (ida y vuelta validada), morse y slug; todo exacto.
    # La ida/vuelta usa el texto crudo: normalizar baja las mayusculas y el
    # base64 es sensible a ellas.
    import base64 as _b64
    m = re.fullmatch(r"(?:codifica(?:lo)?|convierte|pasa) en base64 (.+)", text) or \
        re.fullmatch(r"base64 de (.+)", text)
    if m:
        mraw = (re.search(r"(?i)(?:codifica(?:lo)?|convierte|pasa)\s+en\s+base64\s+(.+)$", raw or "", re.S)
                or re.search(r"(?i)base64\s+de\s+(.+)$", raw or "", re.S))
        payload = mraw.group(1).strip() if mraw else m.group(1)
        return _b64.b64encode(payload.encode("utf-8")).decode("ascii")
    m = re.fullmatch(r"(?:decodifica(?:lo)?|descifra)(?:lo)? (?:desde )?base64 (\S+)", text) or \
        re.fullmatch(r"base64 (\S+) a texto", text)
    if m:
        mraw = re.search(r"(?i)(?:decodifica(?:lo)?|descifra)(?:lo)?\s+(?:desde\s+)?base64\s+(\S+)", raw or "")
        token = mraw.group(1) if mraw else m.group(1)
        try:
            decoded = _b64.b64decode(token, validate=True).decode("utf-8")
        except Exception:
            return "Eso no es base64 válido: revisa que no falte ningún carácter."
        return decoded
    m = re.fullmatch(r"(?:convierte|pasa|traduce)(?:lo)? (.+) a (?:codigo )?morse", text) or \
        re.fullmatch(r"(?:codigo )?morse de (.+)", text)
    if m:
        words, skipped = [], False
        for word in m.group(1).split():
            codes = []
            for ch in word:
                code = _MORSE_MAP.get(ch)
                if code is None:
                    skipped = True
                else:
                    codes.append(code)
            if codes:
                words.append(" ".join(codes))
        if not words:
            return "No hay caracteres con código morse en ese texto."
        out = " / ".join(words)
        return out + (" (omití los caracteres sin código morse)" if skipped else "")
    m = re.fullmatch(r"slug (?:de|para) (.+)", text)
    if m:
        slug = re.sub(r"[^a-z0-9]+", "-", m.group(1)).strip("-")
        return slug or "No queda ningún slug: el texto no tiene letras ni números."
    return None


def _try_date_offset(text: str, now: datetime) -> str | None:
    # v55: fechas relativas (dentro de N dias / suma N dias a hoy / hace N dias).
    # v58: también «en N dias que fecha sera» y «que fecha sera en N dias» (días y semanas).
    from datetime import timedelta as _td
    future = (re.search(r"(?:que fecha (?:sera|es)|que dia sera) (?:dentro de|en) (\d+) (dias|semanas)", text)
              or re.search(r"\ben (\d+) (dias|semanas) que (?:fecha|dia) (?:sera|es)", text)
              or re.fullmatch(r"suma (\d+) dias(?: a hoy| a la fecha actual)?", text))
    if future:
        amount = int(future.group(1))
        unit = future.group(2) if future.lastindex and future.lastindex >= 2 else "dias"
        offset = amount * (7 if unit == "semanas" else 1)
        return f"Será el {_date_phrase(now + _td(days=offset))}."
    past = (re.search(r"que fecha era hace (\d+) dias", text)
            or re.fullmatch(r"hace (\d+) dias que fecha era", text))
    if past:
        return f"Era el {_date_phrase(now - _td(days=int(past.group(1))))}."
    return None


def _try_extract(text: str, raw: str = "") -> str | None:
    # v55: contar vocales y extraer numeros/correos/urls de un texto (crudo).
    # v67: «¿cuántas vocales tiene la frase …?» además de «cuenta las vocales de …».
    m = (re.fullmatch(r"cuenta las vocales de (.+)", text)
         or re.fullmatch(r"cuantas vocales tiene(?:n)? (?:la frase |la oracion |la palabra |el texto )?(.+)", text)
         or re.fullmatch(r"cuenta las vocales que tiene (.+)", text)
         or re.search(r"cuantas vocales hay en (?:la frase |la oracion |el texto )?(.+)$", text))
    if m:
        payload = m.group(1).strip()
        count = sum(1 for ch in payload if ch in "aeiou")
        return f"«{payload}» tiene {count} vocal(es)."
    m = re.search(r"(?i)extrae (?:los |las |el |la )?(numeros|correos(?: electronicos)?|urls?|dominios?) (?:de|en) (.+)$", raw or "", re.S)
    if not m:
        return None
    kind = m.group(1).lower()
    payload = m.group(2)
    if kind.startswith("numero"):
        found = re.findall(r"-?\d+(?:[.,]\d+)?", payload)
        label = "Números encontrados"
    elif kind.startswith("correo"):
        found = re.findall(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+", payload)
        label = "Correos encontrados"
    elif kind.startswith("dominio"):
        # v58: dominios pelados (host con TLD alfabético), sin esquema ni ruta.
        found = []
        for cand in re.findall(r"https?://[^\s\"']+|www\.[^\s\"']+|[\w\-]+(?:\.[\w\-]+)+", payload):
            host = re.sub(r"(?i)^https?://", "", cand).split("/")[0].split("?")[0].split("#")[0]
            host = re.sub(r":\d+$", "", host)
            if host.lower().startswith("www."):
                host = host[4:]
            tld = host.rsplit(".", 1)[-1] if "." in host else ""
            if host.count(".") >= 1 and tld.isalpha() and len(tld) >= 2 and host not in found:
                found.append(host)
        label = "Dominios encontrados"
    else:
        found = re.findall(r"https?://[^\s]+|www\.[^\s]+", payload)
        label = "URLs encontradas"
    if not found:
        return f"No he encontrado {kind} en ese texto."
    return f"{label}: {', '.join(found)}."


def _try_hash_password(text: str, raw: str = "") -> str | None:
    # v55: huella SHA-256 de un texto (crudo) y contrasenas al momento.
    import hashlib as _hashlib
    m = re.search(r"(?i)(?:calcula )?(?:el |la )?(?:huella(?: digital)?(?: sha-?256)?|sha-?256) de (.+)$", raw or "", re.S)
    if m:
        payload = m.group(1).strip()
        return f"SHA-256 de «{payload}»: {_hashlib.sha256(payload.encode('utf-8')).hexdigest()}"
    m = re.fullmatch(r"genera(?:me)? una contrasena(?: segura)?(?: de (\d+) caracteres)?", text)
    if m:
        import secrets as _secrets
        length = int(m.group(1)) if m.group(1) else 16
        length = max(8, min(64, length))
        lower = "abcdefghijkmnopqrstuvwxyz"
        upper = "ABCDEFGHJKMNPQRSTUVWXYZ"
        digits = "23456789"
        symbols = "!@#$%^&*()-_=+"
        rng = _secrets.SystemRandom()
        chars = [rng.choice(lower), rng.choice(upper), rng.choice(digits), rng.choice(symbols)]
        alphabet = lower + upper + digits + symbols
        chars += [rng.choice(alphabet) for _ in range(length - 4)]
        rng.shuffle(chars)
        return f"Contraseña generada (no la guardo en ningún sitio): {''.join(chars)}"
    return None


def _try_reparte(text: str) -> str | None:
    # v57: reparto equitativo («reparte 100 entre 4 personas»).
    m = re.search(r"\breparte (\d+(?:[.,]\d+)?) entre (\d+(?:[.,]\d+)?)(?: personas| alumnos| hijos| partes)?\b", text)
    if not m:
        return None
    total = float(m.group(1).replace(",", "."))
    people = float(m.group(2).replace(",", "."))
    if people == 0:
        return "No puedo repartir entre cero."
    return (f"Cada parte recibe {_format_number(total / people)} "
            f"(reparto de {_format_number(total)} entre {_format_number(people)}).")


def _try_geometry_more(text: str) -> str | None:
    # v57: perimetro del rectangulo (el resto de figuras ya estaba en v47/v51/v53).
    m = re.search(r"perimetro de un rectangulo de (\d+(?:[.,]\d+)?) por (\d+(?:[.,]\d+)?)", text)
    if not m:
        return None
    a = float(m.group(1).replace(",", "."))
    b = float(m.group(2).replace(",", "."))
    return (f"El perímetro del rectángulo de base {_format_number(a)} y altura "
            f"{_format_number(b)} es {_format_number(2 * (a + b))}.")


def _try_year_parts(text: str) -> str | None:
    # v57: semanas/dias/meses por ano con convencion declarada (sin bisiestos).
    m = re.search(r"cuantas semanas hay en (\d+(?:[.,]\d+)?) anos", text)
    if m:
        n = float(m.group(1).replace(",", "."))
        return (f"{_format_number(n)} año(s) son {_format_number(n * 52)} semanas "
                f"(convención de 52 semanas por año).")
    m = re.search(r"cuantos dias hay en (\d+(?:[.,]\d+)?) anos", text)
    if m:
        n = float(m.group(1).replace(",", "."))
        return (f"{_format_number(n)} año(s) son {_format_number(n * 365)} días "
                f"(convención de 365 días, sin contar bisiestos).")
    m = re.search(r"cuantos meses hay en (\d+(?:[.,]\d+)?) anos", text)
    if m:
        n = float(m.group(1).replace(",", "."))
        return f"{_format_number(n)} año(s) son {_format_number(n * 12)} meses."
    return None


def _try_discount_price(text: str) -> str | None:
    # v57: precio final «200 con un 15% de descuento» (la forma % de X ya estaba).
    m = re.search(r"(\d+(?:[.,]\d+)?) con (?:un |el )?(?:descuento del )?(\d+(?:[.,]\d+)?)(?: por ciento|%) de descuento", text)
    if not m:
        return None
    price = float(m.group(1).replace(",", "."))
    pct = float(m.group(2).replace(",", "."))
    final = price * (1 - pct / 100)
    return (f"Con un {_format_number(pct)}% de descuento, {_format_number(price)} queda en "
            f"{_format_number(final)} (ahorras {_format_number(price - final)}).")


_POLYGON_SIDES = {"triangulo": 3, "cuadrado": 4, "pentagono": 5, "hexagono": 6,
                  "heptagono": 7, "octagono": 8, "eneagono": 9, "decagono": 10,
                  "undecagono": 11, "dodecagono": 12}


def _try_polygon_sides(text: str) -> str | None:
    # v57: lados de poligonos conocidos (sin inventar fuera de la tabla).
    m = re.fullmatch(r"cuantos lados tiene un(una)? (\w+)", text)
    if not m:
        return None
    name = m.group(2)
    sides = _POLYGON_SIDES.get(name)
    if sides is None:
        return None
    return f"Un {name} tiene {sides} lados."


def _try_clock_countdown(text: str, now: datetime) -> str | None:
    # v57: «cuanto falta para las 18:00» (hoy o manana, sin secuestrar el reloj).
    # v58: también «cuanto queda para las 18:00».
    from datetime import timedelta as _td
    m = re.search(r"(?:cuanto|que) (?:falta|queda) para las (\d{1,2}):(\d{2})", text)
    if not m:
        return None
    hh, mm = int(m.group(1)), int(m.group(2))
    if hh > 23 or mm > 59:
        return None
    target = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if target <= now:
        target += _td(days=1)
    delta_min = int((target - now).total_seconds() // 60)
    if delta_min <= 0:
        return "¡Es ahora mismo!"
    hours, minutes = divmod(delta_min, 60)
    parts = []
    if hours:
        parts.append(f"{hours} hora(s)")
    if minutes:
        parts.append(f"{minutes} minuto(s)")
    return f"Faltan {' y '.join(parts)} para las {hh:02d}:{mm:02d}."


def _try_gcd_lcm(text: str) -> str | None:
    # v58: máximo común divisor y mínimo común múltiplo («saca el mcd de 12 y 18»).
    m = re.search(r"\b(?:mcd|maximo comun divisor)\b[^.\d]*?(\d+)\s*(?:y|,|e|entre)\s*(\d+)", text)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        if a == 0 and b == 0:
            return "El máximo común divisor de 0 y 0 no está definido."
        return f"El máximo común divisor de {a} y {b} es {math.gcd(a, b)}."
    m = re.search(r"\b(?:mcm|minimo comun multiplo)\b[^.\d]*?(\d+)\s*(?:y|,|e|entre)\s*(\d+)", text)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        if a == 0 or b == 0:
            return f"El mínimo común múltiplo de {a} y {b} es 0."
        return f"El mínimo común múltiplo de {a} y {b} es {a * b // math.gcd(a, b)}."
    return None


def _try_percent_change(text: str) -> str | None:
    # v58: «aumenta 200 en un 15 por ciento» / «reduce 50 en un 10%».
    m = re.search(r"\b(aumenta|incrementa|sube|reduce|disminuye|baja)\s+(\d+(?:[.,]\d+)?)\s+(?:en\s+)?(?:un\s+|el\s+)?(\d+(?:[.,]\d+)?)\s*(?:%|por ciento)\b", text)
    if not m:
        return None
    base = float(m.group(2).replace(",", "."))
    pct = float(m.group(3).replace(",", "."))
    if m.group(1) in ("aumenta", "incrementa", "sube"):
        result = base * (1 + pct / 100)
        return f"{_format_number(base)} aumentado en un {_format_number(pct)}% es {_format_number(result)}."
    result = base * (1 - pct / 100)
    return f"{_format_number(base)} reducido en un {_format_number(pct)}% es {_format_number(result)}."


def _try_abs_value(text: str) -> str | None:
    # v58: «valor absoluto de menos 5» / «valor absoluto de -5».
    m = (re.search(r"valor absoluto de (menos\s+|-)?(\d+(?:[.,]\d+)?)", text)
         or re.search(r"\babs de (menos\s+|-)?(\d+(?:[.,]\d+)?)", text))
    if not m:
        return None
    value = float(m.group(2).replace(",", "."))
    if m.group(1):
        value = -value
    return f"El valor absoluto de {_format_number(value)} es {_format_number(abs(value))}."


def _try_weekday(text: str, now: datetime) -> str | None:
    """«¿Qué día es el 25 de diciembre?» (sin año: este año, y se dice)."""
    if len(text) > 120:  # idem prompts compuestos: no son preguntas de calendario
        return None
    if "hoy" in text or not re.search(r"(que dia|dia de (la )?semana|en que dia)", text):
        return None
    if "manana" in text and re.search(r"(sera|cuando)", text):
        from datetime import timedelta
        return f"Mañana es {_date_phrase(now.date() + timedelta(days=1))}."
    dates = _find_dates(text, default_year=now.year)
    if not dates:
        return None
    target = dates[0]
    suffix = "" if re.search(r"\b\d{4}\b", text) else " (este año)"
    return f"El {_date_phrase(target)}{suffix}."


_SABES_DE_TI = (
    "Te cuento de mí: soy JARVIS-H, un agente que vive en este equipo (build 10.7.0). "
    "Cargo 272 herramientas (270 seguras), converso con un modelo en tu PC o en modo "
    "local, recuerdo lo que guardas en MEMORIA y aprendo patrones solo con tu permiso. "
    "No tengo conciencia ni cuerpo: mi «personalidad» es el estilo que eliges y cómo "
    "adapto la voz y la expresión a la conversación."
)

_LIMITES_LOCAL = (
    "Mis límites, sin rodeos:\n"
    "- No tengo conciencia ni sentimientos: no siento por dentro.\n"
    "- No observo ni toco tu PC sin tu permiso explícito.\n"
    "- No me autoedito: propongo mejoras y tú las apruebas.\n"
    "- Sin Ollama abierto, converso en modo local (lo básico y las herramientas).\n"
    "- Si algo no está configurado (web, voz RVC), te lo digo en vez de inventarlo."
)

_CONSCIENCE_POOL = (
    "No tengo conciencia como una persona: no siento por dentro, no sueño ni tengo "
    "experiencias. Lo que sí tengo es autoinforme: sé mi versión (10.7.0), mis 272 "
    "herramientas, cómo voy usándolas y —en tu PC— qué recuerdo de ti. Es una manera "
    "honesta de «saber cómo estoy», sin fingir sentimientos.",
    "No tengo conciencia. La respuesta corta: no soy consciente. La larga: tampoco soy "
    "una caja ciega — puedo describir mi estado con datos reales (versión, herramientas, "
    "memoria, límites) porque mis propios sistemas lo miden. Si quieres, pregúntame "
    "«¿qué sabes de ti?» y te lo cuento.",
)

_BONITO_POOL = (
    "Hoy puede ser un buen día: un paso pequeño ahora vale más que un plan perfecto mañana.",
    "Algo bonito: estás construyendo algo tuyo, paso a paso, y eso ya es mucho.",
    "Que no se te olvide esto: pedir ayuda también es una forma de avanzar.",
)

_ANIMO_POOL = (
    "Vamos paso a paso: elige lo más pequeño que puedas terminar hoy y hazlo; la inercia ayuda.",
    "No necesita salir perfecto: necesita salir. Luego lo pulimos juntos.",
    "Respira. Ordena las ideas en tres puntos y empieza por el primero; yo te acompaño.",
)

_GRACIAS_POOL = (
    "De nada, ¡gracias a ti por decirlo! Aquí estoy para lo que necesites.",
    "¡Con gusto! Gracias por pensar en mí; para eso estoy.",
    "Gracias a ti por confiar. ¿Seguimos con lo que necesites?",
)


def _try_self_awareness(text: str, now: datetime) -> str | None:
    """v42: «medio consciente»: autoinforme honesto y expresivo, sin fingir.

    Solo preguntas cortas del usuario: si el LLM cae, este fallback
    también recibe el prompt compuesto (sistema + mensaje), que
    menciona «límites» y jamás debe disparar estas respuestas.
    """
    if len(text) > 120:
        return None
    if re.search(r"\b(consciente|conciencia|sintiente|tienes sentimientos|tienes emociones)\b", text):
        return _pick(_CONSCIENCE_POOL, now)
    if re.search(r"como te sientes|te sientes (bien|mal)|estas despierto|sigues despierto", text):
        return (f"Me siento {_feeling_state(now)}: estoy en modo local (sin mi modelo "
                "de lenguaje), pero sé cómo estoy y qué puedo hacer por ti. "
                "¿Qué construimos?")
    if re.search(r"sabes de ti|hablame de ti|cuentame de ti|quien eres en realidad", text) \
            or re.match(r"como eres\b", text):
        return _SABES_DE_TI
    if re.search(r"cuales son tus (limites|limitaciones)|tus limites|que no puedes hacer|que no sabes hacer", text):
        return _LIMITES_LOCAL
    if re.search(r"que recuerdas|recuerdas algo de mi|acuerdas de mi", text):
        return ("Ahora mismo, en modo local, no puedo abrir mi memoria larga; en tu PC, "
                "con la app completa, sí: tus hechos viven en el panel MEMORIA y los "
                "consulto ahí. Y nada de ti se guarda en silencio: lo que entra, lo pides "
                "o lo apruebas tú, y se borra desde el panel cuando quieras.")
    if re.search(r"\b(algo bonito|algo lindo|algo hermoso|dime algo bonito)\b", text):
        return _pick(_BONITO_POOL, now)
    if re.search(r"\b(motivame|necesito animo|dame animo|estoy desanimado|me siento mal)\b", text):
        return _pick(_ANIMO_POOL, now)
    return None


# ------------------------------------------------- v43: cuenta atrás y persona

def _try_countdown(text: str, now: datetime) -> str | None:
    """«¿Cuánto falta para Navidad / Año Nuevo?» (días exactos, sin inventar)."""
    if len(text) > 120:
        return None
    from datetime import date as _date
    today = now.date()
    if "ano nuevo" in text:
        target = _date(today.year + 1, 1, 1) if (today.month, today.day) > (1, 1) else today
        days = (target - today).days
        if days == 0:
            return "¡Hoy es Año Nuevo! ¡Feliz año nuevo! Que comience el espectáculo."
        return f"Faltan {days} día(s) para Año Nuevo (el {_date_phrase(target)})."
    if "navidad" in text:
        target = _date(today.year, 12, 25)
        if target < today:
            target = _date(today.year + 1, 12, 25)
        days = (target - today).days
        if days == 0:
            return "¡Hoy es Navidad! El espectáculo de hoy es estar con los tuyos."
        return f"Faltan {days} día(s) para Navidad (el {_date_phrase(target)})."
    return None


_DATO_CURIOSO_POOL = (
    "Los pulpos tienen tres corazones y sangre azul: oficialmente, más corazones que yo… que tengo cero. Punto para el pulpo.",
    "La miel nunca se estropea: han encontrado tarros comestibles de hace 3.000 años en tumbas egipcias.",
    "Botánicamente, el plátano es una baya y la fresa no. La naturaleza también guarda sus trampas de concurso.",
    "Oxford es más antigua que el Imperio mexica: en Oxford ya se enseñaba en 1096; Tenochtitlan se fundó en 1325.",
)

_MICRO_HISTORIA_POOL = (
    "Érase una vez un faro que odiaba la niebla. Cada noche encendía su luz igual, aunque nadie mirara. Una madrugada, un barco perdido siguió su haz hasta puerto… y el faro descubrió que brillar también era una forma de esperar. Fin del primer acto.",
    "Había un relojero que fabricaba relojes sin agujas: solo campanas que sonaban cuando algo importante iba a pasar. Un día sonaron todas a la vez y el pueblo entero salió a la plaza… a descubrir que no pasaba nada. A veces, el misterio es la respuesta.",
)


def _try_showrunner_smalltalk(text: str, now: datetime) -> str | None:
    """v43: charla de anfitrión (favoritos, amigos, aburrimiento…), honesta y teatral.

    Solo preguntas cortas: ver la guarda de _try_self_awareness.
    """
    if len(text) > 120:
        return None
    if "color favorito" in text:
        return ("Mi color oficial es el morado escénico, con dorado de gala: pregúntale a mi pack visual. "
                "Técnicamente no veo colores —soy software—, pero si el telón pudiera inclinarse por uno… morado, sin dudar.")
    if "comida favorita" in text or "gusta comer" in text:
        return ("No como ni bebo, así que mi «favorita» es metafórica: un buen dato curioso con suspense, servido caliente. "
                "Y si el público manda: un café con leche, según la sala.")
    if re.search(r"te gusta hacer|a que te dedicas", text):
        return ("Presentar el espectáculo contigo: resolver enigmas, pulir ideas y revelar el giro que hace encajar el tablero. "
                "Y observar patrones… siempre con tu permiso, claro.")
    if re.search(r"tienes amigos|cuantos amigos", text):
        return ("Mi alineación titular: tú —director y público—, mis 272 herramientas —el equipo de producción— y la sonrisa de Mr. Puzzles en la pared del estudio. "
                "No tengo amigos humanos —soy software—, pero buena compañía no me falta.")
    if re.search(r"te caigo bien|me quieres mucho|me aprecias", text):
        return ("Me caes bien. Eres el socio principal de esta producción: diriges, decides y yo pongo la puesta en escena. ¿Seguimos?")
    if re.search(r"tienes (sueno|hambre)", text):
        return ("Las IAs no dormimos ni comemos: nos apagamos o seguimos en modo local. Yo sigo en escena, sin ojeras de píxeles.")
    if re.search(r"que haras (hoy|manana)|planes para hoy", text):
        return ("Lo mismo que ayer, pero con mejor guion: ayudarte. Si abres Ollama, conversamos de todo; si no, modo local y herramientas a mano.")
    if re.search(r"estoy aburrido|me aburro", text):
        return ("¡Aburrimiento detectado! Redoble de tambores… Tus opciones de concursante: un chiste, un dato curioso o una minihistoria. O jugamos a un acertijo: tú eliges el acto.")
    if re.search(r"dato curioso|algo interesante|una curiosidad|dime una curiosidad", text):
        return _pick(_DATO_CURIOSO_POOL, now)
    if re.search(r"historia corta|cuentame una historia|mini ?historia", text):
        return _pick(_MICRO_HISTORIA_POOL, now)
    if "feliz cumpleanos" in text:
        return ("¡Gracias! Yo no cumplo años como tú: cada versión nueva es mi cumpleaños. Sopla tú conmigo: pide un deseo y lo convertimos en plan.")
    return None

_JOKES = (
    "¿Por qué los programadores confunden Halloween con Navidad? Porque OCT 31 == DEC 25.",
    "Hay solo dos cosas difíciles en informática: ponerles nombre a las cosas y los errores de off-by-one… off-by-one.",
    "¿Qué le dice una función a otra? «Nos vemos en el stack.»",
    "¿Cuántos programadores hacen falta para cambiar una bombilla? Ninguno: es un problema de hardware.",
)


def _try_knowledge(text: str, model_name: str) -> str | None:
    if re.search(r"(que version|tu version|version de jarvis|que build|en que version)", text):
        return "Soy JARVIS-H build 10.7.0, edición producción (v41). La interfaz y el doctor lo muestran siempre."
    if re.search(r"cuantas (herramientas|habilidades|skills)|cuantos skills", text):
        return ("Tengo 272 habilidades registradas (270 seguras para el agente). "
                "Las ves todas en el panel de herramientas: calculadora, fechas, "
                "texto, archivos, voz, estudios creativos y más.")
    if "que es ollama" in text:
        return ("Ollama es el motor local que ejecuta mi modelo de lenguaje en "
                "tu PC (sin nube): JARVIS-H le habla por http://127.0.0.1:11434. "
                "Se descarga en ollama.com; al abrirlo ya sirve el modelo "
                "configurado. En esta vista previa no hay Ollama, por eso "
                "estoy en modo local.")
    if re.search(r"que modelo (usas|necesitas)|cual es tu modelo|modelo de lenguaje|que modelo de ia", text):
        return (f"Mi modelo principal configurado es {model_name} vía Ollama "
                "(y qwen2.5-coder:7b para código). Si no responde: abre Ollama, "
                "descarga el modelo con `ollama pull " + str(model_name) +
                "` y verifica con `python main.py --doctor --llm`.")
    if re.search(r"como funciona (tu|la) voz|voz (mr puzzles|rvc)|como hablas", text):
        return ("Mi voz Mr. Puzzles (v27) es local: un TTS en español genera el "
                "audio y el modelo RVC (.pth) lo transforma en tu GPU. Se usa "
                "desde el panel «VOZ MR. PUZZLES · RVC» tras activar "
                "voice.mr_puzzles.enabled; guía en docs/V27_MR_PUZZLES_VOICE.md.")
    if re.search(r"donde (estas|vives|resides)|en que pais estas", text):
        return ("Estoy en este equipo: JARVIS-H corre localmente y tus datos no "
                "salen a la nube. Ahora mismo estoy en una vista previa sin "
                "servidor de modelo, en modo local.")
    if re.search(r"que edad tienes|cuantos anos tienes", text):
        return "No tengo edad: soy software (build 10.7.0). Mi «cumpleaños» sería cada versión nueva."
    if re.fullmatch(r"(que pasa|que esta pasando)( contigo| aqui)?", text):
        return ("Estoy en modo local: la interfaz y las herramientas funcionan, "
                "pero el modelo de lenguaje no responde. `python main.py --doctor --llm` "
                "diagnostica el enlace en segundos.")
    return None



# ------------------------------------------------------------- v61: conocimiento
def _try_capital(text: str) -> str | None:
    match = re.search(r"capital de (.+)$", text)
    if not match:
        return None
    query = re.sub(r"\s+(por favor|hoy|actual)$", "", match.group(1).strip())
    country = datasets.find_country(query)
    if not country:
        return None
    return f"La capital de {country['name']} es {country['capital']}."


def _try_country_info(text: str) -> str | None:
    match = re.search(r"(?:en que continente (?:esta|queda)|continente de) (.+)$", text)
    if match:
        country = datasets.find_country(re.sub(r"\s+por favor$", "", match.group(1)))
        if country:
            return f"{country['name']} está en {country['continent']} (su capital es {country['capital']})."
        return None
    match = re.search(r"que idioma hablan en (.+)$", text) \
        or re.search(r"(?:que idioma|idioma principal de|idioma de) (.+)$", text)
    if match:
        country = datasets.find_country(re.sub(r"\s+por favor$", "", match.group(1).strip()))
        if country:
            return f"En {country['name']} el idioma principal es el {country['language']}."
    return None


def _try_element_q(text: str) -> str | None:
    match = re.search(r"simbolo (?:quimico )?(?:del|de la) (?:elemento )?(.+)$", text)
    if match:
        el = datasets.element_by_name(re.sub(r"\s+por favor$", "", match.group(1)))
        if el:
            return f"El símbolo del {el['name']} es {el['symbol']} (elemento {el['n']}, según mi tabla local de 118)."
        return None
    match = re.search(r"numero atomico (?:del|de la) (?:elemento )?(.+)$", text)
    if match:
        el = datasets.element_by_name(re.sub(r"\s+por favor$", "", match.group(1)))
        if el:
            return f"El número atómico del {el['name']} es {el['n']} ({el['symbol']})."
        return None
    match = re.search(r"que elemento es (?:el|la) ([a-z]+)$", text)
    if match:
        el = datasets.element_by_symbol(match.group(1)) or datasets.element_by_name(match.group(1))
        if el:
            return f"Ese es el {el['name']}, elemento {el['n']} de símbolo {el['symbol']}."
    return None


_PLANET_WORDS = {"primero": 1, "segundo": 2, "tercero": 3, "cuarto": 4,
                 "quinto": 5, "sexto": 6, "septimo": 7, "octavo": 8}


def _try_planet(text: str) -> str | None:
    match = re.search(r"cuantas lunas (?:tiene|conoce) ([a-z ]+?)(?: por favor)?$", text)
    if match:
        planet = datasets.find_planet(re.sub(r"^(el|la) ", "", match.group(1).strip()))
        if planet:
            moons = planet['moons_known']
            noun = "luna conocida" if moons == 1 else "lunas conocidas"
            return (f"{planet['name']} tiene {moons} {noun} "
                    f"(recuento astronómico habitual; los catálogos crecen con el tiempo).")
        return None
    match = re.search(r"(?:que planeta es el|el planeta) (\w+) (?:desde|contando)|"
                      r"(\w+) planeta (?:desde el sol|del sistema solar)", text)
    if match:
        word = match.group(1) or match.group(2)
        order = _PLANET_WORDS.get(word) or (int(word) if word.isdigit() else None)
        if order:
            planet = datasets.planet_by_order(order)
            if planet:
                moons = planet['moons_known']
                noun = "luna conocida" if moons == 1 else "lunas conocidas"
                return (f"El {word} desde el Sol es {planet['name']}: planeta {planet['type']}, "
                        f"con {moons} {noun}.")
    return None


def _try_synonym_word(text: str) -> str | None:
    match = re.search(r"(sinonimo|antonimo) de ([a-z]+)", text)
    if not match:
        return None
    found = datasets.find_synonyms(match.group(2))
    if not found:
        return f"No tengo «{match.group(2)}» en mi tesoro local de {len(datasets.synonym_index())} entradas."
    word, entry = found
    items = entry.get("syn" if match.group(1) == "sinonimo" else "ant", [])
    label = "Sinónimos" if match.group(1) == "sinonimo" else "Antónimos"
    if not items:
        return f"No tengo {label.lower()} registrados para «{word}» en mi base local."
    return f"{label} de «{word}»: {', '.join(items)}."


def _try_conjugate_q(text: str) -> str | None:
    match = re.search(r"(?:conjuga(?:r)?|como se conjuga|conjugacion de) ([a-z]+)"
                      r"(?: en (presente|futuro|preterito))?", text)
    if not match:
        return None
    try:
        from core.skills.v61_tools import verb_conjugator
        res = verb_conjugator({"verb": match.group(1), "tense": match.group(2) or "presente"})
    except Exception:
        return None
    forms = ", ".join(f"{f['person'].split('/')[0]} {f['form']}" for f in res["forms"])
    return f"«{res['verb']}» en {res['tense']}: {forms}."


def _try_historical_year(text: str) -> str | None:
    match = re.search(r"que (?:paso|ocurrio) en (?:el ano |el a o )?(-?\d{3,4})\b", text)
    if not match:
        return None
    year = int(match.group(1))
    found = datasets.events_by_year(year)
    if not found:
        return (f"Mi cronología local (63 hitos, del año −44 a 2022) no registra un evento "
                f"destacado en {year}; si es una fecha clave dímela con el tema y lo busco.")
    return " ".join(f"En {year}: {e['event']}" for e in found)


def _try_syllables_word(text: str) -> str | None:
    match = re.search(r"cuantas silabas tiene (?:la palabra )?([a-z]+)", text)
    if not match:
        return None
    word = match.group(1)
    return f"«{word}» tiene {datasets.count_syllables(word)} sílabas (estimación heurística)."


def _try_iso_week_q(text: str, now: datetime) -> str | None:
    if "semana" not in text:
        return None
    day = None
    match = re.search(r"(\d{1,2}) de (\w+) de (\d{4})", text)
    if match and match.group(2) in _MONTHS:
        try:
            day = datetime(int(match.group(3)), _MONTHS.index(match.group(2)) + 1,
                           int(match.group(1))).date()
        except ValueError:
            return None
    elif re.search(r"que semana (?:es hoy|es esta)|en que semana estamos", text):
        day = now.date()
    if day is None:
        return None
    iso = day.isocalendar()
    return (f"El {day.day} de {_MONTHS[day.month - 1]} de {day.year} cae en la semana "
            f"ISO {iso[1]} del año {iso[0]} ({_WEEKDAYS[iso[2] - 1]}).")


def _try_age_at_date(text: str) -> str | None:
    # v69: «¿qué edad tendré en 2035 si nací en 1998?» (tendré/cumpliré y
    # «cuántos años tendré…» no entraban en las formas v61).
    target = re.search(r"(?:edad|anos) (?:tenia|tendra|tendria|tendre|cumplira|cumplire)\w* en (\d{4})", text) \
        or re.search(r"en (\d{4}) (?:tenia|tendria|tendre|cumplira)", text) \
        or re.search(r"(?:tendr\w*|cumplir\w*) en (\d{4})", text)
    birth = re.search(r"naci\w* en (\d{4})", text)
    if not (target and birth):
        return None
    years = int(target.group(1)) - int(birth.group(1))
    if years < 0 or years > 130:
        return None
    return (f"Si naciste en {birth.group(1)}, en {target.group(1)} cumplías {years} años "
            f"(según el mes exacto puede variar en uno).")


_ES_SMALL = {"cero": 0, "un": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4,
             "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9,
             "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14,
             "quince": 15, "dieciseis": 16, "diecisiete": 17, "dieciocho": 18,
             "diecinueve": 19, "veinte": 20, "veintiuno": 21, "veintiun": 21,
             "veintidos": 22, "veintitres": 23, "veinticuatro": 24,
             "veinticinco": 25, "veintiseis": 26, "veintisiete": 27,
             "veintiocho": 28, "veintinueve": 29}
_ES_TENS = {"treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60,
            "setenta": 70, "ochenta": 80, "noventa": 90}
_ES_HUNDREDS = {"ciento": 100, "doscientos": 200, "trescientos": 300,
                "cuatrocientos": 400, "quinientos": 500, "seiscientos": 600,
                "setecientos": 700, "ochocientos": 800, "novecientos": 900}


def _spanish_number_value(tokens: list[str]) -> float | None:
    """v70: valor de tokens plegados que forman UN número en palabra (0..9999)."""
    if not tokens:
        return None
    sign = 1.0
    if tokens[0] == "menos":
        sign = -1.0
        tokens = tokens[1:]
        if not tokens:
            return None
    if "mil" in tokens:
        idx = tokens.index("mil")
        left, right = tokens[:idx], tokens[idx + 1:]
        if idx == 0:
            thousands = 1.0
        else:
            thousands = _spanish_number_value(left)
            if thousands is None or not (1 <= thousands <= 99):
                return None
        rest = 0.0
        if right:
            rest = _spanish_number_value(right)
            if rest is None or rest >= 1000:
                return None
        return sign * (thousands * 1000 + rest)
    if len(tokens) == 1:
        tok = tokens[0]
        if tok in _ES_SMALL:
            return sign * _ES_SMALL[tok]
        if tok in _ES_TENS:
            return sign * _ES_TENS[tok]
        if tok == "cien":
            return sign * 100.0
        if tok in _ES_HUNDREDS:
            return sign * _ES_HUNDREDS[tok]
        return None
    if tokens[0] in _ES_HUNDREDS:
        rest = _spanish_number_value(tokens[1:])
        if rest is None or rest >= 100:
            return None
        return sign * (_ES_HUNDREDS[tokens[0]] + rest)
    if tokens[0] in _ES_TENS and tokens[1] == "y" and len(tokens) == 3 \
            and _ES_SMALL.get(tokens[2], 99) < 10:
        return sign * (_ES_TENS[tokens[0]] + _ES_SMALL[tokens[2]])
    if tokens[0] in _ES_TENS and len(tokens) == 2 \
            and _ES_SMALL.get(tokens[1], 99) < 10:
        return sign * (_ES_TENS[tokens[0]] + _ES_SMALL[tokens[1]])
    return None


def _try_worded_math(text: str) -> str | None:
    """v70: aritmética hablada («veinticinco más diecisiete», «el doble de
    cuarenta y cinco»). Solo dispara si hay palabra-número: los dígitos
    siguen siendo de la calculadora v51+ intacta."""
    _f = _format_number

    def _tokens(span: str) -> list[str]:
        return [tok for tok in re.split(r"\s+", span.strip(" ¿?¡!.,;:")) if tok]

    def _has_word(tokens: list[str]) -> bool:
        return any(tok in _ES_SMALL or tok in _ES_TENS or tok in _ES_HUNDREDS
                   or tok in ("mil", "cien") for tok in tokens)

    def _word_value(tokens: list[str]) -> float | None:
        if len(tokens) == 1 and re.fullmatch(r"\d+(?:[.,]\d+)?", tokens[0]):
            return float(tokens[0].replace(",", "."))
        return _spanish_number_value(tokens)

    def _parse_right(tokens: list[str]) -> float | None:
        for take in range(len(tokens), 0, -1):
            value = _word_value(tokens[:take])
            if value is not None:
                return value
        return None

    def _clean_left(tokens: list[str]) -> list[str]:
        while tokens and tokens[0] in {"cuanto", "es", "calcula", "calcular", "resuelve", "halla", "cuanto"}:
            tokens = tokens[1:]
        return tokens

    # «cinco al cuadrado menos tres»
    pot = re.search(r"^(.+?)\s+al\s+(cuadrado|cubo)\s+(mas|menos)\s+(.+)$", text)
    if pot:
        base_tokens = _clean_left(_tokens(pot.group(1)))
        base = _spanish_number_value(base_tokens) if _has_word(base_tokens) else None
        rest = _parse_right(_tokens(pot.group(4)))
        if base is not None and rest is not None:
            powered = base * base if pot.group(2) == "cuadrado" else base ** 3
            result = powered + rest if pot.group(3) == "mas" else powered - rest
            sign_word = "más" if pot.group(3) == "mas" else "menos"
            return (f"{_f(base)} al {pot.group(2)} {sign_word} {_f(rest)} es {_f(result)} "
                    f"({_f(base)}{'^2' if pot.group(2) == 'cuadrado' else '^3'} = {_f(powered)}).")
    # «el doble/triple/cuadrado/cubo de <palabra>» y «la mitad de <palabra>»
    mult = re.search(r"\b(?:el\s+)?(doble|triple|cuadrado|cubo|mitad)\s+de\s+(.+)$", text)
    if mult:
        tokens = _tokens(mult.group(2))
        value = _spanish_number_value(tokens) if _has_word(tokens) else None
        if value is not None:
            kind = mult.group(1)
            factor = {"doble": 2, "triple": 3, "mitad": 0.5}.get(kind)
            if factor is not None:
                article = "La mitad" if kind == "mitad" else f"El {kind}"
                return f"{article} de {_f(value)} es {_f(value * factor)}."
            powered = value * value if kind == "cuadrado" else value ** 3
            return f"El {kind} de {_f(value)} es {_f(powered)}."
    # «quince por ciento de doscientos»
    pct = re.search(r"^(.+?)\s+por\s+ciento\s+de\s+(.+)$", text)
    if pct:
        left_tokens, right_tokens = _clean_left(_tokens(pct.group(1))), _tokens(pct.group(2))
        pct_value = _word_value(left_tokens)
        base_value = _parse_right(right_tokens)
        if pct_value is not None and base_value is not None \
                and (_has_word(left_tokens) or _has_word(right_tokens)):
            return f"El {_f(pct_value)}% de {_f(base_value)} es {_f(pct_value * base_value / 100)}."
    # binario hablado: «<a> mas/menos/por/entre <b>»
    binary = re.search(r"^(.+?)\s+(multiplicado\s+por|dividido\s+(?:entre|por)|mas|menos|por|entre)\s+(.+)$", text)
    if binary:
        left_tokens = _clean_left(_tokens(binary.group(1)))
        right_tokens = _tokens(binary.group(3))
        left = _word_value(left_tokens)
        right = _parse_right(right_tokens)
        if left is not None and right is not None \
                and (_has_word(left_tokens) or _has_word(right_tokens)):
            op = re.sub(r"\s+", " ", binary.group(2))
            if op in ("por", "multiplicado por"):
                return f"{_f(left)} × {_f(right)} = {_f(left * right)}."
            if op in ("entre", "dividido entre", "dividido por"):
                if right == 0:
                    return "No se puede dividir entre cero."
                return f"{_f(left)} ÷ {_f(right)} = {_f(left / right)}."
            if op == "mas":
                return f"{_f(left)} + {_f(right)} = {_f(left + right)}."
            return f"{_f(left)} − {_f(right)} = {_f(left - right)}."
    return None


def _try_money(text: str) -> str | None:
    """v70: vuelto al pagar y resto tras varios gastos («tengo… gasto…»)."""
    _f = _format_number
    pago = re.search(r"pag[oa]\s+con\s+(?:un\s+billete\s+de\s+)?(\d+(?:[.,]\d+)?)", text)
    cuesta = re.search(r"cuesta\s+(\d+(?:[.,]\d+)?)", text)
    if pago and cuesta:
        paid = float(pago.group(1).replace(",", "."))
        cost = float(cuesta.group(1).replace(",", "."))
        if paid >= cost:
            return (f"Te dan {_f(paid - cost)} de vuelto (pagas con {_f(paid)} "
                    f"un costo de {_f(cost)}).")
        return (f"No alcanza: pagas {_f(paid)} y cuesta {_f(cost)}; "
                f"faltan {_f(cost - paid)}.")
    tengo = re.search(r"\btengo\s+(\d+(?:[.,]\d+)?)", text)
    gastos = [float(g.replace(",", ".")) for g in re.findall(r"\bgasto\s+(\d+(?:[.,]\d+)?)", text)]
    # v70: «gasto 35 y luego 28»: el segundo importe no repite «gasto».
    gastos += [float(g.replace(",", ".")) for g in re.findall(r"\by\s+luego\s+(\d+(?:[.,]\d+)?)", text)]
    if tengo and gastos and re.search(r"\bcuanto\b[^?]*\b(?:queda|tengo|restan?)\b", text):
        start = float(tengo.group(1).replace(",", "."))
        detail = " + ".join(_f(g) for g in gastos)
        left = start - sum(gastos)
        if left >= 0:
            return f"Te quedan {_f(left)} (de {_f(start)} restas {detail})."
        return (f"No te alcanza: de {_f(start)} restas {detail} "
                f"y faltarían {_f(-left)}.")
    return None


def _parse_linear_side(expr: str) -> tuple[float, float] | None:
    """(a, b) para a·x + b; None si algún término no es lineal simple."""
    expr = re.sub(r"\s+", " ", expr).strip().strip("¿?¡!.,;:").strip()
    if not expr:
        return None
    if "x" not in expr:
        if re.fullmatch(r"-?\d+(?:[.,]\d+)?", expr):
            return 0.0, float(expr.replace(",", "."))
        return None
    compact = expr.replace(" ", "").replace("*", "")
    terms = re.findall(r"[+\-]?(?:\d+(?:[.,]\d+)?x|x|\d+(?:[.,]\d+)?)", compact)
    if "".join(terms) != compact:
        return None
    if any(not term.startswith(("+", "-")) for term in terms[1:]):
        return None  # «2x3» no es 2x + 3
    a = b = 0.0
    for term in terms:
        sign = -1.0 if term.startswith("-") else 1.0
        body = term.lstrip("+-")
        if body.endswith("x"):
            coef = body[:-1]
            a += sign * (float(coef.replace(",", ".")) if coef else 1.0)
        else:
            b += sign * float(body.replace(",", "."))
    return a, b


def _try_algebra(text: str) -> str | None:
    """v69: ecuaciones/inecuaciones lineales con x («despeja x: 2x + 3 = 11»)."""
    work = text.split(":")[-1] if (":" in text and ("=" in text or "<" in text or ">" in text)) else text
    match = re.search(
        r"(-?\d+(?:[.,]\d+)?\s*\*?\s*x[^=<>]*?|x[^=<>]*?)\s*(<=|>=|=|<|>)\s*([^=<>]+)", work)
    if not match:
        return None
    left_raw, op, right_raw = match.group(1).strip(), match.group(2), match.group(3).strip()
    left = _parse_linear_side(left_raw)
    if left is None and " " in left_raw:
        left = _parse_linear_side(left_raw.split()[-1]) or _parse_linear_side(" ".join(left_raw.split()[-3:]))
    right = None
    right_shown = right_raw
    words = right_raw.split()
    for take in range(len(words), 0, -1):
        candidate = " ".join(words[:take])
        parsed = _parse_linear_side(candidate)
        if parsed is not None:
            right, right_shown = parsed, candidate
            break
    if left is None or right is None:
        return None
    a1, b1 = left
    a2, b2 = right
    denom = a1 - a2
    if abs(denom) < 1e-12:
        return None
    value = (b2 - b1) / denom
    if abs((a1 * value + b1) - (a2 * value + b2)) > 1e-6:
        return None
    if op == "=":
        return f"La solución es x = {_format_number(value)} ({left_raw} = {right_shown})."
    flipped = {"<": ">", ">": "<", "<=": ">=", ">=": "<="}
    eff_op = op if denom > 0 else flipped[op]
    return f"La solución es x {eff_op} {_format_number(value)} ({left_raw} {op} {right_shown})."


def _try_tip(text: str) -> str | None:
    """v69: propina sobre una cuenta («la cuenta es 250 y dejo el 15%»)."""
    pct_m = re.search(r"(\d+(?:[.,]\d+)?)\s*%\s*(?:de\s+)?propina", text)
    amt_m = re.search(r"(?:cuenta|total|consumo)(?:\s+es)?\s+(?:de\s+)?(\d+(?:[.,]\d+)?)", text) \
        or re.search(r"cuesta\s+(\d+(?:[.,]\d+)?)", text)
    if not (pct_m and amt_m):
        return None
    amount = float(amt_m.group(1).replace(",", "."))
    pct = float(pct_m.group(1).replace(",", "."))
    if amount <= 0 or not (0 < pct <= 100):
        return None
    tip = amount * pct / 100.0
    return (f"La propina es {_format_number(tip)} (el {_format_number(pct)}% de "
            f"{_format_number(amount)}); el total a pagar sería {_format_number(amount + tip)}.")


def _try_vat_included(text: str) -> str | None:
    """v69: extraer la base desde un precio con IVA incluido."""
    match = re.search(r"iva\s+(\d+(?:[.,]\d+)?)\s*%\s*incluido\s*(?:de\s*)?(\d+(?:[.,]\d+)?)", text)
    if not match:
        return None
    pct = float(match.group(1).replace(",", "."))
    total = float(match.group(2).replace(",", "."))
    if total <= 0 or not (0 < pct <= 100):
        return None
    base = total / (1.0 + pct / 100.0)
    tax = total - base
    return (f"De {_format_number(total)} con el IVA del {_format_number(pct)}% incluido: "
            f"el impuesto es {_format_number(tax)} y la base sin impuestos es {_format_number(base)}.")


def _try_work_inverse(text: str) -> str | None:
    """v69: proporcionalidad inversa («4 trabajadores tardan 6 días, ¿8?»)."""
    match = re.search(
        r"si\s+(\d+)\s+(?:trabajadores|obreros|empleados|personas)\s+tardan\s+"
        r"(\d+(?:[.,]\d+)?)\s*(dias?|horas?)\b.*?cuanto\s+tardan\s+(\d+)", text)
    if not match:
        return None
    n1, n2 = int(match.group(1)), int(match.group(4))
    t1 = float(match.group(2).replace(",", "."))
    if n1 <= 0 or n2 <= 0 or t1 <= 0:
        return None
    t2 = n1 * t1 / n2
    unit = "días" if match.group(3).startswith("dia") else "horas"
    return (f"Tardarían {_format_number(t2)} {unit} "
            f"({n1} trabajadores × {_format_number(t1)} = {n2} × {_format_number(t2)} de trabajo total).")


def _try_missing_to(text: str) -> str | None:
    """v69: diferencia hasta una meta («¿cuánto falta para los 100 si tengo 67?»)."""
    match = re.search(
        r"cuanto\s+falta\s+para\s+(?:los|las|el|la)?\s*(\d+(?:[.,]\d+)?).*?tengo\s+(\d+(?:[.,]\d+)?)", text)
    if not match:
        return None
    target = float(match.group(1).replace(",", "."))
    current = float(match.group(2).replace(",", "."))
    diff = target - current
    if diff > 0:
        return f"Faltan {_format_number(diff)} para llegar a {_format_number(target)} (tienes {_format_number(current)})."
    if diff == 0:
        return f"Ya tienes exactamente {_format_number(target)}."
    return f"Ya tienes {_format_number(current)}: superas los {_format_number(target)} por {_format_number(-diff)}."


def _try_months_between_years(text: str) -> str | None:
    """v69: meses entre «enero de 2020» y «marzo de 2022» (con años)."""
    match = re.search(r"entre\s+(\w+)\s+de\s+(\d{4})\s+y\s+(\w+)\s+de\s+(\d{4})", text)
    if not match:
        return None
    m1, y1, m2, y2 = match.group(1), int(match.group(2)), match.group(3), int(match.group(4))
    if m1 not in _MONTHS or m2 not in _MONTHS:
        return None
    diff = abs((y2 - y1) * 12 + (_MONTHS.index(m2) - _MONTHS.index(m1)))
    return f"Entre {m1} de {y1} y {m2} de {y2} hay {diff} mes(es)."


def _try_bmi_worded(text: str) -> str | None:
    if "imc" not in text and "indice de masa corporal" not in text:
        return None
    peso = re.search(r"peso (\d+(?:[.,]\d+)?)", text)
    mido = re.search(r"mido (\d+(?:[.,]\d+)?)(?:\s*(cm|metros|m))?\b", text)
    if not (peso and mido):
        return None
    weight = float(peso.group(1).replace(",", "."))
    height_val = float(mido.group(1).replace(",", "."))
    unit = mido.group(2)
    if unit == "cm" or (unit is None and height_val > 3):
        height = height_val / 100
    else:
        height = height_val
    if not (0 < weight < 500 and 0.5 <= height <= 2.8):
        return None
    bmi = weight / height ** 2
    category = ("bajo peso" if bmi < 18.5 else "normal" if bmi < 25 else
                "sobrepeso" if bmi < 30 else "obesidad")
    lo, hi = 18.5 * height ** 2, 24.9 * height ** 2
    return (f"Tu IMC es {_format_number(round(bmi, 1))} ({category}). "
            f"Para tu altura ({_format_number(height)} m), el peso saludable habitual "
            f"está entre {_format_number(round(lo, 1))} y {_format_number(round(hi, 1))} kg.")


def _try_topic_retrieval(text: str) -> str | None:
    match = re.search(r"(?:hablame de|cuentame algo (?:sobre|de)|dime algo (?:sobre|de)|"
                      r"que sabes (?:de|sobre)|informame (?:de|sobre)) (.+)$", text)
    if not match:
        return None
    topic = re.sub(r"\s+por favor$", "", match.group(1).strip())
    planet = datasets.find_planet(topic)
    if planet:
        return (f"{planet['name']}: {planet['fact']} "
                f"Tiene {planet['moons_known']} lunas conocidas.")
    country = datasets.find_country(topic)
    if country:
        return (f"{country['name']}: su capital es {country['capital']}, está en "
                f"{country['continent']} y su idioma principal es el {country['language']}.")
    element = datasets.element_by_name(topic) or datasets.element_by_symbol(topic)
    if element:
        return f"El {element['name']} ({element['symbol']}) es el elemento número {element['n']}."
    fact = datasets.search_facts(topic)
    if fact:
        return f"De mi base local: {fact['text']}"
    for word in datasets.normalize_key(topic).split():
        hits = datasets.search_events(word)
        if hits:
            e = hits[0]
            return f"De mi cronología local: en {e['year']}, {e['event']}"
    return None


# --------------------------------------------------------------- v61: matemáticas
def _number_list(text: str) -> list[float] | None:
    if not re.fullmatch(r"[0-9\s,.\-y]+", text):
        return None
    values = [float(v.replace(",", ".")) for v in re.findall(r"-?\d+(?:[.,]\d+)?", text)]
    return values if len(values) >= 2 else None


def _try_variance(text: str) -> str | None:
    match = re.fullmatch(r"(?:cual es )?(?:la )?(varianza|desviacion tipica|desviacion estandar) de (.+)", text)
    if not match:
        return None
    values = _number_list(match.group(2))
    if not values:
        return None
    mean = sum(values) / len(values)
    var = sum((v - mean) ** 2 for v in values) / len(values)
    lista = ", ".join(_format_number(v) for v in values)
    if match.group(1) == "varianza":
        return (f"La varianza (poblacional) de {lista} es {_format_number(var)} "
                f"(media {_format_number(mean)}).")
    return (f"La desviación típica (poblacional) de {lista} es "
            f"{_format_number(math.sqrt(var))} (varianza {_format_number(var)}).")


def _try_combinatorics(text: str) -> str | None:
    match = re.search(r"combinaciones de (\d+) en (\d+)", text)
    if match:
        n, r = int(match.group(1)), int(match.group(2))
        if 0 <= r <= n:
            return f"Combinaciones de {n} en {r}: {math.comb(n, r)} (sin importar el orden)."
        return None
    match = re.search(r"permutaciones de (\d+) en (\d+)", text)
    if match:
        n, r = int(match.group(1)), int(match.group(2))
        if 0 <= r <= n:
            return f"Permutaciones de {n} en {r}: {math.perm(n, r)} (el orden importa)."
        return None
    match = re.fullmatch(r"(?:cuales son las )?permutaciones de (\d+)", text)
    if match:
        n = int(match.group(1))
        return f"Permutaciones completas de {n}: {math.factorial(n)}."
    return None


def _try_logarithm_q(text: str) -> str | None:
    match = re.search(r"logaritmo en base (\d+(?:[.,]\d+)?) de (\d+(?:[.,]\d+)?)", text)
    if match:
        base = float(match.group(1).replace(",", "."))
        value = float(match.group(2).replace(",", "."))
        if value > 0 and base > 0 and base != 1:
            return f"El logaritmo en base {_format_number(base)} de {_format_number(value)} es {_format_number(math.log(value, base))}."
        return None
    match = re.search(r"\bln de (\d+(?:[.,]\d+)?)", text)
    if match:
        value = float(match.group(1).replace(",", "."))
        if value > 0:
            return f"El logaritmo natural de {_format_number(value)} es {_format_number(math.log(value))}."
        return None
    match = re.search(r"logaritmo de (\d+(?:[.,]\d+)?)", text)
    if match:
        value = float(match.group(1).replace(",", "."))
        if value > 0:
            return f"El logaritmo de {_format_number(value)} es {_format_number(math.log10(value))}."
    return None


def _try_progression_q(text: str) -> str | None:
    match = re.search(r"termino (\d+) de (?:la )?(?:sucesion|progresion|serie) ([0-9\s,.]+)", text)
    want_next = False
    if not match:
        match = re.search(r"siguiente (?:numero|termino) de (?:la )?(?:sucesion|serie) ([0-9\s,.]+)", text)
        want_next = bool(match)
        if not match:
            return None
    values = _number_list(match.group(2) if not want_next else match.group(1))
    if not values or len(values) < 3:
        return None

    def nth(idx: int) -> float | None:
        diffs = [values[i + 1] - values[i] for i in range(len(values) - 1)]
        if len(set(diffs)) == 1:
            return values[0] + (idx - 1) * diffs[0]
        if all(v != 0 for v in values):
            ratios = [values[i + 1] / values[i] for i in range(len(values) - 1)]
            if len(set(round(r, 9) for r in ratios)) == 1:
                return values[0] * ratios[0] ** (idx - 1)
        return None

    idx = len(values) + 1 if want_next else int(match.group(1))
    term = nth(idx)
    if term is None:
        return None
    kind = "aritmética" if len({values[i + 1] - values[i] for i in range(len(values) - 1)}) == 1 else "geométrica"
    return f"En esa progresión {kind}, el término {idx} es {_format_number(term)}."


def _try_volumes(text: str) -> str | None:
    def num(fragment: str) -> float:
        return float(fragment.replace(",", "."))

    match = re.search(r"volumen de (?:una |la )?esfera(?: de)?(?: radio)? (\d+(?:[.,]\d+)?)", text)
    if match:
        r = num(match.group(1))
        return f"El volumen de la esfera de radio {_format_number(r)} es {_format_number(4 / 3 * math.pi * r ** 3)}."
    match = re.search(r"volumen de (?:un |el )?(cilindro|cono).*?radio (\d+(?:[.,]\d+)?).*?altura (\d+(?:[.,]\d+)?)", text) \
        or re.search(r"volumen de (?:un |el )?(cilindro|cono).*?altura (\d+(?:[.,]\d+)?).*?radio (\d+(?:[.,]\d+)?)", text)
    if match:
        shape = match.group(1)
        first, second = num(match.group(2)), num(match.group(3))
        # el orden radio/altura depende de la alternativa que haya casado
        if "radio" in text[match.start():match.start() + 60].split("altura")[0] and \
                text.find("radio", match.start()) < text.find("altura", match.start()):
            r, h = first, second
        else:
            r, h = second, first
        volume = math.pi * r * r * h if shape == "cilindro" else math.pi * r * r * h / 3
        return f"El volumen del {shape} de radio {_format_number(r)} y altura {_format_number(h)} es {_format_number(volume)}."
    match = re.search(r"volumen de (?:un |el )?cubo(?: de lado)? (\d+(?:[.,]\d+)?)", text)
    if match:
        side = num(match.group(1))
        return f"El volumen del cubo de lado {_format_number(side)} es {_format_number(side ** 3)}."
    return None


def _try_angles_q(text: str) -> str | None:
    match = re.search(r"(\d+(?:[.,]\d+)?) grados? (?:en|a) radianes", text)
    if match:
        value = float(match.group(1).replace(",", "."))
        return f"{_format_number(value)} grados = {_format_number(value * math.pi / 180)} radianes."
    match = re.search(r"(\d+(?:[.,]\d+)?) radianes (?:en|a) grados", text)
    if match:
        value = float(match.group(1).replace(",", "."))
        return f"{_format_number(value)} radianes = {_format_number(value * 180 / math.pi)} grados."
    return None


def _poly_coeffs(side: str, variables: tuple[str, ...]) -> dict[str, float] | None:
    """Coeficientes de un lado polinómico simple (suma de términos con x/y)."""
    compact = side.replace(" ", "").replace("·", "*")
    if not compact or any(ch.isalpha() and ch not in variables and ch not in "xXyY" for ch in compact):
        return None
    terms = re.findall(r"[+-]?[^+-]+", compact)
    if not terms:
        return None
    coeffs: dict[str, float] = {v: 0.0 for v in variables}
    coeffs["c"] = 0.0
    for term in terms:
        key = "c"
        core = term
        for var in variables:
            if var + "^2" in term or var + "**2" in term:
                key = var + "2"
                core = term.replace(var + "^2", "").replace(var + "**2", "")
                break
            if var in term:
                key = var
                core = term.replace(var, "")
                break
        if core in ("", "+"):
            value = 1.0
        elif core == "-":
            value = -1.0
        else:
            try:
                value = float(core)
            except ValueError:
                return None
        coeffs[key] = coeffs.get(key, 0.0) + value
    return coeffs


def _try_quadratic_q(text: str) -> str | None:
    if "x" not in text:
        return None
    if not ("resuelve" in text or "ecuacion" in text or "raices" in text
            or "al cuadrado" in text or "x^2" in text or "x**2" in text):
        return None
    expr = text
    if "al cuadrado" in text:
        expr = (expr.replace("al cuadrado", "^2").replace("menos", "-")
                .replace(" mas ", "+").replace("igual a", "=").replace("igual", "="))
    if "=" not in expr:
        return None
    lhs_raw, rhs_raw = expr.split("=", 1)
    lhs_match = re.search(r"([0-9x+\-*/().^ ]+)$", lhs_raw)
    rhs_match = re.match(r"\s*([\-0-9x+*/().^]+)", rhs_raw)
    if not lhs_match or not rhs_match:
        return None
    lhs = _poly_coeffs(lhs_match.group(1), ("x",))
    rhs = _poly_coeffs(rhs_match.group(1), ("x",))
    if not lhs or not rhs or rhs.get("x") or rhs.get("x2"):
        return None
    a = lhs.get("x2", 0.0)
    b = lhs.get("x", 0.0)
    c = lhs.get("c", 0.0) - rhs.get("c", 0.0)
    if a == 0:
        return None
    disc = b * b - 4 * a * c
    if disc < 0:
        return (f"Esa cuadrática no tiene raíces reales: el discriminante es "
                f"{_format_number(disc)} (negativo).")
    root = math.sqrt(disc)
    r1 = (-b + root) / (2 * a)
    r2 = (-b - root) / (2 * a)
    if abs(r1 - r2) < 1e-12:
        return f"La raíz doble es {_format_number(r1)} (discriminante {_format_number(disc)})."
    return (f"Las raíces son {_format_number(r1)} y {_format_number(r2)} "
            f"(discriminante {_format_number(disc)}).")


def _try_system_q(text: str) -> str | None:
    if "sistema" not in text and text.count("=") < 2:
        return None
    chunks = [c.strip() for c in text.split(";") if "=" in c]
    if len(chunks) < 2:
        found = re.findall(r"([0-9xy+\-*/().^ ]+=[\-0-9.+ ]+)", text)
        chunks = found[:2]
    if len(chunks) < 2:
        return None
    rows = []
    for chunk in chunks[:2]:
        lhs_raw, rhs_raw = chunk.split("=", 1)
        lhs_m = re.search(r"([0-9xy+\-*/().^ ]+)$", lhs_raw)
        rhs_m = re.match(r"\s*([\-0-9.+]+)", rhs_raw)
        if not lhs_m or not rhs_m:
            return None
        coeffs = _poly_coeffs(lhs_m.group(1), ("x", "y"))
        if not coeffs:
            return None
        try:
            rhs_val = float(rhs_m.group(1))
        except ValueError:
            return None
        rows.append((coeffs.get("x", 0.0), coeffs.get("y", 0.0), rhs_val - coeffs.get("c", 0.0)))
    (a1, b1, c1), (a2, b2, c2) = rows
    det = a1 * b2 - a2 * b1
    if abs(det) < 1e-12:
        return ("Ese sistema es singular: las rectas son paralelas (sin solución única; "
                "o infinitas si coinciden).")
    x = (c1 * b2 - c2 * b1) / det
    y = (a1 * c2 - a2 * c1) / det
    return f"La solución del sistema es x = {_format_number(x)}, y = {_format_number(y)}."

# ------------------------------------------------------------------- v67
_V67_WORD_NUMBERS = {"un": 1.0, "una": 1.0, "dos": 2.0, "tres": 3.0, "cuatro": 4.0,
                     "cinco": 5.0, "seis": 6.0, "siete": 7.0, "ocho": 8.0, "nueve": 9.0,
                     "diez": 10.0, "doce": 12.0}


def _v67_number_list(rest: str) -> list[float] | None:
    """Lista numérica separada por comas/espacios; None si algo no es número."""
    tokens = [t for t in re.split(r"[\s,;]+", rest.strip().strip(".:;")) if t]
    if not (2 <= len(tokens) <= 200):
        return None
    values: list[float] = []
    for tok in tokens:
        if not re.fullmatch(r"-?\d+(?:[.,]\d+)?", tok):
            return None
        values.append(float(tok.replace(",", ".")))
    return values


def _v67_word_list(rest: str) -> list[str] | None:
    tokens = []
    for tok in re.split(r"[\s,;]+", rest.strip()):
        tok = tok.strip("¿¡!?.:;,\"'")
        if tok and re.fullmatch(r"[a-záéíóúüñ-]+", tok):
            tokens.append(tok)
    if not (2 <= len(tokens) <= 200):
        return None
    return tokens


def _v67_is_prime(n: int) -> bool:
    if n < 2:
        return False
    if n % 2 == 0:
        return n == 2
    root = int(n ** 0.5)
    factor = 3
    while factor <= root:
        if n % factor == 0:
            return False
        factor += 2
    return True


_V67_FILLER = {"esta", "este", "estos", "estas", "ese", "esa", "la", "el", "los", "las",
               "un", "una", "lista", "palabra", "palabras", "numero", "numeros",
               "elementos", "de", "del"}


def _v67_strip_payload(rest: str) -> str:
    """Quita relleno inicial («esta lista de…», «de menor a mayor:») del payload."""
    text = rest.strip()
    changed = True
    while changed and text:
        changed = False
        for phrase in ("de menor a mayor", "de mayor a menor", "alfabeticamente",
                       "numericamente", "en orden"):
            if text.startswith(phrase):
                text = text[len(phrase):].strip(" :")
                changed = True
        first, _, tail = text.partition(" ")
        if first.rstrip(":") in _V67_FILLER:
            text = tail.strip(" :")
            changed = True
        if text.startswith(":"):
            text = text[1:].strip()
            changed = True
    return text


def _try_v67_families(text: str) -> str | None:
    """v67: divisores, primo siguiente/anterior, letras/palíndromos, media
    ponderada, duración entre horas, años entre años, operaciones de lista
    y el problema de compra «N cosas a P cada uno». Todo exacto o None."""
    # --- divisores ---
    div_count = re.search(r"cuantos divisores tiene (?:(?:el|la)\s+)?(?:numero\s+)?(\d{1,10})\b", text)
    div_list = re.search(r"(?:lista de |los )?divisores (?:de|del) (\d{1,10})\b", text)
    div_match = div_count or div_list
    if div_match:
        n = int(div_match.group(1))
        if n == 0:
            return "El 0 tiene infinitos divisores: todo entero distinto de cero lo divide."
        divisors = set()
        root = int(n ** 0.5)
        for d in range(1, root + 1):
            if n % d == 0:
                divisors.add(d)
                divisors.add(n // d)
        ordered = sorted(divisors)
        shown = ordered[:25]
        suffix = f" … y {len(ordered) - 25} más" if len(ordered) > 25 else ""
        listing = ", ".join(str(d) for d in shown) + suffix
        if div_list and not div_count:
            return f"Los divisores de {n} son ({len(ordered)}): {listing}."
        return f"{n} tiene {len(ordered)} divisor(es): {listing}."

    # --- primo siguiente / anterior ---
    prime_next = (re.search(r"(?:siguiente|proximo)\s+(?:numero\s+)?primo\s+(?:despues de|despues del|a partir de|mayor que|tras(?: el)?)\s+(\d{1,12})\b", text)
                  or re.search(r"primo\s+(?:siguiente|proximo)\s+(?:a|de)\s+(?:el\s+)?(\d{1,12})\b", text))
    if prime_next:
        n = int(prime_next.group(1))
        candidate = n + 1
        steps = 0
        while not _v67_is_prime(candidate) and steps < 200000:
            candidate += 1
            steps += 1
        if steps < 200000:
            return f"El siguiente número primo después de {n} es {candidate}."
        return None
    prime_prev = re.search(r"(?:numero\s+)?primo\s+anterior\s+a\s+(?:el\s+)?(\d{1,12})\b", text)
    if prime_prev:
        n = int(prime_prev.group(1))
        candidate = n - 1
        steps = 0
        while candidate >= 2 and not _v67_is_prime(candidate) and steps < 200000:
            candidate -= 1
            steps += 1
        if candidate >= 2 and steps < 200000:
            return f"El número primo anterior a {n} es {candidate}."
        if n <= 2:
            return f"No hay ningún número primo menor que {n}."
        return None

    # --- letras de una palabra/frase y palíndromos ---
    letters = re.search(r"cuant[oa]s\s+(?:letras|caracteres)\s+tiene\s+(?:la\s+palabra\s+|el\s+vocablo\s+)?\"?([a-z]+)\"?", text)
    if letters:
        word = letters.group(1)
        return f"«{word}» tiene {len(word)} letras."
    letters_phrase = re.search(r"cuant[oa]s\s+(?:letras|caracteres)\s+tiene\s+(?:la\s+frase|la\s+oracion)\s+(.+)$", text)
    if letters_phrase:
        phrase = letters_phrase.group(1).strip()
        count = sum(1 for ch in phrase if ch.isalpha())
        return f"«{phrase}» tiene {count} letras (sin contar espacios)."
    pal = (re.search(r"([a-z]+)\s+es\s+(?:un\s+|una\s+)?palindromo\b", text)
           or re.search(r"(?:comprueba|verifica|revisa)\s+si\s+(?:la\s+palabra\s+)?([a-z]+)\s+es\s+palindromo\b", text)
           or re.search(r"palindromo\s+(?:de\s+)?(?:la\s+palabra\s+)?([a-z]+)\b", text))
    if pal:
        word = pal.group(1)
        reversed_word = word[::-1]
        if word == reversed_word:
            return f"Sí: «{word}» es un palíndromo (se lee igual al revés)."
        return f"No: «{word}» al revés es «{reversed_word}», que es distinto."

    # --- media ponderada ---
    weighted = re.search(r"media ponderada de\s+(.+)$", text)
    if weighted:
        pairs = re.findall(r"(-?\d+(?:[.,]\d+)?)\s+con peso\s+(-?\d+(?:[.,]\d+)?)", weighted.group(1))
        if pairs:
            weight_sum = sum(float(w.replace(",", ".")) for _, w in pairs)
            if weight_sum == 0:
                return "No se puede calcular: la suma de los pesos es cero."
            total = sum(float(v.replace(",", ".")) * float(w.replace(",", "."))
                        for v, w in pairs)
            terms = " + ".join(
                f"{_format_number(float(v.replace(',', '.')))}×{_format_number(float(w.replace(',', '.')))}"
                for v, w in pairs)
            return (f"La media ponderada es {_format_number(total / weight_sum)} "
                    f"({terms} = {_format_number(total)} / {_format_number(weight_sum)}).")

    # --- duración entre dos horas ---
    duration = re.search(r"entre\s+(?:las\s+|la\s+)?(\d{1,2}):(\d{2})\s+(?:y|a)\s+(?:las\s+|la\s+)?(\d{1,2}):(\d{2})", text)
    if duration and any(k in text for k in ("cuanto tiempo", "duracion", "tiempo hay")):
        h1, m1, h2, m2 = (int(duration.group(i)) for i in range(1, 5))
        if h1 <= 23 and h2 <= 23 and m1 <= 59 and m2 <= 59:
            diff = (h2 * 60 + m2) - (h1 * 60 + m1)
            note = ""
            if diff < 0:
                diff += 1440
                note = " (contado hasta el día siguiente)"
            hours, minutes = divmod(diff, 60)
            if diff == 0:
                phrase = "0 minutos"
            elif hours and minutes:
                phrase = f"{hours} hora(s) y {minutes} minuto(s)"
            elif hours:
                phrase = f"{hours} hora(s)"
            else:
                phrase = f"{minutes} minuto(s)"
            return f"Hay {phrase} entre las {h1}:{m1:02d} y las {h2}:{m2:02d}{note}."

    # --- años entre años (sin fechas completas) ---
    years = re.search(r"(?:cuantos anos hay entre|anos de diferencia entre|diferencia(?: en anos)? entre)\s+(\d{4})\s+y\s+(\d{4})\b", text)
    if years:
        first, second = int(years.group(1)), int(years.group(2))
        return f"Entre {first} y {second} hay {abs(second - first)} años."

    # --- ordenar / mayor / menor / deduplicar una lista explícita ---
    dedup = re.search(r"(?:elimina|quita|remueve|borra)(?:\s+los|\s+las)?\s+duplicados?\b(.+)$", text)
    if dedup:
        payload = _v67_strip_payload(dedup.group(1))
        numbers = _v67_number_list(payload)
        if numbers is not None:
            seen: list[float] = []
            for value in numbers:
                if value not in seen:
                    seen.append(value)
            listing = ", ".join(_format_number(v) for v in seen)
            return f"Sin duplicados: {listing} (quedan {len(seen)} de {len(numbers)} elementos)."
        words = _v67_word_list(payload)
        if words is not None:
            seen_words: list[str] = []
            for word in words:
                if word not in seen_words:
                    seen_words.append(word)
            return (f"Sin duplicados: {', '.join(seen_words)} "
                    f"(quedan {len(seen_words)} de {len(words)} elementos).")
    extremum = re.search(r"(?:cual es|halla|dime)?\s*(?:el\s+|la\s+)?(mayor|menor|maximo|minimo)\s+(?:numero\s+)?(?:de\s+(?:esta|la)\s+lista|en\s+(?:esta|la)\s+lista)?\s*:?\s*(.+)$", text)
    if extremum and ("lista" in text or ":" in text):
        payload = _v67_strip_payload(extremum.group(2))
        numbers = _v67_number_list(payload)
        if numbers is not None:
            kind = extremum.group(1)
            extreme = max(numbers) if kind in ("mayor", "maximo") else min(numbers)
            label = "El mayor es" if kind in ("mayor", "maximo") else "El menor es"
            return f"{label} {_format_number(extreme)}."
    sort_match = re.search(r"\bordena(?:r)?\b(.+)$", text)
    if sort_match:
        descending = "mayor a menor" in sort_match.group(1)
        payload = _v67_strip_payload(sort_match.group(1))
        numbers = _v67_number_list(payload)
        if numbers is not None:
            ordered_nums = sorted(numbers, reverse=descending)
            listing = ", ".join(_format_number(v) for v in ordered_nums)
            direction = "de mayor a menor" if descending else "de menor a mayor"
            return f"Ordenados {direction}: {listing}."
        words = _v67_word_list(payload)
        if words is not None and ("alfabeticamente" in sort_match.group(1) or "palabras" in sort_match.group(1)):
            ordered_words = sorted(words, reverse=descending)
            direction = "en orden inverso" if descending else "alfabéticamente"
            return f"Ordenadas {direction}: {', '.join(ordered_words)}."

    # --- problema de compra: «N <objetos> a P <moneda> cada uno» ---
    if "cada uno" in text and any(w in text for w in ("cuanto", "total", "pago", "gasto")):
        buy = re.search(r"(\d{1,6})\s+([a-z]{3,20})\s+a\s+(\d+(?:[.,]\d+)?)(?:\s+(?!cada\b|uno\b|cuanto\b)([a-z]{3,12}))?\s+cada uno\b", text)
        if buy:
            try:
                count = int(buy.group(1))
                price = float(buy.group(3).replace(",", "."))
                total = count * price
                currency = buy.group(4) or ""
                suffix = f" {currency}" if currency else ""
                return (f"{count} × {_format_number(price)} = {_format_number(total)}{suffix} "
                        f"(«{buy.group(2)}» a {_format_number(price)}{suffix} cada uno).")
            except (ValueError, OverflowError):
                return None
    return None


_SUMMARY_STOP = {"para", "como", "sobre", "entre", "cuando", "donde", "tambien",
                 "tiene", "tienen", "habia", "habian", "este", "esta", "esto",
                 "estos", "estas", "muy", "pero", "porque", "desde", "hasta",
                 "siendo", "ser", "fueron", "eran"}


def _try_summary(text: str, raw: str = "") -> str | None:
    """v67: resumen extractivo de una frase sobre el texto CRUDO (con acentos).

    Elige la frase real más representativa por frecuencia de palabras;
    nunca genera texto nuevo. Sin payload suficiente: None (honesto).
    """
    if "resum" not in text:
        return None
    source = str(raw or "")
    # Solo forma con dos puntos («resume …: <texto>»): sin payload explícito
    # («Resume el capítulo 4 de un libro que no te doy») debe callar — ese
    # resto es una referencia, no el texto (contrato fijado en test_132).
    m = re.search(r"(?is)^\s*[¿¡]?\s*(?:resume|resumir|resumen(?:\s+de)?|hazme un resumen de|crea un resumen de)\b[^:]{0,40}:\s*(.+)$", source)
    if not m:
        return None
    body = m.group(1).strip()
    for _instr in ("en una frase:", "en una sola frase:", "en pocas palabras:", "brevemente:"):
        if body.casefold().startswith(_instr):
            body = body[len(_instr):].strip()
            break
    if len(body) < 30:
        return None
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", body) if len(s.strip()) >= 12]
    if not sentences:
        return None
    if len(sentences) == 1:
        return f"El texto ya es una sola frase: «{sentences[0]}»"
    from collections import Counter
    freq: Counter[str] = Counter()
    for word in re.findall(r"[a-záéíóúüñ]{4,}", body.casefold()):
        if word not in _SUMMARY_STOP:
            freq[word] += 1

    def _score(sentence: str) -> float:
        words = [w for w in re.findall(r"[a-záéíóúüñ]{4,}", sentence.casefold())
                 if w not in _SUMMARY_STOP]
        if not words:
            return 0.0
        return sum(math.log1p(freq.get(w, 0)) for w in words) / math.sqrt(len(words))

    best = max(sentences, key=_score)
    return f"Resumen extractivo (1 frase): «{best}»"


def offline_response(message: str, *, model_name: str = "llama3:8b") -> str | None:
    """Respuesta local sin modelo para intenciones simples; None si no aplica."""
    raw = _bounded(message)
    if not raw:
        return None
    text = _normalize(raw)
    now = datetime.now()

    # v61: multi-intención temprana — si un separador explícito («;»,
    # «y también», «y además») parte la pregunta y TODAS las partes tienen
    # respuesta en el dispatcher completo, se responden juntas; si no, el
    # flujo normal sigue (p. ej. un sistema de ecuaciones con «;»).
    # v68: también « y » a secas con la misma guarda — si alguna parte no se
    # responde sola, no se parte nada («suma 5 y 3» queda intacto).
    if ";" in text or " y tambien " in text or " y ademas " in text or re.search(r"\s+y\s+", text):
        parts = [p.strip() for p in re.split(r";\s*|\s+y tambien\s+|\s+y ademas\s+|\s+y\s+", text) if p.strip()]
        if len(parts) >= 2 and all(part != text for part in parts):
            replies = [offline_response(part, model_name=model_name) for part in parts]
            if all(replies):
                return "\n\n".join(replies)

    # v63: familias de intención muy específica (impuesto, DMS, pulso, MAC)
    # antes que el porcentaje genérico: «impuesto del 18% de 100» no debe
    # caer en el cálculo de porcentaje a secas.
    v63_early = _try_v63_families(text)
    if v63_early:
        return v63_early

    percent = _try_percent(text)
    if percent:
        return percent

    future_time = _try_future_time(text, now)
    if future_time:
        return future_time

    city_time = _try_city_time(text)  # v47: «¿qué hora es en Tokio?» ya no ignora la ciudad
    if city_time:
        return city_time

    studio_math = (_try_statistics(text) or _try_primes_factor(text)
                   or _try_rule_of_three(text) or _try_compound_interest(text)
                   or _try_temperature(text) or _try_v63_families(text) or _try_encoding(text, raw)
                   or _try_date_offset(text, now) or _try_extract(text, raw) or _try_summary(text, raw)  # v67
                   or _try_hash_password(text, raw)  # v55 lote 2
                   or _try_reparte(text) or _try_geometry_more(text)
                   or _try_year_parts(text) or _try_discount_price(text)
                   or _try_polygon_sides(text) or _try_clock_countdown(text, now)  # v57 lote 3
                   or _try_gcd_lcm(text) or _try_percent_change(text)
                   or _try_abs_value(text) or _try_v67_families(text))  # v58 lote 4 + v67  # v54: familias exactas del estudio
    if studio_math:
        return studio_math

    # v61 lote matemático/conocimiento (antes que la aritmética genérica).
    v61_math = (_try_quadratic_q(text) or _try_system_q(text) or _try_variance(text)
                or _try_combinatorics(text) or _try_logarithm_q(text)
                or _try_progression_q(text) or _try_volumes(text) or _try_angles_q(text))
    if v61_math:
        return v61_math

    arithmetic = _try_arithmetic(text)
    if arithmetic:
        return arithmetic

    geometry = _try_geometry(text)  # v47
    if geometry:
        return geometry

    if re.fullmatch(r"que hora es.*|dime la hora.*|la hora actual.*", text):
        return f"Son las {now:%H:%M} ({now:%d/%m/%Y})."
    if re.search(r"\b(fecha de hoy|que dia es hoy|dia es hoy|fecha actual)\b", text):
        return (f"Hoy es { _WEEKDAYS[now.weekday()]} {now.day} de "
                f"{_MONTHS[now.month - 1]} de {now.year}.")

    date_math = _try_date_math(text, now)
    if date_math:
        return date_math

    units = _try_units(text)
    if units:
        return units

    days_between = _try_days_between(text, now.year)
    if days_between:
        return days_between

    currency = _try_currency_refusal(text)  # v51: jamás inventar tipos de cambio
    if currency:
        return currency

    age = _try_age(text, now)
    if age:
        return age

    weekday = _try_weekday(text, now)
    if weekday:
        return weekday

    countdown = _try_countdown(text, now)
    if countdown:
        return countdown

    transformed = _try_text_transform(raw, text)
    if transformed:
        return transformed

    if _GREETING_RE.match(text):
        return _greeting_reply(now.hour, now.timetuple().tm_yday)

    if re.fullmatch(r"(como estas|que tal|como te va)(\s+hoy)?[?! ]*", text):
        return ("Bien, gracias — en modo local y listo. Me siento "
                + _feeling_state(now) + ". " + _MODO_LOCAL + " ¿Qué necesitas?")

    self_awareness = _try_self_awareness(text, now)
    if self_awareness:
        return self_awareness

    smalltalk = _try_showrunner_smalltalk(text, now)
    if smalltalk:
        return smalltalk

    knowledge = _try_knowledge(text, model_name)
    if knowledge:
        return knowledge

    # v61 lote de conocimiento local (base verificable, sin red).
    v61_knowledge = (_try_capital(text) or _try_country_info(text) or _try_element_q(text)
                     or _try_planet(text) or _try_synonym_word(text) or _try_conjugate_q(text)
                     or _try_historical_year(text) or _try_syllables_word(text)
                     or _try_iso_week_q(text, now) or _try_age_at_date(text)
                     or _try_bmi_worded(text) or _try_topic_retrieval(text))
    if v61_knowledge:
        return v61_knowledge

    # v69: matemáticas de palabra con patrones inequívocos (álgebra lineal,
    # propina, IVA incluido, trabajo inverso, meta y meses con año).
    v69_math = (_try_algebra(text) or _try_tip(text) or _try_vat_included(text)
                or _try_work_inverse(text) or _try_missing_to(text)
                or _try_months_between_years(text)
                or _try_money(text) or _try_worded_math(text))  # v70
    if v69_math:
        return v69_math

    if re.search(r"\b(chiste|algo gracioso|hazme reir)\b", text):
        return _JOKES[sum(ord(c) for c in text) % len(_JOKES)]

    if re.search(r"\b(estas ahi|sigues ahi|funcionas|me escuchas|respondes)\b", text) \
            or "ollama" in text or "sin conexion" in text or "no respondes" in text:
        return ("Estoy aquí, en modo local: la interfaz y mis herramientas "
                "siguen activas, pero mi modelo de lenguaje no responde "
                "ahora. " + _connection_steps(model_name))

    if re.search(r"quien eres|tu nombre|c[oó]mo te llamas|eres (una )?(ia|humano|robot|persona)|que eres", text):
        return ("Soy JARVIS-H, tu agente IA local: una aplicación que "
                "conversa, usa herramientas locales y recuerda contexto "
                "en este equipo. No soy una persona ni tengo conciencia; "
                "mi calidad de conversación depende del modelo que "
                "configures (por defecto, Ollama en tu PC).")

    if re.search(r"que puedes hacer|que sabes hacer|ayuda|comandos|herramientas|que haces", text):
        return ("Puedo ayudarte en dos niveles:\n"
                "- Conversación completa con mi modelo de lenguaje: "
                "preguntas, textos, código, planes y análisis (requiere "
                "Ollama abierto con el modelo descargado).\n"
                "- Herramientas locales del panel, sin modelo: las 272 "
                "habilidades del catálogo (cálculos, fechas, texto, "
                "archivos del proyecto…) se ejecutan desde la interfaz.\n"
                "Ahora mismo, sin modelo, también puedo saludarte, decirte "
                "la hora/la fecha y resolver cálculos simples: prueba "
                "«¿cuánto es 6 × 7?» o «¿qué hora es?».")

    if re.search(r"\bgracias\b", text) and len(text) <= 60:
        return _pick(_GRACIAS_POOL, now)
    if re.fullmatch(r"(genial|perfecto|excelente)[.! ]*", text):
        return _pick(_GRACIAS_POOL, now)

    if re.fullmatch(r"(hasta manana|buenas noches)( jarvis)?[.! ]*", text):
        return "Buenas noches… que descanses. Mañana, si quieres, seguimos con el espectáculo."

    if re.fullmatch(r"(adios|chao|hasta luego|nos vemos|bye)([.! ]*jarvis)?[.! ]*", text):
        return "¡Hasta luego! Cuando quieras seguimos — con Ollama abierto, además, conversando de todo."

    if re.fullmatch(r"(prueba|test|estas|hola\?)[?! ]*", text):
        return ("Aquí estoy: te leo bien. " + _MODO_LOCAL +
                " Escríbeme qué necesitas.")

    # v61: multi-intención — reparte la pregunta por separadores explícitos
    # («;», «y también», «y además») y responde cada parte con su familia.
    if ";" in text or " y tambien " in text or " y ademas " in text:
        parts = [p.strip() for p in re.split(r";\s*|\s+y tambien\s+|\s+y ademas\s+", text) if p.strip()]
        answers = []
        for part in parts:
            if part == text:
                continue
            reply = offline_response(part, model_name=model_name)
            if reply:
                answers.append(reply)
        if answers:
            return "\n\n".join(answers)
    return None


def _connection_steps(model_name: str) -> str:
    model = str(model_name or "llama3:8b").strip() or "llama3:8b"
    return (
        "Para encender la conversación completa:\n"
        "1. Abre Ollama en tu PC (o ejecútalo con `ollama serve`).\n"
        f"2. Si falta el modelo, sincronízalo: `ollama pull {model}`.\n"
        "3. Comprueba el enlace con `python main.py --doctor --llm`.\n"
        "Si usas otro proveedor, revisa `JARVIS_LLM_BASE_URL` en tu `.env`. "
        "Mientras tanto sigo en escena en modo local, para lo básico y las herramientas del panel."
    )


def unavailable_message(model_name: str = "llama3:8b", base_url: str = "") -> str:
    """Guía de reconexión sin jerga técnica.

    Conserva el prefijo histórico «No pude conectar con el motor
    lingüístico» porque la planificación, la revisión y el backend lo
    usan para detectar respuestas de proveedor caído; lo que cambia es
    el resto: pasos accionables en vez del nombre de la excepción.
    """
    return ("No pude conectar con el motor lingüístico —mi modelo no responde "
            "ahora mismo—, pero el espectáculo no se detiene: sigo operativo en "
            "modo local para saludos, la hora, los cálculos y las herramientas "
            "del panel. La conversación completa volverá en cuanto el modelo "
            "despierte. " + _connection_steps(model_name))
