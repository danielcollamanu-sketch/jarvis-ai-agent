"""v19 units: code_verify_loop (static write->test->fix), invoice_organizer
(duplicates + pay-first priority), quiz_builder (scoring/validation),
deep_reasoning 1.5.0 (self_review + completeness + review_score)."""
import pytest

from core.brain.deep_reasoning import DEEP_REASONING_VERSION, deep_reasoning_brief, verification_pass
from core.skills.registry import SkillRegistry, SkillError
from core.skills.v19_tools import code_verify_loop, invoice_organizer, quiz_builder


@pytest.fixture(scope="module")
def registry():
    return SkillRegistry()


# ------------------------------------------------------------- code_verify_loop

def test_code_loop_python_syntax_error_with_fix_hint():
    out = code_verify_loop({"language": "python", "code": "def f(x)\n    return x + 1\n"})
    assert out["status"] == "needs_fixes" and out["parsed"] is False
    assert out["executed"] is False
    assert any("':'" in s for s in out["fix_suggestions"])


def test_code_loop_undefined_name_and_unused_import():
    out = code_verify_loop({"language": "python", "code": "import os\n\ndef doble(x):\n    return x * 2 + bonus\n"})
    kinds = {i["kind"] for i in out["issues"]}
    assert "possibly_undefined" in kinds and "unused_import" in kinds
    assert out["status"] == "pass_with_warnings"


def test_code_loop_counts_test_assertions():
    out = code_verify_loop({
        "language": "python",
        "code": "def doble(x):\n    return x * 2\n",
        "tests_code": "assert doble(2) == 4\nassert doble(0) == 0\n",
    })
    assert out["status"] == "pass"
    assert out["assertions_in_tests"] == 2


def test_code_loop_js_balance_and_clean():
    bad = code_verify_loop({"language": "javascript", "code": "function f() { return 1;"})
    assert bad["status"] == "needs_fixes"
    good = code_verify_loop({"language": "javascript",
                             "code": 'const s = "}";\nconst f = (a) => { return a + 1; };\n'})
    assert good["status"] == "pass" and good["parsed"] is True


def test_code_loop_language_inference_and_validation():
    out = code_verify_loop({"code": "def g():\n    return 7\n"})
    assert out["language"] == "python" and out["inferred_language"] is True
    with pytest.raises(ValueError, match="language"):
        code_verify_loop({"code": "x = 1", "language": "cobol"})


# ------------------------------------------------------------- invoice_organizer

def test_invoice_text_dedupes_and_prioritizes(registry):
    text = ("Factura luz\n2026-12-01\nVence 2026-12-10\nTotal 85,40 €\n\n"
            "Factura luz\n2026-12-01\nVence 2026-12-10\nTotal 85,40 €\n\n"
            "Internet\n2026-12-05\nVence 2027-01-05\nTotal 39,99 €")
    out = registry.run("invoice_organizer", {"today": "2026-12-26", "invoices_text": text})["result"]
    assert out["count"] == 3 and out["duplicate_groups"] == 1
    assert out["total_amount"] == 210.79 and out["unique_total"] == 125.39
    assert out["overdue_amount_unique"] == 85.4
    assert out["invoices"][0]["status"] == "VENCIDA" and out["pay_first_index"] == 0
    assert "VENCIDA" in out["markdown_table"]


def test_invoice_dict_input_and_missing_fields(registry):
    out = registry.run("invoice_organizer", {
        "today": "2026-12-26",
        "invoices": [
            {"concepto": "Taxi", "importe": "12,50", "fecha": "2026-12-20", "vencimiento": "2026-12-27"},
            {"concepto": "Peaje"},
        ],
    })["result"]
    assert out["invoices"][0]["amount"] == 12.5 and out["invoices"][0]["status"] == "Pendiente"
    assert 1 in out["missing_fields_indexes"]
    with pytest.raises(SkillError):
        registry.run("invoice_organizer", {"today": "2026-12-26"})
    with pytest.raises(SkillError):
        registry.run("invoice_organizer", {"today": "no-fecha", "invoices": [{"concepto": "X", "importe": 1}]})


# ------------------------------------------------------------------ quiz_builder

def test_quiz_rounds_scoring_and_auto_difficulty(registry):
    questions = [{"question": f"¿Pregunta {i}?", "options": ["a", "b"], "answer_index": 0} for i in range(11)]
    out = registry.run("quiz_builder", {"title": "Examen", "questions": questions})["result"]
    assert [r["question_count"] for r in out["rounds"]] == [5, 5, 1]
    # terciles por índice: 4 fáciles (×100), 4 medias (×200), 3 difíciles (×300)
    assert out["max_score"] == 4 * 100 + 4 * 200 + 3 * 300
    assert out["pass_score"] == 1260


def test_quiz_validation_errors_and_warnings():
    with pytest.raises(ValueError, match="opciones"):
        quiz_builder({"questions": [{"question": "¿?", "options": ["solo"], "answer_index": 0}]})
    with pytest.raises(ValueError, match="rango"):
        quiz_builder({"questions": [{"question": "¿?", "options": ["a", "b"], "answer_index": 5}]})
    with pytest.raises(ValueError, match="única opción"):
        quiz_builder({"questions": [{"question": "¿?", "options": ["a", "a"], "answer": "a"}]})
    dup = quiz_builder({"questions": [
        {"question": "¿Capital?", "options": ["París", "Londres"], "answer_index": 0},
        {"question": "¿Capital?", "options": ["París", "Londres"], "answer_index": 0},
    ]})
    assert dup["valid"] is False and dup["warnings"]


# --------------------------------------------------------------------- processing

def test_deep_brief_15_self_review_and_completeness():
    assert DEEP_REASONING_VERSION == "1.5.0"
    brief = deep_reasoning_brief({"tier": "deep"})
    assert "pantalla" in brief["self_review"]
    assert "corto" in brief["completeness"]


def test_verification_review_score_and_actions():
    bad = verification_pass("Seguramente son 3400 millones. Sin duda es así, dale.")
    assert bad["review_score"] < 100
    assert any("certeza absoluta" in a for a in bad["self_review_actions"])
    clean = verification_pass("El informe indica 42 unidades en total, con fuentes listadas arriba.")
    assert clean["review_score"] == 100 and clean["self_review_actions"] == []
