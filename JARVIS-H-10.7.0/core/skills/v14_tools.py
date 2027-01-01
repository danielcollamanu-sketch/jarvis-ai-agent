"""v14 toolset: 12 more deterministic, side-effect-free skills.

Same contract as v12/v13: every executor takes the args dict, returns a
JSON-native dict and raises ValueError on invalid input. Nothing here touches
the filesystem, network or processes. Config values whose key looks secret
are masked, never returned in clear text. Outputs are capped with explicit
counts so the registry payload limits are respected.
"""
from __future__ import annotations

import configparser
import csv
import io
import json
import math
import re
import tomllib
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

_MAX_TEXT = 20_000
_MASK = "••••••"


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


def _int_value(value: Any, key: str) -> int:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"El campo «{key}» debe ser un entero.")
    if isinstance(value, float):
        if not value.is_integer():
            raise ValueError(f"El campo «{key}» debe ser un entero.")
        return int(value)
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"El campo «{key}» debe ser un entero.") from None


def _int_arg(args: dict[str, Any], key: str, default: int | None = None,
             minimum: int | None = None, maximum: int | None = None) -> int:
    if key not in args or args.get(key) is None:
        if default is None:
            raise ValueError(f"Falta el campo entero «{key}».")
        value = default
    else:
        value = _int_value(args.get(key), key)
    if minimum is not None and value < minimum:
        raise ValueError(f"El campo «{key}» debe ser >= {minimum}.")
    if maximum is not None and value > maximum:
        raise ValueError(f"El campo «{key}» debe ser <= {maximum}.")
    return value


_STOPWORDS = frozenset("""
de la el en y a los del las un una unos unas con por para que es se su al lo como más pero sus le ya o
este esta estos estas ese esa eso porque entre cuando muy sin sobre también me hasta hay donde quien desde
todo todos nos durante uno les ni contra otros ante ellos esto antes algunos qué yo otro otra otras él tanto
muchos poco ella estar estas algunas algo nosotros mi mis te tu tus ellas os ello conmigo contigo
the a an and or but if then else when at by for with about against between into through during before after
above below to from up down in out on off over under again further once here there all any both each few
more most other some such no nor not only own same so than too very can will just should now i you he she
it we they me him her us them my your his its our their this that these those am is are was were be been
being have has had having do does did doing would could shall may might must as of
""".split())


# --------------------------------------------------------------------------- #
# Text tools
# --------------------------------------------------------------------------- #
def levenshtein_distance(args: dict[str, Any]) -> dict[str, Any]:
    """Classic edit distance (insert/delete/substitute) plus similarity ratio."""
    a = _required_text(args, "a", 2000)
    b = _required_text(args, "b", 2000)
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(
                previous[j] + 1,            # delete from a
                current[j - 1] + 1,         # insert into a
                previous[j - 1] + (0 if ca == cb else 1),  # substitute / keep
            ))
        previous = current
    distance = previous[-1]
    maxlen = max(len(a), len(b), 1)
    return {"a": a, "b": b, "distance": distance, "equal": a == b,
            "similarity": round(1.0 - distance / maxlen, 4),
            "lengths": {"a": len(a), "b": len(b)}}


def _fold(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")


def _identifier_words(text: str) -> list[str]:
    folded = _fold(text)
    folded = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", folded)
    folded = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", folded)
    return re.findall(r"[A-Za-z0-9]+", folded)


def case_convert(args: dict[str, Any]) -> dict[str, Any]:
    """Convert casing style: snake/kebab/camel/pascal identifiers or title/upper/lower/swap."""
    text = _required_text(args, "text", 5000)
    style = str(args.get("style") or "").strip().lower()
    valid = ("snake", "kebab", "camel", "pascal", "title", "upper", "lower", "swap")
    if style not in valid:
        raise ValueError(f"«style» debe ser uno de: {', '.join(valid)}.")
    if style in ("snake", "kebab", "camel", "pascal"):
        words = _identifier_words(text)
        if not words:
            raise ValueError("El texto no contiene palabras utilizables para un identificador.")
        low = [w.lower() for w in words]
        if style == "snake":
            result = "_".join(low)
        elif style == "kebab":
            result = "-".join(low)
        elif style == "camel":
            result = low[0] + "".join(w.capitalize() for w in low[1:])
        else:
            result = "".join(w.capitalize() for w in low)
    elif style == "title":
        result = text.title()
    elif style == "upper":
        result = text.upper()
    elif style == "lower":
        result = text.lower()
    else:
        result = text.swapcase()
    return {"text": text, "style": style, "result": result}


def summarize_text(args: dict[str, Any]) -> dict[str, Any]:
    """Extractive summary: ranks sentences by stopword-filtered word frequency."""
    text = _required_text(args, "text")
    focus_terms = set(re.findall(r"[a-záéíóúñ]+", str(args.get("focus") or "").lower()))
    count = _int_arg(args, "sentences", 3, 1, 10)
    words = re.findall(r"[a-záéíóúñü0-9]+", text.lower())
    freq = Counter(w for w in words if len(w) > 1 and w not in _STOPWORDS)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", text.strip()) if s.strip()]
    if not sentences:
        raise ValueError("El texto no contiene frases.")
    scored: list[tuple[int, float, str]] = []
    for idx, sentence in enumerate(sentences):
        toks = re.findall(r"[a-záéíóúñü0-9]+", sentence.lower())
        score = sum(freq.get(t, 0) for t in toks) / math.sqrt(max(1, len(toks)))
        if focus_terms:
            score += 2.0 * sum(1 for t in toks if t in focus_terms)
        scored.append((idx, score, sentence))
    chosen_idx = sorted(i for i, _, _ in sorted(scored, key=lambda r: (-r[1], r[0]))[:count])
    summary = " ".join(sentences[i] for i in chosen_idx)
    return {"summary": summary,
            "sentences_total": len(sentences),
            "sentences_selected": len(chosen_idx),
            "keywords": [{"word": w, "count": c} for w, c in freq.most_common(8)],
            "compression_ratio": round(len(summary) / max(1, len(text)), 3),
            "focus_terms": sorted(focus_terms)}


# --------------------------------------------------------------------------- #
# Data / config tools
# --------------------------------------------------------------------------- #
_SECRET_SEGMENTS = frozenset({
    "password", "passwd", "pwd", "secret", "token", "key", "apikey",
    "credential", "credentials", "auth", "private", "session",
})


def _is_secret_key(key: str) -> bool:
    segments = {seg for seg in re.split(r"[^a-z0-9]+", _fold(key).lower()) if seg}
    return bool(segments & _SECRET_SEGMENTS)


def _mask_tree(node: Any, stats: dict[str, int]) -> Any:
    if isinstance(node, dict):
        out: dict[str, Any] = {}
        for key, value in node.items():
            if _is_secret_key(str(key)) and isinstance(value, (str, int, float)):
                out[key] = _MASK
                stats["masked"] += 1
                stats["keys"] += 1
            elif isinstance(value, dict):
                stats["keys"] += 1
                out[key] = _mask_tree(value, stats)
            else:
                stats["keys"] += 1
                out[key] = _mask_tree(value, stats)
        return out
    if isinstance(node, list):
        return [_mask_tree(item, stats) for item in node]
    return node


def config_parse(args: dict[str, Any]) -> dict[str, Any]:
    """Parse INI/TOML/YAML config; values under secret-looking keys are masked."""
    fmt = str(args.get("format") or "").strip().lower()
    content = _required_text(args, "content")
    data: Any
    if fmt == "toml":
        try:
            data = tomllib.loads(content)
        except tomllib.TOMLDecodeError as exc:
            raise ValueError(f"TOML inválido: {exc}") from None
    elif fmt == "ini":
        parser = configparser.ConfigParser(interpolation=None)
        parser.optionxform = str  # type: ignore[method-assign]
        try:
            parser.read_string(content)
        except configparser.Error as exc:
            raise ValueError(f"INI inválido: {exc}") from None
        data = {section: dict(parser.items(section)) for section in parser.sections()}
        if parser.defaults():
            data["DEFAULT"] = dict(parser.defaults())
    elif fmt == "yaml":
        try:
            import yaml
        except ImportError:
            raise ValueError("PyYAML no está disponible en este entorno; usa «ini» o «toml».") from None
        try:
            data = yaml.safe_load(content)
        except yaml.YAMLError as exc:
            raise ValueError(f"YAML inválido: {exc}") from None
    else:
        raise ValueError("El campo «format» debe ser «ini», «toml» o «yaml».")
    stats = {"masked": 0, "keys": 0}
    masked = _mask_tree(data, stats)
    top = list(data.keys()) if isinstance(data, dict) else []
    return {"format": fmt, "data": masked, "top_level_keys": top,
            "key_count": stats["keys"], "masked_values": stats["masked"]}


def json_to_csv(args: dict[str, Any]) -> dict[str, Any]:
    """Convert a JSON array of objects into CSV text (columns in first-seen order)."""
    raw = args.get("data")
    if isinstance(raw, str):
        if len(raw) > _MAX_TEXT:
            raise ValueError(f"«data» supera los {_MAX_TEXT} caracteres permitidos.")
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"JSON inválido en «data»: {exc}") from None
    if not isinstance(raw, list):
        raise ValueError("«data» debe ser una lista de objetos (o su JSON como texto).")
    if len(raw) > 1000:
        raise ValueError("Demasiadas filas (máximo 1000).")
    columns: list[str] = []
    for row in raw:
        if isinstance(row, dict):
            for key in row:
                if str(key) not in columns:
                    columns.append(str(key))
    if not columns and raw:
        columns = ["value"]
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    if columns:
        writer.writerow(columns)
        for row in raw:
            if isinstance(row, dict):
                cells = []
                for col in columns:
                    value = row.get(col, "")
                    if isinstance(value, (dict, list)):
                        value = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
                    cells.append(value)
                writer.writerow(cells)
            else:
                writer.writerow([row])
    csv_text = buffer.getvalue().strip("\n")
    return {"csv": csv_text, "rows": len(raw), "columns": columns}


def markdown_table(args: dict[str, Any]) -> dict[str, Any]:
    """Render a GitHub-flavored Markdown table from headers/rows JSON arrays."""
    headers = args.get("headers")
    rows = args.get("rows")
    if not isinstance(headers, list) or not headers or len(headers) > 50:
        raise ValueError("«headers» debe ser una lista de 1 a 50 columnas.")
    if not isinstance(rows, list) or len(rows) > 500:
        raise ValueError("«rows» debe ser una lista de hasta 500 filas.")
    align = args.get("align") or ["left"] * len(headers)
    if not isinstance(align, list) or len(align) != len(headers):
        raise ValueError("«align» debe tener una alineación por columna: left, center o right.")
    markers = {"left": "---", "center": ":--:", "right": "---:"}
    for item in align:
        if str(item).lower() not in markers:
            raise ValueError("«align» solo admite left, center o right.")

    def cell(value: Any) -> str:
        return str("" if value is None else value).replace("|", "\\|").replace("\n", " ").strip()

    lines = ["| " + " | ".join(cell(h) for h in headers) + " |",
             "| " + " | ".join(markers[str(a).lower()] for a in align) + " |"]
    for idx, row in enumerate(rows):
        if not isinstance(row, list) or len(row) != len(headers):
            raise ValueError(f"La fila {idx} debe tener exactamente {len(headers)} celdas.")
        lines.append("| " + " | ".join(cell(c) for c in row) + " |")
    return {"table": "\n".join(lines), "columns": len(headers), "rows": len(rows)}


# --------------------------------------------------------------------------- #
# Developer tools
# --------------------------------------------------------------------------- #
def xml_pretty(args: dict[str, Any]) -> dict[str, Any]:
    """Pretty-print XML and report basic structure stats, or the parse error."""
    raw = _required_text(args, "xml")
    indent = _int_arg(args, "indent", 2, 0, 8)
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ValueError(f"XML inválido: {exc}") from None
    tree = ET.ElementTree(root)
    ET.indent(tree, space=" " * indent)
    pretty = ET.tostring(root, encoding="unicode", short_empty_elements=True)

    def depth(elem: ET.Element) -> int:
        return 1 + max((depth(child) for child in elem), default=0)

    elements = list(root.iter())
    return {"xml": pretty, "root_tag": root.tag, "elements": len(elements),
            "attributes": sum(len(e.attrib) for e in elements), "max_depth": depth(root)}


_LOG_LEVELS = {"DEBUG": 10, "INFO": 20, "WARN": 30, "WARNING": 30, "ERROR": 40,
               "CRITICAL": 50, "FATAL": 50}
_LOG_CANONICAL = {"WARNING": "WARN", "FATAL": "CRITICAL"}


def log_filter(args: dict[str, Any]) -> dict[str, Any]:
    """Filter log lines by minimum level (lines without a level count as INFO)."""
    text = _required_text(args, "log_text")
    min_level = str(args.get("min_level") or "INFO").strip().upper()
    if min_level not in _LOG_LEVELS:
        raise ValueError(f"«min_level» debe ser uno de: {', '.join(sorted(set(_LOG_LEVELS)))}.")
    keyword = str(args.get("keyword") or "").lower()
    lines = text.splitlines()
    counts: Counter[str] = Counter()
    matched: list[str] = []
    for line in lines:
        found = re.search(r"\b(DEBUG|INFO|WARN|WARNING|ERROR|CRITICAL|FATAL)\b", line)
        level = _LOG_CANONICAL.get(found.group(1), found.group(1)) if found else "INFO"
        counts[level] += 1
        if _LOG_LEVELS[level] >= _LOG_LEVELS[min_level] and (not keyword or keyword in line.lower()):
            matched.append(line)
    return {"total_lines": len(lines), "matched": len(matched),
            "returned": matched[:100], "truncated": len(matched) > 100,
            "counts_by_level": dict(counts), "min_level": min_level}


def _is_prime(n: int) -> bool:
    if n < 2:
        return False
    small = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37)
    for p in small:
        if n % p == 0:
            return n == p
    d = n - 1
    r = 0
    while d % 2 == 0:
        d //= 2
        r += 1
    # Deterministic Miller-Rabin for n < 3.3e24 (first 13 prime bases).
    for a in small:
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(r - 1):
            x = (x * x) % n
            if x == n - 1:
                break
        else:
            return False
    return True


def integer_tools(args: dict[str, Any]) -> dict[str, Any]:
    """Primes, factorization, gcd/lcm, factorial and Fibonacci for integers."""
    operation = str(args.get("operation") or "").strip().lower()
    value = _int_arg(args, "value") if args.get("value") is not None else None
    if operation in ("is_prime", "factors", "next_prime", "prev_prime", "factorial", "fibonacci", "divisors"):
        if value is None:
            raise ValueError(f"La operación «{operation}» requiere «value».")
    elif operation == "gcd_lcm":
        if value is None or args.get("second_value") is None:
            raise ValueError("La operación «gcd_lcm» requiere «value» y «second_value».")
    else:
        raise ValueError("«operation» debe ser: is_prime, factors, next_prime, prev_prime, gcd_lcm, factorial, fibonacci o divisors.")
    assert value is not None
    if operation == "is_prime":
        if value >= 1 << 64:
            raise ValueError("«value» debe ser < 2^64 para la prueba determinista de primalidad.")
        return {"operation": operation, "value": value, "is_prime": _is_prime(value)}
    if operation == "factors":
        if value < 0 or value > 10**12:
            raise ValueError("«factors» admite valores entre 0 y 10^12.")
        remaining = value
        factorization: list[list[int]] = []
        p = 2
        while p * p <= remaining:
            if remaining % p == 0:
                exp = 0
                while remaining % p == 0:
                    remaining //= p
                    exp += 1
                factorization.append([p, exp])
            p = 3 if p == 2 else p + 2
        if remaining > 1:
            factorization.append([remaining, 1])
        flat = [prime for prime, exp in factorization for _ in range(exp)]
        return {"operation": operation, "value": value, "factorization": factorization, "factors": flat}
    if operation == "next_prime":
        candidate = value + 1
        if candidate < 2:
            candidate = 2
        while not _is_prime(candidate):
            candidate += 1 if candidate == 2 else 2
        return {"operation": operation, "value": value, "next_prime": candidate}
    if operation == "prev_prime":
        candidate = value - 1
        while candidate >= 2 and not _is_prime(candidate):
            candidate -= 1
        return {"operation": operation, "value": value,
                "prev_prime": candidate if candidate >= 2 else None}
    if operation == "gcd_lcm":
        second = _int_value(args.get("second_value"), "second_value")
        g = math.gcd(value, second)
        lcm = abs(value * second) // g if g else 0
        return {"operation": operation, "value": value, "second_value": second, "gcd": g, "lcm": lcm}
    if operation == "factorial":
        if value < 0 or value > 200:
            raise ValueError("«factorial» admite valores entre 0 y 200.")
        return {"operation": operation, "value": value, "factorial": math.factorial(value)}
    if operation == "divisors":
        if value < 1 or value > 10**12:
            raise ValueError("«divisors» admite valores entre 1 y 10^12.")
        small: list[int] = []
        large: list[int] = []
        d = 1
        while d * d <= value:
            if value % d == 0:
                small.append(d)
                if d * d != value:
                    large.append(value // d)
            d += 1
        divisors = small + large[::-1]
        return {"operation": operation, "value": value, "divisors": divisors,
                "count": len(divisors)}
    # fibonacci
    if value < 0 or value > 1000:
        raise ValueError("«fibonacci» admite entre 0 y 1000 términos.")
    terms = []
    a, b = 0, 1
    for _ in range(value):
        terms.append(a)
        a, b = b, a + b
    return {"operation": operation, "terms": terms, "count": len(terms)}


# --------------------------------------------------------------------------- #
# Date / time tools
# --------------------------------------------------------------------------- #
def _parse_date(value: Any, key: str) -> date:
    if not isinstance(value, str):
        raise ValueError(f"El campo «{key}» debe ser una fecha YYYY-MM-DD.")
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        raise ValueError(f"El campo «{key}» debe ser una fecha válida YYYY-MM-DD.") from None


def business_days(args: dict[str, Any]) -> dict[str, Any]:
    """Add business days to a date or count business days in (start, end]."""
    operation = str(args.get("operation") or "between").strip().lower()
    holidays_raw = args.get("holidays") or []
    if not isinstance(holidays_raw, list):
        raise ValueError("«holidays» debe ser una lista de fechas YYYY-MM-DD.")
    holidays = {_parse_date(item, "holidays") for item in holidays_raw}

    def is_business(day: date) -> bool:
        return day.weekday() < 5 and day not in holidays

    if operation == "add":
        start = _parse_date(args.get("date"), "date")
        days = _int_arg(args, "days", 0, -3650, 3650)
        result = start
        remaining = abs(days)
        step = timedelta(days=1 if days >= 0 else -1)
        guard = 0
        while remaining > 0:
            result += step
            guard += 1
            if guard > 20000:
                raise ValueError("El cálculo de días laborables superó el límite de seguridad.")
            if is_business(result):
                remaining -= 1
        return {"operation": "add", "start": start.isoformat(), "business_days": days,
                "result": result.isoformat(), "holidays_applied": len(holidays)}
    if operation == "between":
        start = _parse_date(args.get("start"), "start")
        end = _parse_date(args.get("end"), "end")
        sign = 1
        if end < start:
            start, end = end, start
            sign = -1
        count = weekend = holiday_hits = 0
        cursor = start
        while cursor < end:
            cursor += timedelta(days=1)
            if cursor in holidays and cursor.weekday() < 5:
                holiday_hits += 1
            elif cursor.weekday() >= 5:
                weekend += 1
            else:
                count += 1
        return {"operation": "between", "start": start.isoformat(), "end": end.isoformat(),
                "business_days": sign * count, "calendar_days": (end - start).days,
                "weekend_days": weekend, "holidays_in_range": holiday_hits,
                "holidays_applied": len(holidays)}
    raise ValueError("«operation» debe ser «add» o «between».")


def timezone_convert(args: dict[str, Any]) -> dict[str, Any]:
    """Convert a local datetime between IANA time zones (zoneinfo, stdlib)."""
    raw = _required_text(args, "datetime", 100)
    from_zone = str(args.get("from_zone") or "").strip()
    to_zone = str(args.get("to_zone") or "").strip()
    if not from_zone or not to_zone:
        raise ValueError("Faltan «from_zone» o «to_zone» (formato IANA, p. ej. America/Lima).")
    try:
        source_zone = ZoneInfo(from_zone)
        target_zone = ZoneInfo(to_zone)
    except (ZoneInfoNotFoundError, ValueError):
        bad = from_zone if from_zone else to_zone
        raise ValueError(f"Zona horaria desconocida: «{bad}». Usa nombres IANA (p. ej. America/Lima, Europe/Madrid, UTC).") from None
    try:
        moment = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError("«datetime» debe tener formato ISO 8601 (p. ej. 2026-12-26T15:30:00).") from None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=source_zone)
    converted = moment.astimezone(target_zone)
    dst = converted.dst()
    return {"input": raw, "from_zone": from_zone, "to_zone": to_zone,
            "converted": converted.isoformat(),
            "utc": moment.astimezone(timezone.utc).isoformat(),
            "utc_offset": converted.strftime("%z"),
            "is_dst": bool(dst and dst != timedelta(0))}


# --------------------------------------------------------------------------- #
# Cron description
# --------------------------------------------------------------------------- #
_MONTH_NAMES = {"JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
                "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12}
_MONTHS_ES = ["enero", "febrero", "marzo", "abril", "mayo", "junio",
              "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
_DOW_NAMES = {"SUN": 0, "MON": 1, "TUE": 2, "WED": 3, "THU": 4, "FRI": 5, "SAT": 6}
_DOW_ES = ["domingos", "lunes", "martes", "miércoles", "jueves", "viernes", "sábados"]


def _cron_value(token: str, lo: int, hi: int, names: dict[str, int] | None, field: str) -> int:
    upper = token.upper()
    if names and upper in names:
        return names[upper]
    if not upper.isdigit():
        raise ValueError(f"Campo {field}: valor inválido «{token}».")
    value = int(upper)
    if not lo <= value <= hi:
        raise ValueError(f"Campo {field}: {value} fuera de rango ({lo}-{hi}).")
    return value


def _parse_cron_field(raw: str, lo: int, hi: int, names: dict[str, int] | None, field: str) -> dict[str, Any]:
    if raw == "*":
        return {"raw": raw, "kind": "any", "items": []}
    items: list[dict[str, Any]] = []
    for part in raw.split(","):
        if not part:
            raise ValueError(f"Campo {field}: elemento vacío en «{raw}».")
        step = 1
        base = part
        if "/" in part:
            base, _, step_text = part.partition("/")
            if not step_text.isdigit() or int(step_text) < 1:
                raise ValueError(f"Campo {field}: paso inválido en «{part}».")
            step = int(step_text)
        if base == "*":
            items.append({"kind": "step_any", "step": step})
        elif "-" in base:
            left, _, right = base.partition("-")
            start_v = _cron_value(left, lo, hi, names, field)
            end_v = _cron_value(right, lo, hi, names, field)
            if field == "día de la semana":
                start_v, end_v = start_v % 7, end_v % 7
            if start_v > end_v:
                raise ValueError(f"Campo {field}: rango invertido en «{part}».")
            items.append({"kind": "range", "min": start_v, "max": end_v, "step": step})
        else:
            value = _cron_value(base, lo, hi, names, field)
            if field == "día de la semana":
                value %= 7
            items.append({"kind": "value", "value": value, "step": step})
    kind = items[0]["kind"] if len(items) == 1 else "list"
    return {"raw": raw, "kind": kind, "items": items}


def _cron_named_list(field: dict[str, Any], names_es: list[str], month: bool = False) -> str:
    parts: list[str] = []
    for item in field["items"]:
        if item["kind"] == "value":
            parts.append(names_es[item["value"] - 1] if month else names_es[item["value"]])
        elif item["kind"] == "range":
            lo_v = item["min"] - 1 if month else item["min"]
            hi_v = item["max"] - 1 if month else item["max"]
            parts.append(f"de {names_es[lo_v]} a {names_es[hi_v]}")
        elif item["kind"] == "step_any":
            parts.append(f"cada {item['step']}")
    return ", ".join(parts)


def cron_describe(args: dict[str, Any]) -> dict[str, Any]:
    """Describe a 5-field cron expression in Spanish and validate every field."""
    expression = _required_text(args, "expression", 200).strip()
    fields = expression.split()
    if len(fields) != 5:
        raise ValueError("La expresión cron debe tener 5 campos: minuto hora día-del-mes mes día-de-la-semana.")
    minute = _parse_cron_field(fields[0], 0, 59, None, "minuto")
    hour = _parse_cron_field(fields[1], 0, 23, None, "hora")
    dom = _parse_cron_field(fields[2], 1, 31, None, "día del mes")
    month = _parse_cron_field(fields[3], 1, 12, _MONTH_NAMES, "mes")
    dow = _parse_cron_field(fields[4], 0, 7, _DOW_NAMES, "día de la semana")

    clauses: list[str] = []
    if minute["kind"] == "any" and hour["kind"] == "any":
        clauses.append("cada minuto")
    elif hour["kind"] == "any":
        if minute["kind"] == "list" or (minute["kind"] == "value" and len(minute["items"]) == 1 and minute["items"][0]["kind"] == "value"):
            vals = ", ".join(str(i["value"]) for i in minute["items"] if i["kind"] == "value")
            clauses.append(f"en los minutos {vals} de cada hora")
        elif minute["items"] and minute["items"][0]["kind"] in ("step_any", "range"):
            item = minute["items"][0]
            clauses.append(f"cada {item['step']} minutos" if item["kind"] == "step_any"
                           else f"de los minutos {item['min']} a {item['max']} de cada hora")
        else:
            clauses.append("cada hora")
    else:
        if hour["kind"] == "value":
            clauses.append(f"a las {hour['items'][0]['value']:02d}")
        elif hour["kind"] == "list":
            vals = ", ".join(f"{i['value']:02d}" for i in hour["items"] if i["kind"] == "value")
            clauses.append(f"a las {vals}")
        elif hour["kind"] == "range":
            item = hour["items"][0]
            clauses.append(f"de las {item['min']:02d} a las {item['max']:02d}")
        elif hour["kind"] == "step_any":
            clauses.append(f"cada {hour['items'][0]['step']} horas")
        if minute["kind"] == "any":
            clauses.append("en punto")
        elif minute["kind"] == "value":
            clauses.append(f"y {minute['items'][0]['value']:02d} minutos")
        elif minute["kind"] == "list":
            vals = ", ".join(str(i["value"]) for i in minute["items"] if i["kind"] == "value")
            clauses.append(f"a los minutos {vals}")
        elif minute["items"] and minute["items"][0]["kind"] == "step_any":
            clauses.append(f"cada {minute['items'][0]['step']} minutos")
    if dom["kind"] != "any":
        if dom["kind"] == "value":
            clauses.append(f"el día {dom['items'][0]['value']} del mes")
        elif dom["kind"] == "list":
            vals = ", ".join(str(i["value"]) for i in dom["items"] if i["kind"] == "value")
            clauses.append(f"los días {vals} del mes")
        elif dom["kind"] == "range":
            item = dom["items"][0]
            clauses.append(f"del día {item['min']} al {item['max']} del mes")
        elif dom["kind"] == "step_any":
            clauses.append(f"cada {dom['items'][0]['step']} días")
    if month["kind"] != "any":
        clauses.append(f"en {_cron_named_list(month, _MONTHS_ES, month=True)}")
    if dow["kind"] != "any":
        clauses.append(f"los {_cron_named_list(dow, _DOW_ES)}")
    description = "Se ejecuta " + ", ".join(clauses) + "."
    note = None
    if dom["kind"] != "any" and dow["kind"] != "any":
        note = ("En cron clásico, cuando el día del mes y el día de la semana están "
                "restringidos, se aplica OR: basta que uno de los dos coincida.")
    return {"expression": expression, "description": description, "note": note,
            "fields": {"minute": fields[0], "hour": fields[1], "day_of_month": fields[2],
                       "month": fields[3], "day_of_week": fields[4]}}


V14_SKILL_SPECS: tuple[tuple[str, str, str, str, dict[str, Any], Any], ...] = (
    ("levenshtein_distance", "Distancia de Levenshtein", "Texto",
     "Distancia de edición entre dos textos y su ratio de similitud (determinista).",
     {"a": "casa", "b": "caza"}, levenshtein_distance),
    ("summarize_text", "Resumen extractivo de textos", "Texto",
     "Resume un texto eligiendo las frases más relevantes por frecuencia de palabras (sin IA generativa).",
     {"text": "El zorro come. El zorro rápido corre mucho. La casa es grande.", "sentences": 2}, summarize_text),
    ("case_convert", "Conversor de capitalización", "Texto",
     "Convierte un texto a snake_case, kebab-case, camelCase, PascalCase, Title, UPPER, lower o swapCase.",
     {"text": "Hola Mundo Bonito", "style": "snake"}, case_convert),
    ("config_parse", "Parser de configuración", "Desarrollo",
     "Parsea configuración INI, TOML o YAML y devuelve su estructura enmascarando los valores de claves secretas.",
     {"format": "toml", "content": "host = \"localhost\"\npassword = \"secreto\"\n"}, config_parse),
    ("timezone_convert", "Conversor de zonas horarias", "Productividad",
     "Convierte una fecha/hora local entre zonas horarias IANA con zoneinfo (incluye UTC y offset).",
     {"datetime": "2026-12-26T15:30:00", "from_zone": "America/Lima", "to_zone": "Europe/Madrid"}, timezone_convert),
    ("cron_describe", "Descriptor cron", "Desarrollo",
     "Explica en español qué hace una expresión cron de 5 campos y valida rangos (acepta nombres JAN-MON…).",
     {"expression": "0 9 * * MON-FRI"}, cron_describe),
    ("xml_pretty", "Formateador XML", "Desarrollo",
     "Formatea XML con sangría y reporta la etiqueta principal, el nº de elementos, atributos y profundidad; o el error de parseo.",
     {"xml": "<root><hijo attr=\"1\">texto</hijo></root>", "indent": 2}, xml_pretty),
    ("log_filter", "Filtro de logs", "Desarrollo",
     "Filtra líneas de log por nivel mínimo (DEBUG…CRITICAL) y palabra clave opcional; cuenta por nivel.",
     {"log_text": "INFO arranque\nERROR fallo grave\nDEBUG detalle", "min_level": "WARN"}, log_filter),
    ("integer_tools", "Herramientas de enteros", "Utilidades",
     "Primalidad determinista, factorización, siguiente/anterior primo, gcd/lcm, factorial y Fibonacci.",
     {"operation": "factors", "value": 60}, integer_tools),
    ("business_days", "Días laborables", "Productividad",
     "Añade días laborables a una fecha o cuenta los laborables entre dos fechas (admite festivos YYYY-MM-DD).",
     {"operation": "add", "date": "2026-12-24", "days": 2}, business_days),
    ("markdown_table", "Tabla Markdown", "Documentos",
     "Genera una tabla Markdown (GitHub) desde encabezados y filas, con alineación por columna.",
     {"headers": ["Nombre", "Edad"], "rows": [["Ana", 30], ["Luis", 25]]}, markdown_table),
    ("json_to_csv", "JSON a CSV", "Datos",
     "Convierte una lista JSON de objetos a texto CSV con las columnas en orden de aparición.",
     {"data": [{"nombre": "Ana", "edad": 30}]}, json_to_csv),
)
