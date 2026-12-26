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

import re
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
    except (TypeError, ValueError):
        max_chars = 4000
    max_chars = max(500, min(max_chars, 10000))
    try:
        overlap = int(args.get("overlap", 200))
    except (TypeError, ValueError):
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
