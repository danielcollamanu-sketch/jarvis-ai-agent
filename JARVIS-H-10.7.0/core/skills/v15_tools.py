"""v15 toolset: 9 more deterministic skills, polished to perfection standard.

Same contract as v12-v14: executors take the args dict, return JSON-native
dicts and raise ValueError on invalid input. Descriptions are audited so no
skill text contains the tokenizer's canonical math token outside specialist
math tools (see the ranking-hijack regression test in test_119). Secret-looking
config values are masked in outputs, consistent with config_parse/env audit.
Nothing here touches filesystem, network or processes; moon phase values are
labelled approximate.
"""
from __future__ import annotations

import difflib
import math
import re
import textwrap
from datetime import datetime, timezone
from typing import Any

from core.skills.v14_tools import _mask_tree

_MAX_TEXT = 20_000
_BLOCKS = "▁▂▃▄▅▆▇█"


def _text(args: dict[str, Any], key: str, default: str = "", limit: int = _MAX_TEXT) -> str:
    value = args.get(key, default)
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"El campo «{key}» debe ser texto de hasta {limit} caracteres.")
    return value


def _required_text(args: dict[str, Any], key: str, limit: int = _MAX_TEXT) -> str:
    value = _text(args, key, "", limit)
    if not value.strip():
        raise ValueError(f"Falta el campo de texto «{key}».")
    return value


def _float_value(value: Any, key: str) -> float:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"El campo «{key}» debe contener solo números.")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"El campo «{key}» debe contener solo números.") from None
    if not math.isfinite(number):
        raise ValueError(f"El campo «{key}» debe contener números finitos.")
    return number


def _number_list(args: dict[str, Any], key: str = "values") -> list[float]:
    raw = args.get(key)
    if isinstance(raw, str):
        if len(raw) > _MAX_TEXT:
            raise ValueError(f"El campo «{key}» supera los {_MAX_TEXT} caracteres permitidos.")
        parts = [p for p in re.split(r"[,\s]+", raw.strip()) if p]
        values = [_float_value(p, key) for p in parts]
    elif isinstance(raw, list):
        values = [_float_value(item, key) for item in raw]
    else:
        raise ValueError(f"El campo «{key}» debe ser una lista de números o texto con números separados por comas/espacios.")
    if not values:
        raise ValueError(f"El campo «{key}» no contiene números.")
    if len(values) > 200:
        raise ValueError("Demasiados valores (máximo 200).")
    return values


# --------------------------------------------------------------------------- #
# Developer tools
# --------------------------------------------------------------------------- #
_HASH_LINE = re.compile(r"^([0-9a-f]{7,64})\s+(.*)$")
_DECORATIONS = re.compile(r"^\(([^)]+)\)\s*(.*)$")


def git_log_parse(args: dict[str, Any]) -> dict[str, Any]:
    """Parse `git log` output (classic or --oneline) into structured commits."""
    text = _required_text(args, "log_text")
    commits: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    in_message = False
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if line.startswith("commit "):
            current = {"hash": line[7:].strip()}
            commits.append(current)
            in_message = False
            continue
        match = _HASH_LINE.match(line)
        if match and not line.startswith(("Author:", "Date:")):
            rest = match.group(2).strip()
            entry: dict[str, Any] = {"hash": match.group(1)}
            decor = _DECORATIONS.match(rest)
            if decor:
                entry["decorations"] = decor.group(1)
                entry["subject"] = decor.group(2).strip()
            else:
                entry["subject"] = rest
            commits.append(entry)
            current = entry
            in_message = True
            continue
        if current is None:
            continue
        if line.startswith("Author:"):
            current["author"] = line[7:].strip()
        elif line.startswith("Date:"):
            current["date"] = line[5:].strip()
        elif not in_message and line.strip():
            current.setdefault("subject", line.strip())
            in_message = True
    for entry in commits:
        entry["short_hash"] = entry.get("hash", "")[:7]
        entry.setdefault("subject", "")
    truncated = len(commits) > 500
    return {"commits": commits[:500], "count": min(len(commits), 500), "truncated": truncated}


def yaml_pretty(args: dict[str, Any]) -> dict[str, Any]:
    """Reformat a YAML document (optional key sorting); secrets stay masked."""
    content = _required_text(args, "content")
    sort_keys = bool(args.get("sort_keys", False))
    try:
        import yaml
    except ImportError:
        raise ValueError("PyYAML no está disponible en este entorno.") from None
    try:
        data = yaml.safe_load(content)
    except yaml.YAMLError as exc:
        raise ValueError(f"YAML inválido: {exc}") from None
    stats = {"masked": 0, "keys": 0}
    masked = _mask_tree(data, stats)
    rendered = yaml.safe_dump(masked, allow_unicode=True, sort_keys=sort_keys,
                              default_flow_style=False, width=1000)
    return {"yaml": rendered.rstrip("\n"),
            "top_level_keys": list(data.keys()) if isinstance(data, dict) else [],
            "masked_values": stats["masked"], "sort_keys": sort_keys}


def word_diff(args: dict[str, Any]) -> dict[str, Any]:
    """Word-level diff: equal text plain, deletions [-like this-], insertions {+like this+}."""
    a = _required_text(args, "a", 5000)
    b = _required_text(args, "b", 5000)
    tokens_a = a.split()
    tokens_b = b.split()
    if len(tokens_a) > 2000 or len(tokens_b) > 2000:
        raise ValueError("Textos demasiado largos para el diff por palabras (máx. 2000 palabras).")
    matcher = difflib.SequenceMatcher(a=tokens_a, b=tokens_b, autojunk=False)
    segments: list[dict[str, Any]] = []
    marked: list[str] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            chunk = " ".join(tokens_a[i1:i2])
            segments.append({"type": "equal", "text": chunk})
            marked.append(chunk)
        if tag in ("delete", "replace") and i2 > i1:
            chunk = " ".join(tokens_a[i1:i2])
            segments.append({"type": "delete", "text": chunk})
            marked.append(f"[-{chunk}-]")
        if tag in ("insert", "replace") and j2 > j1:
            chunk = " ".join(tokens_b[j1:j2])
            segments.append({"type": "insert", "text": chunk})
            marked.append(f"{{+{chunk}+}}")
    return {"marked": " ".join(marked), "segments": segments,
            "similarity": round(matcher.ratio(), 4), "equal": tokens_a == tokens_b}


# --------------------------------------------------------------------------- #
# Data / format tools
# --------------------------------------------------------------------------- #
def sparkline(args: dict[str, Any]) -> dict[str, Any]:
    """Render a unicode sparkline from numbers, with min/max/average stats."""
    values = _number_list(args, "values")
    low, high = min(values), max(values)
    span = high - low
    chars = []
    for value in values:
        index = 3 if span == 0 else round((value - low) / span * 7)
        chars.append(_BLOCKS[max(0, min(7, index))])
    return {"sparkline": "".join(chars), "min": low, "max": high,
            "average": round(sum(values) / len(values), 4), "count": len(values)}


_IBAN_LENGTHS = {
    "AD": 24, "AE": 23, "AT": 20, "BE": 16, "CH": 21, "CZ": 24, "DE": 22,
    "DK": 18, "EE": 20, "ES": 24, "FI": 18, "FR": 27, "GB": 22, "GR": 27,
    "HR": 21, "HU": 28, "IE": 22, "IL": 23, "IS": 26, "IT": 27, "LT": 20,
    "LU": 20, "LV": 21, "MC": 27, "MT": 31, "NL": 18, "NO": 15, "PL": 28,
    "PT": 25, "QA": 29, "RO": 24, "SA": 24, "SE": 24, "SI": 19, "SK": 24,
    "SM": 27, "TR": 26,
}


def _iban_remainder(compact: str) -> int:
    rearranged = compact[4:] + compact[:4]
    remainder = 0
    for char in rearranged:
        digits = str(ord(char) - 55) if char.isalpha() else char
        for digit in digits:
            remainder = (remainder * 10 + int(digit)) % 97
    return remainder


def iban_tools(args: dict[str, Any]) -> dict[str, Any]:
    """Validate an IBAN (format, country length table, mod-97) and group it by 4."""
    operation = str(args.get("operation") or "validate").strip().lower()
    if operation not in ("validate", "format"):
        raise ValueError("«operation» debe ser «validate» o «format».")
    raw = _required_text(args, "iban", 64)
    compact = re.sub(r"\s+", "", raw).upper()
    formatted = " ".join(compact[i:i + 4] for i in range(0, len(compact), 4))
    format_ok = bool(re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", compact))
    country = compact[:2] if len(compact) >= 2 else ""
    expected = _IBAN_LENGTHS.get(country)
    length_ok = expected is None or len(compact) == expected
    remainder = _iban_remainder(compact) if format_ok else None
    result: dict[str, Any] = {
        "operation": operation,
        "valid": bool(format_ok and length_ok and remainder == 1),
        "iban": formatted,
        "country": country or None,
        "length": len(compact),
        "expected_length": expected,
        "check_digits": compact[2:4] if len(compact) >= 4 else None,
        "mod97_remainder": remainder,
    }
    if country and expected is None:
        result["note"] = "Longitud no verificada: país fuera de la tabla incluida; solo se comprobó el formato y el mod-97."
    return result


def phone_normalize(args: dict[str, Any]) -> dict[str, Any]:
    """Normalize a phone number toward E.164 and validate its basic shape."""
    raw = _required_text(args, "phone", 64)
    default_cc = str(args.get("default_country_code") or "").strip().lstrip("+")
    if default_cc and not default_cc.isdigit():
        raise ValueError("«default_country_code» debe contener solo dígitos (p. ej. 51 o 34).")
    cleaned = re.sub(r"[\s\-().]", "", raw)
    digits = re.sub(r"\D", "", cleaned)
    if not digits:
        raise ValueError("El teléfono no contiene dígitos.")
    if cleaned.startswith("+"):
        normalized = "+" + digits
        has_cc = True
    elif cleaned.startswith("00"):
        normalized = "+" + digits[2:]
        has_cc = True
    elif default_cc:
        national = digits.lstrip("0") or digits
        normalized = "+" + (digits if digits.startswith(default_cc) else default_cc + national)
        has_cc = True
    else:
        normalized = digits
        has_cc = False
    return {"input": raw, "normalized": normalized,
            "e164_valid": bool(re.fullmatch(r"\+[1-9]\d{7,14}", normalized)),
            "digits": digits, "has_country_code": has_cc}


# --------------------------------------------------------------------------- #
# Encoding / text layout
# --------------------------------------------------------------------------- #
def binary_codec(args: dict[str, Any]) -> dict[str, Any]:
    """Encode text as UTF-8 binary groups or decode 8-bit groups back to text."""
    mode = str(args.get("mode") or "encode").strip().lower()
    if mode == "encode":
        text = _required_text(args, "text", 5000)
        data = text.encode("utf-8")
        return {"mode": mode, "result": " ".join(format(b, "08b") for b in data), "bytes": len(data)}
    if mode == "decode":
        raw = _required_text(args, "text")
        compact = re.sub(r"\s+", "", raw)
        if not compact or len(compact) % 8 or any(c not in "01" for c in compact):
            raise ValueError("El binario debe ser grupos de 8 bits (0/1), separados por espacios si se desea.")
        data = bytes(int(compact[i:i + 8], 2) for i in range(0, len(compact), 8))
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            raise ValueError("Los bytes decodificados no forman UTF-8 válido.") from None
        return {"mode": mode, "result": text, "bytes": len(data)}
    raise ValueError("«mode» debe ser «encode» o «decode».")


def text_wrap(args: dict[str, Any]) -> dict[str, Any]:
    """Wrap text to a maximum line width, preserving blank lines between paragraphs."""
    text = _required_text(args, "text")
    width_raw = args.get("width", 80)
    if isinstance(width_raw, bool):
        raise ValueError("El campo «width» debe ser un entero entre 10 y 500.")
    try:
        width = int(width_raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise ValueError("El campo «width» debe ser un entero entre 10 y 500.") from None
    if not 10 <= width <= 500:
        raise ValueError("El campo «width» debe estar entre 10 y 500.")
    lines: list[str] = []
    for paragraph in text.split("\n"):
        if not paragraph.strip():
            lines.append("")
            continue
        lines.extend(textwrap.wrap(paragraph, width=width, break_long_words=True,
                                   break_on_hyphens=True))
    while lines and lines[-1] == "":
        lines.pop()
    return {"wrapped": "\n".join(lines), "width": width, "lines": len(lines)}


# --------------------------------------------------------------------------- #
# Astronomy (approximate, labelled)
# --------------------------------------------------------------------------- #
_SYNODIC_DAYS = 29.530588853
_NEW_MOON_EPOCH = datetime(2000, 1, 6, 18, 14, tzinfo=timezone.utc)
_PHASES_ES = ["Luna nueva", "Luna creciente", "Cuarto creciente", "Gibosa creciente",
              "Luna llena", "Gibosa menguante", "Cuarto menguante", "Luna menguante fina"]


def moon_phase(args: dict[str, Any]) -> dict[str, Any]:
    """Approximate moon phase for a date (synodic cycle from the 2000-01-06 new moon)."""
    raw = str(args.get("date") or args.get("datetime") or "").strip()
    if not raw or len(raw) > 30:
        raise ValueError("Falta «date» (YYYY-MM-DD o fecha-hora ISO 8601).")
    try:
        moment = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError("«date» debe ser una fecha válida (YYYY-MM-DD).") from None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    age = ((moment - _NEW_MOON_EPOCH).total_seconds() / 86400.0) % _SYNODIC_DAYS
    illumination = (1.0 - math.cos(2.0 * math.pi * age / _SYNODIC_DAYS)) / 2.0
    index = int((age / _SYNODIC_DAYS) * 8 + 0.5) % 8
    return {"date": moment.date().isoformat(), "age_days": round(age, 2),
            "illumination": round(illumination, 4),
            "illumination_percent": round(illumination * 100, 1),
            "phase": _PHASES_ES[index], "phase_index": index,
            "period_days": _SYNODIC_DAYS, "approximate": True}


V15_SKILL_SPECS: tuple[tuple[str, str, str, str, dict[str, Any], Any], ...] = (
    ("git_log_parse", "Parser de git log", "Desarrollo",
     "Convierte la salida de git log (clásico o --oneline) en commits estructurados con hash, autor, fecha y asunto.",
     {"log_text": "commit 0123abcd\nAuthor: Ana\nDate: 2026-12-26\n\n    Arregla el login\n"}, git_log_parse),
    ("yaml_pretty", "Formateador YAML", "Desarrollo",
     "Reformatea un documento YAML con sangría uniforme y orden de claves opcional; los valores secretos se enmascaran.",
     {"content": "b: 2\na: 1\ntoken: abc123\n", "sort_keys": True}, yaml_pretty),
    ("word_diff", "Diff por palabras", "Texto",
     "Compara dos textos palabra a palabra marcando lo eliminado [-así-] y lo insertado {+así+}, con ratio de similitud.",
     {"a": "la casa es grande", "b": "la casa es pequeña"}, word_diff),
    ("sparkline", "Sparkline", "Datos",
     "Dibuja una gráfica de línea compacta con bloques Unicode a partir de una lista de números, con mín/máx/media.",
     {"values": [3, 5, 2, 8, 6, 9, 4, 7]}, sparkline),
    ("iban_tools", "Validador IBAN", "Utilidades",
     "Valida un IBAN (formato, longitud por país y mod-97) y lo presenta en grupos de 4 caracteres.",
     {"iban": "ES91 2100 0418 4502 0005 1332", "operation": "validate"}, iban_tools),
    ("phone_normalize", "Normalizador telefónico", "Utilidades",
     "Normaliza un teléfono hacia formato E.164 con código de país por defecto opcional y valida su forma básica.",
     {"phone": "+34 612 345 678"}, phone_normalize),
    ("binary_codec", "Códec binario", "Codificación",
     "Convierte texto UTF-8 a grupos binarios de 8 bits y viceversa, validando la entrada.",
     {"text": "Hola", "mode": "encode"}, binary_codec),
    ("text_wrap", "Ajustador de líneas", "Texto",
     "Ajusta un texto a un ancho máximo de línea conservando los párrafos en blanco.",
     {"text": "Este es un párrafo largo que debe ajustarse a un ancho concreto de línea.", "width": 40}, text_wrap),
    ("moon_phase", "Fase lunar", "Utilidades",
     "Calcula la fase lunar aproximada de una fecha: edad en días, iluminación y nombre de la fase.",
     {"date": "2026-12-26"}, moon_phase),
)
