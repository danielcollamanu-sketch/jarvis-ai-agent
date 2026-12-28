from core.brain.agent import PersonalAgent
from core.skills.registry import SkillRegistry


class Memory:
    def __init__(self): self.messages=[]; self.experiences=[]
    def get_recent_context(self, *args, **kwargs): return ""
    def relevant_memory_context(self, *args, **kwargs): return ""
    def get_similar_corrections(self, *args): return ""
    def list_preferences(self): return []
    def get_facts(self, *args): return []
    def add_message(self, *args, **kwargs): self.messages.append(args)
    def log_experience(self, *args): self.experiences.append(args)


class ReactLLM:
    def __init__(self, answers): self.answers=list(answers); self.calls=[]
    def select_model(self, task_type): return "fake-model"
    def chat(self, message, **kwargs):
        self.calls.append((message, kwargs))
        return self.answers.pop(0) if self.answers else "Respuesta final"


def test_react_runs_allowlisted_tool_and_logs_trace():
    llm=ReactLLM(['{"tool":"skill.calculator","args":{"expression":"2+2"}}', 'El resultado es 4.'])
    memory=Memory(); skills=SkillRegistry()
    agent=PersonalAgent(llm,memory,{"memory":{},"agent":{"react_enabled":True}},skills=skills)
    reply=agent.respond("Necesito que resuelvas una operación y luego expliques el resultado", "react-session")
    assert reply.tool_trace[0]["ok"] is True
    assert reply.tool_trace[0]["result"]["value"] == 4
    assert "resultado es 4" in reply.response.lower()
    assert "PROTOCOLO DE HERRAMIENTAS JARVIS-H" in llm.calls[0][1]["system_addendum"]
    assert len(memory.messages)==2


def test_react_rejects_mutating_skill_even_if_model_requests_it():
    llm=ReactLLM(['{"tool":"skill.task_create","args":{"title":"peligroso"}}', 'No puedo crear esa tarea sin la función autorizada.'])
    agent=PersonalAgent(llm,Memory(),{"memory":{},"agent":{"react_enabled":True}},skills=SkillRegistry())
    reply=agent.respond("Crea una tarea", "react-denied")
    assert reply.tool_trace[0]["ok"] is False
    assert "autorizada" in reply.tool_trace[0]["error"].lower()
    assert "task_create" not in str(reply.tool_trace[0].get("result"))


def test_react_maximum_four_tool_invocations():
    call='{"tool":"skill.calculator","args":{"expression":"1+1"}}'
    llm=ReactLLM([call,call,call,call,"Resumen de cuatro comprobaciones."])
    agent=PersonalAgent(llm,Memory(),{"memory":{},"agent":{"react_enabled":True,"react_max_iterations":9}},skills=SkillRegistry())
    reply=agent.respond("Haz una comprobación", "react-limit", thinking_mode="deep")
    assert len(reply.tool_trace)==4
    assert len(llm.calls)==5


def test_tool_parser_requires_exact_json_and_rejects_duplicates_or_prose():
    assert PersonalAgent._extract_tool_call('texto {"tool":"skill.calculator","args":{}}') is None
    assert PersonalAgent._extract_tool_call('{"tool":"skill.calculator","tool":"skill.time_now","args":{}}') is None
    assert PersonalAgent._extract_tool_call('{"tool":"skill.calculator","args":{"x":NaN}}') is None
    assert PersonalAgent._extract_tool_call('{"tool":"action.click","args":{}}') is None
    assert PersonalAgent._extract_tool_call('```json\n{"tool":"skill.calculator","args":{"expression":"2+2"}}\n```') == (
        "skill.calculator", {"expression":"2+2"})


def test_stream_agent_emits_chunks_and_persists_final_answer():
    class StreamLLM(ReactLLM):
        def chat_stream(self, message, **kwargs):
            yield "Hola "
            yield "desde streaming"
    memory=Memory(); agent=PersonalAgent(StreamLLM(["Borrador listo"]),memory,{"memory":{},"agent":{"react_enabled":False}})
    events=list(agent.respond_stream("Saluda", "stream-session"))
    assert [item["event"] for item in events][-1] == "end"
    chunks=[item["data"]["text"] for item in events if item["event"]=="chunk"]
    assert "".join(chunks)=="Hola desde streaming"
    assert len(memory.messages)==2


def test_json_and_sse_entrypoints_share_identical_react_result_and_trace():
    tool_call = '{"tool":"skill.calculator","args":{"expression":"8*8"}}'
    first_llm = ReactLLM([tool_call, "El resultado es 64."])
    first = PersonalAgent(first_llm, Memory(), {"memory": {}, "agent": {"react_enabled": True}}, skills=SkillRegistry())
    json_reply = first.respond("Necesito una explicación del resultado de evaluar 8 por 8 con una herramienta", "same-path")

    second_llm = ReactLLM([tool_call, "El resultado es 64."])
    second = PersonalAgent(second_llm, Memory(), {"memory": {}, "agent": {"react_enabled": True}}, skills=SkillRegistry())
    events = list(second.respond_stream("Necesito una explicación del resultado de evaluar 8 por 8 con una herramienta", "same-path"))
    stream_end = next(item["data"] for item in events if item["event"] == "end")
    streamed_text = "".join(item["data"]["text"] for item in events if item["event"] == "chunk")

    assert json_reply.response == streamed_text == stream_end["text"]
    assert json_reply.tool_trace == stream_end["tool_trace"]
    assert len(first_llm.calls) == len(second_llm.calls) == 2


def test_deep_mode_allows_four_supervised_tool_steps():
    call='{"tool":"skill.calculator","args":{"expression":"3*3"}}'
    llm=ReactLLM([call,call,call,call,"Verifiqué cuatro pasos y el resultado es 9."])
    agent=PersonalAgent(llm,Memory(),{"memory":{},"agent":{"react_enabled":True,"react_max_iterations":4}},skills=SkillRegistry())
    events=list(agent.respond_stream("Audita este proceso y confirma sus cifras usando varios pasos de herramienta", "deep-four", thinking_mode="deep"))
    end=next(item["data"] for item in events if item["event"]=="end")
    assert len(end["tool_trace"])==4
    assert len(llm.calls)==5


def test_deep_reasoning_budget_reaches_tool_selection_call():
    llm = ReactLLM(["Respuesta final verificada."])
    config = {
        "memory": {},
        "cognition": {"output_token_budgets": {"compact": 800, "standard": 1800, "extended": 5000}},
        "agent": {"react_enabled": True, "react_max_iterations": 12},
    }
    agent = PersonalAgent(llm, Memory(), config, skills=SkillRegistry())
    agent.respond(
        "Diseña, implementa, integra y verifica un videojuego completo con varios sistemas, pruebas y exportación",
        "deep-budget", thinking_mode="deep",
    )
    assert llm.calls
    assert llm.calls[0][1]["max_tokens"] == 5000
