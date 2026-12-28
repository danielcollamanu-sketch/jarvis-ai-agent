"""Coder-agent tools replicated from the reference model (Qwen2.5-Coder).

Deterministic, side-effect-free helpers that mirror a code agent's toolbox
without executing untrusted code (supervised autonomy stays intact):
- js_syntax_check: brace/paren balance + structure counts for JS/TS snippets.
- code_scaffold: boilerplate skeletons (python function/class, FastAPI
  endpoint, HTML page, JS function) from a kind + name.
- text_sections: long-text sectioner with overlap for long-context work.

Executors raise ValueError on invalid input; SkillRegistry.run wraps them.
String inputs are bounded well under the registry's 20k-char field limit.
"""
from __future__ import annotations

import base64
import json
import re
from datetime import datetime, timezone
from typing import Any

_MAX_CODE_CHARS = 20_000
_MAX_TEXT_CHARS = 20_000


def _require_text(args: dict[str, Any], key: str, limit: int) -> str:
    value = args.get(key, "")
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"El campo «{key}» debe ser texto de hasta {limit} caracteres.")
    return value


# -------------------------------------------------------------- JS/TS check

def _strip_js_strings_comments(code: str) -> str:
    out: list[str] = []
    i, n = 0, len(code)
    state = ""  # '', "'", '"', '`', '//', '/*'
    while i < n:
        ch = code[i]
        nxt = code[i + 1] if i + 1 < n else ""
        if state == "":
            if ch in ("'", '"', "`"):
                state = ch
                out.append(" ")
            elif ch == "/" and nxt == "/":
                state = "//"
                out.append("  ")
                i += 2
                continue
            elif ch == "/" and nxt == "*":
                state = "/*"
                out.append("  ")
                i += 2
                continue
            else:
                out.append(ch)
        elif state in ("'", '"', "`"):
            if ch == "\\" and nxt:
                out.append("  ")
                i += 2
                continue
            out.append("\n" if ch == "\n" else " ")
            if ch == state:
                state = ""
        elif state == "//":
            out.append("\n" if ch == "\n" else " ")
            if ch == "\n":
                state = ""
        elif state == "/*":
            out.append("\n" if ch == "\n" else " ")
            if ch == "*" and nxt == "/":
                out.append(" ")
                state = ""
                i += 2
                continue
        i += 1
    if state in ("'", '"'):
        out.append("\n<unterminated-string>")
    return "".join(out)


def js_syntax_check(args: dict[str, Any]) -> dict[str, Any]:
    code = _require_text(args, "code", _MAX_CODE_CHARS)
    if not code.strip():
        raise ValueError("No se recibió código para validar.")
    problems: list[str] = []
    stripped = _strip_js_strings_comments(code)
    if "<unterminated-string>" in stripped:
        problems.append("cadena sin cerrar")
    pairs = {")": "(", "]": "[", "}": "{"}
    stack: list[tuple[str, int]] = []
    line = 1
    for ch in stripped:
        if ch == "\n":
            line += 1
        elif ch in "([{":
            stack.append((ch, line))
        elif ch in pairs:
            if not stack or stack[-1][0] != pairs[ch]:
                problems.append(f"cierre «{ch}» sin apertura en línea {line}")
                break
            stack.pop()
    if stack and not problems:
        opener, opened_line = stack[-1]
        problems.append(f"«{opener}» abierto en línea {opened_line} sin cerrar")
    counts = {
        "functions": len(re.findall(r"\bfunction\b|=>", code)),
        "declarations": len(re.findall(r"\b(?:const|let|var)\b", code)),
        "classes": len(re.findall(r"\bclass\b", code)),
        "imports": len(re.findall(r"\bimport\b|\brequire\s*\(", code)),
        "todos": len(re.findall(r"\b(?:TODO|FIXME|XXX)\b", code)),
    }
    return {"valid": not problems, "problems": problems, "lines": code.count("\n") + 1,
            **counts, "executed": False,
            "note": "Revisión estática de balance/estructura; no ejecuta el código."}


# ------------------------------------------------------------- code scaffold

def _identifier(name: Any, fallback: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]", "_", str(name or "")).strip("_")
    if not cleaned or cleaned[0].isdigit():
        cleaned = fallback
    return cleaned[:64]


_TEMPLATES = {
    "python_function": lambda n: (
        f'def {n}() -> None:\n    """{n}: describe aquí el objetivo."""\n'
        f"    raise NotImplementedError\n\n\n"
        f'if __name__ == "__main__":\n    {n}()\n'),
    "python_class": lambda n: (
        f'class {n}:\n    """{n}: describe aquí la responsabilidad de la clase."""\n\n'
        f"    def __init__(self) -> None:\n        pass\n\n"
        f"    def __repr__(self) -> str:\n        return f\"{n}()\"\n"),
    "fastapi_endpoint": lambda n: (
        "from fastapi import APIRouter\n\n"
        f"router = APIRouter()\n\n\n"
        f'@router.get("/{n.strip(chr(95)).replace(chr(95), chr(45))}")\n'
        f"async def {n}():\n"
        f'    """TODO: implementa el endpoint."""\n'
        f'    return {{"message": "ok"}}\n'),
    "html_page": lambda n: (
        "<!DOCTYPE html>\n<html lang=\"es\">\n<head>\n<meta charset=\"utf-8\">\n"
        f"<title>{n}</title>\n</head>\n<body>\n<h1>{n}</h1>\n</body>\n</html>\n"),
    "js_function": lambda n: (
        f"export function {n}() {{\n  // TODO: implementa {n}.\n"
        f"  throw new Error('{n} no implementado');\n}}\n"),
}


def code_scaffold(args: dict[str, Any]) -> dict[str, Any]:
    kind = str(args.get("kind") or "").strip().lower()
    if kind not in _TEMPLATES:
        raise ValueError(f"Tipo no soportado. Usa uno de: {', '.join(sorted(_TEMPLATES))}.")
    fallback = "MiClase" if kind == "python_class" else "mi_funcion"
    name = _identifier(args.get("name"), fallback)
    if kind == "python_class":
        name = name[0].upper() + name[1:]
    language = {"python_function": "python", "python_class": "python",
                "fastapi_endpoint": "python", "html_page": "html",
                "js_function": "javascript"}[kind]
    return {"kind": kind, "name": name, "language": language,
            "code": _TEMPLATES[kind](name)}


# ------------------------------------------------------------- text sections

def text_sections(args: dict[str, Any]) -> dict[str, Any]:
    text = _require_text(args, "text", _MAX_TEXT_CHARS)
    if not text.strip():
        raise ValueError("No se recibió texto para seccionar.")
    try:
        max_chars = int(args.get("max_chars", 4000))
    except (TypeError, ValueError, OverflowError):
        max_chars = 4000
    max_chars = max(500, min(max_chars, 10000))
    try:
        overlap = int(args.get("overlap", 200))
    except (TypeError, ValueError, OverflowError):
        overlap = 200
    overlap = max(0, min(overlap, 1000))

    raw_sections: list[tuple[str, str]] = []
    title = "Introducción"
    buffer: list[str] = []
    for line in text.splitlines():
        heading = re.match(r"^#{1,6}\s+(.+?)\s*$", line)
        if heading:
            if buffer:
                raw_sections.append((title, "\n".join(buffer).strip()))
            title, buffer = heading.group(1).strip(), []
        else:
            buffer.append(line)
    if buffer:
        raw_sections.append((title, "\n".join(buffer).strip()))

    sections: list[dict[str, Any]] = []
    for sec_title, body in raw_sections:
        if not body:
            continue
        start = 0
        part = 1
        while start < len(body):
            chunk = body[start:start + max_chars]
            sections.append({
                "index": len(sections) + 1,
                "title": sec_title if part == 1 else f"{sec_title} (continúa)",
                "chars": len(chunk),
                "excerpt": chunk[:200].replace("\n", " "),
            })
            if start + max_chars >= len(body):
                break
            start += max_chars - overlap
            part += 1
    return {"section_count": len(sections), "total_chars": len(text),
            "max_chars_per_section": max_chars, "overlap": overlap,
            "sections": sections}


# ------------------------------------------------- v13: Qwen-style code tools

def git_diff_parse(args: dict[str, Any]) -> dict[str, Any]:
    diff = _require_text(args, "diff", 100_000)
    if not diff.strip():
        raise ValueError("No se recibió diff para analizar.")
    files: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    def new_file(path: str) -> dict[str, Any]:
        entry = {"path": path, "additions": 0, "deletions": 0, "hunks": 0, "binary": False}
        files.append(entry)
        return entry

    for line in diff.splitlines():
        if line.startswith("diff --git "):
            parts = line.split()
            path = parts[-1][2:] if len(parts) >= 2 and parts[-1].startswith("b/") else (parts[-1] if parts else "?")
            current = new_file(path)
        elif line.startswith("+++ "):
            path = line[4:].strip()
            path = path[2:] if path.startswith("b/") else path
            if current is None or current["path"] != path:
                current = new_file(path)
        elif line.startswith("--- "):
            if current is None:
                path = line[4:].strip()
                path = path[2:] if path.startswith("a/") else path
                current = new_file(path)
        elif line.startswith("@@"):
            if current is not None:
                current["hunks"] += 1
        elif line.startswith("Binary files"):
            if current is not None:
                current["binary"] = True
        elif line.startswith("+") and not line.startswith("+++"):
            if current is not None:
                current["additions"] += 1
        elif line.startswith("-") and not line.startswith("---"):
            if current is not None:
                current["deletions"] += 1
    return {"files_changed": len(files), "total_additions": sum(f["additions"] for f in files),
            "total_deletions": sum(f["deletions"] for f in files), "files": files}


def _b64url_decode(segment: str) -> bytes:
    padded = segment + "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii"))


def jwt_decode(args: dict[str, Any]) -> dict[str, Any]:
    token = _require_text(args, "token", 8000).strip()
    parts = token.split(".")
    if len(parts) != 3 or not parts[0] or not parts[1]:
        raise ValueError("Un JWT debe tener tres partes separadas por puntos: cabecera.payload.firma.")
    try:
        header = json.loads(_b64url_decode(parts[0]))
        payload = json.loads(_b64url_decode(parts[1]))
    except (ValueError, UnicodeDecodeError):
        raise ValueError("La cabecera o el payload del JWT no son JSON Base64url válido.") from None
    if not isinstance(header, dict) or not isinstance(payload, dict):
        raise ValueError("La cabecera y el payload del JWT deben ser objetos JSON.")
    notes: list[str] = []
    times: dict[str, str] = {}
    for claim in ("exp", "iat", "nbf"):
        value = payload.get(claim)
        if isinstance(value, (int, float)):
            try:
                times[claim] = datetime.fromtimestamp(value, tz=timezone.utc).isoformat()
            except (OverflowError, OSError, ValueError):
                pass
    signature = parts[2]
    return {"header": header, "payload": payload, "times_utc": times,
            "signature_present": bool(signature), "signature_length": len(signature),
            "signature_masked": (signature[:8] + "…") if signature else "",
            "warnings": ["La firma NO se ha verificado: este análisis es solo estructural. "
                         "No confíes en el contenido sin validar la firma con la clave/clave pública correcta."] + notes}


_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)?$")
_SQL_OPS = {"=", "!=", "<>", "<", ">", "<=", ">=", "LIKE", "IN", "IS NULL", "IS NOT NULL"}


def sql_query_builder(args: dict[str, Any]) -> dict[str, Any]:
    table = str(args.get("table") or "").strip()
    if not _IDENT_RE.fullmatch(table):
        raise ValueError("La tabla debe ser un identificador válido (nombre o esquema.tabla).")
    columns = args.get("columns") or ["*"]
    if not isinstance(columns, list) or not columns or len(columns) > 100:
        raise ValueError("«columns» debe ser una lista de 1 a 100 columnas.")
    for column in columns:
        if column != "*" and not _IDENT_RE.fullmatch(str(column)):
            raise ValueError(f"Columna no válida: {column!r}. Solo identificadores [A-Za-z_][A-Za-z0-9_]*.")
    where = args.get("where") or []
    if not isinstance(where, list) or len(where) > 20:
        raise ValueError("«where» debe ser una lista de hasta 20 condiciones.")
    clauses: list[str] = []
    params: list[Any] = []
    for condition in where:
        if not isinstance(condition, dict):
            raise ValueError("Cada condición de «where» debe ser un objeto {column, operator, value}.")
        column = str(condition.get("column") or "")
        if not _IDENT_RE.fullmatch(column):
            raise ValueError(f"Columna de filtro no válida: {column!r}.")
        operator = str(condition.get("operator") or "=").strip().upper()
        if operator not in _SQL_OPS:
            raise ValueError(f"Operador no permitido: {operator!r}. Permitidos: {sorted(_SQL_OPS)}.")
        if operator in {"IS NULL", "IS NOT NULL"}:
            clauses.append(f"{column} {operator}")
        elif operator == "IN":
            values = condition.get("value")
            if not isinstance(values, list) or not values or len(values) > 100:
                raise ValueError("IN requiere una lista «value» de 1 a 100 elementos.")
            clauses.append(f"{column} IN ({', '.join(['%s'] * len(values))})")
            params.extend(values)
        else:
            clauses.append(f"{column} {operator} %s")
            params.append(condition.get("value"))
    sql = f"SELECT {', '.join(str(c) for c in columns)} FROM {table}"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    order_by = args.get("order_by")
    if order_by:
        if not isinstance(order_by, dict):
            raise ValueError("«order_by» debe ser {column, direction}.")
        order_column = str(order_by.get("column") or "")
        if not _IDENT_RE.fullmatch(order_column):
            raise ValueError(f"Columna de ordenación no válida: {order_column!r}.")
        direction = str(order_by.get("direction") or "ASC").strip().upper()
        if direction not in {"ASC", "DESC"}:
            raise ValueError("La dirección debe ser ASC o DESC.")
        sql += f" ORDER BY {order_column} {direction}"
    limit = args.get("limit")
    if limit is not None:
        try:
            limit_int = int(limit)
        except (TypeError, ValueError):
            raise ValueError("«limit» debe ser un entero.") from None
        if not 1 <= limit_int <= 10000:
            raise ValueError("«limit» entre 1 y 10000.")
        sql += f" LIMIT {limit_int}"
    return {"sql": sql, "params": params, "placeholder_style": "%s (psycopg/DB-API)",
            "note": "Consulta parametrizada: los valores nunca se concatenan al SQL."}


_SECRET_NAME_RE = re.compile(r"(SECRET|TOKEN|PASSWORD|PASSWD|API_?KEY|PRIVATE)", re.IGNORECASE)


def env_file_audit(args: dict[str, Any]) -> dict[str, Any]:
    text = _require_text(args, "text", 100_000)
    entries: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    malformed: list[int] = []
    seen: dict[str, int] = {}
    for lineno, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        body = re.sub(r"^export\s+", "", line)
        if "=" not in body:
            malformed.append(lineno)
            continue
        key, _, value = body.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            malformed.append(lineno)
            continue
        seen[key] = seen.get(key, 0) + 1
        entries.append({"key": key, "has_value": bool(value), "length": len(value),
                        "masked": ("********" if value else "")})
        if not value:
            issues.append({"key": key, "issue": "valor vacío"})
        elif _SECRET_NAME_RE.search(key) and len(value) < 16:
            issues.append({"key": key, "issue": "valor corto para un nombre secreto (<16 caracteres)"})
    duplicates = sorted(key for key, count in seen.items() if count > 1)
    return {"count": len(entries), "entries": entries, "duplicates": duplicates,
            "issues": issues, "malformed_lines": malformed,
            "note": "Los valores nunca se devuelven: solo longitudes y máscaras."}


def function_extract(args: dict[str, Any]) -> dict[str, Any]:
    import ast as _ast
    code = _require_text(args, "code", 100_000)
    name = str(args.get("name") or "").strip()
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        raise ValueError("«name» debe ser un identificador válido.")
    language = str(args.get("language") or "auto").strip().lower()
    lines = code.splitlines()
    if language in {"auto", "python"}:
        try:
            tree = _ast.parse(code)
        except SyntaxError:
            tree = None
        if tree is not None:
            available = []
            for node in _ast.walk(tree):
                if isinstance(node, (_ast.FunctionDef, _ast.AsyncFunctionDef)):
                    available.append(node.name)
                    if node.name == name:
                        source = "\n".join(lines[node.lineno - 1:node.end_lineno])
                        return {"found": True, "language": "python", "name": name,
                                "start_line": node.lineno, "end_line": node.end_lineno,
                                "source": source[:8000]}
            if language == "python":
                return {"found": False, "language": "python", "name": name,
                        "available_functions": sorted(set(available))[:50]}
    if language in {"auto", "javascript"}:
        pattern = re.compile(rf"(?:function\s+{re.escape(name)}\s*\(|(?:const|let|var)\s+{re.escape(name)}\s*=\s*(?:async\s+)?(?:function\s*)?\()")
        match = pattern.search(code)
        if match:
            brace = code.find("{", match.start())
            if brace != -1:
                depth, index = 0, brace
                while index < len(code):
                    if code[index] == "{":
                        depth += 1
                    elif code[index] == "}":
                        depth -= 1
                        if depth == 0:
                            break
                    index += 1
                start_line = code.count("\n", 0, match.start()) + 1
                end_line = code.count("\n", 0, index) + 1
                return {"found": True, "language": "javascript", "name": name,
                        "start_line": start_line, "end_line": end_line,
                        "source": code[match.start():index + 1][:8000]}
        if language == "javascript":
            return {"found": False, "language": "javascript", "name": name, "available_functions": []}
    return {"found": False, "language": language, "name": name, "available_functions": []}


_HTTP_STATUS = {
    100: ("Continue", "Petición inicial recibida; el cliente debe continuar."),
    101: ("Switching Protocols", "Cambio de protocolo aceptado."),
    200: ("OK", "La petición tuvo éxito."),
    201: ("Created", "Recurso creado correctamente."),
    202: ("Accepted", "Petición aceptada pero aún sin procesar."),
    204: ("No Content", "Éxito sin contenido en la respuesta."),
    206: ("Partial Content", "Respuesta parcial (rangos)."),
    301: ("Moved Permanently", "El recurso se movió de forma permanente."),
    302: ("Found", "Redirección temporal a otra URL."),
    304: ("Not Modified", "Sin cambios desde la versión cacheada."),
    307: ("Temporary Redirect", "Redirección temporal conservando el método."),
    308: ("Permanent Redirect", "Redirección permanente conservando el método."),
    400: ("Bad Request", "La petición es inválida o mal formada."),
    401: ("Unauthorized", "Falta autenticación válida."),
    403: ("Forbidden", "Autenticado pero sin permiso."),
    404: ("Not Found", "Recurso no encontrado."),
    405: ("Method Not Allowed", "Método no permitido para este recurso."),
    408: ("Request Timeout", "El servidor agotó el tiempo de espera."),
    409: ("Conflict", "Conflicto con el estado actual del recurso."),
    410: ("Gone", "El recurso ya no existe."),
    422: ("Unprocessable Content", "Datos sintácticamente válidos pero semánticamente incorrectos."),
    429: ("Too Many Requests", "Límite de peticiones alcanzado (rate limit)."),
    500: ("Internal Server Error", "Error interno del servidor."),
    501: ("Not Implemented", "Funcionalidad no implementada."),
    502: ("Bad Gateway", "Respuesta inválida desde un servidor upstream."),
    503: ("Service Unavailable", "Servicio temporalmente no disponible."),
    504: ("Gateway Timeout", "El servidor upstream no respondió a tiempo."),
}


def http_status_info(args: dict[str, Any]) -> dict[str, Any]:
    try:
        code = int(args.get("code"))
    except (TypeError, ValueError, OverflowError):
        raise ValueError("«code» debe ser un código HTTP entero (100–599).") from None
    if not 100 <= code <= 599:
        raise ValueError("«code» debe estar entre 100 y 599.")
    name, description = _HTTP_STATUS.get(code, ("Código no catalogado", ""))
    klass = f"{code // 100}xx"
    class_names = {"1xx": "informativo", "2xx": "éxito", "3xx": "redirección", "4xx": "error del cliente", "5xx": "error del servidor"}
    return {"code": code, "name": name, "class": klass, "category": class_names.get(klass, ""),
            "description": description or f"Respuesta {klass} ({class_names.get(klass, '')}).",
            "retriable": code in {408, 429} or code >= 500}


def uuid_parse(args: dict[str, Any]) -> dict[str, Any]:
    import uuid as _uuid
    raw = _require_text(args, "value", 64).strip()
    try:
        parsed = _uuid.UUID(raw)
    except (ValueError, TypeError, AttributeError):
        raise ValueError(f"UUID no válido: {raw!r}.") from None
    result: dict[str, Any] = {"valid": True, "canonical": str(parsed), "hex": parsed.hex,
                             "version": parsed.version, "variant": str(parsed.variant),
                             "is_nil": parsed.int == 0, "is_max": parsed.int == (1 << 128) - 1}
    if parsed.version == 1:
        epoch_offset = 12219292800  # segundos entre 1582-10-15 y 1970-01-01
        unix_seconds = parsed.time // 10_000_000 - epoch_offset
        try:
            result["timestamp_utc"] = datetime.fromtimestamp(unix_seconds, tz=timezone.utc).isoformat()
        except (OverflowError, OSError, ValueError):
            pass
        result["timestamp_100ns"] = parsed.time
    return result


def markdown_to_text(args: dict[str, Any]) -> dict[str, Any]:
    text = _require_text(args, "text", 100_000)
    keep_urls = bool(args.get("keep_urls", True))
    out_lines: list[str] = []
    in_fence = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            out_lines.append(line)
            continue
        rendered = line
        rendered = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)",
                          lambda m: f"{m.group(1)} ({m.group(2)})" if keep_urls and m.group(2) else m.group(1),
                          rendered)
        rendered = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)",
                          lambda m: f"{m.group(1)} ({m.group(2)})" if keep_urls else m.group(1),
                          rendered)
        rendered = re.sub(r"^#{1,6}\s+", "", rendered)
        rendered = re.sub(r"^>\s?", "", rendered)
        rendered = re.sub(r"(\*\*|__)(.*?)\1", r"\2", rendered)
        rendered = re.sub(r"(?<!\w)([*_])(.+?)\1(?!\w)", r"\2", rendered)
        rendered = rendered.replace("`", "")
        rendered = re.sub(r"^\s*[-*+]\s+", "- ", rendered)
        out_lines.append(rendered)
    return {"result": "\n".join(out_lines), "chars_in": len(text),
            "chars_out": len("\n".join(out_lines))}

