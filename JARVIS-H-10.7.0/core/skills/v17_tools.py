"""v17 toolset: 6 complex, composite, deterministic skills.

Same contract as v12-v15: executors take the args dict, return JSON-native
dicts and raise ValueError on invalid input. These are deliberately more
complex than single-transform utilities: schema inference from samples,
group-by aggregation, PII redaction with checksum validation, log signature
clustering, full document assembly and a regex pattern explainer. Nothing
here touches the filesystem or network; descriptions avoid tokenizer
canonical-math synonyms (see the ranking tripwire in test_119).
"""
from __future__ import annotations

import ipaddress
import json
import math
import re
import urllib.parse  # noqa: F401  (kept for parity with sibling modules)
from collections import Counter
from typing import Any

from core.skills.expansion_tools import pattern_is_risky, run_bounded
from core.skills.v15_tools import _iban_remainder

_MAX_TEXT = 20_000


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


def _int_arg(args: dict[str, Any], key: str, default: int, minimum: int, maximum: int) -> int:
    raw = args.get(key, default)
    if isinstance(raw, bool):
        raise ValueError(f"El campo «{key}» debe ser un entero.")
    try:
        value = int(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise ValueError(f"El campo «{key}» debe ser un entero.") from None
    if not minimum <= value <= maximum:
        raise ValueError(f"El campo «{key}» debe estar entre {minimum} y {maximum}.")
    return value


# --------------------------------------------------------------------------- #
# JSON Schema inference
# --------------------------------------------------------------------------- #
def _json_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    return "object"


def _infer_schema(values: list[Any], depth: int = 0) -> dict[str, Any]:
    if depth > 6 or not values:
        return {}
    types = {_json_type(v) for v in values}
    if types <= {"integer", "number"} and "number" in types:
        types = {"number"}
    if len(types) > 1:
        return {"anyOf": [{"type": t} for t in sorted(types)]}
    kind = next(iter(types))
    schema: dict[str, Any] = {"type": kind}
    if kind == "object":
        keys: list[str] = []
        for value in values:
            for key in value:
                if key not in keys:
                    keys.append(str(key))
        schema["properties"] = {
            key: _infer_schema([v[key] for v in values if isinstance(v, dict) and key in v], depth + 1)
            for key in keys
        }
        required = [k for k in keys if all(isinstance(v, dict) and k in v for v in values)]
        if required:
            schema["required"] = required
    elif kind == "array":
        items = [item for v in values for item in v][:500]
        if items:
            schema["items"] = _infer_schema(items, depth + 1)
    elif kind in ("string", "integer", "number", "boolean"):
        distinct: list[Any] = []
        for value in values:
            if value not in distinct:
                distinct.append(value)
            if len(distinct) > 5:
                break
        if len(distinct) <= 5 and 3 <= len(values) and len(distinct) < len(values):
            schema["enum"] = distinct
        if kind in ("integer", "number"):
            schema["minimum"] = min(values)
            schema["maximum"] = max(values)
    return schema


def json_schema_generate(args: dict[str, Any]) -> dict[str, Any]:
    """Infer a JSON Schema (draft 2020-12) from example values."""
    raw = args.get("samples")
    if isinstance(raw, str):
        if len(raw) > _MAX_TEXT:
            raise ValueError(f"«samples» supera los {_MAX_TEXT} caracteres permitidos.")
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"JSON inválido en «samples»: {exc}") from None
    if not isinstance(raw, list) or not raw:
        raise ValueError("«samples» debe ser una lista no vacía de ejemplos JSON.")
    if len(raw) > 50:
        raise ValueError("Demasiadas muestras (máximo 50).")
    core = _infer_schema(raw)
    schema = {"$schema": "https://json-schema.org/draft/2020-12/schema", **core}
    return {"schema": schema, "samples_used": len(raw),
            "inferred_type": core.get("type", "anyOf")}


# --------------------------------------------------------------------------- #
# Table pivot (group-by aggregation)
# --------------------------------------------------------------------------- #
def table_pivot(args: dict[str, Any]) -> dict[str, Any]:
    """Group rows by a field and aggregate (count/sum/avg/min/max), with Markdown."""
    rows = args.get("rows")
    if not isinstance(rows, list) or not rows:
        raise ValueError("«rows» debe ser una lista no vacía de objetos.")
    if len(rows) > 1000:
        raise ValueError("Demasiadas filas (máximo 1000).")
    if not all(isinstance(r, dict) for r in rows):
        raise ValueError("«rows» debe ser una lista de objetos.")
    group_by = str(args.get("group_by") or "").strip()
    if not group_by:
        raise ValueError("Falta el campo «group_by».")
    aggregate = str(args.get("aggregate") or "count").strip().lower()
    if aggregate not in ("count", "sum", "avg", "min", "max"):
        raise ValueError("«aggregate» debe ser count, sum, avg, min o max.")
    value_field = str(args.get("value_field") or "").strip() or None
    if aggregate != "count" and not value_field:
        raise ValueError("«value_field» es obligatorio salvo con aggregate=count.")
    groups: dict[str, dict[str, Any]] = {}
    for row in rows:
        key = str(row.get(group_by, ""))
        bucket = groups.setdefault(key, {"count": 0, "values": []})
        bucket["count"] += 1
        if value_field:
            value = row.get(value_field)
            if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                bucket["values"].append(float(value))
    out: list[dict[str, Any]] = []
    for key in sorted(groups)[:100]:
        bucket = groups[key]
        vals = bucket["values"]
        if aggregate == "count":
            value: Any = bucket["count"]
        elif not vals:
            value = None
        elif aggregate == "sum":
            value = round(sum(vals), 4)
        elif aggregate == "avg":
            value = round(sum(vals) / len(vals), 4)
        elif aggregate == "min":
            value = min(vals)
        else:
            value = max(vals)
        out.append({"group": key, "value": value, "count": bucket["count"]})
    lines = [f"| {group_by} | {aggregate} | filas |", "| --- | ---: | ---: |"]
    for group in out:
        shown = "" if group["value"] is None else group["value"]
        lines.append(f"| {str(group['group']).replace('|', chr(92) + '|')} | {shown} | {group['count']} |")
    return {"groups": out, "group_count": len(groups), "returned": len(out),
            "aggregate": aggregate, "group_by": group_by, "markdown": "\n".join(lines)}


# --------------------------------------------------------------------------- #
# PII redaction
# --------------------------------------------------------------------------- #
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_URL_RE = re.compile(r"\b(?:https?://|www\.)[^\s<>\"']+")
_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,7}\b")
_CARD_RE = re.compile(r"\b(?:\d[ -]?){13,19}\d\b")
_PHONE_RE = re.compile(r"(?:\+\d{1,3}[\s.-]?)?(?:\d{3}[\s.-]?){2}\d{3}\b")
_DNI_RE = re.compile(r"\b(?:[XYZ]\d{7}|\d{8})[A-Z]\b")
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b")
_REDACT_TYPES = {"email", "phone", "credit_card", "url", "ip", "iban", "dni", "jwt"}
_DNI_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"


def _luhn_ok(digits: str) -> bool:
    total = 0
    alternate = False
    for char in reversed(digits):
        d = int(char)
        if alternate:
            d *= 2
            if d > 9:
                d -= 9
        total += d
        alternate = not alternate
    return total % 10 == 0


def _dni_ok(candidate: str) -> bool:
    """Spanish DNI/NIE checksum: (number mod 23) maps to the control letter."""
    text = candidate.strip().upper()
    if len(text) != 9:
        return False
    prefix, digits, letter = text[0], text[1:8], text[8]
    if prefix in "XYZ":
        number_text = str("XYZ".index(prefix)) + digits
    elif prefix.isdigit():
        number_text = prefix + digits
    else:
        return False
    if not number_text.isdigit():
        return False
    return _DNI_LETTERS[int(number_text) % 23] == letter


def _ip_ok(candidate: str) -> bool:
    try:
        ipaddress.ip_address(candidate)
        return True
    except ValueError:
        return False


def text_redact(args: dict[str, Any]) -> dict[str, Any]:
    """Mask personal-data patterns (IBAN/cards validated by checksum) with counts."""
    text = _required_text(args, "text")
    raw_types = args.get("types")
    if raw_types is None:
        types = set(_REDACT_TYPES)
    else:
        if not isinstance(raw_types, list):
            raise ValueError("«types» debe ser una lista de tipos a enmascarar.")
        types = {str(t).strip().lower() for t in raw_types}
        unknown = types - _REDACT_TYPES
        if unknown:
            raise ValueError(f"Tipos no soportados: {', '.join(sorted(unknown))}. Válidos: {', '.join(sorted(_REDACT_TYPES))}.")
        if not types:
            types = set(_REDACT_TYPES)
    counts = {t: 0 for t in sorted(types)}
    result = text

    if "dni" in types:
        def _dni_sub(match: re.Match[str]) -> str:
            if _dni_ok(match.group(0)):
                counts["dni"] += 1
                return "[REDACTED_DNI]"
            return match.group(0)
        result = _DNI_RE.sub(_dni_sub, result)
    if "jwt" in types:
        def _jwt_sub(match: re.Match[str]) -> str:
            counts["jwt"] += 1
            return "[REDACTED_JWT]"
        result = _JWT_RE.sub(_jwt_sub, result)
    if "iban" in types:
        def _iban_sub(match: re.Match[str]) -> str:
            compact = re.sub(r"\s+", "", match.group(0))
            if _iban_remainder(compact) == 1 and len(compact) >= 15:
                counts["iban"] += 1
                return "[REDACTED_IBAN]"
            return match.group(0)
        result = _IBAN_RE.sub(_iban_sub, result)
    if "credit_card" in types:
        def _card_sub(match: re.Match[str]) -> str:
            digits = re.sub(r"\D", "", match.group(0))
            if 13 <= len(digits) <= 19 and _luhn_ok(digits):
                counts["credit_card"] += 1
                return "[REDACTED_CARD]"
            return match.group(0)
        result = _CARD_RE.sub(_card_sub, result)
    if "email" in types:
        def _email_sub(match: re.Match[str]) -> str:
            counts["email"] += 1
            return "[REDACTED_EMAIL]"
        result = _EMAIL_RE.sub(_email_sub, result)
    if "url" in types:
        def _url_sub(match: re.Match[str]) -> str:
            counts["url"] += 1
            return "[REDACTED_URL]"
        result = _URL_RE.sub(_url_sub, result)
    if "ip" in types:
        def _ip_sub(match: re.Match[str]) -> str:
            if _ip_ok(match.group(0)):
                counts["ip"] += 1
                return "[REDACTED_IP]"
            return match.group(0)
        result = _IPV4_RE.sub(_ip_sub, result)
    if "phone" in types:
        def _phone_sub(match: re.Match[str]) -> str:
            counts["phone"] += 1
            return "[REDACTED_PHONE]"
        result = _PHONE_RE.sub(_phone_sub, result)
    return {"redacted": result, "counts": counts,
            "total_redacted": sum(counts.values()), "types_applied": sorted(types)}


# --------------------------------------------------------------------------- #
# Log analysis (signatures)
# --------------------------------------------------------------------------- #
_LOG_LEVEL_RE = re.compile(r"\b(DEBUG|INFO|WARN|WARNING|ERROR|CRITICAL|FATAL)\b")
_LOG_CANON = {"WARNING": "WARN", "FATAL": "CRITICAL"}
_TS_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}:\d{2})?\b")


def _signature(line: str) -> str:
    sig = _TS_RE.sub("<ts>", line)
    sig = re.sub(r"\b[0-9a-fA-F]{8,}\b", "<hex>", sig)
    sig = re.sub(r"\d+(?:[.,]\d+)?", "<n>", sig)
    sig = re.sub(r'"[^"]*"', "<str>", sig)
    sig = re.sub(r"'[^']*'", "<str>", sig)
    return re.sub(r"\s+", " ", sig).strip()[:160]


def log_analyze(args: dict[str, Any]) -> dict[str, Any]:
    """Cluster log lines into normalized signatures with level counts and time range."""
    text = _required_text(args, "log_text")
    top = _int_arg(args, "top", 10, 1, 50)
    lines = [ln for ln in text.splitlines() if ln.strip()]
    counts: Counter[str] = Counter()
    sig_counts: Counter[str] = Counter()
    sig_example: dict[str, str] = {}
    timestamps: list[str] = []
    for line in lines:
        found = _LOG_LEVEL_RE.search(line)
        level = _LOG_CANON.get(found.group(1), found.group(1)) if found else "INFO"
        counts[level] += 1
        ts = _TS_RE.search(line)
        if ts:
            timestamps.append(ts.group(0))
        sig = _signature(line)
        sig_counts[sig] += 1
        sig_example.setdefault(sig, line.strip()[:200])
    return {"total_lines": len(lines), "counts_by_level": dict(counts),
            "top_signatures": [{"signature": s, "count": c, "example": sig_example[s]}
                                for s, c in sig_counts.most_common(top)],
            "first_timestamp": timestamps[0] if timestamps else None,
            "last_timestamp": timestamps[-1] if timestamps else None}


# --------------------------------------------------------------------------- #
# Markdown report builder
# --------------------------------------------------------------------------- #
def markdown_report_builder(args: dict[str, Any]) -> dict[str, Any]:
    """Assemble a complete Markdown document: title, contents, sections, tables."""
    title = str(args.get("title") or "").strip()
    if not title or len(title) > 200:
        raise ValueError("El campo «title» es obligatorio (máx. 200 caracteres).")
    sections = args.get("sections")
    if not isinstance(sections, list) or not sections:
        raise ValueError("«sections» debe ser una lista no vacía de secciones.")
    if len(sections) > 30:
        raise ValueError("Demasiadas secciones (máximo 30).")
    blocks = [f"# {title}", ""]
    toc: list[str] = []
    body_blocks: list[str] = []
    words = len(title.split())
    for section in sections:
        if not isinstance(section, dict):
            raise ValueError("Cada sección debe ser un objeto con heading/body.")
        heading = str(section.get("heading") or "").strip()
        if not heading or len(heading) > 200:
            raise ValueError("Cada sección necesita un «heading» (máx. 200 caracteres).")
        anchor = re.sub(r"[^a-z0-9 ]", "", heading.lower()).strip().replace(" ", "-")
        toc.append(f"- [{heading}](#{anchor})")
        body_blocks.extend([f"## {heading}", ""])
        words += len(heading.split())
        body = str(section.get("body") or "").strip()
        if body:
            body_blocks.extend([body, ""])
            words += len(body.split())
        bullets = section.get("bullets") or []
        if not isinstance(bullets, list):
            raise ValueError("«bullets» debe ser una lista de textos.")
        for item in bullets[:50]:
            text_item = str(item).strip()
            body_blocks.append(f"- {text_item}")
            words += len(text_item.split())
        if bullets:
            body_blocks.append("")
        table = section.get("table")
        if table is not None:
            if not isinstance(table, dict):
                raise ValueError("«table» debe ser un objeto con headers y rows.")
            headers = table.get("headers")
            rows = table.get("rows") or []
            if not isinstance(headers, list) or not headers or len(headers) > 20:
                raise ValueError("La tabla necesita entre 1 y 20 columnas.")
            if not isinstance(rows, list) or len(rows) > 200:
                raise ValueError("La tabla admite hasta 200 filas.")
            def _cell(value: Any) -> str:
                return str("" if value is None else value).replace("|", "\\|").replace("\n", " ").strip()
            body_blocks.append("| " + " | ".join(_cell(h) for h in headers) + " |")
            body_blocks.append("| " + " | ".join("---" for _ in headers) + " |")
            for idx, row in enumerate(rows):
                if not isinstance(row, list) or len(row) != len(headers):
                    raise ValueError(f"La fila {idx} de la tabla debe tener {len(headers)} celdas.")
                body_blocks.append("| " + " | ".join(_cell(c) for c in row) + " |")
            body_blocks.append("")
    blocks.extend([*toc, "", *body_blocks])
    return {"markdown": "\n".join(blocks).strip(), "title": title,
            "sections": len(sections), "words": words}


# --------------------------------------------------------------------------- #
# Regex explainer
# --------------------------------------------------------------------------- #
_ESCAPE_MEANINGS = {
    "d": "un dígito (0-9)", "D": "un carácter que no es dígito",
    "w": "una letra, dígito o guión bajo", "W": "un carácter que no es de palabra",
    "s": "un espacio en blanco", "S": "un carácter que no es espacio",
    "b": "límite de palabra", "B": "no-límite de palabra",
    "n": "salto de línea", "t": "tabulación", "r": "retorno de carro",
}
_QUANTIFIERS = {"*": "cero o más veces", "+": "una o más veces", "?": "cero o una vez"}


def regex_explain(args: dict[str, Any]) -> dict[str, Any]:
    """Explain a regex pattern token by token in Spanish; optionally test a sample."""
    pattern = _required_text(args, "pattern", 300)
    try:
        compiled = re.compile(pattern)
    except re.error as exc:
        raise ValueError(f"Patrón inválido: {exc}") from None
    parts: list[dict[str, Any]] = []

    def add(token: str, meaning: str) -> None:
        parts.append({"token": token, "meaning": meaning})

    i = 0
    n = len(pattern)
    while i < n:
        ch = pattern[i]
        if ch == "\\":
            nxt = pattern[i + 1] if i + 1 < n else ""
            token = "\\" + nxt
            if nxt.isdigit():
                add(token, f"referencia al grupo {nxt}")
            else:
                add(token, _ESCAPE_MEANINGS.get(nxt, f"escape literal: {nxt or '(fin)'}"))
            i += 2
            continue
        if ch == "[":
            j = pattern.find("]", i + 1)
            if j == -1:
                add("[", "clase de caracteres sin cerrar")
                break
            cls = pattern[i:j + 1]
            negated = cls.startswith("[^")
            inner = cls[2:-1] if negated else cls[1:-1]
            add(cls, ("clase negada: cualquier carácter excepto " if negated else "clase: uno de ") + inner[:40])
            i = j + 1
            continue
        if ch == "(":
            add("(", "inicio de grupo")
            i += 1
            continue
        if ch == ")":
            add(")", "fin de grupo")
            i += 1
            continue
        if ch == "|":
            add("|", "alternativa (o)")
            i += 1
            continue
        if ch in _QUANTIFIERS:
            add(ch, _QUANTIFIERS[ch])
            i += 1
            continue
        if ch == "{":
            j = pattern.find("}", i + 1)
            inner = pattern[i + 1:j] if j > i else ""
            if j > i and inner and re.fullmatch(r"\d+(,\d*)?", inner):
                add(pattern[i:j + 1], f"repetir {inner} veces")
                i = j + 1
                continue
            add(ch, "llave literal")
            i += 1
            continue
        if ch == "^":
            add(ch, "inicio del texto o de la línea")
        elif ch == "$":
            add(ch, "fin del texto o de la línea")
        elif ch == ".":
            add(ch, "cualquier carácter (excepto salto de línea)")
        else:
            add(ch, f"carácter literal «{ch}»")
        i += 1
    result: dict[str, Any] = {
        "pattern": pattern, "explanations": parts, "parts": len(parts),
        "summary": " ".join(f"{p['token']} → {p['meaning']}" for p in parts),
    }
    sample = args.get("sample")
    if sample is not None:
        if not isinstance(sample, str) or len(sample) > 5000:
            raise ValueError("«sample» debe ser texto de hasta 5000 caracteres.")
        if pattern_is_risky(pattern):
            result["sample_matches"] = []
            result["sample_match_count"] = 0
            result["sample_skipped"] = "Patrón potencialmente costoso: no se ejecutó contra la muestra."
            return result
        matches = run_bounded(lambda: compiled.findall(sample), timeout=3.0)
        flat = [m if isinstance(m, str) else " | ".join(str(x) for x in m) for m in matches]
        result["sample_matches"] = flat[:20]
        result["sample_match_count"] = len(flat)
    return result


V17_SKILL_SPECS: tuple[tuple[str, str, str, str, dict[str, Any], Any], ...] = (
    ("json_schema_generate", "Generador de esquemas JSON", "Desarrollo",
     "Infiere un esquema JSON Schema desde muestras: tipos, propiedades, required, enum y mínimos/máximos.",
     {"samples": [{"name": "Ana", "age": 30}, {"name": "Luis", "age": 25}]}, json_schema_generate),
    ("table_pivot", "Pivot de tablas", "Datos",
     "Agrupa filas por un campo y agrega con count/sum/avg/min/max; devuelve grupos ordenados y tabla Markdown.",
     {"rows": [{"region": "norte", "amount": 10}, {"region": "norte", "amount": 5}, {"region": "sur", "amount": 7}],
      "group_by": "region", "aggregate": "sum", "value_field": "amount"}, table_pivot),
    ("text_redact", "Redactor de datos personales", "Seguridad",
     "Enmascara emails, URLs, IPs, teléfonos, tarjetas e IBANs (con validación de checksum) y cuenta por tipo.",
     {"text": "Escríbeme a ana@example.com o llama al +34 612 345 678. Tarjeta 4539 1488 0343 6467."}, text_redact),
    ("log_analyze", "Analizador de logs", "Desarrollo",
     "Agrupa líneas de log por firma normalizada (sin timestamps ni números), con conteo por nivel y rango temporal.",
     {"log_text": "2026-12-26T10:00:00 ERROR fallo de conexión 12\n2026-12-26T10:01:00 ERROR fallo de conexión 99\nINFO arranque ok", "top": 5}, log_analyze),
    ("markdown_report_builder", "Constructor de informes Markdown", "Documentos",
     "Ensambla un documento Markdown completo: título, índice enlazado, secciones con texto, viñetas y tablas.",
     {"title": "Informe semanal",
      "sections": [{"heading": "Resumen", "body": "Semana tranquila.", "bullets": ["Sin incidencias"]}]},
     markdown_report_builder),
    ("regex_explain", "Explicador de regex", "Desarrollo",
     "Explica un patrón regex token a token en español y, si das una muestra, lista sus coincidencias.",
     {"pattern": "^\\d{3}-\\d{4}$", "sample": "123-4567"}, regex_explain),
)
