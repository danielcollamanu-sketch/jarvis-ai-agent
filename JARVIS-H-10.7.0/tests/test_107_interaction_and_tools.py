from __future__ import annotations

from core.brain.cognition import CognitiveEngine
from core.skills.registry import SkillRegistry


def test_interaction_policy_is_explicit_and_non_diagnostic():
    engine = CognitiveEngine({})
    supportive = engine.analyze("Estoy frustrado, no me sale y me cuesta entenderlo")
    assert supportive.interaction_mode == "supportive_calm"
    assert "frustración_o_malestar_expresado" in supportive.interaction_signals
    assert supportive.explanation_depth in {"compact", "standard", "foundational"}

    mentor = engine.analyze("Enséñame esto desde cero, paso a paso")
    assert mentor.interaction_mode == "patient_mentor"
    assert mentor.explanation_depth == "foundational"

    professional = engine.analyze("Configura el control del PC y confirma antes de modificar archivos")
    assert professional.interaction_mode == "calm_professional"


def test_creative_and_playful_tasks_keep_showrunner_energy_without_forcing_it_everywhere():
    engine = CognitiveEngine({})
    playful = engine.analyze("Juguemos un reto de acertijos")
    assert playful.interaction_mode == "theatrical_playful"
    natural = engine.analyze("Hola, ¿qué tal?")
    assert natural.interaction_mode == "natural_conversational"


def test_reasoning_prompt_uses_social_policy_and_never_claims_human_feelings():
    engine = CognitiveEngine({})
    profile = engine.analyze("Estoy frustrado; analiza este código y explícame la solución paso a paso", thinking_mode="deep")
    prompt = engine.prompt_brief(profile)
    assert "Política de interacción" in prompt
    assert "Presencia conversacional natural" in prompt
    assert "no atribuyas sentimientos" in prompt
    assert "no reveles una cadena de pensamiento privada" in prompt.lower()
    assert profile.work_mode in {"multi_stage", "program_scale"}


def test_every_tool_guide_has_actionable_preparation_verification_and_recovery():
    registry = SkillRegistry()
    rows = registry.list_skills()
    assert len(rows) >= 90
    required = {"best_for", "before_you_start", "steps", "returns", "verify", "if_it_fails", "avoid_when", "difficulty", "limits"}
    for row in rows:
        guide = row["guide"]
        assert required <= set(guide), row["id"]
        assert all(isinstance(guide[key], str) and guide[key].strip() for key in required), row["id"]


def test_discovered_tools_include_their_usage_guide():
    registry = SkillRegistry()
    result = registry._tool_discover({"query": "auditar un videojuego con niveles y colisiones", "limit": 5})
    assert result["suggestions"]
    for item in result["suggestions"]:
        assert "guide" in item
        assert "verify" in item["guide"]
        assert "steps" in item["guide"]


def test_personality_is_natural_and_transparent_not_a_fake_human_identity():
    from pathlib import Path
    text = Path("config/personalities.yaml").read_text(encoding="utf-8")
    assert "HUMANIDAD CONVERSACIONAL Y PRESENCIA EMOCIONAL" in text
    assert "No afirmes tener conciencia" in text
    assert "debes ser transparente" in text
