"""Best-of-task routing + processing improvements (analyze cache, context packing)."""
from core.brain.agent import PersonalAgent
from core.brain.best_of import best_of_brief, best_of_profile
from core.brain.cognition import CognitiveEngine
from core.brain.processing import pack_context_pieces


# ---------------------------------------------------------------- best-of router

def test_best_of_routes_research_with_source_grounding():
    profile = best_of_profile("Investiga la actualidad de la IA y busca fuentes recientes")
    assert profile.id == "investigacion"
    assert "Perplexity" in profile.inspired_by
    assert profile.grounding == "web_or_local_sources_required"
    assert "no_invented_urls" in profile.quality_checks
    assert profile.signals  # explainable routing


def test_best_of_routes_web_app_to_build_preview_loop_not_plain_coding():
    profile = best_of_profile("Crea una aplicación web tipo landing page para mi negocio")
    assert profile.id in {"apps_web", "negocios"}
    coding = best_of_profile("Corrige este bug de sintaxis en mi código Python y pasa los tests")
    assert coding.id == "codigo"
    assert "Claude Code" in coding.inspired_by
    assert "tests_run_or_declared" in coding.quality_checks


def test_best_of_study_prefers_user_documents():
    profile = best_of_profile("Estudia con mis documentos para mi examen de mañana")
    assert profile.id == "estudio"
    assert "NotebookLM" in profile.inspired_by
    assert profile.grounding == "local_first"
    assert any("documentos" in signal for signal in profile.signals)


def test_best_of_writing_and_business_and_general_fallback():
    writing = best_of_profile("Redacta un correo formal para un cliente")
    assert writing.id == "escritura"
    assert "Claude" in writing.inspired_by
    business = best_of_profile("Quiero ganar dinero vendiendo mi negocio online a clientes")
    assert business.id == "negocios"
    assert "no_income_guarantees" in business.quality_checks
    general = best_of_profile("Hola, ¿qué tal?")
    assert general.id == "general"
    assert general.verification == "standard"


def test_best_of_uses_cognitive_category_boost():
    profile = best_of_profile("Cuéntame algo interesante", {"category": "research"})
    assert profile.id == "investigacion"
    assert any(signal.startswith("categoria:") for signal in profile.signals)


def test_best_of_brief_is_honest_about_not_calling_external_models():
    brief = best_of_brief(best_of_profile("Investiga fuentes recientes sobre energía"))
    assert "MEJOR IA PARA ESTA TAREA" in brief
    assert "no se llama a ese servicio externo" in brief
    assert "Perplexity" in brief


# ---------------------------------------------------------------- analyze cache

def test_analyze_cache_returns_same_profile_for_same_request():
    engine = CognitiveEngine()
    first = engine.analyze("Analiza este código Python y explica el error")
    second = engine.analyze("Analiza este código Python y explica el error")
    assert first is second
    deep = engine.analyze("Analiza este código Python y explica el error", thinking_mode="deep")
    assert deep is not first
    assert deep.thinking_mode == "deep"


def test_analyze_cache_is_bounded():
    engine = CognitiveEngine()
    for index in range(600):
        engine.analyze(f"mensaje distinto numero {index} sobre temas variados")
    assert len(engine._analyze_cache) <= 512


# ---------------------------------------------------------------- context packer

def test_pack_context_deduplicates_blocks_and_long_lines():
    long_line = "Esta es una línea larga compartida entre dos fuentes de contexto distintas."
    pieces = [
        (100, f"Conversación reciente:\n{long_line}\nOtra línea única de la conversación reciente."),
        (95, f"Memoria relevante:\n{long_line}\nDato relevante exclusivo que debe conservarse."),
        (95, f"Memoria relevante:\n{long_line}\nDato relevante exclusivo que debe conservarse."),
    ]
    packed = pack_context_pieces(pieces, 10000)
    assert packed.count(long_line) == 1
    assert "Dato relevante exclusivo que debe conservarse." in packed
    assert packed.index("Conversación reciente") < packed.index("Memoria relevante")


def test_pack_context_respects_budget_and_priority():
    pieces = [
        (10, "bajo " * 200),
        (100, "alta prioridad " * 20),
    ]
    packed = pack_context_pieces(pieces, 300)
    assert len(packed) <= 300
    assert packed.startswith("alta prioridad")


# ---------------------------------------------------------------- agent integration

class FakeMemory:
    def __init__(self, recent="", relevant=""):
        self.messages = []
        self._recent = recent
        self._relevant = relevant

    def get_recent_context(self, session, limit):
        return self._recent

    def relevant_memory_context(self, query, limit):
        return self._relevant

    def get_similar_corrections(self, query, limit):
        return ""

    def list_preferences(self):
        return []

    def get_facts(self, query, limit):
        return []

    def add_message(self, session, role, content):
        self.messages.append((session, role, content))

    def log_experience(self, *args):
        pass


class FakeLLM:
    def __init__(self):
        self.chat_calls = []

    def select_model(self, task_type):
        return "fake-model"

    def chat(self, message, **kwargs):
        self.chat_calls.append(kwargs)
        return "Respuesta de prueba"


def test_agent_stream_exposes_best_of_profile_and_brief():
    llm = FakeLLM()
    agent = PersonalAgent(llm, FakeMemory(), {"memory": {}})
    events = list(agent.respond_stream(
        "Investiga la actualidad y busca fuentes recientes sobre robots", "best-of-session"))
    cognition = next(event["data"] for event in events if event["event"] == "cognition")
    assert cognition["best_of"]["id"] == "investigacion"
    assert cognition["best_of"]["grounding"] == "web_or_local_sources_required"
    assert llm.chat_calls, "expected at least the ReAct chat call"
    addendums = " ".join(str(call.get("system_addendum", "")) for call in llm.chat_calls)
    assert "MEJOR IA PARA ESTA TAREA" in addendums
    assert "Perplexity" in addendums


def test_memory_context_deduplicates_overlapping_lines():
    long_line = "Línea larga compartida que debe aparecer una sola vez en el contexto final."
    memory = FakeMemory(recent=long_line, relevant=f"{long_line}\nHecho relevante adicional y único.")
    agent = PersonalAgent(FakeLLM(), memory, {"memory": {}})
    context, _blocks = agent._memory_context("hola", "session-dedupe", "default", "conversation")
    assert context.count(long_line) == 1
    assert "Hecho relevante adicional y único." in context
