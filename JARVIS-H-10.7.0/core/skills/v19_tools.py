"""v19 toolset: code_verify_loop, invoice_organizer, quiz_builder.

Inspired by the Opus 5.6 demos (write -> test -> fix loops, invoice
organization with duplicate alerts and pay-first ordering, quiz games),
but fully deterministic and side-effect free: code is analyzed statically
and NEVER executed (same rule as python_syntax_check/js_syntax_check).
Executors take the args dict, return JSON-native dicts and raise
ValueError on invalid input.
"""
from __future__ import annotations

import ast
import builtins
import re
from datetime import date
from typing import Any

_MAX_CODE = 20_000
_MAX_INVOICE_TEXT = 30_000
_MAX_INVOICES = 200
_MAX_QUESTIONS = 200
_AMOUNT_KEYWORDS = ("total", "importe", "amount", "monto", "precio")
_DUE_KEYWORDS = ("vence", "vencimiento", "pagar antes", "fecha límite", "fecha limite", "due")
_AMOUNT_RE = re.compile(r"([+-]?\d{1,3}(?:[.\s]\d{3})+(?:,\d{1,2})?|[+-]?\d+(?:[.,]\d+)?)")
_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4})\b")


def _str_arg(args: dict[str, Any], key: str, limit: int, *, required: bool = True, default: str = "") -> str:
    value = args.get(key, default)
    if not isinstance(value, str) or len(value) > limit or (required and not value):
        raise ValueError(f"El campo «{key}» debe ser texto no vacío de hasta {limit} caracteres.")
    return value


# ------------------------------------------------------------- code_verify_loop

def _syntax_hint_py(exc: SyntaxError) -> str:
    msg = str(getattr(exc, "msg", "") or "")
    if "expected ':'" in msg:
        return "Falta ':' al final de la línea que abre el bloque (if/for/while/def/class)."
    if "was never closed" in msg or "unexpected EOF" in msg or "eof in multi-line" in msg:
        return "Hay un paréntesis, llave o corchete sin cerrar: equilibra los delimitadores abiertos."
    if "expected an indented block" in msg or "unexpected indent" in msg or "unindent" in msg:
        return "Revisa la indentación: el cuerpo del bloque debe estar indentado de forma consistente."
    if "invalid syntax" in msg:
        return "Revisa la línea señalada: suele ser un '=' donde va '==', una coma de más o una palabra clave mal escrita."
    return f"Error de sintaxis ({msg}): corrige la línea indicada y vuelve a comprobar."


def _analyze_python(code: str, extra_defined: Any = None) -> dict[str, Any]:
    try:
        compile(code, "<jarvis-code-verify>", "exec")
    except SyntaxError as exc:
        fix = _syntax_hint_py(exc)
        return {"parsed": False, "assertions": 0, "functions": 0, "classes": 0,
                "defined_names": set(),
                "issues": [{"severity": "error", "kind": "syntax",
                            "message": f"{exc.msg} (línea {exc.lineno})", "fix": fix}]}
    tree = ast.parse(code)
    defined: set[str] = set(dir(builtins)) | set(extra_defined or ())
    imported: dict[str, int] = {}
    loads: set[str] = set()
    functions = classes = assertions = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            functions += 1
            defined.add(node.name)
        elif isinstance(node, ast.ClassDef):
            classes += 1
            defined.add(node.name)
        elif isinstance(node, ast.Assert):
            assertions += 1
        elif isinstance(node, ast.Name):
            if isinstance(node.ctx, ast.Store):
                defined.add(node.id)
            elif isinstance(node.ctx, ast.Load):
                loads.add(node.id)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                root = (alias.asname or alias.name).split(".")[0]
                imported[root] = node.lineno
                defined.add(root)
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name != "*":
                    imported[alias.asname or alias.name] = node.lineno
                    defined.add(alias.asname or alias.name)
        elif isinstance(node, ast.arg):
            defined.add(node.arg)
    issues: list[dict[str, Any]] = []
    for name in sorted(n for n in loads if n not in defined):
        issues.append({"severity": "warning", "kind": "possibly_undefined",
                       "message": f"«{name}» se usa pero no se define en el código (heurística).",
                       "fix": f"Define o importa «{name}» antes de usarlo."})
    for name, line in sorted(imported.items()):
        if name not in loads:
            issues.append({"severity": "warning", "kind": "unused_import",
                           "message": f"Import «{name}» (línea {line}) sin uso.",
                           "fix": f"Elimina el import de «{name}» o úsalo."})
    return {"parsed": True, "assertions": assertions, "functions": functions,
            "classes": classes, "issues": issues, "defined_names": defined}


def _analyze_js(code: str) -> dict[str, Any]:
    """Delimiter-balance scan that skips strings and comments (heuristic)."""
    pairs = {"(": ")", "[": "]", "{": "}"}
    closers = {v: k for k, v in pairs.items()}
    stack: list[tuple[str, int]] = []
    issues: list[dict[str, Any]] = []
    state: str | None = None  # None | quote char | "line" | "block"
    line = 1
    i = 0
    while i < len(code):
        ch = code[i]
        nxt = code[i + 1] if i + 1 < len(code) else ""
        if ch == "\n":
            line += 1
            if state == "line":
                state = None
        elif state in ("'", '"', "`"):
            if ch == "\\":
                i += 1
            elif ch == state:
                state = None
        elif state == "line":
            pass
        elif state == "block":
            if ch == "*" and nxt == "/":
                state = None
                i += 1
        elif ch == "/" and nxt == "/":
            state = "line"
            i += 1
        elif ch == "/" and nxt == "*":
            state = "block"
            i += 1
        elif ch in ("'", '"', "`"):
            state = ch
        elif ch in pairs:
            stack.append((ch, line))
        elif ch in closers:
            if not stack or stack[-1][0] != closers[ch]:
                issues.append({"severity": "error", "kind": "unbalanced",
                               "message": f"Cierre «{ch}» sin apertura en la línea {line}.",
                               "fix": "Equilibra los delimitadores: cada cierre necesita su apertura previa."})
                if stack:
                    stack.pop()
            else:
                stack.pop()
        i += 1
    for opener, ln in stack:
        issues.append({"severity": "error", "kind": "unbalanced",
                       "message": f"Apertura «{opener}» sin cierre (desde la línea {ln}).",
                       "fix": f"Cierra el «{opener}» abierto en la línea {ln} antes del final del archivo."})
    functions = len(re.findall(r"\bfunction\s+\w+|\bconst\s+\w+\s*=\s*(?:async\s*)?(?:function\b|\()", code))
    return {"parsed": not any(i["severity"] == "error" for i in issues),
            "assertions": 0, "functions": functions, "classes": 0, "issues": issues}


def code_verify_loop(args: dict[str, Any]) -> dict[str, Any]:
    """Static write->check->fix report (never executes the given code)."""
    code = _str_arg(args, "code", _MAX_CODE)
    language = str(args.get("language") or "").strip().lower()
    inferred = False
    if language in ("js", "javascript", "ts", "typescript"):
        lang = "javascript"
    elif language in ("py", "python"):
        lang = "python"
    elif language:
        raise ValueError("«language» debe ser «python» o «javascript».")
    else:
        inferred = True
        looks_js = bool(re.search(r"\b(console\.log|const\s|let\s|var\s|=>|function\s+\w+\s*\()", code))
        looks_py = bool(re.search(r"(?m)^\s*(def|class|from|import|print\s*\()", code))
        lang = "javascript" if looks_js and not looks_py else "python"
    tests_code = args.get("tests_code")
    if tests_code is not None and (not isinstance(tests_code, str) or len(tests_code) > _MAX_CODE):
        raise ValueError(f"«tests_code» debe ser texto de hasta {_MAX_CODE} caracteres.")
    analyze = _analyze_python if lang == "python" else _analyze_js
    report = analyze(code)
    test_assertions = 0
    test_issues: list[dict[str, Any]] = []
    if tests_code:
        treport = _analyze_python(tests_code, extra_defined=report.get("defined_names")) if lang == "python" else analyze(tests_code)
        test_issues = treport["issues"]
        if lang == "python":
            test_assertions = treport["assertions"]
        else:
            test_assertions = len(re.findall(r"\bassert\b", tests_code))
    issues = report["issues"] + [
        {**issue, "kind": f"tests:{issue['kind']}"} for issue in test_issues
    ]
    errors = [i for i in issues if i["severity"] == "error"]
    status = "needs_fixes" if errors else ("pass_with_warnings" if issues else "pass")
    suggestions: list[str] = []
    for issue in issues:
        if issue["fix"] not in suggestions:
            suggestions.append(issue["fix"])
    return {"language": lang, "inferred_language": inferred, "status": status,
            "parsed": report["parsed"], "functions": report["functions"],
            "classes": report["classes"], "assertions_in_tests": test_assertions,
            "issues": issues[:20], "issue_count": len(issues),
            "fix_suggestions": suggestions[:10],
            "next_action": ("Corrige los errores señalados y vuelve a comprobar (bucle escribe→prueba→corrige)."
                            if errors else
                            "Sin errores: puedes ejecutar tus propias pruebas sobre el código." if not issues else
                            "Revisa los avisos y vuelve a comprobar si quieres el veredicto limpio."),
            "executed": False,
            "note": "Análisis estático sin ejecutar el código (ni el tuyo ni el de pruebas)."}


# ------------------------------------------------------------- invoice_organizer

def _parse_amount_es(raw: Any) -> float | None:
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    text = str(raw).replace("\u00a0", " ").replace("€", " ").replace("$", " ").strip()
    text = re.sub(r"(?i)\b(eur|usd)\b", "", text).strip()
    if not text:
        return None
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def _parse_date_any(token: str) -> date | None:
    token = str(token).strip()
    try:
        return date.fromisoformat(token)
    except ValueError:
        pass
    m = re.fullmatch(r"(\d{1,2})[-/](\d{1,2})[-/](\d{2,4})", token)
    if not m:
        return None
    day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if year < 100:
        year += 2000 if year < 70 else 1900
    try:
        return date(day=day, month=month, year=year)
    except ValueError:
        return None


def _first_amount(text: str) -> float | None:
    m = _AMOUNT_RE.search(text)
    return _parse_amount_es(m.group(1)) if m else None


def _invoice_from_block(block: str, index: int) -> dict[str, Any]:
    lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
    concept = ""
    amount: float | None = None
    amount_line_idx = -1
    issue_date: date | None = None
    due_date: date | None = None
    for pos, line in enumerate(lines):
        low = line.lower()
        if any(k in low for k in _AMOUNT_KEYWORDS) and amount is None:
            candidate = _first_amount(line)
            if candidate is not None:
                amount = candidate
                amount_line_idx = pos
    for pos, line in enumerate(lines):
        low = line.lower()
        date_match = _DATE_RE.search(line)
        if date_match:
            found = _parse_date_any(date_match.group(1))
            if found is not None:
                if any(k in low for k in _DUE_KEYWORDS):
                    if due_date is None:
                        due_date = found
                elif issue_date is None:
                    issue_date = found
            continue
        if pos == amount_line_idx:
            continue
        if not concept:
            concept = re.sub(r"\s*([+-]?\d[\d.\s,]*)\s*(€|eur|usd|\$)?\s*$", "", line, flags=re.I).strip(" -:")
    if amount is None:
        for pos in range(len(lines) - 1, -1, -1):
            if _DATE_RE.search(lines[pos]):
                continue
            candidate = _first_amount(lines[pos])
            if candidate is not None:
                amount = candidate
                break
    return {"index": index, "concept": concept or f"(sin concepto #{index + 1})",
            "amount": round(amount, 2) if amount is not None else None,
            "date": issue_date.isoformat() if issue_date else None,
            "due_date": due_date.isoformat() if due_date else None}


def _invoice_from_dict(raw: dict[str, Any], index: int) -> dict[str, Any]:
    concept = str(raw.get("concept") or raw.get("concepto") or raw.get("description") or "").strip()
    amount = _parse_amount_es(raw.get("amount", raw.get("importe", raw.get("total"))))
    issue = _parse_date_any(str(raw.get("date") or raw.get("fecha") or ""))
    due = _parse_date_any(str(raw.get("due_date") or raw.get("vencimiento") or ""))
    return {"index": index, "concept": concept or f"(sin concepto #{index + 1})",
            "amount": round(amount, 2) if amount is not None else None,
            "date": issue.isoformat() if issue else None,
            "due_date": due.isoformat() if due else None}


def invoice_organizer(args: dict[str, Any]) -> dict[str, Any]:
    today_raw = args.get("today")
    today = _parse_date_any(str(today_raw)) if today_raw else date.today()
    if today is None:
        raise ValueError("«today» debe ser una fecha válida (YYYY-MM-DD).")
    invoices_text = args.get("invoices_text")
    raw_list = args.get("invoices")
    if invoices_text is not None:
        if not isinstance(invoices_text, str) or not invoices_text.strip() or len(invoices_text) > _MAX_INVOICE_TEXT:
            raise ValueError(f"«invoices_text» debe ser texto no vacío de hasta {_MAX_INVOICE_TEXT} caracteres.")
        blocks = [b for b in re.split(r"\n\s*\n", invoices_text.strip()) if b.strip()]
        invoices = [_invoice_from_block(b, i) for i, b in enumerate(blocks)]
    elif raw_list is not None:
        if not isinstance(raw_list, list) or not raw_list or len(raw_list) > _MAX_INVOICES:
            raise ValueError(f"«invoices» debe ser una lista de 1 a {_MAX_INVOICES} facturas.")
        invoices = []
        for i, raw in enumerate(raw_list):
            if not isinstance(raw, dict):
                raise ValueError(f"La factura {i + 1} no es un objeto.")
            invoices.append(_invoice_from_dict(raw, i))
    else:
        raise ValueError("Indica «invoices_text» o «invoices» (lista de objetos).")
    if len(invoices) > _MAX_INVOICES:
        raise ValueError(f"Máximo {_MAX_INVOICES} facturas por análisis.")
    # duplicates: same concept + amount + date
    groups: dict[tuple[str, str, str], list[int]] = {}
    for inv in invoices:
        key = (inv["concept"].strip().lower(), str(inv["amount"]), inv["date"] or inv["due_date"] or "")
        groups.setdefault(key, []).append(inv["index"])
    duplicates = []
    duplicate_extra_indexes: set[int] = set()
    for (concept, amount_s, date_s), idxs in groups.items():
        if len(idxs) > 1:
            duplicates.append({"concept": concept, "amount": amount_s, "date": date_s or None,
                               "indexes": idxs, "copies": len(idxs)})
            duplicate_extra_indexes.update(idxs[1:])
    for inv in invoices:
        due = _parse_date_any(inv["due_date"]) if inv["due_date"] else None
        inv["status"] = "VENCIDA" if due and due < today else ("Pendiente" if due else "Sin vencimiento")
    def _priority(inv: dict[str, Any]) -> tuple[int, str, int]:
        due = inv["due_date"] or ""
        if inv["status"] == "VENCIDA":
            return (0, due, inv["index"])
        if due:
            return (1, due, inv["index"])
        return (2, "", inv["index"])
    ordered = sorted(invoices, key=_priority)
    total = round(sum(i["amount"] for i in invoices if i["amount"] is not None), 2)
    unique_total = round(sum(i["amount"] for i in invoices
                             if i["amount"] is not None and i["index"] not in duplicate_extra_indexes), 2)
    overdue_total = round(sum(i["amount"] for i in invoices
                              if i["amount"] is not None and i["status"] == "VENCIDA"
                              and i["index"] not in duplicate_extra_indexes), 2)
    missing = [i["index"] for i in invoices if i["amount"] is None or i["concept"].startswith("(sin") or not i["date"]]
    table_lines = ["| # | Concepto | Fecha | Vencimiento | Importe | Estado |",
                   "|---|---|---|---|---|---|"]
    for inv in ordered:
        table_lines.append(
            f"| {inv['index'] + 1} | {inv['concept']} | {inv['date'] or '—'} | "
            f"{inv['due_date'] or '—'} | {inv['amount'] if inv['amount'] is not None else '—'} | {inv['status']} |"
        )
    return {"count": len(invoices), "today": today.isoformat(), "invoices": ordered,
            "duplicates": duplicates, "duplicate_groups": len(duplicates),
            "total_amount": total, "unique_total": unique_total,
            "overdue_amount_unique": overdue_total,
            "missing_fields_indexes": missing,
            "pay_first_index": ordered[0]["index"] if ordered else None,
            "markdown_table": "\n".join(table_lines),
            "note": "Orden de pago: vencidas primero (las más antiguas antes), luego por vencimiento próximo. "
                    "Los duplicados se marcan; unique_total los cuenta una sola vez."}


# ------------------------------------------------------------------ quiz_builder

_DIFF_ALIASES = {"easy": "easy", "facil": "easy", "fácil": "easy",
                 "medium": "medium", "media": "medium", "medio": "medium",
                 "hard": "hard", "dificil": "hard", "difícil": "hard"}
_DIFF_FACTOR = {"easy": 1, "medium": 2, "hard": 3}


def quiz_builder(args: dict[str, Any]) -> dict[str, Any]:
    title = _str_arg(args, "title", 120, required=False, default="Quiz") or "Quiz"
    raw_qs = args.get("questions")
    if not isinstance(raw_qs, list) or not 1 <= len(raw_qs) <= _MAX_QUESTIONS:
        raise ValueError(f"«questions» debe ser una lista de 1 a {_MAX_QUESTIONS} preguntas.")
    lives = args.get("lives", 3)
    if isinstance(lives, bool) or not isinstance(lives, int) or not 1 <= lives <= 9:
        raise ValueError("«lives» debe ser un entero entre 1 y 9.")
    points_base = args.get("points_per_correct", 100)
    if isinstance(points_base, bool) or not isinstance(points_base, int) or not 10 <= points_base <= 10_000:
        raise ValueError("«points_per_correct» debe ser un entero entre 10 y 10000.")
    total_n = len(raw_qs)
    questions: list[dict[str, Any]] = []
    warnings: list[str] = []
    seen: dict[str, int] = {}
    for i, raw in enumerate(raw_qs):
        if not isinstance(raw, dict):
            raise ValueError(f"La pregunta {i + 1} no es un objeto.")
        qtext = str(raw.get("question") or raw.get("pregunta") or "").strip()
        if not qtext:
            raise ValueError(f"La pregunta {i + 1} no tiene texto.")
        dup_key = qtext.lower()
        if dup_key in seen:
            warnings.append(f"Pregunta duplicada: la {i + 1} repite a la {seen[dup_key] + 1}.")
        seen[dup_key] = i
        options_raw = raw.get("options") or raw.get("opciones")
        if not isinstance(options_raw, list) or not 2 <= len(options_raw) <= 8:
            raise ValueError(f"La pregunta {i + 1} necesita entre 2 y 8 opciones.")
        options = [str(o).strip() for o in options_raw]
        if any(not o for o in options):
            raise ValueError(f"La pregunta {i + 1} tiene una opción vacía.")
        if len({o.lower() for o in options}) != len(options):
            warnings.append(f"Opciones duplicadas en la pregunta {i + 1}.")
        idx = raw.get("answer_index", raw.get("correct_index"))
        if idx is None:
            answer_text = str(raw.get("answer") or raw.get("correct") or "").strip().lower()
            matches = [j for j, o in enumerate(options) if o.lower() == answer_text]
            if len(matches) != 1:
                raise ValueError(f"La pregunta {i + 1}: «answer» no identifica una única opción.")
            idx = matches[0]
        if isinstance(idx, bool) or not isinstance(idx, int) or not 0 <= idx < len(options):
            raise ValueError(f"La pregunta {i + 1}: índice de respuesta fuera de rango.")
        difficulty_raw = str(raw.get("difficulty") or "").strip().lower()
        difficulty = _DIFF_ALIASES.get(difficulty_raw)
        if difficulty is None:
            difficulty = "easy" if i * 3 < total_n else ("medium" if i * 3 < 2 * total_n else "hard")
        explanation = str(raw.get("explanation") or raw.get("explicacion") or "").strip()
        questions.append({"question": qtext, "options": options, "answer_index": idx,
                          "explanation": explanation or None, "difficulty": difficulty,
                          "points": points_base * _DIFF_FACTOR[difficulty]})
    rounds = []
    for start in range(0, total_n, 5):
        chunk = questions[start:start + 5]
        rounds.append({"round": len(rounds) + 1, "question_count": len(chunk),
                       "points": sum(q["points"] for q in chunk)})
    max_score = sum(q["points"] for q in questions)
    pass_score = -(-max_score * 6 // 10)  # ceil(60 %)
    rules = (f"## {title}\n"
             f"- {total_n} preguntas en {len(rounds)} rondas de hasta 5.\n"
             f"- Vidas: {lives} · Puntos máximos: {max_score} · Aprobado: {pass_score} (60 %).\n"
             f"- Cada error resta una vida; al quedarte sin vidas, fin del juego.\n"
             f"- Dificultad por rondas: fácil ×1, media ×2, difícil ×3 (base {points_base}).")
    return {"title": title, "total_questions": total_n, "max_score": max_score,
            "pass_score": pass_score, "lives": lives, "rounds": rounds,
            "questions": questions, "warnings": warnings, "valid": not warnings,
            "rules_markdown": rules}


V19_SKILL_SPECS: tuple[tuple[str, str, str, str, dict[str, Any], Any], ...] = (
    ("code_verify_loop", "Bucle de verificación de código", "Desarrollo",
     "Analiza código Python o JavaScript sin ejecutarlo: sintaxis, nombres posiblemente indefinidos e imports sin uso, con sugerencias de corrección (bucle escribe→prueba→corrige).",
     {"language": "python", "code": "def suma(a, b):\n    return a + b\n\nprint(suma(2, 3))"}, code_verify_loop),
    ("invoice_organizer", "Organizador de facturas", "Datos",
     "Organiza facturas desde texto o lista: extrae concepto, fecha, vencimiento e importe, detecta duplicadas, calcula totales y ordena por prioridad de pago con tabla Markdown.",
     {"today": "2026-12-26",
      "invoices_text": "Factura luz\n2026-12-01\nVence 2026-12-10\nTotal 85,40 €\n\nInternet\n2026-12-05\nVence 2027-01-05\nTotal 39,99 €"}, invoice_organizer),
    ("quiz_builder", "Constructor de quizzes jugables", "Educación",
     "Convierte preguntas con opciones y respuesta en un juego: rondas de 5, dificultad y puntos por nivel, vidas, puntuación de aprobado y reglas en Markdown.",
     {"title": "Repaso rápido", "lives": 3,
      "questions": [{"question": "¿Capital de Francia?", "options": ["París", "Londres"], "answer_index": 0},
                    {"question": "¿2 + 2?", "options": ["3", "4", "5"], "answer": "4", "difficulty": "hard"}]}, quiz_builder),
)
