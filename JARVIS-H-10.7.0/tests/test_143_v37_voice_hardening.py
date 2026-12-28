"""v37: endurecimiento de la voz Mr. Puzzles adoptado tras investigar
la tercera tanda de ChatGPT (5 módulos de voice/ más estrictos).

- RVC rechaza entradas/salidas que no sean WAV RIFF/WAVE válidos y
  cualquier ruta simbólica; XTTS exige model.pth/config.json locales
  (nada se descarga en frío) y rechaza enlaces simbólicos; Piper en
  local_voice valida RIFF+WAVE completos; el pipeline confina la
  salida al directorio privado de trabajo y publica con escritura
  atómica; VoiceConfig suma xtts_model_path/xtts_config_path y su
  lectura por entorno (JARVIS_XTTS_MODEL/CONFIG).
El resto de la tanda (tools/*, authorized_profiles,
background_listener, player, action_engine) llegó idéntico al
proyecto (mismo md5) y no se tocó.
"""
from pathlib import Path

import pytest
from voice.mr_puzzles_pipeline import MrPuzzlesVoice
from voice.rvc_config import VoiceConfig
from voice.rvc_engine import RVCConverter, VoiceEngineError
from voice.tts_engine import LocalXTTS

ROOT = Path(__file__).resolve().parents[1]
WAV = b"RIFF" + b"\x24\x08\x00\x00WAVE" + b"0" * 100


def _fake_cfg(tmp_path: Path) -> VoiceConfig:
    cli = tmp_path / "vendor/RVC/infer/cli.py"
    cli.parent.mkdir(parents=True)
    cli.write_text("# fake cli\n", encoding="utf-8")
    model = tmp_path / "voice/models/mr_puzzles/Mr_Puzzles_v2.pth"
    model.parent.mkdir(parents=True)
    model.write_bytes(b"fake-model")
    index = tmp_path / "voice/models/mr_puzzles/model.index"
    index.write_bytes(b"fake-index")
    return VoiceConfig.from_config(
        {"voice": {"mr_puzzles": {"enabled": True}}},
        {"RVC_ROOT": "vendor/RVC",
         "MR_PUZZLES_MODEL": "voice/models/mr_puzzles/Mr_Puzzles_v2.pth",
         "MR_PUZZLES_INDEX": "voice/models/mr_puzzles/model.index"},
        project_root=tmp_path)


def test_rvc_rejects_non_wave_input(tmp_path):
    converter = RVCConverter(_fake_cfg(tmp_path))
    bad = tmp_path / "bad.wav"
    bad.write_bytes(b"RIFF" + b"0" * 100)  # RIFF sin firma WAVE
    with pytest.raises(VoiceEngineError):
        converter.convert(bad, tmp_path / "out.wav")


def test_pipeline_confines_output(tmp_path):
    voice = MrPuzzlesVoice(
        voice_config=VoiceConfig(project_root=tmp_path, work_dir=tmp_path / "work"))
    with pytest.raises(ValueError):
        voice._resolve_output_path(tmp_path / "outside.wav")
    inside = voice._resolve_output_path("ok.wav")
    assert inside.parent == (tmp_path / "work").resolve()
    assert inside.name == "ok.wav"


def test_xtts_strict_local_paths():
    with pytest.raises(VoiceEngineError):
        LocalXTTS()  # sin rutas locales: no se descarga nada en frío
    cfg = VoiceConfig()
    assert cfg.xtts_model_path.name == "model.pth"
    assert cfg.xtts_config_path.name == "config.json"


def test_wave_signature_checks_present():
    for rel in ("voice/rvc_engine.py", "voice/tts_engine.py", "voice/local_voice.py"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "RIFF" in text and "WAVE" in text, rel
    config_text = (ROOT / "voice" / "rvc_config.py").read_text(encoding="utf-8")
    assert "JARVIS_XTTS_MODEL" in config_text
