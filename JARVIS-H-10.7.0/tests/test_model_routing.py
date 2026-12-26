from core.brain.llm_manager import LLMManager


def test_task_routing_uses_fast_and_technical_models():
    manager = LLMManager.__new__(LLMManager)
    manager.models = {"primary": "general", "secondary": "fast", "technical": "technical"}
    assert manager.select_model("conversation") == "general"
    assert manager.select_model("summary") == "fast"
    assert manager.select_model("coding") == "technical"
    assert manager.select_model("reasoning") == "technical"
