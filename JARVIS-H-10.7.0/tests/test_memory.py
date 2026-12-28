import pytest
from core.memory.memory_engine import MemoryEngine


def test_memory_persists_messages_facts_and_corrections(tmp_path):
    db = tmp_path / "memory.db"
    memory = MemoryEngine(str(db))
    memory.add_message("test", "user", "hola")
    memory.add_message("test", "assistant", "buenos días")
    assert "USER: hola" in memory.get_recent_context("test")
    memory.add_fact("Prefiere respuestas en español", "usuario", 1.0)
    assert memory.get_facts("español") == ["Prefiere respuestas en español"]
    memory.save_correction("gramática inglesa", "confundió since", "since indica punto inicial")
    assert "since indica" in memory.get_similar_corrections("since")


def test_memory_redacts_secret_like_values_and_rejects_secret_facts(tmp_path):
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    memory.add_message("test", "user", "mi api_key=abc123secret está aquí")
    memory.add_message("test", "user", "mi contraseña es secreto123")
    assert "[REDACTADO]" in memory.get_recent_context("test")
    try:
        memory.add_fact("password=secreto123")
    except ValueError:
        pass
    else:
        raise AssertionError("No debería guardar una contraseña como recuerdo")


def test_memory_only_auto_retains_explicit_remember_request(tmp_path):
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    assert memory.remember_explicit_message("Hola, ¿cómo estás?") is None
    saved = memory.remember_explicit_message("Recuerda que prefiero explicaciones en español.")
    assert saved == "Preferencia del usuario: prefiero explicaciones en español"
    assert memory.get_facts("español") == ["Preferencia del usuario: prefiero explicaciones en español"]
    # Duplicate requests do not create duplicate rows.
    memory.remember_explicit_message("Recuerda que prefiero explicaciones en español.")
    assert len(memory.list_facts()) == 1


def test_memory_does_not_auto_retain_secrets(tmp_path):
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    assert memory.remember_explicit_message("Recuerda que api_key=abc123secret") is None
    assert memory.list_facts() == []


def test_memory_refuses_plain_language_passwords(tmp_path):
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    assert memory.remember_explicit_message("Recuerda que mi contraseña es secreto123") is None
    try:
        memory.add_fact("Mi token de acceso es abcdefghijklmnop")
    except ValueError:
        pass
    else:
        raise AssertionError("No debería guardar referencias a credenciales")


def test_memory_learns_direct_preference_statements(tmp_path):
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    saved = memory.remember_explicit_message("Prefiero que me expliques paso a paso.")
    assert saved == "Preferencia del usuario: Prefiero que me expliques paso a paso"
    assert memory.get_facts("paso") == [saved]


def test_relevant_memory_retrieval(tmp_path):
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    memory.add_fact("El usuario está desarrollando JARVIS-H con Python y Ollama.")
    memory.add_fact("Prefiere respuestas breves sobre recetas.")
    results = memory.search_relevant_memories("JARVIS-H Python Ollama", 5)
    assert results
    assert "JARVIS-H" in results[0]["text"]
    memory.close()


def test_learning_insights_and_consolidation(tmp_path):
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    memory.log_experience("prueba", "unit_test", "correcto", True, 10)
    memory.log_experience("prueba fallida", "unit_test", "error", False, 20)
    insights = memory.learning_insights()
    assert insights["total_experiences"] == 2
    assert insights["by_tool"][0]["tool"] == "unit_test"
    memory.add_fact("Hecho repetido")
    # v46: add_fact ya no duplica; el duplicado legacy llega por SQL directo.
    with memory._connection() as conn:
        conn.execute(
            "INSERT INTO long_term_facts(fact,source,confidence) VALUES('Hecho repetido','usuario',1.0)")
    assert memory.consolidate_memories()["duplicates_removed"] == 1
    memory.close()


@pytest.mark.parametrize("message", [
    "Recuerda que mi pwd es abc123",
    "Recuerda que mi passphrase es MiFraseMuySecreta",
    "Recuerda que mi clave de acceso es secreto",
    "Recuerda que mi bearer_token=eyJhbGciOiJIUzI1NiJ9",
    "Recuerda que mi credencial es usuario:clave",
])
def test_memory_rejects_more_secret_variants(tmp_path, message):
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    assert memory.remember_explicit_message(message) is None
    assert memory.list_facts() == []


def test_memory_normalizes_explicit_preferences_and_rejects_noise(tmp_path):
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    assert memory.remember_explicit_message("Prefiero que uses ejemplos claros!!!") == (
        "Preferencia del usuario: Prefiero que uses ejemplos claros"
    )
    assert memory.remember_explicit_message("Recuerda que x") is None
    assert len(memory.list_facts()) == 1


def test_memory_rejects_non_finite_confidence(tmp_path):
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    import math
    import pytest
    with pytest.raises(ValueError):
        memory.add_fact("Dato válido", confidence=math.nan)


def test_memory_redacts_quoted_secret_values_with_spaces(tmp_path):
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    memory.add_message("test", "user", 'mi password = "esta es una frase secreta"')
    stored = memory.get_recent_context("test")
    assert "esta es una frase secreta" not in stored
    assert "[REDACTADO]" in stored


def test_memory_rejects_overflowing_confidence(tmp_path):
    memory = MemoryEngine(str(tmp_path / "memory.db"))
    import pytest
    with pytest.raises(ValueError):
        memory.add_fact("Dato válido", confidence=10 ** 1000)


def test_conversation_profiles_are_isolated_and_profile_deletion_is_scoped(tmp_path):
    memory = MemoryEngine(tmp_path / "memory.db")
    memory.add_message("same-session", "user", "secreto del perfil A", profile_id="profile-A")
    memory.add_message("same-session", "user", "dato del perfil B", profile_id="profile-B")
    assert "perfil A" in memory.get_recent_context("same-session", profile_id="profile-A")
    assert "perfil B" not in memory.get_recent_context("same-session", profile_id="profile-A")
    assert "perfil B" in memory.get_recent_context("same-session", profile_id="profile-B")
    assert memory.delete_profile_messages("profile-A") == 1
    assert memory.get_recent_context("same-session", profile_id="profile-A") == ""
    assert "perfil B" in memory.get_recent_context("same-session", profile_id="profile-B")
    memory.close()
