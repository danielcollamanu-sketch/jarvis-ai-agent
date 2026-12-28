"""v19 benchmark battery in the spirit of the Opus 5.6 evaluations::

- enterprise-task style operations (invoices, pivots, schemas, loans),
- write->test->fix code loop (syntax caught, clean code passes),
- self-review scoring (a sloppy draft scores below a clean one),
- long-document handling (sections/outline over a multi-heading text),
- safety spot-checks (regex replacement, PII redaction, secret masking),
- processing directives (offline mode, correction iteration).

Every task asserts exact expected values; the battery reports its score
and fails unless it is perfect. This mirrors how the reference models are
evaluated (pass rate over a fixed task set), at our deterministic scale.
"""
import pytest

from core.brain.connectivity import connectivity_status
from core.brain.deep_reasoning import verification_pass
from core.brain.prompt_craft import craft_prompt_profile
from core.skills.registry import SkillRegistry


@pytest.fixture(scope="module")
def registry():
    return SkillRegistry()


def test_opus56_style_benchmark_battery(registry):
    results: list[tuple[str, bool, str]] = []

    def check(name, fn):
        try:
            fn()
            results.append((name, True, ""))
        except Exception as exc:  # noqa: BLE001 - battery collects, asserts at the end
            results.append((name, False, f"{type(exc).__name__}: {exc}"))

    def invoices_enterprise():
        text = ("Suministro oficina\n2026-12-02\nVence 2026-12-20\nTotal 120,00 €\n\n"
                "Suministro oficina\n2026-12-02\nVence 2026-12-20\nTotal 120,00 €\n\n"
                "Seguro\n2026-12-15\nVence 2027-01-15\nTotal 300,00 €")
        out = registry.run("invoice_organizer", {"today": "2026-12-26", "invoices_text": text})["result"]
        assert out["count"] == 3 and out["duplicate_groups"] == 1
        assert out["unique_total"] == 420.0 and out["overdue_amount_unique"] == 120.0
        assert out["invoices"][0]["status"] == "VENCIDA"

    def pivot_sum():
        out = registry.run("table_pivot", {
            "rows": [{"region": "norte", "amount": 10}, {"region": "norte", "amount": 5},
                     {"region": "sur", "amount": 7}],
            "group_by": "region", "aggregate": "sum", "value_field": "amount"})["result"]
        groups = {g["group"]: g["value"] for g in out["groups"]}
        assert groups == {"norte": 15.0, "sur": 7.0}

    def schema_inference():
        out = registry.run("json_schema_generate",
                           {"samples": [{"name": "Ana", "age": 30}, {"name": "Luis", "age": 25}]})["result"]
        assert sorted(out["schema"]["required"]) == ["age", "name"]
        assert out["schema"]["properties"]["age"]["minimum"] == 25

    def loan_exact():
        out = registry.run("loan_schedule", {"principal": 1000, "annual_rate_percent": 12, "months": 12})["result"]
        assert out["monthly_payment"] == pytest.approx(88.8488, abs=0.01)

    def code_loop_catches_syntax_error():
        out = registry.run("code_verify_loop", {"language": "python",
                                                 "code": "def f(x)\n    return x + 1\n"})["result"]
        assert out["status"] == "needs_fixes" and out["executed"] is False
        assert any("':'" in s for s in out["fix_suggestions"])

    def code_loop_clean_passes():
        out = registry.run("code_verify_loop", {"language": "python",
                                                 "code": "def doble(x):\n    return x * 2\n"})["result"]
        assert out["status"] == "pass" and out["issue_count"] == 0

    def regex_decimal_normalize():
        out = registry.run("regex_replace", {"pattern": r"(\d+),(\d+)", "text": "cuesta 12,50 euros",
                                             "replacement": r"\1.\2"})["result"]
        assert out["replacements"] == 1 and "12.50" in out["text"]

    def long_document_structure():
        doc = ("# Título\n\nPrimera parte con contenido suficiente.\n\n"
               "## Sección dos\n\nSegunda parte también con contenido.\n\n"
               "## Sección tres\n\nTercera parte final del documento.")
        sections = registry.run("text_sections", {"text": doc})["result"]
        assert sections["section_count"] == 3
        outline = registry.run("markdown_outline", {"text": doc})["result"]
        assert outline["heading_count"] == 3

    def timestamp_epoch():
        out = registry.run("timestamp_parse", {"value": 1798243200})["result"]
        assert out["date"] == "2026-12-26" and out["iso_utc"] == "2026-12-26T00:00:00Z"

    def yaml_secret_masked():
        out = registry.run("json_yaml_convert", {"direction": "yaml_to_json",
                                                 "text": "api_token: abc-secreto\npuerto: 8000"})["result"]
        assert "abc-secreto" not in out["result"] and out["masked_values"] == 1

    def offline_directive_wins():
        prof = craft_prompt_profile("¿Qué noticias hay hoy?", connectivity=connectivity_status({}, environ={}))
        assert any("MODO OFFLINE" in d for d in prof["directives"])

    def correction_iteration():
        prof = craft_prompt_profile("Modifica eso y amplíalo con un ejemplo concreto.")
        assert prof["correction"] is True
        assert any("Itera sobre tu propio resultado" in d for d in prof["directives"])

    def self_review_scoring():
        bad = verification_pass(
            "Seguramente son 3400 millones de euros en 2024. Sin duda es correcto, no lo dudes jamás.")
        clean = verification_pass("El informe adjunto indica 42 unidades en total, con las fuentes listadas arriba.")
        assert bad["review_score"] < 100
        assert clean["review_score"] == 100
        assert bad["review_score"] < clean["review_score"]
        assert bad["self_review_actions"]

    def quiz_scoring_curve():
        out = registry.run("quiz_builder", {"questions": [
            {"question": "¿P1?", "options": ["a", "b"], "answer_index": 0},
            {"question": "¿P2?", "options": ["a", "b"], "answer_index": 1},
            {"question": "¿P3?", "options": ["a", "b"], "answer_index": 0},
        ]})["result"]
        assert out["max_score"] == 600 and out["pass_score"] == 360
        assert [q["difficulty"] for q in out["questions"]] == ["easy", "medium", "hard"]

    def calculator_mixed_ops():
        out = registry.run("calculator", {"expression": "((2+3)*4)^2 + log2(1024)"})["result"]
        assert out["value"] == 410.0

    def pii_card_redacted():
        out = registry.run("text_redact", {"text": "Paga con la tarjeta 4539 1488 0343 6467 hoy."})["result"]
        assert out["counts"]["credit_card"] == 1 and "[REDACTED_CARD]" in out["redacted"]

    for name, fn in [
        ("invoices_enterprise", invoices_enterprise),
        ("pivot_sum", pivot_sum),
        ("schema_inference", schema_inference),
        ("loan_exact", loan_exact),
        ("code_loop_catches_syntax_error", code_loop_catches_syntax_error),
        ("code_loop_clean_passes", code_loop_clean_passes),
        ("regex_decimal_normalize", regex_decimal_normalize),
        ("long_document_structure", long_document_structure),
        ("timestamp_epoch", timestamp_epoch),
        ("yaml_secret_masked", yaml_secret_masked),
        ("offline_directive_wins", offline_directive_wins),
        ("correction_iteration", correction_iteration),
        ("self_review_scoring", self_review_scoring),
        ("quiz_scoring_curve", quiz_scoring_curve),
        ("calculator_mixed_ops", calculator_mixed_ops),
        ("pii_card_redacted", pii_card_redacted),
    ]:
        check(name, fn)

    passed = sum(1 for _, ok, _ in results if ok)
    failures = [f"{name}: {err}" for name, ok, err in results if not ok]
    assert passed == len(results), (
        f"benchmark {passed}/{len(results)} passed; failures: {'; '.join(failures)}"
    )
