"""v63: lote pesado de herramientas puras (14 skills nuevas).

Tercera tanda de ampliación del catálogo (238 -> 252): seguridad
(TOTP), red (MAC y tiempos de transferencia), datos (gráfico ASCII),
finanzas (impuestos y regla 50/30/20), física básica, trigonometría,
números complejos, texto (cifrado César), educación (GPA),
investigación (citas), salud (zonas de frecuencia cardíaca) y
utilidades (coordenadas DMS). Todas puras y deterministas (sin red
ni disco): la única entrada variable son los argumentos del usuario
y, en TOTP, la marca temporal indicada o la hora actual.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import math
import re
import struct
import time
from typing import Any

# Nota v63: SkillError local (subclase de ValueError, igual que la de
# registry.py) para evitar el import circular: registry importa este
# módulo arriba y define SkillError más abajo. El runner de skills
# captura ValueError, así que el mensaje llega igual al usuario.
class SkillError(ValueError):
    pass


def _raise(message: str):
    raise SkillError(message)


def _req_str(args: dict[str, Any], key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip():
        _raise(f"Falta «{key}» (texto no vacío).")
    return value.strip()


def _coerce_num(value: Any, key: str) -> float:
    if isinstance(value, bool):
        _raise(f"«{key}» debe ser numérico.")
    if isinstance(value, (int, float)):
        number = float(value)
    else:
        try:
            number = float(str(value).strip().replace(",", "."))
        except (TypeError, ValueError) as exc:
            _raise(f"«{key}» debe ser numérico.")
    if not math.isfinite(number):
        _raise(f"«{key}» está fuera del rango permitido.")
    return number


def _req_num(args: dict[str, Any], key: str, *, lo: float | None = None,
             hi: float | None = None) -> float:
    if key not in args or args.get(key) is None:
        _raise(f"Falta «{key}».")
    number = _coerce_num(args.get(key), key)
    if lo is not None and number < lo:
        _raise(f"«{key}» debe ser >= {lo:g}.")
    if hi is not None and number > hi:
        _raise(f"«{key}» debe ser <= {hi:g}.")
    return number


def _opt_num(args: dict[str, Any], key: str, default: float, *, lo: float | None = None,
             hi: float | None = None) -> float:
    if args.get(key) is None:
        return default
    return _req_num(args, key, lo=lo, hi=hi)


def _round(value: float, digits: int = 6) -> float:
    return round(float(value), digits)


# ---------------------------------------------------------------- TOTP
def totp_generator(args: dict[str, Any]) -> dict[str, Any]:
    secret_raw = _req_str(args, "secret")
    cleaned = re.sub(r"[\s-]", "", secret_raw).upper()
    cleaned += "=" * (-len(cleaned) % 8)
    try:
        key = base64.b32decode(cleaned)
    except Exception as exc:
        _raise("El secreto debe ser base32 válido (A-Z, 2-7).")
    digits = int(_opt_num(args, "digits", 6, lo=6, hi=8))
    period = int(_opt_num(args, "period", 30, lo=5, hi=300))
    algorithm = str(args.get("algorithm") or "sha1").strip().lower()
    hashers = {"sha1": hashlib.sha1, "sha256": hashlib.sha256, "sha512": hashlib.sha512}
    if algorithm not in hashers:
        _raise("«algorithm» debe ser sha1, sha256 o sha512.")
    at = _opt_num(args, "at", time.time(), lo=0)
    counter = int(at // period)
    digest = hmac.new(key, struct.pack(">Q", counter), hashers[algorithm]).digest()
    offset = digest[-1] & 0x0F
    code_int = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    code = str(code_int % (10 ** digits)).zfill(digits)
    return {
        "code": code,
        "algorithm": algorithm.upper(),
        "digits": digits,
        "period_seconds": period,
        "counter": counter,
        "valid_for_seconds": period - (int(at) % period),
        "note": "Código temporal estándar (RFC 6238); válido para el contador indicado.",
    }


# ------------------------------------------------------------------ MAC
_MAC_OUI = {
    "00005E": "IANA (bloque registrado, p. ej. multicast)",
    "080027": "Oracle VirtualBox",
    "525400": "QEMU/KVM",
    "001C42": "Parallels",
    "000C29": "VMware",
    "005056": "VMware",
    "3C5A37": "Google (Nest)",
    "B827EB": "Raspberry Pi",
    "DCA632": "Raspberry Pi",
    "0013EF": "Microsoft (Hyper-V)",
}


def mac_address(args: dict[str, Any]) -> dict[str, Any]:
    raw = _req_str(args, "address")
    hexonly = re.sub(r"[^0-9a-fA-F]", "", raw)
    if len(hexonly) != 12:
        _raise("La dirección MAC debe tener 12 dígitos hexadecimales.")
    try:
        first = int(hexonly[:2], 16)
    except ValueError as exc:
        _raise("La dirección MAC contiene caracteres no hexadecimales.")
    normalized = ":".join(hexonly[i:i + 2].upper() for i in range(0, 12, 2))
    eui64 = ":".join([hexonly[0:2], hexonly[2:4], hexonly[4:6], "FF", "FE",
                      hexonly[6:8], hexonly[8:10], hexonly[10:12]]).upper()
    # El bit U/L se invierte en EUI-64.
    flip = int(hexonly[1], 16) ^ 2
    eui64 = eui64[:1] + format(flip, "X") + eui64[2:]
    return {
        "address": raw,
        "normalized": normalized,
        "eui64": eui64,
        "is_broadcast": hexonly.upper() == "F" * 12,
        "is_multicast": bool(first & 1),
        "is_locally_administered": bool(first & 2),
        "oui": hexonly[:6].upper(),
        "vendor_hint": _MAC_OUI.get(hexonly[:6].upper(), "desconocido en la tabla local"),
    }


# ------------------------------------------------------- transferencias
_SIZE_UNITS = {
    "b": 1, "byte": 1, "bytes": 1,
    "kb": 1000, "mb": 1000 ** 2, "gb": 1000 ** 3, "tb": 1000 ** 4,
    "kib": 1024, "mib": 1024 ** 2, "gib": 1024 ** 3, "tib": 1024 ** 4,
}
_BW_UNITS = {  # bits por segundo
    "bps": 1, "b/s": 1, "bit/s": 1,
    "kbps": 1000, "kbit/s": 1000,
    "mbps": 1000 ** 2, "mbit/s": 1000 ** 2,
    "gbps": 1000 ** 3, "gbit/s": 1000 ** 3,
    "b/s ": 8, "byte/s": 8, "bytes/s": 8,
    "kb/s": 8000, "mb/s": 8 * 1000 ** 2, "gb/s": 8 * 1000 ** 3,
    "kib/s": 8192, "mib/s": 8 * 1024 ** 2, "gib/s": 8 * 1024 ** 3,
}


def _parse_quantity(raw: Any, units: dict[str, float], key: str) -> float:
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw)
    text = str(raw or "").strip().lower().replace(",", ".")
    m = re.fullmatch(r"(-?[\d.]+)\s*([a-z/]+)?", text)
    if not m:
        _raise(f"«{key}» debe ser un número o una cantidad como '500 MB'.")
    value = float(m.group(1))
    unit = (m.group(2) or "b").strip()
    if unit not in units:
        _raise(f"Unidad no reconocida en «{key}»: {unit}.")
    return value * units[unit]


def _human_duration(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    if seconds < 60:
        return f"{seconds:.1f} s"
    minutes, secs = divmod(int(round(seconds)), 60)
    if minutes < 60:
        return f"{minutes} min {secs} s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes} min {secs} s"


def transfer_time(args: dict[str, Any]) -> dict[str, Any]:
    size_bytes = _parse_quantity(args.get("size"), _SIZE_UNITS, "size")
    if size_bytes <= 0:
        _raise("«size» debe ser mayor que cero.")
    bits_per_second = _parse_quantity(args.get("bandwidth"), _BW_UNITS, "bandwidth")
    if bits_per_second <= 0:
        _raise("«bandwidth» debe ser mayor que cero.")
    efficiency = _opt_num(args, "efficiency", 1.0, lo=0.05, hi=1.0)
    seconds = (size_bytes * 8) / (bits_per_second * efficiency)
    return {
        "size_bytes": _round(size_bytes, 2),
        "bandwidth_bps": _round(bits_per_second, 2),
        "efficiency": efficiency,
        "seconds": _round(seconds, 3),
        "duration": _human_duration(seconds),
        "note": "Estimación ideal sin pérdidas salvo el factor de eficiencia indicado.",
    }


# ------------------------------------------------------------- gráfico
def ascii_chart(args: dict[str, Any]) -> dict[str, Any]:
    data = args.get("data")
    if not isinstance(data, list) or not data:
        _raise("«data» debe ser una lista no vacía de {label, value}.")
    width = int(_opt_num(args, "width", 40, lo=10, hi=100))
    rows = []
    for index, item in enumerate(data[:50]):
        if not isinstance(item, dict):
            _raise("Cada punto de «data» debe ser un objeto {label, value}.")
        label = str(item.get("label") or index + 1)
        value = _coerce_num(item.get("value"), f"data[{index}].value")
        rows.append((label, value))
    peak = max(abs(v) for _, v in rows) or 1.0
    label_w = max(len(label) for label, _ in rows)
    lines = []
    for label, value in rows:
        blocks = max(0, int(abs(value) / peak * width))
        lines.append(f"{label:<{label_w}} | {'█' * blocks} {_fmt_num(value)}")
    title = args.get("title")
    chart = ((str(title) + "\n") if title else "") + "\n".join(lines)
    return {"chart": chart, "rows": len(rows), "max_value": _round(peak)}


def _fmt_num(value: float) -> str:
    text = f"{float(value):,.6g}"
    return text


# --------------------------------------------------------------- impuestos
_TAX_PRESETS = {
    "peru_igv": 18.0, "igv": 18.0,
    "espana_iva": 21.0, "españa_iva": 21.0, "iva_es": 21.0,
    "mexico_iva": 16.0, "méxico_iva": 16.0,
    "colombia_iva": 19.0, "chile_iva": 19.0, "argentina_iva": 21.0,
}


def tax_tools(args: dict[str, Any]) -> dict[str, Any]:
    operation = str(args.get("operation") or "").strip().lower()
    if operation not in ("add_tax", "remove_tax"):
        _raise("«operation» debe ser add_tax o remove_tax.")
    amount = _req_num(args, "amount", lo=0)
    preset = str(args.get("preset") or "").strip().lower()
    if args.get("rate_percent") is not None:
        rate = _req_num(args, "rate_percent", lo=0, hi=1000)
        preset_note = None
    elif preset in _TAX_PRESETS:
        rate = _TAX_PRESETS[preset]
        preset_note = preset
    else:
        _raise("Indica «rate_percent» o un «preset» (peru_igv, espana_iva, mexico_iva, colombia_iva, chile_iva, argentina_iva).")
    if operation == "add_tax":
        tax = amount * rate / 100.0
        net, gross = amount, amount + tax
    else:
        net = amount / (1.0 + rate / 100.0)
        tax, gross = amount - net, amount
    return {
        "operation": operation,
        "amount": _round(amount, 2),
        "rate_percent": rate,
        "preset": preset_note,
        "net": _round(net, 2),
        "tax": _round(tax, 2),
        "gross": _round(gross, 2),
    }


# ------------------------------------------------------------ presupuesto
_NEED_WORDS = ("renta", "alquiler", "hipoteca", "comida", "supermercado", "transporte",
               "gasolina", "luz", "agua", "electricidad", "telefono", "teléfono", "internet",
               "salud", "medico", "médico", "medicina", "educacion", "educación", "colegio",
               "universidad", "servicio", "seguro", "factura")
_WANT_WORDS = ("ocio", "viaje", "vacaciones", "restaurante", "cine", "juego", "compras",
               "ropa", "gusto", "streaming", "suscripcion", "suscripción", "salida", "fiesta")
_SAVE_WORDS = ("ahorro", "inversion", "inversión", "fondo", "jubilacion", "jubilación",
               "deuda", "prestamo", "préstamo", "tarjeta", "colchon", "colchón")


def budget_503020(args: dict[str, Any]) -> dict[str, Any]:
    income = _req_num(args, "income", lo=0.0001)
    expenses = args.get("expenses")
    if not isinstance(expenses, dict) or not expenses:
        _raise("«expenses» debe ser un objeto categoría -> importe.")
    buckets_map = args.get("buckets") if isinstance(args.get("buckets"), dict) else {}
    totals = {"needs": 0.0, "wants": 0.0, "savings": 0.0}
    unclassified: list[str] = []
    detail = {}
    for category, raw_amount in expenses.items():
        amount = _coerce_num(raw_amount, str(category))
        if amount < 0:
            _raise(f"El importe de «{category}» no puede ser negativo.")
        key = str(category).strip().lower()
        if key in buckets_map:
            bucket = str(buckets_map[key]).strip().lower()
            if bucket not in totals:
                _raise("«buckets» solo admite needs, wants o savings.")
        elif any(w in key for w in _SAVE_WORDS):
            bucket = "savings"
        elif any(w in key for w in _WANT_WORDS):
            bucket = "wants"
        elif any(w in key for w in _NEED_WORDS):
            bucket = "needs"
        else:
            bucket = "needs"
            unclassified.append(str(category))
        totals[bucket] += amount
        detail[str(category)] = {"amount": _round(amount, 2), "bucket": bucket}
    targets = {"needs": 50.0, "wants": 30.0, "savings": 20.0}
    spent = sum(totals.values())
    summary = {}
    for bucket, total in totals.items():
        pct = total / income * 100.0
        summary[bucket] = {
            "amount": _round(total, 2),
            "percent_of_income": _round(pct, 2),
            "target_percent": targets[bucket],
            "difference_points": _round(pct - targets[bucket], 2),
        }
    verdict = []
    if spent > income:
        verdict.append(f"¡Ojo! Los gastos ({spent:g}) superan al ingreso declarado ({income:g}).")
    if summary["savings"]["percent_of_income"] < targets["savings"]:
        verdict.append("El ahorro está por debajo del 20% orientativo: recorta deseos antes que necesidades.")
    if summary["needs"]["percent_of_income"] > targets["needs"]:
        verdict.append("Las necesidades superan el 50%: revisa renta/alquiler y suscripciones fijas.")
    if not verdict:
        verdict.append("Presupuesto dentro de la regla 50/30/20 (orientativo, no una norma).")
    return {
        "income": _round(income, 2),
        "total_expenses": _round(spent, 2),
        "remaining": _round(income - spent, 2),
        "buckets": summary,
        "detail": detail,
        "unclassified_assumed_needs": unclassified,
        "verdict": verdict,
    }


# ----------------------------------------------------------------- física
_PHYSICS_OPS = {
    "force": ("F = m · a", ("mass", "acceleration"), "N"),
    "weight": ("P = m · g", ("mass",), "N"),
    "momentum": ("p = m · v", ("mass", "velocity"), "kg·m/s"),
    "work": ("W = F · d", ("force", "distance"), "J"),
    "kinetic_energy": ("Ec = ½·m·v²", ("mass", "velocity"), "J"),
    "potential_energy": ("Ep = m · g · h", ("mass", "height"), "J"),
    "power_electric": ("P = V · I", ("voltage", "current"), "W"),
    "power_mechanical": ("P = W / t", ("work", "time"), "W"),
    "pressure": ("P = F / A", ("force", "area"), "Pa"),
}


def physics_tools(args: dict[str, Any]) -> dict[str, Any]:
    operation = str(args.get("operation") or "").strip().lower()
    g = 9.80665
    if operation == "velocity":
        known = {k: args.get(k) for k in ("distance", "time", "velocity") if args.get(k) is not None}
        if len(known) < 2:
            _raise("velocity necesita dos de: distance, time, velocity.")
        vals = {k: _coerce_num(v, k) for k, v in known.items()}
        if "velocity" in vals and "time" in vals:
            result, unit, formula = vals["velocity"] * vals["time"], "m", "d = v · t"
            solved = "distance"
        elif "velocity" in vals and "distance" in vals:
            if vals["velocity"] == 0:
                _raise("velocity no puede ser 0 para despejar el tiempo.")
            result, unit, formula = vals["distance"] / vals["velocity"], "s", "t = d / v"
            solved = "time"
        else:
            if vals["time"] == 0:
                _raise("time no puede ser 0.")
            result, unit, formula = vals["distance"] / vals["time"], "m/s", "v = d / t"
            solved = "velocity"
        return {"operation": operation, "formula": formula, "inputs": vals,
                "solved": solved, "result": _round(result), "unit": unit}
    if operation == "acceleration":
        v1 = _req_num(args, "velocity_initial")
        v2 = _req_num(args, "velocity_final")
        t = _req_num(args, "time")
        if t == 0:
            _raise("time no puede ser 0.")
        return {"operation": operation, "formula": "a = Δv / t",
                "inputs": {"velocity_initial": v1, "velocity_final": v2, "time": t},
                "solved": "acceleration", "result": _round((v2 - v1) / t), "unit": "m/s²"}
    if operation == "density":
        known = {k: args.get(k) for k in ("mass", "volume", "density") if args.get(k) is not None}
        if len(known) < 2:
            _raise("density necesita dos de: mass, volume, density.")
        vals = {k: _coerce_num(v, k) for k, v in known.items()}
        if "density" in vals and "volume" in vals:
            result, solved, formula, unit = vals["density"] * vals["volume"], "mass", "m = ρ · V", "kg"
        elif "density" in vals and "mass" in vals:
            if vals["density"] == 0:
                _raise("density no puede ser 0.")
            result, solved, formula, unit = vals["mass"] / vals["density"], "volume", "V = m / ρ", "m³"
        else:
            if vals["volume"] == 0:
                _raise("volume no puede ser 0.")
            result, solved, formula, unit = vals["mass"] / vals["volume"], "density", "ρ = m / V", "kg/m³"
        return {"operation": operation, "formula": formula, "inputs": vals,
                "solved": solved, "result": _round(result), "unit": unit}
    if operation not in _PHYSICS_OPS:
        _raise("«operation» debe ser una de: " + ", ".join(
            ["velocity", "acceleration", "density"] + list(_PHYSICS_OPS)) + ".")
    formula, params, unit = _PHYSICS_OPS[operation]
    vals = {k: _req_num(args, k) for k in params}
    if operation == "force":
        result = vals["mass"] * vals["acceleration"]
    elif operation == "weight":
        result = vals["mass"] * g
    elif operation == "momentum":
        result = vals["mass"] * vals["velocity"]
    elif operation == "work":
        result = vals["force"] * vals["distance"]
    elif operation == "kinetic_energy":
        result = 0.5 * vals["mass"] * vals["velocity"] ** 2
    elif operation == "potential_energy":
        result = vals["mass"] * g * vals["height"]
    elif operation == "power_electric":
        result = vals["voltage"] * vals["current"]
    elif operation == "power_mechanical":
        if vals["time"] == 0:
            _raise("time no puede ser 0.")
        result = vals["work"] / vals["time"]
    else:  # pressure
        if vals["area"] == 0:
            _raise("area no puede ser 0.")
        result = vals["force"] / vals["area"]
    return {"operation": operation, "formula": formula, "inputs": vals,
            "solved": operation, "result": _round(result), "unit": unit}


# ------------------------------------------------------------- trigonometría
def trig_solver(args: dict[str, Any]) -> dict[str, Any]:
    given = {}
    for key in ("a", "b", "c", "A", "B"):
        if args.get(key) is not None:
            given[key] = _coerce_num(args.get(key), key)
    if "C" in args and args.get("C") is not None and abs(_coerce_num(args.get("C"), "C") - 90) > 1e-9:
        _raise("Este solver es solo para triángulos rectángulos (C=90°).")
    sides = {k: given.get(k) for k in ("a", "b", "c")}
    angles = {k: given.get(k) for k in ("A", "B")}
    for name, value in angles.items():
        if value is not None and not (0 < value < 90):
            _raise(f"El ángulo {name} debe estar entre 0 y 90 grados.")
    for name, value in sides.items():
        if value is not None and value <= 0:
            _raise(f"El lado {name} debe ser positivo.")
    a, b, c = sides["a"], sides["b"], sides["c"]
    A = math.radians(angles["A"]) if angles["A"] is not None else None
    B = math.radians(angles["B"]) if angles["B"] is not None else None
    fixed = False
    if a and b:
        c = math.hypot(a, b); A = math.atan2(a, b); B = math.pi / 2 - A; fixed = True
    elif a and c:
        if a >= c:
            _raise("El cateto a no puede ser mayor o igual que la hipotenusa c.")
        b = math.sqrt(c * c - a * a); A = math.asin(a / c); B = math.pi / 2 - A; fixed = True
    elif b and c:
        if b >= c:
            _raise("El cateto b no puede ser mayor o igual que la hipotenusa c.")
        a = math.sqrt(c * c - b * b); B = math.asin(b / c); A = math.pi / 2 - B; fixed = True
    elif a and A is not None:
        b = a / math.tan(A); c = a / math.sin(A); B = math.pi / 2 - A; fixed = True
    elif b and B is not None:
        a = b / math.tan(B); c = b / math.sin(B); A = math.pi / 2 - B; fixed = True
    elif a and B is not None:
        A = math.pi / 2 - B; b = a * math.tan(B); c = a / math.sin(A); fixed = True
    elif b and A is not None:
        B = math.pi / 2 - A; a = b * math.tan(A); c = b / math.sin(B); fixed = True
    if not fixed:
        _raise("Indica dos datos (lados a/b/c o ángulos A/B) para resolver el triángulo.")
    # Consistencia si sobran datos.
    checks = [(sides["a"], a, "a"), (sides["b"], b, "b"), (sides["c"], c, "c"),
              (angles["A"], math.degrees(A), "A"), (angles["B"], math.degrees(B), "B")]
    for given_value, solved_value, name in checks:
        if given_value is not None and abs(given_value - solved_value) > 1e-6 * max(1.0, abs(solved_value)):
            _raise(f"Datos inconsistentes: {name} no encaja con el resto.")
    return {
        "a": _round(a), "b": _round(b), "c": _round(c),
        "A_deg": _round(math.degrees(A)), "B_deg": _round(math.degrees(B)), "C_deg": 90.0,
        "area": _round(a * b / 2), "perimeter": _round(a + b + c),
    }


# ---------------------------------------------------------- números complejos
def _parse_complex(value: Any, key: str) -> tuple[float, float]:
    if isinstance(value, dict):
        return (_coerce_num(value.get("real", 0), f"{key}.real"),
                _coerce_num(value.get("imag", 0), f"{key}.imag"))
    text = str(value or "").strip().lower().replace("j", "i").replace(" ", "")
    if not text:
        _raise(f"Falta «{key}».")
    m = re.fullmatch(r"([+-]?\d+(?:[.,]\d+)?)?([+-]?\d+(?:[.,]\d+)?)?i?", text)
    if not m or (m.group(1) is None and m.group(2) is None and "i" not in text):
        _raise(f"«{key}» no es un complejo válido (usa p. ej. 3+4i).")
    real_s = m.group(1)
    imag_s = m.group(2)
    if real_s is None and imag_s is None:
        return (0.0, 1.0 if not text.startswith("-") else -1.0)
    real = float(real_s.replace(",", ".")) if real_s else 0.0
    if imag_s is None:
        imag = 0.0
    elif imag_s in ("+", "-"):
        imag = 1.0 if imag_s == "+" else -1.0
    else:
        imag = float(imag_s.replace(",", "."))
    if "i" not in text:  # era un real puro; el segundo grupo no aplica
        return (real, 0.0)
    return (real, imag)


def _fmt_complex(re_, im_) -> str:
    def n(v: float) -> str:
        return f"{v:.10g}".replace(".", ",")
    if im_ == 0:
        return n(re_)
    sign = "+" if im_ >= 0 else "-"
    return f"{n(re_)}{sign}{n(abs(im_))}i"


def complex_numbers(args: dict[str, Any]) -> dict[str, Any]:
    operation = str(args.get("operation") or "").strip().lower()
    valid = ("add", "subtract", "multiply", "divide", "modulus", "argument", "conjugate")
    if operation not in valid:
        _raise("«operation» debe ser una de: " + ", ".join(valid) + ".")
    ar, ai = _parse_complex(args.get("a"), "a")
    if operation in ("add", "subtract", "multiply", "divide"):
        br, bi = _parse_complex(args.get("b"), "b")
    if operation == "add":
        rr, ri = ar + br, ai + bi
    elif operation == "subtract":
        rr, ri = ar - br, ai - bi
    elif operation == "multiply":
        rr, ri = ar * br - ai * bi, ar * bi + ai * br
    elif operation == "divide":
        den = br * br + bi * bi
        if den == 0:
            _raise("No se puede dividir entre cero.")
        rr, ri = (ar * br + ai * bi) / den, (ai * br - ar * bi) / den
    elif operation == "conjugate":
        rr, ri = ar, -ai
    else:
        rr, ri = ar, ai
    return {
        "operation": operation,
        "result": {"real": _round(rr), "imag": _round(ri)},
        "text": _fmt_complex(rr, ri),
        "modulus": _round(math.hypot(rr, ri)),
        "argument_degrees": _round(math.degrees(math.atan2(ri, rr))),
    }


# -------------------------------------------------------------------- GPA
_GPA_MAP = {
    "A+": 4.0, "A": 4.0, "A-": 3.7, "B+": 3.3, "B": 3.0, "B-": 2.7,
    "C+": 2.3, "C": 2.0, "C-": 1.7, "D+": 1.3, "D": 1.0, "D-": 0.7, "F": 0.0,
}


def gpa_calculator(args: dict[str, Any]) -> dict[str, Any]:
    courses = args.get("courses")
    if not isinstance(courses, list) or not courses:
        _raise("«courses» debe ser una lista no vacía de {name, credits, grade}.")
    total_points = 0.0
    total_credits = 0.0
    detail = []
    for index, course in enumerate(courses):
        if not isinstance(course, dict):
            _raise(f"courses[{index}] debe ser un objeto.")
        credits = _req_num(course, "credits", lo=0.0001)
        grade_raw = course.get("grade")
        letter = str(grade_raw or "").strip().upper()
        if letter in _GPA_MAP:
            points = _GPA_MAP[letter]
        else:
            try:
                points = float(str(grade_raw).strip().replace(",", "."))
            except (TypeError, ValueError) as exc:
                _raise(f"Nota no reconocida en courses[{index}]: {grade_raw!r}.")
            if not (0.0 <= points <= 4.0):
                _raise("Las notas numéricas deben estar entre 0 y 4.0.")
        total_points += points * credits
        total_credits += credits
        detail.append({
            "name": str(course.get("name") or f"Curso {index + 1}"),
            "credits": _round(credits, 2),
            "grade": letter if letter in _GPA_MAP else points,
            "points": points,
        })
    gpa = total_points / total_credits
    letter_eq = "F"
    for letter, points in sorted(_GPA_MAP.items(), key=lambda kv: -kv[1]):
        if gpa >= points - 0.05:
            letter_eq = letter
            break
    return {
        "gpa": _round(gpa, 2),
        "letter_equivalent": letter_eq,
        "total_credits": _round(total_credits, 2),
        "scale": "4.0 (A=4.0, A-=3.7, B+=3.3, B=3.0, B-=2.7, C+=2.3, C=2.0, C-=1.7, D+=1.3, D=1.0, D-=0.7, F=0.0)",
        "courses": detail,
    }


# ------------------------------------------------------------------ César
def _caesar(text: str, shift: int) -> str:
    out = []
    for char in text:
        if "a" <= char <= "z":
            out.append(chr((ord(char) - 97 + shift) % 26 + 97))
        elif "A" <= char <= "Z":
            out.append(chr((ord(char) - 65 + shift) % 26 + 65))
        else:
            out.append(char)
    return "".join(out)


def caesar_codec(args: dict[str, Any]) -> dict[str, Any]:
    operation = str(args.get("operation") or "").strip().lower()
    text = _req_str(args, "text")
    if operation == "crack":
        return {
            "operation": "crack",
            "candidates": [{"shift": s, "text": _caesar(text, -s)} for s in range(1, 26)],
            "note": "Decodificaciones con cada desplazamiento 1-25; elige la que tenga sentido.",
        }
    if operation not in ("encode", "decode"):
        _raise("«operation» debe ser encode, decode o crack.")
    shift = int(_opt_num(args, "shift", 3, lo=1, hi=25))
    return {
        "operation": operation,
        "shift": shift,
        "result": _caesar(text, shift if operation == "encode" else -shift),
    }


# ------------------------------------------------------------------- citas
def citation_format(args: dict[str, Any]) -> dict[str, Any]:
    authors_raw = args.get("authors")
    if isinstance(authors_raw, str):
        authors = [a.strip() for a in authors_raw.split(";") if a.strip()]
    elif isinstance(authors_raw, list) and authors_raw:
        authors = [str(a).strip() for a in authors_raw if str(a).strip()]
    else:
        _raise("«authors» debe ser texto o lista de autores.")
    year = _req_num(args, "year", lo=0, hi=9999)
    title = _req_str(args, "title")
    outlet = _req_str(args, "outlet")
    kind = str(args.get("type") or "article").strip().lower()
    if kind not in ("article", "book", "web"):
        _raise("«type» debe ser article, book o web.")
    style = str(args.get("style") or "apa").strip().lower()
    doi = str(args.get("doi") or "").strip()
    url = str(args.get("url") or "").strip()
    year_text = str(int(year)) if float(year).is_integer() else str(year)
    if style == "apa":
        joined = ", ".join(authors[:-1]) + (f", & {authors[-1]}" if len(authors) > 1 else authors[0])
        if kind == "article":
            cite = f"{joined} ({year_text}). {title}. {outlet}."
            if doi:
                cite += f" https://doi.org/{doi}"
        elif kind == "book":
            cite = f"{joined} ({year_text}). {title}. {outlet}."
        else:
            cite = f"{joined} ({year_text}). {title}. {outlet}."
            if url:
                cite += f" {url}"
    elif style == "mla":
        joined = authors[0] + (f", et al." if len(authors) > 1 else "")
        if kind == "article":
            cite = f"{joined}. «{title}». {outlet}, {year_text}."
            if doi:
                cite += f" https://doi.org/{doi}"
        elif kind == "book":
            cite = f"{joined}. {title}. {outlet}, {year_text}."
        else:
            cite = f"{joined}. «{title}». {outlet}, {year_text}."
            if url:
                cite += f" {url}"
    else:
        _raise("«style» debe ser apa o mla.")
    return {"style": style.upper(), "type": kind, "citation": cite,
            "note": "Formato aproximado según la plantilla indicada (revísalo antes de entregar)."}


# --------------------------------------------------------- frecuencia cardíaca
def heart_rate_zones(args: dict[str, Any]) -> dict[str, Any]:
    age = _req_num(args, "age", lo=5, hi=100)
    resting = args.get("resting_hr")
    resting_val = _coerce_num(resting, "resting_hr") if resting is not None else None
    if resting_val is not None and not (30 <= resting_val < 120):
        _raise("«resting_hr» debe estar entre 30 y 119.")
    fox = 220 - age
    tanaka = 208 - 0.7 * age
    bands = [
        ("Z1", "Recuperación", 0.50, 0.60),
        ("Z2", "Quema de grasa", 0.60, 0.70),
        ("Z3", "Aeróbica", 0.70, 0.80),
        ("Z4", "Umbral", 0.80, 0.90),
        ("Z5", "Máxima", 0.90, 1.00),
    ]
    zones = []
    for code, label, lo, hi in bands:
        zone = {"zone": code, "label": label,
                "range_bpm": [int(tanaka * lo), int(tanaka * hi)]}
        if resting_val is not None:
            zone["karvonen_bpm"] = [int(resting_val + lo * (tanaka - resting_val)),
                                    int(resting_val + hi * (tanaka - resting_val))]
        zones.append(zone)
    return {
        "age": int(age),
        "max_hr_fox": _round(fox, 1),
        "max_hr_tanaka": _round(tanaka, 1),
        "resting_hr": resting_val,
        "zones": zones,
        "note": "Estimaciones poblacionales (Fox y Tanaka); no son consejo médico.",
    }


# -------------------------------------------------------------- coordenadas
def coordinate_convert(args: dict[str, Any]) -> dict[str, Any]:
    operation = str(args.get("operation") or "").strip().lower()
    axis = str(args.get("axis") or "lat").strip().lower()
    if axis not in ("lat", "lon"):
        _raise("«axis» debe ser lat o lon.")
    limit = 90 if axis == "lat" else 180
    if operation == "to_dms":
        value = _req_num(args, "value", lo=-limit, hi=limit)
        absolute = abs(value)
        degrees = int(absolute)
        remainder = (absolute - degrees) * 60
        minutes = int(remainder)
        seconds = round((remainder - minutes) * 60, 2)
        if seconds >= 60:
            seconds -= 60
            minutes += 1
        if minutes >= 60:
            minutes -= 60
            degrees += 1
        if axis == "lat":
            hemisphere = "N" if value >= 0 else "S"
        else:
            hemisphere = "E" if value >= 0 else "O"
        text = f"{degrees}°{minutes:02d}′{seconds:05.2f}″ {hemisphere}"
        return {"operation": operation, "axis": axis, "decimal_degrees": _round(value, 8),
                "degrees": degrees, "minutes": minutes, "seconds": seconds,
                "hemisphere": hemisphere, "dms": text}
    if operation == "to_decimal":
        degrees = _req_num(args, "degrees", lo=0, hi=limit)
        minutes = _req_num(args, "minutes", lo=0, hi=59.999)
        seconds = _req_num(args, "seconds", lo=0, hi=59.999)
        hemisphere = str(args.get("hemisphere") or "N").strip().upper()
        valid = ("N", "S") if axis == "lat" else ("E", "O", "W")
        if hemisphere not in valid:
            _raise(f"Hemisferio inválido para {axis}: usa {'N/S' if axis == 'lat' else 'E/O'}.")
        value = degrees + minutes / 60 + seconds / 3600
        if value > limit:
            _raise("La coordenada supera el rango del eje.")
        if hemisphere in ("S", "O", "W"):
            value = -value
        return {"operation": operation, "axis": axis, "decimal_degrees": _round(value, 8),
                "dms": f"{int(degrees)}°{int(minutes):02d}′{seconds:05.2f}″ {hemisphere}"}
    _raise("«operation» debe ser to_dms o to_decimal.")


V63_SKILL_SPECS = [
    ("totp_generator", "Generador TOTP/HOTP", "Seguridad",
     "Genera códigos temporales TOTP u HOTP de 6 a 8 dígitos desde un secreto base32, con algoritmo y periodo indicados.",
     {"secret": "JBSWY3DPEHPK3PXP", "digits": 6, "period": 30}, totp_generator),
    ("mac_address", "Analizar dirección MAC", "Red",
     "Valida y normaliza una dirección MAC en cualquier formato y clasifica si es unicast o multicast, local o de difusión, con su forma EUI-64.",
     {"address": "00:1A:2B:3C:4D:5E"}, mac_address),
    ("transfer_time", "Tiempo de transferencia", "Red",
     "Estima cuánto tardaría en transferirse un tamaño dado a un ancho de banda indicado, con factor de eficiencia opcional.",
     {"size": "500 MB", "bandwidth": "100 Mbps"}, transfer_time),
    ("ascii_chart", "Gráfico de barras ASCII", "Datos",
     "Dibuja un gráfico de barras de texto con etiquetas y valores escalado al máximo, para ver distribuciones de un vistazo.",
     {"data": [{"label": "Ene", "value": 12}, {"label": "Feb", "value": 30}]}, ascii_chart),
    ("tax_tools", "Impuestos: añadir o quitar", "Finanzas",
     "Añade o retira impuestos (IGV/IVA) a un importe con tasa indicada o preset por país y devuelve neto, impuesto y bruto.",
     {"operation": "add_tax", "amount": 100, "preset": "peru_igv"}, tax_tools),
    ("budget_503020", "Presupuesto 50/30/20", "Finanzas",
     "Clasifica gastos en necesidades, deseos y ahorro, los compara con la regla 50/30/20 de un ingreso dado y señala desviaciones.",
     {"income": 3000, "expenses": {"renta": 900, "comida": 400, "ocio": 300, "ahorro": 500}}, budget_503020),
    ("physics_tools", "Física básica guiada", "Física",
     "Resuelve fórmulas de física (velocidad, fuerza, peso, densidad, trabajo, energía, potencia eléctrica y presión) despejando el dato que falte.",
     {"operation": "force", "mass": 5, "acceleration": 3}, physics_tools),
    ("trig_solver", "Triángulos rectángulos", "Matemáticas",
     "Completa un triángulo rectángulo (lados a, b, c y ángulos A, B con C=90°) desde dos datos conocidos y devuelve también área y perímetro.",
     {"a": 3, "b": 4}, trig_solver),
    ("complex_numbers", "Complejos en forma a+bi", "Matemáticas",
     "Opera con cantidades complejas escritas como 3+4i: producto, cociente, módulo, argumento en grados y conjugado.",
     {"operation": "multiply", "a": "3+4i", "b": "1-2i"}, complex_numbers),
    ("gpa_calculator", "Promedio GPA ponderado", "Educación",
     "Convierte notas con letras (de A+ a F) y créditos en un GPA ponderado sobre 4.0 con su equivalencia en letra.",
     {"courses": [{"name": "Cálculo", "credits": 4, "grade": "A"},
                  {"name": "Física", "credits": 3, "grade": "B+"}]}, gpa_calculator),
    ("caesar_codec", "Cifrado César", "Texto",
     "Codifica y decodifica texto con cifrado César (desplazamiento 1-25) y prueba todos los desplazamientos si se desconoce la clave.",
     {"operation": "encode", "text": "Hola", "shift": 3}, caesar_codec),
    ("citation_format", "Citas académicas APA/MLA", "Educación",
     "Formatea una referencia académica con autores, año, título y medio en estilo APA o MLA, con DOI o URL cuando se aportan.",
     {"authors": ["García, M."], "year": 2024, "title": "Redes neuronales",
      "outlet": "Revista XY", "type": "article", "style": "apa"}, citation_format),
    ("heart_rate_zones", "Zonas de frecuencia cardíaca", "Salud",
     "Determina las cinco zonas de frecuencia cardíaca según la edad con las fórmulas de Fox y Tanaka, y el objetivo por reserva si se indica el reposo.",
     {"age": 30, "resting_hr": 60}, heart_rate_zones),
    ("coordinate_convert", "Coordenadas DMS", "Utilidades",
     "Convierte coordenadas entre grados decimales y grados-minutos-segundos con su hemisferio (N/S/E/O), para latitud o longitud.",
     {"operation": "to_dms", "value": 40.7411, "axis": "lat"}, coordinate_convert),
]
