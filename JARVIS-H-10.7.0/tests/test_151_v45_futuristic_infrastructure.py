"""v45 — infraestructura futurista: routing adaptativo por modelo, verificación
independiente (aritmética recomputada + Python generado parseado), memoria con
decaimiento por antigüedad y telemetría en vivo en el panel de métricas."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _manager(models=None):
    from core.brain.llm_manager import LLMManager
    manager = LLMManager.__new__(LLMManager)
    manager.models = models or {"primary": "general", "secondary": "fast",
                                "technical": "tech"}
    return manager


COMPLEX = ("analiza y compara la arquitectura paso a paso con ventajas y "
           "desventajas detalladamente " * 3)


# --------------------------------------------------------------- routing v45

def test_simple_conversation_goes_to_fast_model():
    assert _manager().select_model("conversation", "hola, ¿qué tal?") == "fast"


def test_complex_conversation_stays_on_primary():
    assert _manager().select_model("conversation", COMPLEX) == "general"


def test_routing_without_message_keeps_legacy_behaviour():
    manager = _manager()
    assert manager.select_model("conversation") == "general"
    assert manager.select_model("quick") == "fast"
    assert manager.select_model("coding") == "tech"
    assert manager.select_model("reasoning") == "tech"


def test_estimate_complexity_bounds_and_order():
    manager = _manager()
    assert manager.estimate_complexity("") == 0.0
    simple = manager.estimate_complexity("hola")
    complex_ = manager.estimate_complexity(COMPLEX)
    assert 0.0 <= simple <= complex_ <= 1.0
    assert complex_ > 0.35 > simple


def test_model_health_down_skips_and_recovers_without_init():
    manager = _manager()  # sin __init__: los mapas de salud nacen perezosos
    manager._mark_model_down("general")
    assert manager._healthy_model("general") is False
    assert manager.select_model("conversation", COMPLEX) == "fast"
    manager._mark_model_ok("general")
    assert manager._healthy_model("general") is True
    assert manager.select_model("conversation", COMPLEX) == "general"


def test_routing_report_shape_and_no_secrets():
    manager = _manager()
    manager._mark_model_down("fast")
    report = manager.routing_report()
    assert report["models"]["primary"] == "general"
    assert report["health"]["fast"]["state"] == "cooldown"
    assert report["health"]["general"]["state"] == "healthy"
    assert isinstance(report["global_cooldown_active"], bool)
    flat = str(report).lower()
    assert "api_key" not in flat and "secret" not in flat


# ------------------------------------------- verificación independiente v45

def test_verification_recomputes_arithmetic():
    from core.brain.verification import ResponseVerifier
    verifier = ResponseVerifier()
    wrong = verifier.audit("cuanto es 6x7", "6×7 = 41")
    assert "arithmetic_claim_mismatch" in wrong["issues"]
    assert "independent_checks" in wrong
    right = verifier.audit("cuanto es 6x7", "6×7 = 42")
    assert "arithmetic_claim_mismatch" not in right["issues"]


def test_verification_parses_generated_python_without_running_it():
    from core.brain.verification import ResponseVerifier
    verifier = ResponseVerifier()
    broken = verifier.audit("codigo", "```python\ndef f(:\n    pass\n```")
    assert "generated_python_syntax_error" in broken["issues"]
    valid = verifier.audit("codigo", "```python\ndef f():\n    return 1\n```")
    assert "generated_python_syntax_error" not in valid["issues"]


def test_verification_plain_text_has_no_false_positives():
    from core.brain.verification import ResponseVerifier
    result = ResponseVerifier().audit("hola", "Hola, ¿qué tal?")
    assert "arithmetic_claim_mismatch" not in result["issues"]
    assert "generated_python_syntax_error" not in result["issues"]


# ------------------------------------------------- memoria con decaimiento

def test_memory_decay_prefers_recent_fact_over_old_confident_one(tmp_path):
    from core.memory.memory_engine import MemoryEngine
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    memory.add_fact("el servidor antiguo usa el puerto 8000", confidence=0.95)
    memory.add_fact("el servidor nuevo usa el puerto 9000", confidence=0.75)
    with memory._connection() as conn:
        conn.execute(
            "UPDATE long_term_facts SET created_at = datetime('now','-400 days') "
            "WHERE fact LIKE '%antiguo%'")
    facts = memory.get_facts(limit=5)
    assert "el servidor nuevo usa el puerto 9000" in facts
    assert "el servidor antiguo usa el puerto 8000" in facts  # decae, no borra
    assert facts.index("el servidor nuevo usa el puerto 9000") < \
        facts.index("el servidor antiguo usa el puerto 8000")


def test_memory_fresh_facts_keep_confidence_order(tmp_path):
    from core.memory.memory_engine import MemoryEngine
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    memory.add_fact("prefiere el tema oscuro", confidence=0.9)
    memory.add_fact("prefiere el tema claro", confidence=0.5)
    facts = memory.get_facts(limit=5)
    assert facts.index("prefiere el tema oscuro") < facts.index("prefiere el tema claro")


# ------------------------------------------------------- autoconciencia v45

def test_self_status_includes_routing_and_cooldown_note():
    from core.ops.self_awareness import build_self_status
    status = build_self_status(
        version="10.7.0", catalog_total=191, catalog_safe=189,
        routing={"models": {"primary": "general"},
                 "health": {"general": {"state": "cooldown"}}})
    assert status["routing"] is not None
    assert "enfriamiento" in status["summary"]
    plain = build_self_status(version="10.7.0", catalog_total=191, catalog_safe=189)
    assert plain["routing"] is None


# ------------------------------------------------------------- telemetría UI

def test_frontend_metrics_poll_is_live_when_system_visible():
    js = (ROOT / "frontend/static/app.js").read_text(encoding="utf-8")
    idx = js.index("ensureMetricsPoll")
    window = js[idx:idx + 600]
    assert "loadMetrics" in js
    assert "5000" in window
