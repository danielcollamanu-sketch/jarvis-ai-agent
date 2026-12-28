from core.personality.jarvis_homelander import JarvisHomelanderPersonality


def test_default_profile_has_puzzle_showrunner_character():
    personality = JarvisHomelanderPersonality("config/personalities.yaml", mode="puzzle_showrunner")
    prompt = personality.get_system_prompt().lower()
    assert personality.profile_name == "puzzle_showrunner"
    assert personality.profile_label == "Puzzle Showrunner"
    assert "anfitrión" in prompt or "maestro de ceremonias" in prompt
    assert "acertijos" in prompt
    assert "manipular" in prompt and "nunca uses el misterio para ocultar" in prompt
    assert "el usuario es tu aliado" in prompt


def test_legacy_profile_remains_selectable():
    personality = JarvisHomelanderPersonality("config/personalities.yaml", mode="jarvis_homelander")
    assert personality.profile_name == "jarvis_homelander"
    assert personality.profile_label == "Strategic Operator (legacy)"
    assert "calculador y estratégico" in personality.get_system_prompt().lower()


def test_unknown_profile_falls_back_to_legacy():
    personality = JarvisHomelanderPersonality("config/personalities.yaml", mode="not-a-profile")
    assert personality.profile_name == "jarvis_homelander"
    assert "honesto" in personality.get_system_prompt().lower()
