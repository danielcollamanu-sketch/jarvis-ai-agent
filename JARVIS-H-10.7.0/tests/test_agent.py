from core.brain.agent import PersonalAgent


class FakeMemory:
    def __init__(self): self.messages = []; self.experiences = []
    def get_recent_context(self, session, limit): return ""
    def relevant_memory_context(self, query, limit): return ""
    def get_similar_corrections(self, query, limit): return ""
    def list_preferences(self): return []
    def get_facts(self, query, limit): return []
    def add_message(self, session, role, content): self.messages.append((session, role, content))
    def log_experience(self, *args): self.experiences.append(args)


class FakeLLM:
    def select_model(self, task_type): return "fake-model"
    def chat(self, message, **kwargs): return "Respuesta de prueba"


def test_agent_orchestrates_and_logs_without_tools():
    memory = FakeMemory()
    agent = PersonalAgent(FakeLLM(), memory, {"memory": {}})
    result = agent.respond("Hola", "session-test")
    assert result.response == "Respuesta de prueba"
    assert [item[1] for item in memory.messages] == ["user", "assistant"]
    assert len(memory.experiences) == 1
    assert result.model == "fake-model"


def test_agent_executes_only_clear_registered_skills_and_injects_awareness():
    from core.skills.registry import SkillRegistry

    memory = FakeMemory()
    skills = SkillRegistry()
    agent = PersonalAgent(
        FakeLLM(), memory, {"memory": {}}, skills=skills,
        awareness=lambda: {"pending_tasks": 2, "llm_status": "online"},
    )
    result = agent.respond("calcula 7 * 6", "session-skills")
    assert result.skill_used == "calculator"
    assert "42" in result.response
    assert len(memory.experiences) == 1

    class ContextLLM(FakeLLM):
        def chat(self, message, **kwargs):
            self.context = kwargs.get("memory_context", "")
            return "Respuesta contextual"

    llm = ContextLLM()
    agent = PersonalAgent(llm, memory, {"memory": {}}, skills=skills,
                          awareness=lambda: {"pending_tasks": 3})
    normal_reply = agent.respond("Necesito que me ayudes con un proyecto", "session-aware")
    assert "pending_tasks" in llm.context
    assert "calculator" in llm.context
    assert normal_reply.memory_used is False  # La telemetría no se cuenta como recuerdo personal.


def test_agent_injects_relevant_supervised_examples_as_reference_context(tmp_path):
    from core.learning import AdaptiveTrainer

    memory = FakeMemory()
    trainer = AdaptiveTrainer(tmp_path / "learning.db")
    trainer.add_training_example(
        user_input="Explícame química con analogías sencillas.",
        ideal_output="Compara cada concepto con una situación cotidiana y define los términos.",
        task_type="study",
    )

    class ContextLLM(FakeLLM):
        def chat(self, message, **kwargs):
            self.context = kwargs.get("memory_context", "")
            return "Respuesta con ejemplos"

    llm = ContextLLM()
    agent = PersonalAgent(llm, memory, {"memory": {}}, learning=trainer)
    agent.respond("Quiero una explicación de química usando analogías", "learning-session", "study")
    assert "EJEMPLOS SUPERVISADOS" in llm.context
    assert "situación cotidiana" in llm.context
    trainer.close()
