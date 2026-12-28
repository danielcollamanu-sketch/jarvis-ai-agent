from __future__ import annotations

import json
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
            "fact_checking": False,
        }
