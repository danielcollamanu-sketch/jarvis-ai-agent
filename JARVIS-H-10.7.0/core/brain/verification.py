from __future__ import annotations

import ast
import json
import operator
import re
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
        pattern = re.compile(r"([0-9][0-9\s+\-*/×÷().%^]{1,60}?)\s*=\s*(-?\d+(?:[.,]\d+)?)")
        for expr, claimed in pattern.findall(answer):
            expected = cls._safe_arith(expr)
            if expected is None:
                continue
            try:
                claimed_value = float(claimed.replace(",", "."))
            except ValueError:
                continue
            if abs(expected - claimed_value) > max(1e-9, abs(expected) * 1e-6):
                return True
        return False

    @staticmethod
    def _python_fences_invalid(answer: str) -> bool:
        """Parsea (sin ejecutar) los bloques ```python; True si alguno no compila."""
        for block in re.findall(r"```python\s*\n(.*?)```", answer, flags=re.I | re.S):
            try:
                ast.parse(block)
            except (SyntaxError, ValueError, RecursionError, MemoryError):
                return True
        return False

    @classmethod
    def _json_fences_invalid(cls, answer: str) -> bool:
        """Valida (sin ejecutar) los bloques ```json con las mismas reglas estrictas."""
        for block in re.findall(r"```json\s*\n(.*?)```", answer, flags=re.I | re.S):
            if not cls._is_valid_json(block):
                return True
        return False

    @staticmethod
    def _percentage_claims_mismatch(answer: str) -> bool:
        """Recomputa «X % de Y es Z»; True si alguna afirmación no cuadra (v46)."""
        pattern = re.compile(
            r"(-?\d+(?:[.,]\d+)?)\s*%\s*(?:de|del)\s*(-?\d+(?:[.,]\d+)?)"
            r"\s*(?:es|son|=)\s*(-?\d+(?:[.,]\d+)?)")
        for pct, base, claimed in pattern.findall(answer):
            try:
                expected = float(pct.replace(",", ".")) / 100.0 * float(base.replace(",", "."))
                claimed_value = float(claimed.replace(",", "."))
            except ValueError:
                continue
            if abs(expected - claimed_value) > max(1e-9, abs(expected) * 0.005):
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
