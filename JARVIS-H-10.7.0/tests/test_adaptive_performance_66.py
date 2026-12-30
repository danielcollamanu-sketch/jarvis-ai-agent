from __future__ import annotations

from types import SimpleNamespace

from core.brain.cognition import CognitiveEngine
from core.brain.planner import Planner
from core.memory.embeddings import EmbeddingService
from core.memory.memory_engine import MemoryEngine


def test_multisignal_cognition_detects_cross_domain_tasks_and_formats():
    engine = CognitiveEngine()
    profile = engine.analyze(
        "Analiza este código Python, compara dos enfoques, crea un plan y prepara pruebas unitarias. "
        "Entrega una tabla con riesgos y criterios de éxito."
    )
    assert profile.category == "coding"
    assert "reasoning" in profile.secondary_categories
    assert "planning" in profile.secondary_categories
    assert profile.intent == "evaluate"
    assert "table" in profile.format_requirements
    assert "code" in profile.format_requirements
    assert profile.review_required is True
    assert profile.reasoning_budget == "extended"
    assert profile.context_budget_chars > 10000


def test_cognition_uses_compact_budget_for_fast_and_extended_for_deep():
    engine = CognitiveEngine()
    quick = engine.analyze("Hola", thinking_mode="fast")
    deep = engine.analyze("Analiza la arquitectura, compara alternativas y diseña una estrategia", thinking_mode="deep")
    assert quick.output_token_budget < deep.output_token_budget
    assert quick.context_budget_chars < deep.context_budget_chars
    assert deep.review_required is True


def test_cognition_flags_contextual_reference_without_forcing_unneeded_question():
    profile = CognitiveEngine().analyze("Explícame esto")
    assert any("referencia_contextual" in item for item in profile.ambiguity_flags)
    assert profile.clarification_recommended is False


def test_embedding_cache_avoids_repeated_provider_calls_and_is_bounded():
    class CountingEmbeddings:
        def __init__(self):
            self.calls = 0

        def create(self, **kwargs):
            self.calls += 1
            return SimpleNamespace(data=[SimpleNamespace(embedding=[1.0, 0.0, 0.0])])

    provider = CountingEmbeddings()
    service = EmbeddingService(
        SimpleNamespace(embeddings=provider), enabled=True,
        base_url="http://127.0.0.1:11434/v1", cache_size=2,
    )
    assert service.embed("consulta  repetida") == [1.0, 0.0, 0.0]
    assert service.embed("consulta repetida") == [1.0, 0.0, 0.0]
    assert provider.calls == 1
    service.embed("segunda consulta")
    service.embed("tercera consulta")
    stats = service.cache_stats()
    assert stats["entries"] == 2
    assert stats["hits"] == 1
    assert stats["evictions"] == 1
    assert stats["hit_rate"] > 0
    assert service.clear_cache() == 2


def test_memory_consolidation_removes_vectors_for_deduplicated_facts(tmp_path):
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    vector_provider = SimpleNamespace(embeddings=SimpleNamespace(
        create=lambda **kwargs: SimpleNamespace(data=[SimpleNamespace(embedding=[1.0, 0.0, 0.0])])
    ))
    memory.attach_embeddings(EmbeddingService(vector_provider, enabled=True,
                                              base_url="http://127.0.0.1:11434/v1"))
    memory.add_fact("Preferencia de respuestas claras", "test", 0.8)
    # v46: add_fact ya deduplica al guardar; el duplicado preexistente llega por SQL.
    with memory._connection() as conn:
        dup_id = int(conn.execute(
            "INSERT INTO long_term_facts(fact,source,confidence) "
            "VALUES('preferencia de respuestas claras','test',0.9)").lastrowid)
    memory._store_embedding("fact", dup_id, "preferencia de respuestas claras")
    with memory._connection() as conn:
        before = conn.execute("SELECT COUNT(*) FROM memory_embeddings WHERE kind='fact'").fetchone()[0]
    result = memory.consolidate_memories()
    with memory._connection() as conn:
        after = conn.execute("SELECT COUNT(*) FROM memory_embeddings WHERE kind='fact'").fetchone()[0]
    assert result["duplicates_removed"] == 1
    assert result["orphan_embeddings_removed"] == 1
    assert after == before - 1
    assert result["facts_remaining"] == 1


def test_planner_extracts_steps_risks_criteria_and_keeps_preview_only():
    class FakeLLM:
        def plan_task(self, objective):
            return (
                "## Objetivo\nPreparar una demo funcional.\n\n"
                "## Supuestos y dependencias\n- Hay un equipo disponible.\n\n"
                "## Pasos\n1. Definir alcance y requisitos verificables.\n"
                "2. Construir un prototipo mínimo.\n3. Ejecutar pruebas con usuarios.\n\n"
                "## Riesgos y mitigaciones\n- Retraso de materiales; preparar alternativa.\n\n"
                "## Criterios de éxito\n- La demo completa el flujo principal sin errores críticos.\n"
            )

    result = Planner(FakeLLM()).create_plan("Preparar una demo funcional")
    assert result.available is True
    assert result.executed is False
    assert len(result.steps) == 3
    assert result.steps[0]["requires_approval"] is True
    assert result.risks
    assert result.success_criteria
    assert result.assumptions
    assert result.structure_quality == "structured"


def test_planner_does_not_mark_provider_failure_as_a_plan():
    class FakeLLM:
        def plan_task(self, objective):
            return "No pude conectar con el motor lingüístico."

    result = Planner(FakeLLM()).create_plan("Crear algo")
    assert result.available is False
    assert result.steps == []
    assert result.executed is False


def test_embedding_singleflight_collapses_simultaneous_identical_queries():
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor

    class SlowEmbeddings:
        def __init__(self):
            self.calls = 0
            self.lock = threading.Lock()

        def create(self, **kwargs):
            with self.lock:
                self.calls += 1
            time.sleep(0.04)
            return SimpleNamespace(data=[SimpleNamespace(embedding=[0.25, 0.5, 0.75])])

    provider = SlowEmbeddings()
    service = EmbeddingService(
        SimpleNamespace(embeddings=provider), enabled=True,
        base_url="http://127.0.0.1:11434/v1", cache_size=8,
    )
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(service.embed, ["misma consulta"] * 8))
    assert provider.calls == 1
    assert results == [[0.25, 0.5, 0.75]] * 8
    assert service.cache_stats()["entries"] == 1
    assert service.cache_stats()["hits"] == 7


def test_legacy_llm_adapters_ignore_new_optional_budget_without_breaking():
    from core.brain.agent import PersonalAgent

    captured = {}

    def legacy_chat_stream(message, model=None, memory_context="", task_type="conversation",
                           session_id="default", profile_id="default", system_addendum=""):
        captured.update(message=message, task_type=task_type, system_addendum=system_addendum)
        return iter(["respuesta compatible"])

    result = PersonalAgent._call_compatible(
        legacy_chat_stream, "hola", task_type="conversation", max_tokens=800,
        system_addendum="directiva controlada",
    )
    assert list(result) == ["respuesta compatible"]
    assert captured["message"] == "hola"
    assert captured["system_addendum"] == "directiva controlada"
