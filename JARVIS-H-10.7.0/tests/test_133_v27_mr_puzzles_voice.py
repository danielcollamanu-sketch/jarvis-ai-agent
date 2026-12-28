"""v27: voz Mr. Puzzles (RVC local) integrada en JARVIS-H.

Cubre la resolución de configuración (config.yaml + variables del
paquete aportado), el comando RVC seguro (argv fijo, shell=False,
timeout), el pipeline texto→TTS→RVC→WAV con piezas falsas, el estado
honesto cuando falta el motor/modelo, los endpoints HTTP (503 sin
activar, 403 sin CSRF, audio solo desde el directorio de trabajo) y el
chequeo del doctor. Sin GPU ni modelos reales en el entorno de pruebas.
"""
import re
import subprocess
from pathlib import Path

import pytest

from voice.mr_puzzles_pipeline import MrPuzzlesVoice
from voice.rvc_config import VoiceConfig, mr_puzzles_status
from voice.rvc_engine import RVCConverter, VoiceEngineError

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")
APP_JS = (ROOT / "frontend/static/app.js").read_text(encoding="utf-8")

MP_ENV = {
    "RVC_ROOT": "vendor/Retrieval-based-Voice-Conversion-WebUI",
    "MR_PUZZLES_MODEL": "voice/models/mr_puzzles/Mr_Puzzles_v2.pth",
    "MR_PUZZLES_INDEX": "voice/models/mr_puzzles/added_IVF481_Flat_nprobe_1_Mr_Puzzles_v2.index",
    "JARVIS_TTS_REFERENCE": "voice/reference/neutral_es.wav",
    "JARVIS_VOICE_WORK": "runtime/voice",
    "JARVIS_TTS_LANGUAGE": "es",
    "JARVIS_TTS_DEVICE": "cuda",
    "MR_PUZZLES_PITCH": "0",
    "MR_PUZZLES_INDEX_RATE": "0.75",
    "MR_PUZZLES_F0_METHOD": "rmvpe",
}


def _cfg(tmp_path, env_extra=None, **yaml_overrides):
    env = dict(MP_ENV)
    env.update(env_extra or {})
    section = {"enabled": True, "pitch": 1}
    section.update(yaml_overrides)
    return VoiceConfig.from_config(
        {"voice": {"mr_puzzles": section}}, env, project_root=tmp_path)


# ------------------------------------------------------------------- config

def test_config_defaults_disabled_and_env_wins(tmp_path):
    cfg = VoiceConfig.from_config({}, {}, project_root=tmp_path)
    assert cfg.enabled is False
    assert cfg.pitch == 0 and cfg.index_rate == 0.75 and cfg.f0_method == "rmvpe"
    assert cfg.resolve(cfg.work_dir) == (tmp_path / "runtime/voice").resolve()

    wired = _cfg(tmp_path, {"MR_PUZZLES_PITCH": "3", "MR_PUZZLES_VOICE_ENABLED": "1"})
    assert wired.enabled is True
    assert wired.pitch == 3  # el entorno manda sobre el YAML (1)
    assert wired.model_path.name == "Mr_Puzzles_v2.pth"
    assert wired.index_path.name == "added_IVF481_Flat_nprobe_1_Mr_Puzzles_v2.index"


def test_config_tolerant_parsing():
    cfg = VoiceConfig.from_config(
        {"voice": {"mr_puzzles": {"pitch": "abc", "index_rate": 99,
                                   "f0_method": "inventado", "protect": -5}}},
        {}, project_root=ROOT)
    assert cfg.pitch == 0
    assert cfg.index_rate == 1.0
    assert cfg.f0_method == "rmvpe"
    assert cfg.protect == 0.0


def test_status_reports_missing_pieces_honestly(tmp_path):
    status = mr_puzzles_status(
        {"voice": {"mr_puzzles": {"enabled": True}}}, {}, project_root=tmp_path)
    assert status["enabled"] is True
    assert status["ready"] is False
    assert status["model_present"] is False
    assert any(".pth" in item or "Modelo" in item for item in status["missing"])
    assert any("RVC" in item for item in status["missing"])
    assert status["paths"]["model"].endswith("Mr_Puzzles_v2.pth")


# ----------------------------------------------------------------- RVC engine

def _fake_rvc_project(tmp_path: Path, with_index=True) -> VoiceConfig:
    cli = tmp_path / "vendor/RVC/infer/cli.py"
    cli.parent.mkdir(parents=True)
    cli.write_text("# fake cli\n", encoding="utf-8")
    model = tmp_path / "voice/models/mr_puzzles/Mr_Puzzles_v2.pth"
    model.parent.mkdir(parents=True)
    model.write_bytes(b"fake-model")
    index = tmp_path / "voice/models/mr_puzzles/model.index"
    if with_index:
        index.write_bytes(b"fake-index")
    return VoiceConfig.from_config(
        {"voice": {"mr_puzzles": {"enabled": True}}},
        {"RVC_ROOT": "vendor/RVC", "MR_PUZZLES_MODEL": "voice/models/mr_puzzles/Mr_Puzzles_v2.pth",
         "MR_PUZZLES_INDEX": "voice/models/mr_puzzles/model.index"},
        project_root=tmp_path)


def test_rvc_command_is_fixed_argv_with_index(tmp_path):
    cfg = _fake_rvc_project(tmp_path, with_index=True)
    converter = RVCConverter(cfg)
    out = tmp_path / "out.wav"
    command = converter.command_for(tmp_path / "in.wav", out)
    assert command[0]  # intérprete (sys.executable o RVC_PYTHON)
    assert str(cfg.cli_path) in command
    for flag in ("--model", "--input", "--output", "--pitch", "--f0-method",
                 "--index-rate", "--rms-mix-rate", "--protect", "--index"):
        assert flag in command
    assert command[command.index("--index-rate") + 1] == "0.75"
    assert "--index" in command


def test_rvc_convert_runs_without_shell_and_with_timeout(tmp_path, monkeypatch):
    cfg = _fake_rvc_project(tmp_path, with_index=True)
    converter = RVCConverter(cfg)
    source = tmp_path / "in.wav"
    source.write_bytes(b"RIFF" + b"\x24\x08\x00\x00WAVE" + b"0" * 100)
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        out = Path(command[command.index("--output") + 1])
        out.write_bytes(b"RIFF" + b"\x24\x08\x00\x00WAVE" + b"1" * 100)
        return subprocess.CompletedProcess(command, 0, stdout="ok", stderr="")

    monkeypatch.setattr("voice.rvc_engine.subprocess.run", fake_run)
    result = converter.convert(source, tmp_path / "deep/out.wav")
    assert result.is_file()
    assert captured["kwargs"].get("shell") in (False, None) or captured["kwargs"].get("shell") is False
    assert captured["kwargs"]["timeout"] == cfg.timeout_seconds
    assert captured["kwargs"]["cwd"] == str(cfg.resolve(cfg.rvc_root))
    joined = " ".join(captured["command"])
    assert "shell" not in joined


def test_rvc_without_index_passes_rate_zero(tmp_path):
    cfg = _fake_rvc_project(tmp_path, with_index=False)
    converter = RVCConverter(cfg)
    command = converter.command_for(tmp_path / "in.wav", tmp_path / "out.wav")
    assert command[command.index("--index-rate") + 1] == "0"
    assert "--index" not in command


def test_rvc_missing_model_is_friendly_error(tmp_path):
    cfg = VoiceConfig.from_config({}, {"MR_PUZZLES_VOICE_ENABLED": "1"}, project_root=tmp_path)
    converter = RVCConverter(cfg)
    source = tmp_path / "in.wav"
    source.write_bytes(b"RIFF" + b"0" * 10)
    with pytest.raises(VoiceEngineError, match="motor RVC|modelo"):
        converter.convert(source, tmp_path / "out.wav")


# --------------------------------------------------------------------- pipeline

def test_pipeline_end_to_end_with_fakes_and_emotion_pitch(tmp_path, monkeypatch):
    cfg = _fake_rvc_project(tmp_path, with_index=True)
    cfg = VoiceConfig.from_config(
        {"voice": {"mr_puzzles": {"enabled": True, "pitch": 2}}},
        {"RVC_ROOT": "vendor/RVC", "MR_PUZZLES_MODEL": "voice/models/mr_puzzles/Mr_Puzzles_v2.pth",
         "JARVIS_VOICE_WORK": str(tmp_path / "runtime/voice")},
        project_root=tmp_path)
    voice = MrPuzzlesVoice(voice_config=cfg)
    seen = {}

    def fake_base(text, dest):
        seen["base_text"] = text
        dest.write_bytes(b"RIFFbase")
        return dest

    def fake_convert(source, dest, pitch_override=None):
        seen["pitch"] = pitch_override
        seen["source_bytes"] = Path(source).read_bytes()
        dest.write_bytes(b"RIFFconverted")
        return dest

    monkeypatch.setattr(voice, "_synthesize_base", fake_base)
    monkeypatch.setattr(voice.rvc, "convert", fake_convert)
    output = voice.synthesize("Buenas tardes. Sistemas operativos.", emotion="excited")
    assert output.is_file()
    assert output.read_bytes() == b"RIFFconverted"
    assert output.parent == voice.work_dir()
    assert output.name.startswith("mr_puzzles_") and output.suffix == ".wav"
    assert seen["pitch"] == 4  # base 2 + excited (+2), dentro de [-12, 12]
    assert seen["base_text"] == "Buenas tardes. Sistemas operativos."


def test_pipeline_rejects_bad_text(tmp_path):
    voice = MrPuzzlesVoice(voice_config=_cfg(tmp_path))
    for bad in ("", "   ", "¡¿?!", "x" * 1001, 123):
        with pytest.raises(ValueError):
            voice.synthesize(bad)  # type: ignore[arg-type]


# ------------------------------------------------------------------ HTTP endpoints

def test_http_status_and_synthesis_gating(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.main import app

    work_dir = tmp_path / "voice-out"
    monkeypatch.setenv("JARVIS_VOICE_WORK", str(work_dir))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        status = client.get("/api/voice/mr-puzzles/status")
        assert status.status_code == 200
        body = status.json()["status"]
        assert "enabled" in body and "ready" in body and "missing" in body
        assert body["paths"]["work_dir"].endswith("voice-out") or "voice-out" in body["paths"]["work_dir"]

        page = client.get("/")
        token = re.search(r'<meta name="jarvis-token" content="([^"]+)"', page.text).group(1)

        denied = client.post("/api/voice/mr-puzzles/synthesize",
                             json={"text": "hola"})
        assert denied.status_code == 403  # sin CSRF ni se evalúa

        # Por defecto en este repo la voz está desactivada → 503 claro.
        reply = client.post("/api/voice/mr-puzzles/synthesize",
                            headers={"X-Jarvis-Token": token},
                            json={"text": "hola"})
        assert reply.status_code in (201, 503)
        if reply.status_code == 503:
            assert "activada" in reply.json()["detail"] or "Falta" in reply.json()["detail"]


def test_http_audio_serves_only_from_work_dir(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.main import app

    work_dir = tmp_path / "voice-out"
    work_dir.mkdir(parents=True)
    (work_dir / "mr_puzzles_abcdef.wav").write_bytes(b"RIFF" + b"0" * 100)
    monkeypatch.setenv("JARVIS_VOICE_WORK", str(work_dir))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        ok = client.get("/api/voice/mr-puzzles/audio/mr_puzzles_abcdef.wav")
        assert ok.status_code == 200
        assert ok.content.startswith(b"RIFF")
        missing = client.get("/api/voice/mr-puzzles/audio/mr_puzzles_999999.wav")
        assert missing.status_code == 404
        other = client.get("/api/voice/mr-puzzles/audio/config.yaml")
        assert other.status_code == 404


# -------------------------------------------------------------------------- doctor

def test_doctor_reports_mr_puzzles_check(tmp_path):
    from core.ops.doctor import run_doctor
    (tmp_path / "VERSION").write_text("10.7.0\n", encoding="utf-8")
    (tmp_path / "data").mkdir()
    (tmp_path / "workspace").mkdir()
    cfg = {"app": {"host": "127.0.0.1", "port": 8000, "log_level": "INFO", "version": "10.7.0"},
           "voice": {"mr_puzzles": {"enabled": True}}}
    report = run_doctor(project_root=tmp_path, config=cfg, environ={})
    ids = {c["id"]: c for c in report["checks"]}
    assert ids["mr_puzzles_voice"]["status"] == "warn"  # activada pero sin piezas


# ----------------------------------------------------------------------- frontend

def test_frontend_mr_puzzles_panel():
    assert "VOZ MR. PUZZLES · RVC" in HTML
    assert 'id="btn-mr-puzzles-voice"' in HTML
    assert 'id="mr-puzzles-text"' in HTML
    assert 'id="mr-puzzles-player"' in HTML
    assert "/api/voice/mr-puzzles/synthesize" in APP_JS
    assert "/api/voice/mr-puzzles/status" in APP_JS
    assert "loadMrPuzzlesVoiceStatus" in APP_JS
