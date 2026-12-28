"""v39: capacidades del entorno en tiempo de ejecución.

Adoptado de la tanda recibida (``test_105_runtime_capabilities.py`` del
paquete externo): en nuestro árbol ese módulo no existía, así que se
implementó de verdad (`core/ops/runtime_capabilities.py` + las 4 skills
de `core/skills/runtime_tools.py`) en vez de copiar el test a ciegas.
Con ello el catálogo pasa de 186 a 190 skills *reales*; las copias de
190 de test_116/117/118/119/122 coinciden ahora en la cifra, pero se
conservan nuestras copias con el resto de aserciones verificadas.

Contrato fijado: probes acotados (CUDA/torch, Playwright), informe de
entorno y preflight de voz de solo lectura, sonda del LLM local solo
contra loopback sin prompts ni redirecciones, e integridad del
proyecto con ast.parse (nunca se ejecuta el código).
"""
from __future__ import annotations

import json
from pathlib import Path

from core.ops import runtime_capabilities as runtime_caps
from core.ops.runtime_capabilities import (
    build_environment_report,
    build_project_integrity_report,
    build_voice_preflight,
    probe_browser,
    probe_cuda,
    probe_local_llm,
)


def test_probe_cuda_returns_bounded_shape():
    result = probe_cuda()
    assert set(result) >= {"available", "torch_installed", "torch_version", "devices", "detail"}
    assert isinstance(result["available"], bool)
    assert isinstance(result["devices"], list)
    assert isinstance(result["detail"], str)


def test_probe_browser_does_not_run_smoke_test_by_default():
    result = probe_browser(run_smoke_test=False)
    assert isinstance(result["playwright_installed"], bool)
    assert isinstance(result["installed"], bool)
    assert result["smoke_test"] == {
        "attempted": False, "passed": False, "detail": "No solicitado."
    }


def test_environment_report_is_read_only_and_has_expected_sections(tmp_path: Path):
    report = build_environment_report(project_root=tmp_path, voice_status={})
    assert {"host", "hardware", "voice", "browser", "build", "checks", "summary", "notes"} <= set(report)
    assert report["summary"]["check_count"] == len(report["checks"])
    assert all(item["status"] in {"ok", "warn", "error"} for item in report["checks"])
    assert not (tmp_path / "data").exists()
    assert not (tmp_path / "runtime").exists()


def test_voice_preflight_contains_only_voice_and_gpu_checks(tmp_path: Path):
    report = build_voice_preflight(project_root=tmp_path, voice_status={})
    assert set(report) == {"voice", "cuda", "checks", "summary", "notes"}
    assert {item["id"] for item in report["checks"]} <= {"cuda", "rvc", "xtts", "piper", "audio"}


def test_report_handles_broken_optional_environment_without_raising(tmp_path: Path):
    status = {
        "enabled": True,
        "ready": False,
        "device": "cuda",
        "paths": {
            "rvc_root": "vendor/RVC",
            "model": "voice/model.pth",
            "index": "voice/model.index",
            "xtts_model": "models/xtts/model.pth",
            "xtts_config": "models/xtts/config.json",
            "piper_model": "models/piper/model.onnx",
        },
    }
    report = build_environment_report(project_root=tmp_path, voice_status=status)
    assert report["voice"]["mr_puzzles_enabled"] is True
    assert report["voice"]["mr_puzzles_ready"] is False
    assert report["voice"]["rvc"]["ready"] is False
    assert report["voice"]["xtts"]["ready"] is False
    assert report["voice"]["piper"]["ready"] is False


def test_capability_auditor_skills_are_registered_and_agent_safe():
    from core.brain.tools import SAFE_AGENT_SKILLS
    from core.skills.registry import SkillRegistry

    registry = SkillRegistry()
    skill_ids = {item["id"] for item in registry.list_skills()}
    expected = {"runtime_capability_audit", "voice_stack_preflight", "local_llm_preflight", "project_integrity_audit"}
    assert expected <= skill_ids
    assert expected <= SAFE_AGENT_SKILLS
    voice = registry.run("voice_stack_preflight", {})
    payload = voice.get("result", voice)
    assert "voice" in payload and "cuda" in payload and "checks" in payload
    llm = registry.run("local_llm_preflight", {})
    assert "reachable" in llm.get("result", llm)
    project = registry.run("project_integrity_audit", {"node_check": False})
    assert "python_files" in project.get("result", project)


def test_local_llm_probe_refuses_remote_hosts_without_network(monkeypatch):
    def fail_if_called(*args, **kwargs):
        raise AssertionError("No debe salir a la red")
    monkeypatch.setattr(runtime_caps, "build_opener", fail_if_called)
    result = probe_local_llm({"ollama": {"base_url": "https://example.com/v1"}, "models": {"primary": "llama3:8b"}})
    assert result["checked"] is False
    assert result["reachable"] is False
    assert "loopback" in result["detail"]


def test_local_llm_probe_lists_models_without_sending_prompts(monkeypatch):
    class FakeResponse:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self, limit):
            return json.dumps({"models": [{"name": "llama3:8b"}]}).encode()
    calls = []
    class FakeOpener:
        def open(self, request, timeout):
            calls.append((request.full_url, request.get_method(), timeout))
            return FakeResponse()
    monkeypatch.setattr(runtime_caps, "build_opener", lambda handler: FakeOpener())
    result = probe_local_llm({"ollama": {"base_url": "http://127.0.0.1:11434/v1"}, "models": {"primary": "llama3:8b"}})
    assert result["reachable"] is True and result["model_available"] is True
    assert calls == [("http://127.0.0.1:11434/api/tags", "GET", 1.5)]


def test_project_integrity_report_finds_syntax_errors_without_executing(tmp_path: Path):
    (tmp_path / "core").mkdir()
    (tmp_path / "core" / "good.py").write_text("VALUE = 42\n", encoding="utf-8")
    (tmp_path / "core" / "bad.py").write_text("def broken(:\n", encoding="utf-8")
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "config.yaml").write_text("app:\n  port: 8000\n", encoding="utf-8")
    report = build_project_integrity_report(tmp_path)
    assert report["python_files"] == 2
    assert report["python_errors"] == 1
    assert report["yaml_files"] == 1
    assert report["yaml_errors"] == 0
    assert any(item["id"] == "python_syntax" and item["status"] == "error" for item in report["checks"])
    assert not (tmp_path / "__pycache__").exists()


def test_environment_report_can_add_opt_in_local_llm_and_project_audit(tmp_path: Path):
    report = build_environment_report(
        project_root=tmp_path,
        config={"ollama": {"base_url": "http://example.com/v1"}},
        voice_status={}, probe_llm=True, project_audit=True,
    )
    assert report["local_llm"]["checked"] is False
    assert report["project_integrity"] is not None
    ids = {item["id"] for item in report["checks"]}
    assert "local_llm" in ids and "project_python_syntax" in ids


def test_local_llm_probe_does_not_follow_redirects(monkeypatch):
    from urllib.error import HTTPError
    class FakeOpener:
        def open(self, request, timeout):
            raise HTTPError(request.full_url, 302, "redirect blocked", {}, None)
    monkeypatch.setattr(runtime_caps, "build_opener", lambda handler: FakeOpener())
    result = probe_local_llm({"ollama": {"base_url": "http://localhost:11434/v1"}, "models": {"primary": "llama3:8b"}})
    assert result["reachable"] is False
    assert result["http_status"] == 302
