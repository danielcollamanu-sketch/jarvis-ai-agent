import pytest

from core.skills.registry import SkillError, SkillRegistry


class FakeTasks:
    def __init__(self): self.items = []
    def list(self, status=None, limit=20):
        rows = self.items if status is None else [x for x in self.items if x["status"] == status]
        return rows[:limit]
    def create(self, title, description="", priority="normal"):
        item = {"id": "task1", "title": title, "description": description,
                "priority": priority, "status": "pending"}
        self.items.append(item)
        return item


class FakeMonitor:
    def snapshot(self): return {"platform": "test", "cpu_count": 4}


def test_calculator_and_safe_ast_rejection():
    registry = SkillRegistry()
    result = registry.run("calculator", {"expression": "sqrt(144) + 2^3"})["result"]
    assert result["value"] == 20
    with pytest.raises(SkillError):
        registry.run("calculator", {"expression": "__import__('os').system('whoami')"})


def test_unit_converter_and_temperature():
    registry = SkillRegistry()
    cm = registry.run("unit_converter", {"value": 10, "from": "cm", "to": "in"})["result"]
    assert cm["converted"] == pytest.approx(3.937007874)
    temp = registry.run("unit_converter", {"value": 0, "from": "c", "to": "f"})["result"]
    assert temp["converted"] == pytest.approx(32)
    with pytest.raises(SkillError):
        registry.run("unit_converter", {"value": -300, "from": "c", "to": "k"})


def test_text_and_json_skills():
    registry = SkillRegistry()
    stats = registry.run("text_analyzer", {"text": "Hola mundo. Hola", "mode": "stats"})["result"]
    assert stats["words"] == 3
    formatted = registry.run("json_formatter", {"text": '{"active":true}'} )["result"]
    assert formatted["valid"] is True
    with pytest.raises(SkillError):
        registry.run("json_formatter", {"text": "{bad}"})


def test_task_skills_are_explicit_and_scoped():
    tasks = FakeTasks()
    registry = SkillRegistry(FakeMonitor(), tasks)
    created = registry.run("task_create", {"title": "Estudiar"})["result"]
    assert created["created"] is True
    listed = registry.run("task_list", {"status": "pending"})["result"]["tasks"]
    assert len(listed) == 1
    assert registry.match_chat("muestra mis tareas") == ("task_list", {"status": "pending", "limit": 20})


def test_chat_skill_recognition_is_narrow():
    registry = SkillRegistry()
    assert registry.match_chat("calcula 2 + 2") == ("calculator", {"expression": "2 + 2"})
    assert registry.match_chat("convierte 10 cm a pulgadas")[0] == "unit_converter"
    assert registry.match_chat("quizá luego calcule un ejemplo") is None
    assert registry.match_chat("quiero mover el cursor") is None


def test_date_csv_and_python_syntax_skills():
    registry = SkillRegistry()
    shifted = registry.run("date_calculator", {
        "operation": "add_days", "date": "2026-11-01", "days": 14,
    })["result"]
    assert shifted["result"] == "2026-11-15"
    csv_result = registry.run("csv_analyzer", {
        "text": "name,score\nAna,18\nLuis,17", "has_header": True,
    })["result"]
    assert csv_result["rows"] == 2
    assert csv_result["columns"] == 2
    python_result = registry.run("python_syntax_check", {
        "code": "def greet():\n    return 'hello'\n",
    })["result"]
    assert python_result["valid"] is True
    assert python_result["executed"] is False
    with pytest.raises(SkillError):
        registry.run("python_syntax_check", {"code": "def broken(:"})


def test_strict_json_and_spanish_intent_variants():
    registry = SkillRegistry()
    with pytest.raises(SkillError):
        registry.run("json_formatter", {"text": '{"value": NaN}'})
    assert registry.match_chat("¿Cuánto es 8 * 8?")[0] == "calculator"
    assert registry.match_chat("¿Qué hora es?")[0] == "time_now"
    assert registry.match_chat("diagnóstico del sistema")[0] == "system_diagnostics"


def test_text_diff_hash_and_base64_skills():
    registry = SkillRegistry()
    diff = registry.run("text_diff", {
        "original": "uno\ndos", "modified": "uno\ntres\ncuatro",
    })["result"]
    assert diff["changed"] is True
    assert diff["added_lines"] == 2
    assert diff["removed_lines"] == 1

    hashed = registry.run("hash_text", {"text": "hola", "algorithm": "sha256"})["result"]
    assert len(hashed["digest"]) == 64
    with pytest.raises(SkillError):
        registry.run("hash_text", {"text": "hola", "algorithm": "md5"})

    encoded = registry.run("base64_codec", {"text": "¡Hola!", "mode": "encode"})["result"]
    decoded = registry.run("base64_codec", {"text": encoded["result"], "mode": "decode"})["result"]
    assert decoded["result"] == "¡Hola!"
    with pytest.raises(SkillError):
        registry.run("base64_codec", {"text": "***", "mode": "decode"})


def test_six_new_analysis_and_productivity_skills():
    registry = SkillRegistry()
    extracted = registry.run("regex_extract", {"text": "Orden A-102 y B-205", "pattern": r"[A-Z]-\d+"})["result"]
    assert extracted["matches"] == ["A-102", "B-205"]

    frequency = registry.run("word_frequency", {"text": "Hola mundo hola"})["result"]
    assert frequency["frequencies"][0] == {"word": "hola", "count": 2}

    reading = registry.run("reading_time", {"text": "uno dos tres cuatro", "words_per_minute": 120})["result"]
    assert reading["seconds"] == 2

    slug = registry.run("slugify", {"text": "Mi Proyecto: Versión 2"})["result"]
    assert slug["slug"] == "mi-proyecto-version-2"

    email = registry.run("email_validator", {"email": "persona@example.com"})["result"]
    assert email["syntactically_valid"] is True and email["verified_mailbox"] is False

    dedup = registry.run("deduplicate_list", {"items": ["Ana", "ana", "Luis"]})["result"]
    assert dedup["items"] == ["Ana", "Luis"]
    assert dedup["removed_count"] == 1


def test_new_skills_are_in_supervised_allowlist():
    from core.brain.tools import SAFE_AGENT_SKILLS
    expected = {"regex_extract", "word_frequency", "reading_time", "slugify", "email_validator", "deduplicate_list"}
    assert expected <= SAFE_AGENT_SKILLS

