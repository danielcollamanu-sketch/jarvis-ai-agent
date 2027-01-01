from __future__ import annotations

import ast
import json
import math
import operator
import re
import unicodedata
from datetime import datetime
from typing import Any


class ResponseVerifier:
    """Small deterministic final-output audit; reports gaps instead of inventing fixes."""

    @staticmethod
    def _is_valid_json(text: str) -> bool:
        candidate = text.strip()
        fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", candidate, flags=re.I | re.S)
        if fenced:
            candidate = fenced.group(1).strip()
        def reject_duplicate_keys(pairs):
            output = {}
            for key, value in pairs:
                if key in output:
                    raise ValueError("duplicate_json_key")
                output[key] = value
            return output
        try:
            json.loads(candidate, object_pairs_hook=reject_duplicate_keys,
                       parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
            return True
        except (ValueError, TypeError, json.JSONDecodeError, RecursionError):
            return False

    _BINOPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
               ast.Div: operator.truediv, ast.Mod: operator.mod}

    @classmethod
    def _safe_arith(cls, expr: str) -> float | None:
        """Evalúa aritmética simple con AST acotado (sin eval). None si no aplica."""
        cleaned = (expr.replace("×", "*").replace("÷", "/").replace("−", "-")
                   .replace("^", "**").replace(",", ".").strip())
        if not cleaned or len(cleaned) > 60 or not any(op in cleaned for op in ("+", "-", "*", "/", "%")):
            return None
        try:
            tree = ast.parse(cleaned, mode="eval")
        except (SyntaxError, ValueError, RecursionError):
            return None

        def walk(node: ast.AST) -> float:
            if isinstance(node, ast.Expression):
                return walk(node.body)
            if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) \
                    and not isinstance(node.value, bool):
                return float(node.value)
            if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
                value = walk(node.operand)
                return -value if isinstance(node.op, ast.USub) else value
            if isinstance(node, ast.BinOp):
                if isinstance(node.op, ast.Pow):
                    base, exp = walk(node.left), walk(node.right)
                    if abs(exp) > 6 or abs(base) > 1e6:
                        raise ValueError("pow_out_of_bounds")
                    return base ** exp
                func = cls._BINOPS.get(type(node.op))
                if func is None:
                    raise ValueError("op_not_allowed")
                return func(walk(node.left), walk(node.right))
            raise ValueError("node_not_allowed")

        try:
            result = walk(tree)
        except (ValueError, ZeroDivisionError, OverflowError, RecursionError):
            return None
        return result if abs(result) < 1e15 else None

    @classmethod
    def _arith_claims_mismatch(cls, answer: str) -> bool:
        """Recomputa afirmaciones «expr = número» del texto; True si alguna no cuadra."""
        # v70: el lado derecho también puede ser una fracción («= 5/6»); antes
        # solo se capturaba el numerador y «1/2 + 1/3 = 5/6» se marcaba falso.
        pattern = re.compile(r"([0-9][0-9\s+\-*/×÷().,%^]{1,60}?)\s*=\s*(-?\d+(?:[.,]\d+)?(?:\s*/\s*\d+(?:[.,]\d+)?)?)")  # v53: coma decimal dentro de la expresión
        pos = 0
        while pos < len(answer):
            found = pattern.search(answer, pos)
            if not found:
                break
            expr, claimed = found.group(1), found.group(2)
            expected = cls._safe_arith(re.sub(r"(?<=\d),(?=\d)", ".", expr))  # v53: «2,5 + 2,5 = 6» ya se audita
            if expected is None:
                # v51: la primera coincidencia puede tragarse una afirmación real
                # posterior («es 7 (3 + 4 = 8)»): reescanear desde la posición +1.
                pos = found.start() + 1
                continue
            try:
                if "/" in claimed:  # v70: «5/6» completo, no solo el numerador
                    _num, _den = claimed.split("/", 1)
                    _den_f = float(_den.replace(",", ".").strip())
                    if _den_f == 0:
                        pos = found.end()
                        continue
                    claimed_value = float(_num.replace(",", ".").strip()) / _den_f
                else:
                    claimed_value = float(claimed.replace(",", "."))
            except ValueError:
                pos = found.end()
                continue
            if abs(expected - claimed_value) > max(1e-9, abs(expected) * 1e-6):
                return True
            pos = found.end()
        # v53: resto afirmado con palabra («17 mod 5 = 3») no lo caza la regex de símbolos.
        for _a, _b, _claimed in re.findall(
                r"(-?\d+)\s*(?:mod|módulo|modulo)\s*(-?\d+)\s*=\s*(-?\d+(?:[.,]\d+)?)", answer, flags=re.I):
            try:
                _av, _bv, _cv = int(_a), int(_b), float(_claimed.replace(",", "."))
            except ValueError:
                continue
            if _bv and _av % _bv != _cv:
                return True
        return False

    @staticmethod
    def _python_fences_invalid(answer: str) -> bool:
        """Parsea (sin ejecutar) los bloques ```python; True si alguno no compila."""
        for block in re.findall(r"```python\s*(.*?)```", answer, flags=re.I | re.S):  # v48: inline también
            try:
                ast.parse(block)
            except (SyntaxError, ValueError, RecursionError, MemoryError):
                return True
        return False

    @classmethod
    def _json_fences_invalid(cls, answer: str) -> bool:
        """Valida (sin ejecutar) los bloques ```json con las mismas reglas estrictas."""
        for block in re.findall(r"```json\s*(.*?)```", answer, flags=re.I | re.S):  # v48: inline también
            if not cls._is_valid_json(block):
                return True
        return False

    @classmethod
    def _word_math_claims_mismatch(cls, answer: str) -> bool:
        """v57: afirmaciones con palabras (raiz cuadrada, potencias, doble/
        mitad/triple, fraccion de cantidad) recomputadas sin fiarse del texto."""
        plain = cls._strip_accents(str(answer or "").lower())

        def num(s: str) -> float:
            return float(s.replace(",", "."))

        m = re.search(r"raiz cuadrada de (\d+(?:[.,]\d+)?) es (\d+(?:[.,]\d+)?)", plain)
        if m:
            import math as _math
            if abs(num(m.group(2)) - _math.sqrt(num(m.group(1)))) > 0.06:
                return True
        pow_cases: list[tuple[int, int, float]] = []
        m = re.search(r"(\d{1,7})\s*\^\s*(\d{1,3})\s*=\s*(\d+(?:[.,]\d+)?)", plain)
        if m:
            pow_cases.append((int(m.group(1)), int(m.group(2)), num(m.group(3))))
        m = re.search(r"(\d{1,7}) elevado a (\d{1,3}) es (\d+(?:[.,]\d+)?)", plain)
        if m:
            pow_cases.append((int(m.group(1)), int(m.group(2)), num(m.group(3))))
        m = re.search(r"(\d{1,7}) al cuadrado es (\d+(?:[.,]\d+)?)", plain)
        if m:
            pow_cases.append((int(m.group(1)), 2, num(m.group(2))))
        m = re.search(r"(\d{1,7}) al cubo es (\d+(?:[.,]\d+)?)", plain)
        if m:
            pow_cases.append((int(m.group(1)), 3, num(m.group(2))))
        for base, exp, claimed in pow_cases:
            if exp <= 30 and float(base ** exp) != claimed:
                return True
        m = re.search(r"(\d+)\s*/\s*(\d+) de (\d+(?:[.,]\d+)?) es (\d+(?:[.,]\d+)?)", plain)
        if m and int(m.group(2)) != 0:
            expected = num(m.group(1)) / int(m.group(2)) * num(m.group(3))
            if abs(num(m.group(4)) - expected) > 0.06:
                return True
        m = re.search(r"\b(doble|triple|mitad) de (\d+(?:[.,]\d+)?) es (\d+(?:[.,]\d+)?)", plain)
        if m:
            factor = {"doble": 2.0, "triple": 3.0, "mitad": 0.5}[m.group(1)]
            if abs(num(m.group(3)) - factor * num(m.group(2))) > 0.011:
                return True
        # v58: raíz cúbica, símbolo √, superíndices ²/³ y «mod/modulo» con palabras.
        m = re.search(r"raiz cubica de (\d+(?:[.,]\d+)?) es (\d+(?:[.,]\d+)?)", plain)
        if m:
            import math as _m58
            if abs(num(m.group(2)) - num(m.group(1)) ** (1.0 / 3.0)) > 0.06:
                return True
        m = re.search(r"√\s*(\d+(?:[.,]\d+)?)\s*(?:=|es)\s*(\d+(?:[.,]\d+)?)", plain)
        if m:
            import math as _m58
            if abs(num(m.group(2)) - _m58.sqrt(num(m.group(1)))) > 0.06:
                return True
        # (sobre el texto crudo: NFKD convierte «²»/«³» en «2»/«3» y el patrón no vería nada)
        m = re.search(r"(-?\d+(?:[.,]\d+)?)\s*([²³])\s*(?:=|es)\s*(-?\d+(?:[.,]\d+)?)", str(answer or "").lower())
        if m:
            expected = num(m.group(1)) ** (2 if m.group(2) == "²" else 3)
            if abs(num(m.group(3)) - expected) > 0.011:
                return True
        m = re.search(r"(-?\d+)\s+(?:mod|modulo)\s+(-?\d+)\s*(?:=|es)\s*(-?\d+)", plain)
        if m and int(m.group(2)) != 0:
            if int(m.group(1)) % int(m.group(2)) != int(m.group(3)):
                return True
        return False

    @classmethod
    def _spoken_number_claims_mismatch(cls, answer: str) -> bool:
        """v58: «dos mas dos es cinco» (números hablados, 0–100) recomputado."""
        plain = cls._strip_accents(str(answer or "").lower())
        units = {"cero": 0, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5,
                 "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11,
                 "doce": 12, "trece": 13, "catorce": 14, "quince": 15, "dieciseis": 16,
                 "diecisiete": 17, "dieciocho": 18, "diecinueve": 19, "veinte": 20,
                 "veintiuno": 21, "veintidos": 22, "veintitres": 23, "veinticuatro": 24,
                 "veinticinco": 25, "veintiseis": 26, "veintisiete": 27, "veintiocho": 28,
                 "veintinueve": 29, "treinta": 30, "cuarenta": 40, "cincuenta": 50,
                 "sesenta": 60, "setenta": 70, "ochenta": 80, "noventa": 90, "cien": 100}

        def word_num(fragment: str):
            fragment = fragment.strip()
            if fragment in units:
                return float(units[fragment])
            cm = re.fullmatch(r"(treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|noventa) y (uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve)", fragment)
            if cm:
                return float(units[cm.group(1)] + units[cm.group(2)])
            return None

        alt = "|".join(sorted(units, key=len, reverse=True))
        compound = rf"(?:(?:treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|noventa) y (?:uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve)|{alt})"
        m = re.search(rf"\b({compound}) (mas|menos|por|entre|dividido entre) ({compound}) es ({compound})\b", plain)
        if not m:
            return False
        va = word_num(m.group(1))
        vb = word_num(m.group(3))
        vc = word_num(m.group(4))
        if va is None or vb is None or vc is None:
            return False
        op = m.group(2)
        if op == "mas":
            expected = va + vb
        elif op == "menos":
            expected = va - vb
        elif op == "por":
            expected = va * vb
        elif vb == 0:
            return False
        else:
            expected = va / vb
        return abs(vc - expected) > 0.011

    @staticmethod
    def _percentage_claims_mismatch(answer: str) -> bool:
        """Recomputa «X % de Y es Z»; True si alguna afirmación no cuadra (v46)."""
        pattern = re.compile(
            r"(-?\d+(?:[.,]\d+)?)\s*(?:%|por ciento)\s*(?:de|del)\s*(-?\d+(?:[.,]\d+)?)"
            r"\s*(?:es|son|=)\s*(-?\d+(?:[.,]\d+)?)")
        for pct, base, claimed in pattern.findall(answer):
            try:
                expected = float(pct.replace(",", ".")) / 100.0 * float(base.replace(",", "."))
                claimed_value = float(claimed.replace(",", "."))
            except ValueError:
                continue
            if abs(expected - claimed_value) > max(1e-9, abs(expected) * 0.005):
                return True
        # v53: forma inversa («50 es el 25% de 200»); antes solo se auditaba «X% de Y es Z».
        reverse = re.compile(
            r"(-?\d+(?:[.,]\d+)?)\s+(?:es|son)\s+el\s+(-?\d+(?:[.,]\d+)?)\s*(?:%|por ciento)\s*(?:de|del)\s*(-?\d+(?:[.,]\d+)?)")
        for claimed, pct, base in reverse.findall(answer):
            try:
                expected = float(pct.replace(",", ".")) / 100.0 * float(base.replace(",", "."))
                claimed_value = float(claimed.replace(",", "."))
            except ValueError:
                continue
            if abs(expected - claimed_value) > max(1e-9, abs(expected) * 0.005):
                return True
        # v58: «el 15% mas que 200 es …» / «el 10% menos que 50 es …» (también «por ciento»).
        change = re.compile(
            r"(-?\d+(?:[.,]\d+)?)\s*(?:%|por ciento)\s+(mas|más|menos)\s+que\s+(-?\d+(?:[.,]\d+)?)"
            r"\s*(?:es|son|=)\s*(-?\d+(?:[.,]\d+)?)")
        for pct, sign_word, base, claimed in change.findall(answer):
            try:
                pct_v = float(pct.replace(",", "."))
                base_v = float(base.replace(",", "."))
                claimed_v = float(claimed.replace(",", "."))
            except ValueError:
                continue
            expected = base_v * (1 - pct_v / 100) if sign_word == "menos" else base_v * (1 + pct_v / 100)
            if abs(expected - claimed_v) > max(1e-9, abs(expected) * 0.005):
                return True
        return False

    _WEEKDAY_NAMES = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
    _MONTH_NAMES = ("enero", "febrero", "marzo", "abril", "mayo", "junio",
                    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")

    # ------------------------------------------------ v61: conocimiento local
    @classmethod
    def _knowledge_claims_mismatch(cls, answer: str) -> bool:
        """«La capital de Francia es Londres» / «el símbolo del oro es Ag».

        Se ancla en el dataset (cada país/elemento conocido): si la frase
        afirma una capital distinta de la registrada, es un mismatch. Una
        afirmación correcta seguida de más texto («…es Madrid y …») no
        cuenta como error (regla de prefijo sobre la capital esperada).
        """
        try:
            from core.knowledge import datasets
        except Exception:
            return False
        plain = cls._strip_accents(answer).lower()
        for country in datasets.countries():
            norm_name = datasets.normalize_key(country["name"])
            norm_cap = datasets.normalize_key(country["capital"])
            cap_flex = re.escape(norm_cap).replace(r"\.", r"\.?")
            correct = re.compile(
                r"capital de " + re.escape(norm_name)
                + r"\b[^.!?\n]*?\b(?:es|queda)\s+" + cap_flex + r"\b")
            if correct.search(plain):
                continue
            pattern = re.compile(
                r"capital de " + re.escape(norm_name)
                + r"\b[^.!?\n]*?\b(?:es|queda)\s+([a-z][a-z. ]*?)(?:[.!?,]|$)")
            match = pattern.search(plain)
            if match:
                claimed = datasets.normalize_key(match.group(1)).replace(".", "")
                expected = norm_cap.replace(".", "")
                if claimed != expected and not claimed.startswith(expected + " "):
                    return True
        for match in re.finditer(r"simbolo (?:quimico )?del ([a-z]+) es ([a-z]{1,2})\b", plain):
            el = datasets.element_by_name(match.group(1))
            if el and el["symbol"].lower() != match.group(2).lower():
                return True
        for match in re.finditer(r"numero atomico (?:del|de la) ([a-z]+) es (\d+)", plain):
            el = datasets.element_by_name(match.group(1))
            if el and el["n"] != int(match.group(2)):
                return True
        return False

    _V61_UNIT_FACTORS = {
        "m/s": ("m/s", 1.0), "km/h": ("m/s", 1000 / 3600), "mph": ("m/s", 0.44704),
        "nudos": ("m/s", 0.514444),
        "pa": ("pa", 1.0), "kpa": ("pa", 1000.0), "bar": ("pa", 100000.0),
        "atm": ("pa", 101325.0), "psi": ("pa", 6894.757293168),
        "j": ("j", 1.0), "kj": ("j", 1000.0), "cal": ("j", 4.184),
        "kcal": ("j", 4184.0), "kwh": ("j", 3600000.0),
        "bit": ("b", 0.125), "bits": ("b", 0.125), "b": ("b", 1.0),
        "kb": ("b", 1000.0), "mb": ("b", 1000000.0), "gb": ("b", 1000000000.0),
    }

    @classmethod
    def _new_unit_claims_mismatch(cls, answer: str) -> bool:
        """«100 km/h son 50 m/s» (falso) en las unidades nuevas de v61."""
        plain = cls._strip_accents(answer).lower()
        # v68: se suman longitud/masa/tiempo/volumen desde la tabla única del
        # cerebro offline («5 km son 500 metros» falso ya se caza aquí).
        factors = dict(cls._V61_UNIT_FACTORS)
        try:
            from core.brain.offline_fallback import _UNIT_FACTORS as _offline_factors
            for _unit, _factor in _offline_factors.items():
                factors.setdefault(_unit, _factor)
        except Exception:
            pass
        units = "|".join(re.escape(u) for u in sorted(factors, key=len, reverse=True))
        pattern = re.compile(r"(-?\d+(?:[.,]\d+)?)\s*(" + units + r")\s*(?:son|es|equivalen a|=)\s*(-?\d+(?:[.,]\d+)?)\s*(" + units + r")\b")
        for match in pattern.finditer(plain):
            src = factors.get(match.group(2))
            dst = factors.get(match.group(4))
            if not src or not dst or src[0] != dst[0]:
                continue
            value = float(match.group(1).replace(",", "."))
            claimed = float(match.group(3).replace(",", "."))
            expected = value * src[1] / dst[1]
            tolerance = max(0.02 * abs(expected), 0.02 * abs(claimed), 0.01)
            if abs(expected - claimed) > tolerance:
                return True
        return False

    @staticmethod
    def _strip_accents(text: str) -> str:
        return "".join(ch for ch in unicodedata.normalize("NFKD", text)
                       if not unicodedata.combining(ch))

    @classmethod
    def _temporal_claims_mismatch(cls, answer: str) -> list[str]:
        """v47: «hoy es martes», «hoy es 1 de enero de 1999» y «son las 03:00»
        recomputados contra el reloj real. Devuelve los tipos que no cuadran."""
        found: list[str] = []
        plain = cls._strip_accents(answer.lower())
        today = datetime.now()
        weekday_alt = "|".join(cls._strip_accents(d) for d in cls._WEEKDAY_NAMES)
        for claimed in re.findall(rf"\bhoy es (?:dia )?({weekday_alt})\b", plain):
            if claimed != cls._strip_accents(cls._WEEKDAY_NAMES[today.weekday()]):
                found.append("weekday_claim_mismatch")
                break
        month_alt = "|".join(cls._MONTH_NAMES)
        m = re.search(rf"\bhoy es (?:(?:{weekday_alt}) )?(?:dia )?(\d{{1,2}}) de ({month_alt})(?: de (\d{{4}}))?\b", plain)
        if m:
            day = int(m.group(1))
            month = cls._MONTH_NAMES.index(m.group(2)) + 1
            year = int(m.group(3)) if m.group(3) else today.year
            if (day, month, year) != (today.day, today.month, today.year):
                found.append("date_claim_mismatch")
        # v55: mes numerico y fechas imposibles («32 de 12», «30 de febrero»).
        m_num = re.search(rf"\bhoy es (?:(?:{weekday_alt}) )?(?:dia )?(\d{{1,2}}) de (\d{{1,2}})(?: de (\d{{4}}))?\b", plain)
        if m_num:
            from datetime import date as _date_cls
            _day, _month = int(m_num.group(1)), int(m_num.group(2))
            _year = int(m_num.group(3)) if m_num.group(3) else today.year
            try:
                _date_cls(_year, _month, _day)
                _valid = True
            except ValueError:
                _valid = False
            if not _valid or (_day, _month, _year) != (today.day, today.month, today.year):
                found.append("date_claim_mismatch")
        m = re.search(r"\bson las (\d{1,2}):(\d{2})\b", plain)
        if m:
            claimed_minutes = int(m.group(1)) * 60 + int(m.group(2))
            delta = abs(claimed_minutes - (today.hour * 60 + today.minute))
            if min(delta, 1440 - delta) > 2:  # 2 min de tolerancia por latencia real
                found.append("time_claim_mismatch")
        return found

    # ---------------------------------------------------------- v68: claims
    @classmethod
    def _factorial_claims_mismatch(cls, answer: str) -> bool:
        """«5! = 100» / «el factorial de 5 es 120» recomputados exactos."""
        plain = cls._strip_accents(answer).lower()
        claims = re.findall(r"(\d{1,3})\s*!\s*(?:es|=|son)\s*(-?\d+)", plain)
        claims += re.findall(r"factorial de (\d{1,3})\s*(?:es|=)\s*(-?\d+)", plain)
        for n_str, claimed_str in claims:
            n = int(n_str)
            if n > 100:
                continue
            if math.factorial(n) != int(claimed_str):
                return True
        return False

    @classmethod
    def _temperature_claims_mismatch(cls, answer: str) -> bool:
        """«100 °C equivalen a 200 °F» (falso) — conversiones afines exactas."""
        plain = cls._strip_accents(answer).lower()
        unit_alt = r"(celsius|centigrados|fahrenheit|kelvin|°c|°f)"
        num = r"(-?\d+(?:[.,]\d+)?)"
        pattern = re.compile(num + r"\s*(?:grados?\s*)?" + unit_alt
                             + r"\s*(?:son|es|equivalen a|equivale a|=)\s*"
                             + num + r"\s*(?:grados?\s*)?" + unit_alt + r"\b")

        def _norm(unit: str) -> str:
            return {"°c": "celsius", "°f": "fahrenheit"}.get(unit, unit)

        def _to_celsius(v: float, u: str) -> float:
            u = _norm(u)
            if u == "fahrenheit":
                return (v - 32) * 5 / 9
            if u == "kelvin":
                return v - 273.15
            return v

        def _from_celsius(c: float, u: str) -> float:
            u = _norm(u)
            if u == "fahrenheit":
                return c * 9 / 5 + 32
            if u == "kelvin":
                return c + 273.15
            return c

        for m in pattern.finditer(plain):
            value = float(m.group(1).replace(",", "."))
            claimed = float(m.group(3).replace(",", "."))
            expected = _from_celsius(_to_celsius(value, m.group(2)), m.group(4))
            if abs(expected - claimed) > max(0.6, 0.01 * abs(expected)):
                return True
        return False

    _ROMAN_CANONICAL = re.compile(r"^m{0,3}(cm|cd|d?c{0,3})(xc|xl|l?x{0,3})(ix|iv|v?i{0,3})$")

    @classmethod
    def _roman_value(cls, text: str) -> int:
        values = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100, "d": 500, "m": 1000}
        total = 0
        prev = 0
        for ch in reversed(text):
            v = values[ch]
            if v < prev:
                total -= v
            else:
                total += v
                prev = v
        return total

    @classmethod
    def _roman_claims_mismatch(cls, answer: str) -> bool:
        """«XIV son 15» / «14 en números romanos es XV» (falsos)."""
        plain = cls._strip_accents(answer).lower()

        def _check(roman: str, claimed: int) -> bool:
            if not cls._ROMAN_CANONICAL.match(roman):
                return False  # no canónico: no se afirma nada
            return cls._roman_value(roman) != claimed

        for roman, claimed in re.findall(r"\b([ivxlcdm]{2,})\s+(?:es|equivale a|=)\s*(\d{1,4})\b", plain):
            if _check(roman, int(claimed)):
                return True
        for roman, claimed in re.findall(r"\b([ivxlcdm]{2,})\s+en numeros romanos\s+(?:es|=)\s*(\d{1,4})\b", plain):
            if _check(roman, int(claimed)):
                return True
        for claimed, roman in re.findall(r"(\d{1,4})\s+en numeros romanos\s+(?:es|=)\s*([ivxlcdm]{2,})\b", plain):
            if _check(roman, int(claimed)):
                return True
        return False

    @staticmethod
    def _is_prime_number(n: int) -> bool:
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

    @classmethod
    def _prime_claims_mismatch(cls, answer: str) -> bool:
        """«18 es un número primo» (falso) / «17 no es primo» (falso)."""
        plain = cls._strip_accents(answer).lower()
        claims: list[tuple[int, bool]] = []
        for num in re.findall(r"(\d{1,10})\s+es\s+(?:un\s+)?(?:numero\s+)?primo\b", plain):
            claims.append((int(num), True))
        for num in re.findall(r"(\d{1,10})\s+no es\s+(?:un\s+)?(?:numero\s+)?primo\b", plain):
            claims.append((int(num), False))
        for num in re.findall(r"\bes primo\s+(?:el\s+)?(\d{1,10})\b", plain):
            claims.append((int(num), True))
        return any(cls._is_prime_number(n) != claimed for n, claimed in claims)

    @classmethod
    def _gcd_lcm_claims_mismatch(cls, answer: str) -> bool:
        """«El mcd de 12 y 18 es 9» (falso: es 6) y el mcm análogo."""
        plain = cls._strip_accents(answer).lower()
        for a_str, b_str, claimed_str in re.findall(
                r"(?:maximo comun divisor|mcd)(?:\s+de)?\s+(\d{1,10})\s*(?:y|,|e)\s*(\d{1,10})\s*(?:es|=)\s*(\d{1,12})", plain):
            if math.gcd(int(a_str), int(b_str)) != int(claimed_str):
                return True
        for a_str, b_str, claimed_str in re.findall(
                r"(?:minimo comun multiplo|mcm)(?:\s+de)?\s+(\d{1,10})\s*(?:y|,|e)\s*(\d{1,10})\s*(?:es|=)\s*(\d{1,12})", plain):
            if math.lcm(int(a_str), int(b_str)) != int(claimed_str):
                return True
        return False

    @classmethod
    def _date_interval_claims_mismatch(cls, answer: str) -> bool:
        """«Entre el 1 y el 10 de enero hay 5 días» (falso: hay 9).

        Se exige que el claim falle en año normal y bisiesto a la vez
        (los intervalos que cruzan el 29 de febrero nunca se condenan).
        """
        plain = cls._strip_accents(answer).lower()
        from datetime import date as _date
        month_alt = "|".join(cls._MONTH_NAMES)
        patterns = (
            rf"\bentre el (\d{{1,2}}) y el (\d{{1,2}}) de ({month_alt}) hay (\d+) dias",
            rf"\bdel (\d{{1,2}}) al (\d{{1,2}}) de ({month_alt}) hay (\d+) dias",
        )
        for pattern in patterns:
            for d1_str, d2_str, month_name, claimed_str in re.findall(pattern, plain):
                month = cls._MONTH_NAMES.index(month_name) + 1
                diffs: set[int] = set()
                valid = True
                for year in (2023, 2024):
                    try:
                        diffs.add(abs((_date(year, month, int(d2_str))
                                       - _date(year, month, int(d1_str))).days))
                    except ValueError:
                        valid = False
                if valid and int(claimed_str) not in diffs:
                    return True
        return False

    @classmethod
    def _geometry_claims_mismatch(cls, answer: str) -> bool:
        """Perímetros/áreas con parámetros etiquetados, recomputados.

        Solo formas canónicas con datos completos; π con tolerancia del 2%.
        """
        plain = cls._strip_accents(answer).lower()
        num = r"(\d+(?:[.,]\d+)?)"

        def _f(s: str) -> float:
            return float(s.replace(",", "."))

        def _close(expected: float, claimed: float) -> bool:
            return abs(expected - claimed) <= max(0.01, 0.005 * abs(expected))

        for kind, side_str, claimed_str in re.findall(
                r"(perimetro|area)\s+de\s+un\s+cuadrado\s+de\s+lado\s+" + num
                + r"\s*(?:es|=)\s*" + num, plain):
            side = _f(side_str)
            expected = 4 * side if kind == "perimetro" else side * side
            if not _close(expected, _f(claimed_str)):
                return True
        for side_str, claimed_str in re.findall(
                r"perimetro\s+de\s+un\s+triangulo\s+equilatero\s+de\s+lado\s+" + num
                + r"\s*(?:es|=)\s*" + num, plain):
            if not _close(3 * _f(side_str), _f(claimed_str)):
                return True
        for kind, which, given_str, claimed_str in re.findall(
                r"(area|perimetro|longitud)(?:\s+de\s+la\s+circunferencia)?\s+de\s+un\s+circulo\s+"
                r"(?:de\s+|con\s+)?(radio|diametro)\s+" + num + r"\s*(?:es|=)\s*" + num, plain):
            given = _f(given_str)
            radius = given / 2 if which == "diametro" else given
            expected = math.pi * radius * radius if kind == "area" else 2 * math.pi * radius
            if abs(expected - _f(claimed_str)) > max(0.02 * abs(expected), 0.02):
                return True
        for m in re.finditer(r"(perimetro|area)\s+de\s+un\s+(rectangulo|triangulo)\b([^.]{0,90}?)(?:\s+es\s+|\s*=\s*)" + num, plain):
            kind, shape, middle, claimed_str = m.group(1), m.group(2), m.group(3), m.group(4)
            base_m = re.search(r"base\s*(?:de\s*)?" + num, middle)
            alt_m = re.search(r"altura\s*(?:de\s*)?" + num, middle)
            if not base_m or not alt_m:
                continue
            base, height = _f(base_m.group(1)), _f(alt_m.group(1))
            if shape == "rectangulo":
                expected = 2 * (base + height) if kind == "perimetro" else base * height
            elif kind == "area":
                expected = base * height / 2
            else:
                continue
            if not _close(expected, _f(claimed_str)):
                return True
        return False

    @classmethod
    def _stats_claims_mismatch(cls, answer: str) -> bool:
        """v70: «la media/promedio/mediana de <nums> es <num>» recomputados."""

        def _numbers(text_value: str) -> list[float]:
            return [float(v.replace(",", ".")) for v in re.findall(r"-?\d+(?:[.,]\d+)?", text_value)]

        def _close(claimed: float, expected: float) -> bool:
            return abs(claimed - expected) <= max(0.02, 0.01 * abs(expected))

        for kind, listing, claimed in re.findall(
                r"\b(media|promedio|mediana)\s+de\s+([-\d][\d\s,.;y\-]*?)\s+es\s+(-?\d+(?:[.,]\d+)?)",
                answer, flags=re.I):
            values = _numbers(listing)
            if len(values) < 2:
                continue
            try:
                claimed_f = float(claimed.replace(",", "."))
            except ValueError:
                continue
            if kind.lower() == "mediana":
                ordered = sorted(values)
                mid = len(ordered) // 2
                expected = ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2
            else:
                expected = sum(values) / len(values)
            if not _close(claimed_f, expected):
                return True
        return False

    @classmethod
    def _log_claims_mismatch(cls, answer: str) -> bool:
        """v70: «logaritmo en base B de N es R» / «logB(N) = R» recomputados."""
        patterns = (
            r"\blogaritmo\s+en\s+base\s+(\d+(?:[.,]\d+)?)\s+de\s+(\d+(?:[.,]\d+)?)\s+(?:es|=)\s+(-?\d+(?:[.,]\d+)?)",
            r"\blog_\{?(\d+(?:[.,]\d+)?)\}?\s*\(\s*(\d+(?:[.,]\d+)?)\s*\)\s*=\s*(-?\d+(?:[.,]\d+)?)",
            r"\blog\s*(\d+(?:[.,]\d+)?)\s*\(\s*(\d+(?:[.,]\d+)?)\s*\)\s*=\s*(-?\d+(?:[.,]\d+)?)",
        )
        for pattern in patterns:
            for base_s, num_s, claimed_s in re.findall(pattern, answer, flags=re.I):
                try:
                    base = float(base_s.replace(",", "."))
                    number = float(num_s.replace(",", "."))
                    claimed = float(claimed_s.replace(",", "."))
                except ValueError:
                    continue
                if base <= 1 or number <= 0:
                    continue
                expected = math.log(number, base)
                if abs(claimed - expected) > max(0.02, 0.01 * abs(expected)):
                    return True
        return False

    @classmethod
    def _power_claims_mismatch(cls, answer: str) -> bool:
        """v70: «el cuadrado/cubo de N es M» y «raíz cúbica de N es M»."""

        def _close(claimed: float, expected: float) -> bool:
            return abs(claimed - expected) <= max(0.02, 0.001 * abs(expected))

        checks = (
            (r"\bcuadrado\s+de\s+(-?\d+(?:[.,]\d+)?)\s+es\s+(-?\d+(?:[.,]\d+)?)", lambda n: n * n),
            (r"\bcubo\s+de\s+(-?\d+(?:[.,]\d+)?)\s+es\s+(-?\d+(?:[.,]\d+)?)", lambda n: n ** 3),
            (r"\bra[ií]z\s+c[uú]bica\s+de\s+(-?\d+(?:[.,]\d+)?)\s+es\s+(-?\d+(?:[.,]\d+)?)",
             lambda n: math.copysign(abs(n) ** (1.0 / 3.0), n) if n != 0 else 0.0),
        )
        for pattern, func in checks:
            for num_s, claimed_s in re.findall(pattern, answer, flags=re.I):
                try:
                    number = float(num_s.replace(",", "."))
                    claimed = float(claimed_s.replace(",", "."))
                except ValueError:
                    continue
                if not _close(claimed, func(number)):
                    return True
        return False

    def audit(self, request: str, answer: str, tool_trace: list[dict[str, Any]] | None = None,
              profile: dict[str, Any] | None = None) -> dict[str, Any]:
        answer = str(answer or "").strip()
        profile = profile if isinstance(profile, dict) else {}
        trace = tool_trace if isinstance(tool_trace, list) else []
        issues: list[str] = []
        checks: list[str] = []
        if answer:
            checks.append("non_empty")
        else:
            issues.append("empty_answer")

        safe_trace = [item for item in trace if isinstance(item, dict)]
        failed_tools = [item for item in safe_trace if item.get("ok") is False or item.get("status") in {"failed", "partial_or_failed"}]
        partial_tools = [item for item in safe_trace if item.get("partial") is True or item.get("status") in {"partial", "partial_or_failed"}]
        if failed_tools or partial_tools:
            checks.append("tool_failure_disclosure")
            disclosed = bool(re.search(
                r"\b(no pude|no se pudo|no fue posible|fall[oó]|error|no est[aá] disponible|"
                r"fall[oó] la herramienta|herramienta.*fall[oó]|parcial|bloquead[oa]|pendiente|"
                r"could not|couldn't|failed|unavailable|partial|blocked)\b", answer, re.I,
            ))
            if not disclosed:
                issues.append("tool_failure_not_disclosed")

        raw_requirements = profile.get("format_requirements") or []
        requirements = set(raw_requirements) if isinstance(raw_requirements, (list, tuple, set)) else set()
        if "json" in requirements:
            checks.append("json_format")
            if not self._is_valid_json(answer):
                issues.append("requested_json_missing_or_invalid")
        if "code" in requirements:
            checks.append("code_format")
            code_present = "```" in answer or bool(re.search(
                r"(?m)^\s*(?:def |class |async def |function |const |let |SELECT |INSERT |<html|<div)", answer
            ))
            if not code_present:
                issues.append("requested_code_missing")
        if "numbered_steps" in requirements:
            checks.append("step_sequence")
            if not re.search(r"(?m)^\s*(?:\d{1,2}[.)]|[-*•])\s+\S", answer):
                issues.append("requested_steps_missing")
        if "bullets" in requirements:
            checks.append("bullet_list")
            if not re.search(r"(?m)^\s*[-*•]\s+\S", answer):
                issues.append("requested_bullets_missing")
        if "table" in requirements:
            checks.append("table_format")
            table_lines = [line.strip() for line in answer.splitlines() if line.count("|") >= 2]
            if len(table_lines) < 2 or not any(re.fullmatch(r"\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?", line) for line in table_lines):
                issues.append("requested_table_missing_or_malformed")
        # v45: verificación independiente (recalcular y parsear, no fiarse del texto).
        independent_checks: list[str] = []
        if self._arith_claims_mismatch(answer):
            checks.append("independent_arithmetic_recompute")
            independent_checks.append("arithmetic_recompute")
            issues.append("arithmetic_claim_mismatch")
        elif re.search(r"[0-9]\s*[-+*/×÷]\s*[0-9]\s*=", answer):
            checks.append("independent_arithmetic_recompute")
            independent_checks.append("arithmetic_recompute")
        if "```python" in answer.lower():
            checks.append("independent_python_syntax_parse")
            independent_checks.append("python_syntax_parse")
            if self._python_fences_invalid(answer):
                issues.append("generated_python_syntax_error")
        if "```json" in answer.lower():
            checks.append("independent_json_parse")
            independent_checks.append("json_parse")
            if self._json_fences_invalid(answer):
                issues.append("generated_json_invalid")
        if self._percentage_claims_mismatch(answer):
            checks.append("independent_percentage_recompute")
            independent_checks.append("percentage_recompute")
            issues.append("percentage_claim_mismatch")
        elif re.search(r"\d+(?:[.,]\d+)?\s*%\s*(?:de|del)\s*\d", answer):
            checks.append("independent_percentage_recompute")
            independent_checks.append("percentage_recompute")
        if self._word_math_claims_mismatch(answer):  # v57: palabras matemáticas
            checks.append("independent_word_math_recompute")
            independent_checks.append("word_math_recompute")
            if "arithmetic_claim_mismatch" not in issues:
                issues.append("arithmetic_claim_mismatch")
        if self._knowledge_claims_mismatch(answer):  # v61: capitales y elementos
            checks.append("independent_knowledge_recompute")
            independent_checks.append("knowledge_recompute")
            if "knowledge_claim_mismatch" not in issues:
                issues.append("knowledge_claim_mismatch")
        if self._new_unit_claims_mismatch(answer):  # v61: velocidad/presión/energía/datos
            checks.append("independent_unit_recompute")
            independent_checks.append("unit_recompute")
            if "unit_claim_mismatch" not in issues:
                issues.append("unit_claim_mismatch")
        if self._spoken_number_claims_mismatch(answer):  # v58: números hablados
            checks.append("independent_spoken_number_recompute")
            independent_checks.append("spoken_number_recompute")
            if "arithmetic_claim_mismatch" not in issues:
                issues.append("arithmetic_claim_mismatch")
        temporal = self._temporal_claims_mismatch(answer)  # v47
        if temporal:
            checks.append("independent_temporal_recompute")
            independent_checks.append("temporal_recompute")
            issues.extend(temporal)
        # v68: claims exactos nuevos — recomputar o callar.
        _v68_checks = (
            (self._factorial_claims_mismatch(answer), "factorial_recompute",
             "factorial_claim_mismatch", r"\d\s*!|factorial de \d"),
            (self._temperature_claims_mismatch(answer), "temperature_recompute",
             "temperature_claim_mismatch",
             r"°[cCfF]|grados?\s+(?:celsius|fahrenheit|kelvin)|(?:celsius|fahrenheit|kelvin)\s+(?:son|es|=)"),
            (self._roman_claims_mismatch(answer), "roman_recompute",
             "roman_claim_mismatch", r"[IVXLCDM]{2,}|romanos?"),
            (self._prime_claims_mismatch(answer), "prime_recompute",
             "prime_claim_mismatch", r"\bprimo\b"),
            (self._gcd_lcm_claims_mismatch(answer), "gcd_lcm_recompute",
             "gcd_claim_mismatch", r"\b(mcd|mcm)\b|maximo comun|minimo comun|máximo común|mínimo común"),
            (self._date_interval_claims_mismatch(answer), "date_interval_recompute",
             "date_interval_claim_mismatch", r"hay\s+\d+\s+d[ií]as"),
            (self._geometry_claims_mismatch(answer), "geometry_recompute",
             "geometry_claim_mismatch", r"\b(per[ií]metro|[aá]rea) de un"),
        )
        for _mismatch, _check_name, _issue_name, _presence in _v68_checks:
            if _mismatch:
                checks.append(f"independent_{_check_name}")
                independent_checks.append(_check_name)
                issues.append(_issue_name)
            elif re.search(_presence, answer, re.I):
                checks.append(f"independent_{_check_name}")
                independent_checks.append(_check_name)
        # v70: media/mediana, logaritmos y potencias explícitas «de».
        _v70_checks = (
            (self._stats_claims_mismatch(answer), "statistics_recompute",
             "statistics_claim_mismatch", r"\b(media|promedio|mediana)\b"),
            (self._log_claims_mismatch(answer), "logarithm_recompute",
             "logarithm_claim_mismatch", r"\blogaritmo|\blog\b|\blog_"),
            (self._power_claims_mismatch(answer), "power_recompute",
             "power_claim_mismatch", r"cuadrado de|cubo de|ra[ií]z c[uú]bica"),
        )
        for _mismatch, _check_name, _issue_name, _presence in _v70_checks:
            if _mismatch:
                checks.append(f"independent_{_check_name}")
                independent_checks.append(_check_name)
                issues.append(_issue_name)
            elif re.search(_presence, answer, re.I):
                checks.append(f"independent_{_check_name}")
                independent_checks.append(_check_name)

        if answer.count("```") % 2:
            checks.append("code_fence_balance")
            issues.append("unclosed_code_fence")
        if re.search(r"(?im)^\s*(?:TODO|TBD|FIXME|por completar|[\[<]completar[\]>])\s*$", answer):
            checks.append("unfinished_placeholder_scan")
            issues.append("unfinished_placeholder_present")

        tool_names = {str(item.get("tool", "")).partition(".")[2] for item in safe_trace if item.get("ok") is True}
        requested_citations = bool(re.search(
            r"\b(cita fuentes|cita las fuentes|incluye referencias|incluye bibliograf[ií]a|con fuentes|referencias bibliogr[aá]ficas)\b",
            str(request or ""), re.I,
        ))
        citation_pattern = re.search(r"https?://|www\.|doi:\s*\S+|【turn[0-9]+(?:search|news|fetch)[0-9]+】|\[[^\]]+\]\(https?://", answer, re.I)
        if requested_citations:
            checks.append("requested_source_citations")
            if not citation_pattern:
                issues.append("requested_source_citations_missing")

        web_claim = bool(re.search(r"\b(he buscado en la web|consult[eé] fuentes actuales|he consultado noticias|according to current sources|I searched the web)\b", answer, re.I))
        if web_claim:
            checks.append("web_claim_traceability")
            if "web_search" not in tool_names:
                issues.append("web_search_claim_without_tool_evidence")
        execution_claim = bool(re.search(r"\b(ejecut[eé] las pruebas|corr[ií] la suite|he ejecutado el c[oó]digo|tested it on windows|ran the test suite)\b", answer, re.I))
        if execution_claim:
            checks.append("execution_claim_traceability")
            has_test_evidence = any(any(token in str(item.get("tool", "")).lower() for token in ("test", "syntax", "audit"))
                                     for item in safe_trace if item.get("ok") is True)
            if not has_test_evidence and not re.search(r"\b(este entorno|en esta sesi[oó]n|la salida proporcionada|el informe adjunto)\b", request, re.I):
                issues.append("execution_claim_without_tool_evidence")

        # A structured plan may be proposed, but a plan is never proof that work was executed.
        structured_plan = profile.get("structured_plan")
        if isinstance(structured_plan, dict) and structured_plan.get("execution") == "not_started":
            if re.search(r"\b(proyecto completado|ya est[aá] implementado|todo fue ejecutado|despliegue realizado)\b", answer, re.I):
                checks.append("plan_execution_boundary")
                issues.append("plan_misrepresented_as_execution")

        return {
            "passed": not issues,
            "issues": list(dict.fromkeys(issues)),
            "checks": checks,
            "failed_tool_count": len(failed_tools),
            "partial_tool_count": len(partial_tools),
            "answer_characters": len(answer),
            "verification_type": "deterministic_output_contract_and_trace_audit",
            "independent_checks": independent_checks,
            "fact_checking": False,
        }
