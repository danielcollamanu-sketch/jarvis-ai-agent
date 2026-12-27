"""v18 toolset: regex_replace, timestamp_parse, json_yaml_convert.

Same contract as v12-v17: executors take the args dict, return JSON-native
dicts and raise ValueError on invalid input. regex_replace shares the
expansion_tools ReDoS guard (pattern_is_risky + run_bounded). The YAML/JSON
converter masks secret-looking values by default (house rule, like
config_parse/yaml_pretty) and only uses yaml.safe_load.
"""
from __future__ import annotations

import json
import math
import re
from datetime import date, datetime, time, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import yaml

from core.skills.expansion_tools import assert_pattern_safe, run_bounded
from core.skills.v14_tools import _mask_tree

_MAX_PATTERN = 1000
_MAX_TEXT = 20_000
_MAX_REPLACEMENT = 1_000
_MAX_INTERMEDIATE = 2_000_000
_MAX_CONVERT_TEXT = 30_000
_FLAG_MAP = {"i": re.IGNORECASE, "m": re.MULTILINE, "s": re.DOTALL, "x": re.VERBOSE}
_WEEKDAYS_ES = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


def _str_arg(args: dict[str, Any], key: str, limit: int, *, required: bool = True, default: str = "") -> str:
    value = args.get(key, default)
    if not isinstance(value, str) or len(value) > limit or (required and not value):
        raise ValueError(f"El campo «{key}» debe ser texto no vacío de hasta {limit} caracteres.")
    return value


# ---------------------------------------------------------------- regex_replace

def regex_replace(args: dict[str, Any]) -> dict[str, Any]:
    """Replace regex matches; replacement supports \\g<name>/\\1 backreferences."""
    pattern = _str_arg(args, "pattern", _MAX_PATTERN)
    text = _str_arg(args, "text", _MAX_TEXT, required=False)
    replacement = _str_arg(args, "replacement", _MAX_REPLACEMENT, required=False)
    flags_str = str(args.get("flags") or "").strip().lower()
    flags = 0
    for char in flags_str:
        if char not in _FLAG_MAP:
            raise ValueError(f"Flag no soportada: {char!r} (usa i, m, s, x).")
        flags |= _FLAG_MAP[char]
    count = args.get("count", 0)
    if isinstance(count, bool) or not isinstance(count, int) or not 0 <= count <= 10_000:
        raise ValueError("«count» debe ser un entero entre 0 (sin límite) y 10000.")
    if len(replacement) * max(count or len(text), 1) > _MAX_INTERMEDIATE:
        raise ValueError("La sustitución podría generar un texto demasiado grande; acorta el reemplazo o limita count.")
    assert_pattern_safe(pattern)
    try:
        compiled = re.compile(pattern, flags)
    except re.error as exc:
        raise ValueError(f"Expresión regular inválida: {exc.msg}.") from None

    def _do() -> tuple[str, int]:
        return compiled.subn(replacement, text, count=count)

    try:
        new_text, amount = run_bounded(_do, timeout=3.0)
    except re.error as exc:
        raise ValueError(f"Reemplazo inválido (¿backreference inexistente?): {exc.msg}.") from None
    truncated = len(new_text) > _MAX_TEXT
    return {"pattern": pattern, "flags": flags_str, "replacements": amount,
            "count_limit": count or "sin límite",
            "text": new_text[:_MAX_TEXT], "truncated": truncated,
            "original_length": len(text), "result_length": len(new_text)}


# --------------------------------------------------------------- timestamp_parse

_MS_THRESHOLD = 100_000_000_000  # |value| >= 1e11 is interpreted as milliseconds


def _epoch_to_dt(value: float) -> datetime:
    seconds = value / 1000.0 if abs(value) >= _MS_THRESHOLD else value
    try:
        return datetime.fromtimestamp(seconds, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        raise ValueError("El valor numérico está fuera del rango de fechas representable.") from None


def _parse_string(raw: str) -> tuple[datetime, bool]:
    """Return (datetime, assumed_utc)."""
    text = raw.strip()
    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?", text):
        return _epoch_to_dt(float(text)), False
    iso_text = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
    try:
        parsed = datetime.fromisoformat(iso_text)
    except ValueError:
        parsed = None
    if parsed is not None:
        return (parsed, False) if parsed.tzinfo else (parsed.replace(tzinfo=timezone.utc), True)
    try:
        parsed = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        parsed = None
    if parsed is not None:
        return (parsed, False) if parsed.tzinfo else (parsed.replace(tzinfo=timezone.utc), True)
    for fmt in ("%Y/%m/%d %H:%M:%S", "%Y/%m/%d %H:%M", "%Y/%m/%d",
                "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y",
                "%d-%m-%Y %H:%M:%S", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc), True
        except ValueError:
            continue
    raise ValueError(
        f"No se pudo interpretar la fecha: {raw[:40]!r}. Usa epoch (s o ms), ISO 8601, "
        "RFC 2822 o formatos como 2026/12/26 o 26/12/2026."
    )


def _relative_es(delta_seconds: float) -> str:
    total = int(delta_seconds)
    if abs(total) < 45:
        return "ahora mismo"
    prefix = "hace" if total >= 0 else "en"
    amount = abs(total)
    for secs, singular, plural in (
        (31_536_000, "año", "años"), (2_592_000, "mes", "meses"), (604_800, "semana", "semanas"),
        (86_400, "día", "días"), (3_600, "hora", "horas"), (60, "minuto", "minutos"), (1, "segundo", "segundos"),
    ):
        if amount >= secs:
            n = amount // secs
            return f"{prefix} {n} {singular if n == 1 else plural}"
    return "ahora mismo"


def timestamp_parse(args: dict[str, Any]) -> dict[str, Any]:
    raw = args.get("value")
    if raw is None or isinstance(raw, bool) or (isinstance(raw, str) and not raw.strip()):
        raise ValueError("El campo «value» es obligatorio (epoch, fecha ISO o texto de fecha).")
    assumed_utc = False
    if isinstance(raw, (int, float)):
        numeric = float(raw)
        if not math.isfinite(numeric):
            raise ValueError("El valor numérico debe ser finito.")
        moment = _epoch_to_dt(numeric)
    elif isinstance(raw, str):
        if len(raw) > 64:
            raise ValueError("El campo «value» supera los 64 caracteres.")
        moment, assumed_utc = _parse_string(raw)
    else:
        raise ValueError("«value» debe ser un número (epoch) o una cadena de fecha.")
    utc = moment.astimezone(timezone.utc)
    now = datetime.now(timezone.utc)
    delta = (utc - now).total_seconds()
    offset = moment.utcoffset()
    return {"input": str(raw)[:64], "iso_utc": utc.isoformat().replace("+00:00", "Z"),
            "unix_seconds": int(utc.timestamp()), "date": utc.date().isoformat(),
            "time": utc.strftime("%H:%M:%S"), "weekday": _WEEKDAYS_ES[utc.weekday()],
            "utc_offset_seconds": int(offset.total_seconds()) if offset is not None else 0,
            "assumed_utc": assumed_utc, "is_past": delta < 0, "relative": _relative_es(delta),
            "days_from_today": int((utc.date() - now.date()).days)}


# ------------------------------------------------------------- json_yaml_convert

def _normalize(node: Any) -> Any:
    """Make yaml-loaded data JSON-native (dates to ISO text, keys to str)."""
    if isinstance(node, dict):
        return {str(k): _normalize(v) for k, v in node.items()}
    if isinstance(node, (list, tuple)):
        return [_normalize(v) for v in node]
    if isinstance(node, (datetime, date, time)):
        return node.isoformat()
    if isinstance(node, (bytes, bytearray)):
        return bytes(node).decode("utf-8", errors="replace")
    if isinstance(node, float) and not math.isfinite(node):
        return str(node)  # .inf/.nan are not strict JSON
    return node


def json_yaml_convert(args: dict[str, Any]) -> dict[str, Any]:
    direction = str(args.get("direction") or "").strip().lower()
    aliases = {"yaml_to_json": "yaml_to_json", "to_json": "yaml_to_json",
               "json_to_yaml": "json_to_yaml", "to_yaml": "json_to_yaml"}
    if direction not in aliases:
        raise ValueError("«direction» debe ser «yaml_to_json» o «json_to_yaml».")
    direction = aliases[direction]
    text = _str_arg(args, "text", _MAX_CONVERT_TEXT)
    mask = args.get("mask_secrets", True)
    if not isinstance(mask, bool):
        raise ValueError("«mask_secrets» debe ser booleano.")
    stats = {"masked": 0, "keys": 0}
    if direction == "yaml_to_json":
        try:
            data = yaml.safe_load(text)
        except yaml.YAMLError as exc:
            raise ValueError(f"YAML no válido: {exc}") from None
        data = _normalize(data)
        if mask:
            data = _mask_tree(data, stats)
        out = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)
    else:
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"JSON no válido: {exc.msg} (línea {exc.lineno}).") from None
        if mask:
            data = _mask_tree(data, stats)
        out = yaml.safe_dump(data, allow_unicode=True, sort_keys=False, default_flow_style=False)
    truncated = len(out) > _MAX_CONVERT_TEXT
    return {"direction": direction, "result": out[:_MAX_CONVERT_TEXT], "truncated": truncated,
            "masked_values": stats["masked"], "mask_secrets": mask,
            "note": "Conversión estructural; los valores de claves con aspecto secreto se enmascaran salvo mask_secrets=false."}


V18_SKILL_SPECS: tuple[tuple[str, str, str, str, dict[str, Any], Any], ...] = (
    ("regex_replace", "Sustitución con regex", "Texto",
     "Sustituye coincidencias de un patrón regex (el reemplazo admite backreferences \\1), con flags i/m/s/x y límite count; rechaza patrones potencialmente costosos.",
     {"pattern": r"\b(\w+)@ejemplo\.com", "text": "escribe a ana@ejemplo.com o luis@ejemplo.com",
      "replacement": r"\1@correo.local", "flags": "i"}, regex_replace),
    ("timestamp_parse", "Intérprete de fechas y epochs", "Utilidades",
     "Interpreta un epoch en segundos o milisegundos o una fecha en texto (ISO 8601, RFC 2822, d/m/año) y devuelve ISO UTC, unix, día de semana y distancia al presente.",
     {"value": "2026-12-26"}, timestamp_parse),
    ("json_yaml_convert", "Conversor JSON a YAML", "Datos",
     "Convierte YAML a JSON y JSON a YAML con carga segura; enmascara los valores de claves con aspecto secreto salvo que se pase mask_secrets=false.",
     {"direction": "yaml_to_json", "text": "nombre: JARVIS\npuerto: 8000"}, json_yaml_convert),
)
