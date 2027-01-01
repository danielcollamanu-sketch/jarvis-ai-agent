from __future__ import annotations

import base64
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from core.brain.llm_manager import LLMManager
from core.brain.agent import PersonalAgent
from core.brain.task_graph import TaskGraph
from core.brain.verification import ResponseVerifier
from core.skills.registry import Skill, SkillError, SkillRegistry
from tools.app_control import AppControl, AppControlError
from tools.media_processor import MediaProcessor, MediaError
from voice.local_voice import LocalVoiceService
from voice.authorized_profiles import AuthorizedVoiceProfiles, VoiceProfileError


VALID_GRAPH = {
    "tasks": [
        {"id": "research", "title": "Investigar requisitos", "depends_on": [],
         "estimated_minutes": 10, "acceptance_criteria": "Fuentes y requisitos documentados"},
        {"id": "design", "title": "Diseñar arquitectura", "depends_on": ["research"],
         "estimated_minutes": 15, "acceptance_criteria": "Diagrama y decisiones revisadas"},
        {"id": "test", "title": "Verificar solución", "depends_on": ["design"],
         "estimated_minutes": 20, "acceptance_criteria": "Pruebas reproducibles aprobadas"},
    ]
}


class MemoryStub:
    def get_recent_context(self, *args, **kwargs): return ""
    def relevant_memory_context(self, *args, **kwargs): return ""
    def get_similar_corrections(self, *args): return ""
    def list_preferences(self): return []
    def get_facts(self, *args): return []
    def add_message(self, *args, **kwargs): pass
    def log_experience(self, *args): pass


def test_structured_plan_parser_rejects_duplicate_json_keys_and_cycles():
    assert LLMManager._parse_plan_json('{"tasks":[],"tasks":[]}') is None
    cyclic = {"tasks": [
        {"id": "a", "title": "A", "depends_on": ["b"]},
        {"id": "b", "title": "B", "depends_on": ["a"]},
    ]}
    assert LLMManager._parse_plan_json(json.dumps(cyclic)) is None


def test_structured_planner_returns_validated_graph_without_claiming_execution():
    manager = object.__new__(LLMManager)
    manager.chat = lambda *args, **kwargs: json.dumps(VALID_GRAPH)
    result = manager.plan_task_graph("Construye un sistema de extremo a extremo", "Contrato de ejecución")
    assert result["status"] == "validated"
    assert result["execution"] == "not_started"
    assert result["task_count"] == 3
    assert result["layers"] == [["research"], ["design"], ["test"]]
    assert result["critical_path_minutes_estimate"] == 45


def test_structured_planner_repairs_invalid_json_once_then_validates():
    manager = object.__new__(LLMManager)
    outputs = iter(["No es JSON", json.dumps(VALID_GRAPH)])
    calls = []
    def fake_chat(*args, **kwargs):
        calls.append(args[0])
        return next(outputs)
    manager.chat = fake_chat
    result = manager.plan_task_graph("Prepara un proyecto complejo")
    assert result and result["status"] == "validated"
    assert len(calls) == 2
    assert "SALIDA A REPARAR" in calls[1]


def test_structured_planner_does_not_retry_provider_unavailable_message():
    manager = object.__new__(LLMManager)
    calls = []
    manager.chat = lambda *args, **kwargs: calls.append(args[0]) or "No pude conectar con el motor lingüístico."
    assert manager.plan_task_graph("Proyecto complejo") is None
    assert len(calls) == 1


def test_agent_injects_validated_graph_as_data_for_program_scale_task():
    class FakeLLM:
        def __init__(self): self.context = ""; self.plan_calls = 0
        def select_model(self, task_type): return "local-test"
        def plan_task_graph(self, objective, execution_brief="", **kwargs):
            self.plan_calls += 1
            return {"status": "validated", **TaskGraph.build(VALID_GRAPH["tasks"]).to_dict(),
                    "execution": "not_started"}
        def chat(self, prompt, **kwargs):
            self.context = kwargs.get("memory_context", "")
            return "Propuesta de trabajo con etapas, dependencias y criterios de validación."
    llm = FakeLLM()
    agent = PersonalAgent(llm, MemoryStub(), {"memory": {}, "agent": {"react_enabled": False}})
    events = list(agent.respond_stream(
        "Construye desde cero un sistema completo, investiga, diseña arquitectura, implementa módulos, integra, prueba y documenta",
        thinking_mode="deep",
    ))
    end = events[-1]["data"]
    phases = [event.get("data", {}).get("stage") for event in events if event["event"] == "phase"]
    assert llm.plan_calls == 1
    assert "structured_planning" in phases
    assert end["cognitive_profile"]["structured_plan"]["status"] == "validated"
    assert end["cognitive_profile"]["structured_plan"]["execution"] == "not_started"
    assert "PLAN ESTRUCTURADO VALIDADO" in llm.context


def test_agent_uses_one_targeted_repair_if_deterministic_format_audit_still_fails():
    class FakeLLM:
        def __init__(self): self.repair_calls = 0
        def select_model(self, task_type): return "local-test"
        def chat(self, prompt, **kwargs): return "Esto no tiene formato JSON."
        def review_answer(self, request, draft, **kwargs):
            return {"text": "Esta revisión tampoco entrega JSON.", "reviewed": True,
                    "changed": True, "reason": "completed"}
        def repair_answer(self, request, draft, issues, **kwargs):
            self.repair_calls += 1
            return {"text": '{"status":"ok","steps":["analizar","verificar"]}',
                    "repaired": True, "reason": "completed"}
    llm = FakeLLM()
    agent = PersonalAgent(llm, MemoryStub(), {"memory": {}, "agent": {"react_enabled": False},
                                                  "cognition": {"review_enabled": True}})
    events = list(agent.respond_stream("Analiza el problema y devuelve JSON", thinking_mode="deep"))
    end = events[-1]["data"]
    assert llm.repair_calls == 1
    assert json.loads(end["text"])["status"] == "ok"
    assert end["quality_gate"]["passed"] is True
    assert end["review_status"] == "targeted_repair"


def test_agent_rejects_review_candidate_that_introduces_more_contract_issues():
    class FakeLLM:
        def select_model(self, task_type): return "local-test"
        def chat(self, prompt, **kwargs): return '{"status":"ok"}'
        def review_answer(self, request, draft, **kwargs):
            return {"text": "Respuesta sin JSON", "reviewed": True, "changed": True, "reason": "completed"}
    agent = PersonalAgent(FakeLLM(), MemoryStub(), {"memory": {}, "agent": {"react_enabled": False}})
    events = list(agent.respond_stream("Devuelve JSON válido", thinking_mode="deep"))
    end = events[-1]["data"]
    assert end["text"] == '{"status":"ok"}'
    assert end["quality_gate"]["passed"] is True
    assert end["review_status"] == "review_not_improved"


def test_response_verifier_rejects_duplicate_json_keys_and_accepts_bullet_contract():
    verifier = ResponseVerifier()
    assert not verifier.audit("Devuelve JSON", '{"x":1,"x":2}', [], {"format_requirements": ["json"]})["passed"]
    good = verifier.audit("Responde con viñetas", "- uno\n- dos", [], {"format_requirements": ["bullets"]})
    assert good["passed"] is True


def test_skill_registry_rejects_non_json_or_oversized_tool_results_and_counts_failure(tmp_path, monkeypatch):
    import core.skills.registry as registry_module
    monkeypatch.setattr(registry_module, "PROJECT_ROOT", tmp_path)
    registry = SkillRegistry()
    registry._register(Skill("bad_output", "Bad output", "test", "test", "{}", lambda args: {"bad": {1, 2}}))
    with pytest.raises(SkillError, match="JSON"):
        registry.run("bad_output", {})
    assert registry.skill_profile("bad_output")["failures"] == 1

    registry._register(Skill("large_output", "Large output", "test", "test", "{}", lambda args: {"data": "x" * 70_000}))
    with pytest.raises(SkillError, match="límite"):
        registry.run("large_output", {})
    assert registry.skill_profile("large_output")["success_rate"] == 0


def test_skill_registry_rejects_deep_arguments_and_nonfinite_values(tmp_path, monkeypatch):
    import core.skills.registry as registry_module
    monkeypatch.setattr(registry_module, "PROJECT_ROOT", tmp_path)
    registry = SkillRegistry()
    deeply_nested = {"x": {"x": {"x": {"x": {"x": {"x": {"x": {"x": {"x": 1}}}}}}}}}
    with pytest.raises(SkillError): registry.run("json_formatter", {"text": "ok", "deep": deeply_nested})
    with pytest.raises(SkillError): registry.run("calculator", {"expression": "1+1", "not_finite": float("nan")})


def test_regex_tool_rejects_catastrophic_backtracking_patterns(tmp_path, monkeypatch):
    import core.skills.registry as registry_module
    monkeypatch.setattr(registry_module, "PROJECT_ROOT", tmp_path)
    registry = SkillRegistry()
    with pytest.raises(SkillError, match="potencialmente costosa"):
        registry.run("regex_extract", {"text": "a" * 10000 + "!", "pattern": "(a+)+$"})
    with pytest.raises(SkillError, match="potencialmente costosa"):
        registry.run("regex_extract", {"text": "abc", "pattern": r"(a)\1+"})
    with pytest.raises(SkillError, match="potencialmente costosa"):
        registry.run("regex_extract", {"text": "a" * 10000 + "!", "pattern": r"(a|aa)+$"})
    safe = registry.run("regex_extract", {"text": "ID A-102 y B-205", "pattern": r"[A-Z]-\d+"})
    assert safe["result"]["matches"] == ["A-102", "B-205"]


def test_web_search_count_rejects_boolean_instead_of_treating_true_as_one(tmp_path, monkeypatch):
    import os
    import core.skills.registry as registry_module
    monkeypatch.setattr(registry_module, "PROJECT_ROOT", tmp_path)
    monkeypatch.setenv("BRAVE_SEARCH_API_KEY", "test-key")
    registry = SkillRegistry()
    with pytest.raises(SkillError, match="entero"):
        registry.run("web_search", {"query": "documentación de prueba", "count": True})


def test_app_control_canonicalizes_idn_but_keeps_exact_host_allowlist(monkeypatch):
    opened = []
    monkeypatch.setattr("tools.app_control.webbrowser.open", lambda url, **kwargs: opened.append(url) or True)
    control = AppControl({"pc_control": {"enabled": True, "applications": {},
        "allowed_web_hosts": ["xn--bcher-kva.example", "docs.example.com"]}})
    assert control.open_url("https://bücher.example/path")["status"] == "opened"
    assert opened[-1] == "https://xn--bcher-kva.example/path"
    with pytest.raises(PermissionError): control.open_url("https://sub.docs.example.com/guide")
    with pytest.raises(AppControlError): control.open_url("https://docs.example.com:80/")
    with pytest.raises(AppControlError): control.open_url("https://user@docs.example.com/")
    with pytest.raises(AppControlError): control.open_url("https://docs.example.com/\r\nHost:evil")


def test_media_processor_rejects_symlinked_upload_root_and_source(tmp_path):
    outside = tmp_path / "outside"; outside.mkdir()
    uploads_target = outside / "uploads"; uploads_target.mkdir()
    root_link = tmp_path / "linked-uploads"
    try:
        root_link.symlink_to(uploads_target, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("El entorno no permite crear enlaces simbólicos")
    with pytest.raises(MediaError, match="enlaces simbólicos"):
        MediaProcessor(root_link, tmp_path / "exports-a")

    uploads = tmp_path / "uploads"; uploads.mkdir()
    victim = outside / "victim.wav"; victim.write_bytes(b"RIFF" + b"x" * 200)
    try:
        (uploads / "escape.wav").symlink_to(victim)
    except (OSError, NotImplementedError):
        pytest.skip("El entorno no permite crear enlaces simbólicos")
    processor = MediaProcessor(uploads, tmp_path / "exports-b")
    with pytest.raises(MediaError): processor._source("escape.wav")


def test_media_extract_audio_creates_unique_wav_with_audio_only_mapping(tmp_path, monkeypatch):
    uploads = tmp_path / "uploads"; uploads.mkdir()
    (uploads / "source.mp4").write_bytes(b"0" * 100)
    processor = MediaProcessor(uploads, tmp_path / "exports")
    monkeypatch.setattr("tools.media_processor.shutil.which", lambda name: "/usr/bin/ffmpeg")
    calls = []
    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        Path(command[-1]).write_bytes(b"RIFF" + b"WAVE" + b"0" * 100)
        return __import__("subprocess").CompletedProcess(command, 0, "", "")
    monkeypatch.setattr("tools.media_processor.subprocess.run", fake_run)
    first = processor.extract_audio("source.mp4")
    second = processor.extract_audio("source.mp4")
    assert first["operation"] == "audio_extracted" and first["audio_only"] is True
    assert first["filename"] != second["filename"]
    command = calls[0][0]
    assert "-protocol_whitelist" in command and "file,pipe" in command
    assert command[command.index("-map") + 1] == "0:a:0?"
    assert calls[0][1]["shell"] is False


def _wav_bytes(size=5000):
    return b"RIFF" + (size - 8).to_bytes(4, "little") + b"WAVE" + b"\x00" * (size - 12)


def test_local_voice_audio_container_validation_and_language_codes():
    encoded = base64.b64encode(_wav_bytes()).decode("ascii")
    assert LocalVoiceService._decode_audio(encoded).startswith(b"RIFF")
    with pytest.raises(ValueError, match="no parece"):
        LocalVoiceService._decode_audio(base64.b64encode(b"not an audio container" * 20).decode("ascii"))
    assert LocalVoiceService._language_code("es-PE") == "es"
    with pytest.raises(ValueError): LocalVoiceService._language_code("../../etc/passwd")


def test_authorized_voice_profiles_require_attestation_and_store_sample_fingerprint(tmp_path):
    uploads = tmp_path / "uploads"; uploads.mkdir()
    sample = uploads / "voice.wav"; sample.write_bytes(_wav_bytes())
    store = tmp_path / "data" / "profiles.json"
    profiles = AuthorizedVoiceProfiles({"voice": {"voice_clone_enabled": True}}, uploads, store)
    with pytest.raises(PermissionError, match="permiso expreso"):
        profiles.register("my_voice", "My voice", "voice.wav", False)
    result = profiles.register("my_voice", "My voice", "voice.wav", True)
    assert result["consent_attested"] is True
    loaded = AuthorizedVoiceProfiles({"voice": {"voice_clone_enabled": True}}, uploads, store)
    assert loaded.list_profiles()[0]["id"] == "my_voice"
    sample.write_bytes(_wav_bytes()[:-1] + b"1")
    with pytest.raises(PermissionError, match="muestra cambió"):
        loaded.synthesize("my_voice", "Hola", "es")


def test_authorized_voice_profile_delete_revokes_profile_but_not_uploaded_source(tmp_path):
    uploads = tmp_path / "uploads"; uploads.mkdir()
    sample = uploads / "voice.wav"; sample.write_bytes(_wav_bytes())
    profiles = AuthorizedVoiceProfiles({"voice": {"voice_clone_enabled": True}}, uploads, tmp_path / "profiles.json")
    profiles.register("my_voice", "My voice", "voice.wav", True)
    result = profiles.delete("my_voice")
    assert result["sample_deleted"] is False
    assert sample.is_file()
    assert profiles.list_profiles() == []


def test_voice_profile_request_requires_actual_boolean_attestation():
    from backend.main import VoiceProfileRegisterRequest
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        VoiceProfileRegisterRequest(profile_id="my_voice", label="My voice", sample_filename="voice.wav",
                                     consent_confirmed="false")
    payload = VoiceProfileRegisterRequest(profile_id="my_voice", label="My voice", sample_filename="voice.wav",
                                           consent_confirmed=True)
    assert payload.consent_confirmed is True


def test_voice_profile_feature_is_disabled_by_default_and_model_never_auto_downloaded(tmp_path):
    uploads = tmp_path / "uploads"; uploads.mkdir()
    service = AuthorizedVoiceProfiles({"voice": {}}, uploads, tmp_path / "profiles.json")
    assert service.status()["enabled"] is False
    with pytest.raises(RuntimeError, match="desactivada"):
        service.register("my_voice", "My voice", "voice.wav", True)
    with pytest.raises(RuntimeError, match="desactivada"):
        service.synthesize("my_voice", "Hola")


def test_interface_preserves_original_left_center_right_order_and_composer():
    root = Path(__file__).resolve().parents[1]
    html = (root / "frontend/templates/index.html").read_text(encoding="utf-8")
    css = (root / "frontend/static/style.css").read_text(encoding="utf-8")
    left = html.index('<aside class="left-rail">')
    center = html.index('<section class="main-stage">')
    right = html.index('<aside class="right-rail">')
    assert left < center < right
    composer = html.index('<div class="composer-wrap">')
    chat_view = html.index('id="chat-view"')
    assert center < chat_view < composer < right
    assert '.left-rail{order:0!important}' in css
    assert '.main-stage{order:1!important}' in css
    assert '.right-rail{order:2!important;display:grid!important' in css
    assert 'grid-template-columns:244px minmax(0,1fr) 232px' in css


def test_special_feature_routes_and_frontend_controls_are_registered():
    from backend.main import app
    routes = {(route.path, method) for route in app.routes
              for method in getattr(route, "methods", set())}
    expected = {
        ("/api/media/extract-audio", "POST"),
        ("/api/media/inspect", "POST"),
        ("/api/media/convert", "POST"),
        ("/api/voice/transcribe", "POST"),
        ("/api/voice/synthesize", "POST"),
        ("/api/voice/profiles", "GET"),
        ("/api/voice/profiles", "POST"),
        ("/api/voice/synthesize-profile", "POST"),
    }
    assert expected <= routes
    root = Path(__file__).resolve().parents[1]
    html = (root / "frontend/templates/index.html").read_text(encoding="utf-8")
    js = (root / "frontend/static/app.js").read_text(encoding="utf-8")
    for element_id in ("btn-extract-audio", "voice-profile-consent", "btn-register-voice-profile",
                       "btn-synthesize-voice-profile", "voice-profile-player"):
        assert f'id="{element_id}"' in html
    assert "/api/voice/profiles" in js
    assert "/api/voice/synthesize-profile" in js
    assert "/api/media/extract-audio" in js


def test_local_whisper_transcription_uses_validated_audio_and_local_backend(monkeypatch):
    import sys, types
    from types import SimpleNamespace
    calls = []
    class FakeWhisper:
        def __init__(self, *args, **kwargs): calls.append(("init", args, kwargs))
        def transcribe(self, filename, **kwargs):
            calls.append(("transcribe", Path(filename).suffix, kwargs))
            return iter([SimpleNamespace(text=" Hola "), SimpleNamespace(text="JARVIS")]), SimpleNamespace(language="es")
    module = types.ModuleType("faster_whisper")
    module.WhisperModel = FakeWhisper
    monkeypatch.setitem(sys.modules, "faster_whisper", module)
    service = LocalVoiceService({"voice": {"local_stt_enabled": True, "whisper_model": "tiny"}})
    encoded = base64.b64encode(_wav_bytes()).decode("ascii")
    result = service.transcribe(encoded, "es-PE")
    assert result["text"] == "Hola JARVIS"
    assert result["provider"] == "faster-whisper-local"
    assert result["audio_saved"] is False
    assert calls[0][1] == ("tiny",)
    assert calls[1][1] == ".wav"
    assert calls[1][2]["condition_on_previous_text"] is False
    assert service.status()["whisper_loaded"] is True


def test_local_piper_synthesis_uses_safe_command_and_validates_output(tmp_path, monkeypatch):
    import subprocess
    model = tmp_path / "voice.onnx"
    model.write_bytes(b"model")
    service = LocalVoiceService({"voice": {"local_tts_enabled": True, "piper_model": str(model)}})
    monkeypatch.setattr("voice.local_voice.shutil.which", lambda _name: "/usr/bin/piper")
    commands = []
    def fake_run(command, **kwargs):
        commands.append((command, kwargs))
        output = Path(command[command.index("--output_file") + 1])
        output.write_bytes(_wav_bytes())
        return subprocess.CompletedProcess(command, 0, "", "")
    monkeypatch.setattr("voice.local_voice.subprocess.run", fake_run)
    result = service.synthesize("Hola, JARVIS")
    assert result["provider"] == "piper-local"
    assert base64.b64decode(result["audio_base64"]).startswith(b"RIFF")
    assert commands[0][1]["shell"] is False
    assert commands[0][1]["timeout"] == 90


def test_authorized_xtts_synthesis_runs_only_with_registered_unchanged_local_sample(tmp_path, monkeypatch):
    import sys, types
    uploads = tmp_path / "uploads"; uploads.mkdir()
    (uploads / "voice.wav").write_bytes(_wav_bytes())
    model = tmp_path / "model.pth"; model.write_bytes(b"local-model")
    config = tmp_path / "config.json"; config.write_text("{}", encoding="utf-8")
    service = AuthorizedVoiceProfiles(
        {"voice": {"voice_clone_enabled": True, "xtts_model_path": str(model),
                   "xtts_config_path": str(config)}}, uploads, tmp_path / "data" / "profiles.json")
    service.register("my_voice", "My voice", "voice.wav", True)
    calls = []
    class FakeTTS:
        def __init__(self, **kwargs): calls.append(("init", kwargs))
        def tts_to_file(self, **kwargs):
            calls.append(("synthesize", kwargs["language"], kwargs["text"]))
            Path(kwargs["file_path"]).write_bytes(_wav_bytes())
    package = types.ModuleType("TTS"); package.__path__ = []
    api = types.ModuleType("TTS.api"); api.TTS = FakeTTS
    monkeypatch.setitem(sys.modules, "TTS", package)
    monkeypatch.setitem(sys.modules, "TTS.api", api)
    result = service.synthesize("my_voice", "Hola, Daniel", "es")
    assert result["provider"] == "xtts-local"
    assert result["profile_id"] == "my_voice"
    assert base64.b64decode(result["audio_base64"]).startswith(b"RIFF")
    assert calls[0][1]["model_path"] == str(model)
    assert calls[1][1:] == ("es", "Hola, Daniel")


def test_pc_control_routes_are_exposed_but_disabled_by_default_config():
    from backend.main import app
    routes = {(route.path, method) for route in app.routes
              for method in getattr(route, "methods", set())}
    assert ("/api/system/apps", "GET") in routes
    assert ("/api/system/apps/{app_id}/launch", "POST") in routes
    assert ("/api/system/open-url", "POST") in routes
    config = __import__("yaml").safe_load((Path(__file__).resolve().parents[1] / "config/config.yaml").read_text(encoding="utf-8"))
    assert config["pc_control"]["enabled"] is False


def test_optional_xtts_install_guide_matches_runtime_error_and_keeps_feature_opt_in():
    root = Path(__file__).resolve().parents[1]
    requirements = (root / "requirements-voice-clone.txt").read_text(encoding="utf-8")
    guide = (root / "VOICE_CLONE_SETUP.md").read_text(encoding="utf-8")
    runtime = (root / "voice/authorized_profiles.py").read_text(encoding="utf-8")
    assert "coqui-tts==0.28.0" in requirements
    assert "VOICE_CLONE_SETUP.md" in runtime
    assert "requirements-voice-clone.txt" in guide
    assert "voice.voice_clone_enabled: false" in guide
    assert "no equivale a consentimiento" in guide


def test_skill_registry_rejects_python_tuples_that_json_encoder_would_coerce(tmp_path, monkeypatch):
    import core.skills.registry as registry_module
    monkeypatch.setattr(registry_module, "PROJECT_ROOT", tmp_path)
    registry = SkillRegistry()
    registry._register(Skill("tuple_output", "Tuple output", "test", "test", "{}",
                             lambda args: {"value": ("a", {"nested": [1, 2]})}))
    with pytest.raises(SkillError, match="tipos JSON nativos"):
        registry.run("tuple_output", {})
    assert registry.skill_profile("tuple_output")["failures"] == 1


def test_llm_targeted_repair_preserves_original_on_unavailable_provider():
    manager = object.__new__(LLMManager)
    manager.select_model = lambda task_type: "local-model"
    manager.chat = lambda *args, **kwargs: '{"ok": true, "steps": ["verificar"]}'
    repaired = manager.repair_answer("Devuelve JSON", "No es JSON", ["requested_json_missing_or_invalid"])
    assert repaired["repaired"] is True
    assert json.loads(repaired["text"])["ok"] is True

    manager.chat = lambda *args, **kwargs: "No pude conectar con el motor lingüístico."
    unavailable = manager.repair_answer("Devuelve JSON", "Borrador original", ["requested_json_missing_or_invalid"])
    assert unavailable["text"] == "Borrador original"
    assert unavailable["repaired"] is False


def test_llm_quality_review_is_bounded_and_falls_back_to_original():
    manager = object.__new__(LLMManager)
    manager.select_model = lambda task_type: "local-model"
    prompts = []
    manager.chat = lambda prompt, **kwargs: prompts.append(prompt) or "Respuesta corregida y concisa."
    result = manager.review_answer("Explica el resultado", "Borrador inicial", task_type="reasoning")
    assert result["reviewed"] is True and result["changed"] is True
    assert "No reveles razonamiento privado" in prompts[0]  # El revisor no pide ni expone CoT.
    assert "BORRADOR" in prompts[0]

    manager.chat = lambda *args, **kwargs: "No pude conectar con el motor lingüístico."
    unavailable = manager.review_answer("Petición", "Respuesta original")
    assert unavailable["text"] == "Respuesta original"
    assert unavailable["reviewed"] is False
