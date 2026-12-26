from __future__ import annotations

import ast
import subprocess
from pathlib import Path

import pytest

from core.brain.cognition import CognitiveEngine
from core.brain.specialists import route_specialists
from core.skills.registry import SkillRegistry, SkillError
from core.brain.tools import SAFE_AGENT_SKILLS
from core.workspace.game_quality import GameCodeAuditor, GameAuditError
from core.workspace.projects import ProjectStore
from core.workspace.templates import WorkspaceTemplateFactory

ROOT = Path(__file__).resolve().parents[1]


def test_game_code_audit_detects_engine_frame_delta_and_unsafe_dynamic_execution():
    source = '''const canvas = document.querySelector("canvas");
const ctx = canvas.getContext("2d");
function update(dt) { player.x += 3 * dt; }
function loop(now) { requestAnimationFrame(loop); update(Math.min(0.05, now / 1000)); }
window.addEventListener("keydown", onKeyDown);
eval("alert(1)");
'''
    report = GameCodeAuditor.audit(source, "auto")
    codes = {item["code"] for item in report["findings"]}
    assert report["engine"] == "html_canvas"
    assert report["executed"] is False
    assert "dynamic_code_execution" in codes
    assert "touch_input_missing" in codes
    assert report["score"] < 100


def test_game_audit_rejects_invalid_engine_empty_and_oversized_source():
    with pytest.raises(GameAuditError):
        GameCodeAuditor.audit("  ")
    with pytest.raises(GameAuditError):
        GameCodeAuditor.audit("print('x')", "custom-engine")
    with pytest.raises(GameAuditError):
        GameCodeAuditor.audit("x" * (GameCodeAuditor.MAX_SOURCE_CHARS + 1))


def test_game_project_audit_is_bounded_and_ignores_symlink_files(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    (project / "game.js").write_text('const canvas=document.querySelector("canvas"); function loop(dt){requestAnimationFrame(loop);}', encoding="utf-8")
    external = tmp_path / "outside.js"
    external.write_text('eval("danger")', encoding="utf-8")
    try:
        (project / "outside.js").symlink_to(external)
    except OSError:
        pass
    report = GameCodeAuditor.audit_project(project)
    assert report["files_scanned"] == 1
    assert report["executed"] is False
    assert report["files"][0]["file"] == "game.js"


def test_game_audit_is_registered_and_explicitly_allowlisted():
    registry = SkillRegistry()
    assert len(registry.list_skills()) == 157
    assert "game_code_audit" in SAFE_AGENT_SKILLS
    result = registry.run("game_code_audit", {
        "source": 'const canvas=document.querySelector("canvas"); function loop(dt){ requestAnimationFrame(loop); }',
        "engine": "auto",
    })["result"]
    assert result["engine"] == "html_canvas"
    assert result["executed"] is False
    with pytest.raises(SkillError):
        registry.run("game_code_audit", {"source": 123})


def test_game_requests_get_game_specific_cognitive_and_specialist_routing():
    request = "Diseña y programa un videojuego 2D en Godot con niveles, sprites, colisiones y enemigos."
    profile = CognitiveEngine().analyze(request)
    assert profile.task_type == "game_dev"
    assert "game_dev" in profile.to_dict()["task_type"]
    routing = route_specialists(request)
    team_text = str(routing)
    assert "game_designer" in team_text


def test_game_templates_are_complete_and_javascript_parses(tmp_path):
    store = ProjectStore(tmp_path / "projects.db", tmp_path / "projects")
    project = store.create("Neon Run", "Prototipo de juego 2D")
    factory = WorkspaceTemplateFactory(store)
    html = factory.apply(project["id"], "html_canvas_game")
    pygame = factory.apply(project["id"], "pygame_2d")
    base = store.project_dir(project["id"]) / "templates"
    js_path = base / "html_canvas_game" / "game.js"
    js = js_path.read_text(encoding="utf-8")
    assert all(token in js for token in ("requestAnimationFrame", "Math.hypot", "visibilitychange", "pointerdown", "paused", "over"))
    assert (base / "html_canvas_game" / "index.html").is_file()
    assert "touch-pad" in (base / "html_canvas_game" / "index.html").read_text(encoding="utf-8")
    py_path = base / "pygame_2d" / "main.py"
    ast.parse(py_path.read_text(encoding="utf-8"))
    assert "finally:" in py_path.read_text(encoding="utf-8")
    node = __import__("shutil").which("node")
    if node:
        result = subprocess.run([node, "--check", str(js_path)], capture_output=True, text=True, timeout=10)
        assert result.returncode == 0, result.stderr
    assert "templates/html_canvas_game/game.js" in html["files"]
    assert "templates/pygame_2d/main.py" in pygame["files"]


def test_right_rail_has_showrunner_face_and_creator_studios_preserve_three_rail_order():
    html = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")
    css = (ROOT / "frontend/static/style.css").read_text(encoding="utf-8")
    js = (ROOT / "frontend/static/face_expressions.js").read_text(encoding="utf-8")
    assert html.index('<aside class="left-rail">') < html.index('<section class="main-stage">') < html.index('<aside class="right-rail">')
    assert html.index('class="panel showrunner-face-panel"') < html.index('class="panel active-panel"')
    assert 'data-face-preview="laughing"' in html and 'data-face-preview="skeptical"' in html
    assert 'GAME STUDIO' in html and 'APP &amp; WEB STUDIO' in html and 'CREATIVE STUDIO' in html
    assert 'OFFICE / DOCUMENTOS' in html and 'PC CONTROL' in html and 'VOICE LAB' in html
    assert 'btn-audit-game' in html and '/api/projects/${encodeURIComponent(activeWorkspaceProjectId)}/game-audit' in (ROOT / "frontend/static/app.js").read_text(encoding="utf-8")
    assert 'data-expression="neutral"' in html
    assert 'data-expression="scheming"' in css and 'data-expression="laughing"' in css
    assert 'fromVoiceEmotion' in js and 'startIdleBlink' in js


class _FakeMemory:
    def get_recent_context(self, *args, **kwargs): return ""
    def relevant_memory_context(self, *args, **kwargs): return ""
    def get_similar_corrections(self, *args): return ""
    def list_preferences(self): return []
    def get_facts(self, *args): return []
    def add_message(self, *args, **kwargs): pass
    def log_experience(self, *args): pass


class _SequenceLLM:
    def __init__(self, values): self.values = list(values); self.calls = 0
    def select_model(self, task_type): return "test-model"
    def chat(self, message, **kwargs):
        self.calls += 1
        return self.values.pop(0) if self.values else "No hay más pasos disponibles."


def test_agent_blocks_only_identical_calls_that_already_failed_and_recovers_with_new_args():
    invalid = '{"tool":"skill.calculator","args":{"expression":"1/0"}}'
    valid = '{"tool":"skill.calculator","args":{"expression":"6*7"}}'
    llm = _SequenceLLM([invalid, valid, "El resultado comprobado es 42."])
    from core.brain.agent import PersonalAgent
    agent = PersonalAgent(llm, _FakeMemory(), {"memory": {}, "agent": {"react_enabled": True}}, skills=SkillRegistry())
    reply = agent.respond("Necesito una revisión técnica del cálculo 6 por 7, utiliza herramientas y explica la evidencia", "game-recovery-test")
    assert [item["ok"] for item in reply.tool_trace] == [False, True]
    assert reply.tool_trace[1]["result"]["value"] == 42
    assert "42" in reply.response


def test_agent_blocks_retry_of_same_failed_signature():
    invalid = '{"tool":"skill.calculator","args":{"expression":"1/0"}}'
    llm = _SequenceLLM([invalid, invalid, "No pude calcularlo; la repetición fue bloqueada."])
    from core.brain.agent import PersonalAgent
    agent = PersonalAgent(llm, _FakeMemory(), {"memory": {}, "agent": {"react_enabled": True}}, skills=SkillRegistry())
    reply = agent.respond("Comprueba esta operación y revisa el error con una herramienta", "game-duplicate-fail")
    assert len(reply.tool_trace) == 2
    assert "repeated_failed_call_blocked" in reply.tool_trace[-1]["error"]


def test_game_auditor_auto_detects_godot_javascript_and_generic_sources():
    godot = GameCodeAuditor.audit("extends Node2D\nfunc _physics_process(delta):\n    var p = Input.get_vector('a','d','w','s')\n    velocity = p * delta\n    move_and_slide()", "auto")
    assert godot["engine"] == "godot"
    js = GameCodeAuditor.audit("const game = true;", "auto")
    assert js["engine"] == "javascript"
    generic = GameCodeAuditor.audit("Just a design note.", "auto")
    assert generic["engine"] == "generic"
    pygame = GameCodeAuditor.audit("import pygame\npygame.init()\n", "auto")
    assert pygame["engine"] == "pygame"


def test_game_auditor_reports_pygame_godot_and_shell_risks():
    pygame = GameCodeAuditor.audit("import pygame\nwhile True: pass", "pygame")
    pygame_codes = {finding["code"] for finding in pygame["findings"]}
    assert {"event_loop_missing", "frame_cap_missing", "shutdown_missing", "delta_time_missing", "cleanup_not_guarded"} <= pygame_codes
    godot = GameCodeAuditor.audit("extends Node2D\n", "godot")
    godot_codes = {finding["code"] for finding in godot["findings"]}
    assert {"godot_loop_missing", "godot_input_missing", "godot_delta_missing", "godot_render_or_physics_missing"} <= godot_codes
    shell = GameCodeAuditor.audit("subprocess.run('echo hi', shell=True)", "generic")
    assert any(finding["code"] == "shell_execution" for finding in shell["findings"])


def test_game_auditor_flags_html_sinks_and_missing_loop_controls():
    report = GameCodeAuditor.audit('<canvas></canvas>\ndocument.body.innerHTML = userInput;', "html_canvas")
    codes = {finding["code"] for finding in report["findings"]}
    assert {"missing_game_loop", "keyboard_input_missing", "touch_input_missing", "canvas_responsive_missing", "unsafe_html_sink", "restart_flow_missing"} <= codes


def test_game_project_audit_reports_truncation_and_rejects_invalid_roots(tmp_path):
    project = tmp_path / "game_project"
    project.mkdir()
    for index in range(3):
        (project / f"level_{index}.js").write_text(f"const level{index} = true;", encoding="utf-8")
    limited = GameCodeAuditor.audit_project(project, max_files=1)
    assert limited["files_scanned"] == 1
    assert limited["truncated"] is True
    with pytest.raises(GameAuditError):
        GameCodeAuditor.audit_project(tmp_path / "does-not-exist")
    normal_file = tmp_path / "not-a-directory.js"
    normal_file.write_text("const a = 1", encoding="utf-8")
    with pytest.raises(GameAuditError):
        GameCodeAuditor.audit_project(normal_file)
    with pytest.raises(GameAuditError):
        GameCodeAuditor.audit_project(project, max_files="unbounded")


def test_successful_repeated_react_signature_is_allowed_within_tool_budget():
    call = '{"tool":"skill.calculator","args":{"expression":"6*7"}}'
    llm = _SequenceLLM([call, call, "La herramienta confirmó 42 en dos comprobaciones."])
    from core.brain.agent import PersonalAgent
    agent = PersonalAgent(llm, _FakeMemory(), {"memory": {}, "agent": {"react_enabled": True}}, skills=SkillRegistry())
    reply = agent.respond("Comprueba dos veces el cálculo de 6 por 7 y resume la evidencia", "game-repeat-success")
    assert len(reply.tool_trace) == 2
    assert all(item["ok"] for item in reply.tool_trace)
    assert [item["result"]["value"] for item in reply.tool_trace] == [42, 42]


def test_showrunner_face_revision_has_24_styles_and_authentic_tv_host_features():
    html = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")
    css = (ROOT / "frontend/static/style.css").read_text(encoding="utf-8")
    source = (ROOT / "frontend/static/face_expressions.js").read_text(encoding="utf-8")
    assert "face-top-hat" in html and "face-test-pattern" in html
    assert "MEJORAR" not in html
    assert "maniacal" in source and "narcissistic" in source and "insane" in source
    for name in ("maniacal", "narcissistic", "sadistic", "shocked", "clenched", "insane", "blushing", "proud"):
        assert f'data-expression="{name}"' in css
    assert "clearPreview" in source and "fromVoiceEmotion" in source
