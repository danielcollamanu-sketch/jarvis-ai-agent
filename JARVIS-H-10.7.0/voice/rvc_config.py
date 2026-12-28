"""Configuración de la voz Mr. Puzzles (RVC local): YAML + entorno.

Prioridad: variable de entorno > `voice.mr_puzzles` en config.yaml >
valores por defecto. Las rutas relativas se resuelven contra la raíz del
proyecto (no contra el directorio de trabajo), como el resto de JARVIS-H.
Las variables aceptadas son las del paquete de integración aportado por
el usuario (RVC_ROOT, MR_PUZZLES_MODEL, MR_PUZZLES_INDEX,
JARVIS_XTTS_MODEL, JARVIS_XTTS_CONFIG, JARVIS_TTS_REFERENCE,
JARVIS_VOICE_WORK, JARVIS_TTS_LANGUAGE,
JARVIS_TTS_DEVICE, JARVIS_VOICE_PLAY, MR_PUZZLES_PITCH,
MR_PUZZLES_INDEX_RATE, MR_PUZZLES_F0_METHOD, MR_PUZZLES_PROTECT,
MR_PUZZLES_RMS_MIX_RATE) más RVC_PYTHON (intérprete del entorno RVC
cuando vive separado) y MR_PUZZLES_VOICE_ENABLED.

Todo el parseo es tolerante: un valor inválido vuelve al defecto acotado
en vez de romper el arranque (la validación dura de servidor sigue en
core.settings). La función está desactivada por defecto: JARVIS-H solo
usa RVC si el operador habilita `enabled` y coloca sus archivos.
"""
from __future__ import annotations

import importlib.util
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.settings import PROJECT_ROOT

_F0_METHODS = ("rmvpe", "pm", "harvest", "crepe")
_TRUE = {"1", "true", "yes", "on"}


def _bounded_float(raw: Any, default: float, low: float, high: float) -> float:
    try:
        value = float(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        return default
    if value != value or value in (float("inf"), float("-inf")):
        return default
    return max(low, min(high, value))


def _bounded_int(raw: Any, default: int, low: int, high: int) -> int:
    try:
        value = int(float(raw))  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        return default
    return max(low, min(high, value))


def _as_bool(raw: Any, default: bool = False) -> bool:
    if isinstance(raw, bool):
        return raw
    if raw is None:
        return default
    value = str(raw).strip().lower()
    if not value:
        return default
    if value in _TRUE:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    return default


@dataclass(frozen=True)
class VoiceConfig:
    """Rutas y parámetros del pipeline XTTS/Piper → RVC (Mr. Puzzles)."""

    project_root: Path = PROJECT_ROOT
    enabled: bool = False
    rvc_root: Path = Path("vendor/Retrieval-based-Voice-Conversion-WebUI")
    rvc_python: str = ""
    model_path: Path = Path("voice/models/mr_puzzles/Mr_Puzzles_v2.pth")
    index_path: Path = Path("voice/models/mr_puzzles/added_IVF481_Flat_nprobe_1_Mr_Puzzles_v2.index")
    xtts_model_path: Path = Path("models/xtts/model.pth")
    xtts_config_path: Path = Path("models/xtts/config.json")
    reference_wav: Path = Path("voice/reference/neutral_es.wav")
    work_dir: Path = Path("runtime/voice")
    language: str = "es"
    device: str = "cuda"
    play_audio: bool = False
    pitch: int = 0
    index_rate: float = 0.75
    f0_method: str = "rmvpe"
    protect: float = 0.33
    rms_mix_rate: float = 1.0
    timeout_seconds: int = 600

    def resolve(self, path: str | Path) -> Path:
        candidate = Path(path).expanduser()
        if not candidate.is_absolute():
            candidate = self.project_root / candidate
        return candidate.resolve()

    @property
    def cli_path(self) -> Path:
        return self.resolve(self.rvc_root) / "infer" / "cli.py"

    @classmethod
    def from_config(
        cls,
        config: dict[str, Any] | None = None,
        environ: Any = None,
        project_root: str | Path | None = None,
    ) -> "VoiceConfig":
        env = os.environ if environ is None else environ
        root_cfg = config if isinstance(config, dict) else {}
        voice_cfg = root_cfg.get("voice", {}) if isinstance(root_cfg.get("voice", {}), dict) else {}
        section = voice_cfg.get("mr_puzzles", {}) if isinstance(voice_cfg.get("mr_puzzles", {}), dict) else {}

        def pick(env_key: str, yaml_key: str, default: Any) -> Any:
            env_value = env.get(env_key)
            if env_value not in (None, ""):
                return env_value
            return section.get(yaml_key, default)

        def pick_path(env_key: str, yaml_key: str, default: str) -> Path:
            return Path(str(pick(env_key, yaml_key, default) or default))

        def pick_xtts_path(env_key: str, yaml_key: str, default: str) -> Path:
            env_value = env.get(env_key)
            if env_value not in (None, ""):
                return Path(str(env_value))
            # XTTS was already configured at voice.* in the project's main YAML.
            value = section.get(yaml_key, voice_cfg.get(yaml_key, default))
            return Path(str(value or default))

        f0 = str(pick("MR_PUZZLES_F0_METHOD", "f0_method", "rmvpe") or "rmvpe").strip().lower()
        configured_enabled = _as_bool(section.get("enabled", False), default=False)
        configured_play = _as_bool(section.get("play_audio", False), default=False)
        env_enabled = env.get("MR_PUZZLES_VOICE_ENABLED")
        env_play = env.get("JARVIS_VOICE_PLAY")
        return cls(
            project_root=Path(project_root).resolve() if project_root else PROJECT_ROOT,
            enabled=_as_bool(
                env_enabled if env_enabled not in (None, "") else configured_enabled,
                default=configured_enabled,
            ),
            rvc_root=pick_path("RVC_ROOT", "rvc_dir", "vendor/Retrieval-based-Voice-Conversion-WebUI"),
            rvc_python=str(pick("RVC_PYTHON", "rvc_python", "") or "").strip(),
            model_path=pick_path("MR_PUZZLES_MODEL", "model_path", "voice/models/mr_puzzles/Mr_Puzzles_v2.pth"),
            index_path=pick_path("MR_PUZZLES_INDEX", "index_path",
                                 "voice/models/mr_puzzles/added_IVF481_Flat_nprobe_1_Mr_Puzzles_v2.index"),
            xtts_model_path=pick_xtts_path("JARVIS_XTTS_MODEL", "xtts_model_path",
                                           "models/xtts/model.pth"),
            xtts_config_path=pick_xtts_path("JARVIS_XTTS_CONFIG", "xtts_config_path",
                                            "models/xtts/config.json"),
            reference_wav=pick_path("JARVIS_TTS_REFERENCE", "reference_wav", "voice/reference/neutral_es.wav"),
            work_dir=pick_path("JARVIS_VOICE_WORK", "work_dir", "runtime/voice"),
            language=str(pick("JARVIS_TTS_LANGUAGE", "language", "es") or "es").strip() or "es",
            device=str(pick("JARVIS_TTS_DEVICE", "device", "cuda") or "cuda").strip() or "cuda",
            play_audio=_as_bool(
                env_play if env_play not in (None, "") else configured_play,
                default=configured_play,
            ),
            pitch=_bounded_int(pick("MR_PUZZLES_PITCH", "pitch", 0), 0, -12, 12),
            index_rate=_bounded_float(pick("MR_PUZZLES_INDEX_RATE", "index_rate", 0.75), 0.75, 0.0, 1.0),
            f0_method=f0 if f0 in _F0_METHODS else "rmvpe",
            protect=_bounded_float(pick("MR_PUZZLES_PROTECT", "protect", 0.33), 0.33, 0.0, 1.0),
            rms_mix_rate=_bounded_float(pick("MR_PUZZLES_RMS_MIX_RATE", "rms_mix_rate", 1.0), 1.0, 0.0, 1.0),
            timeout_seconds=_bounded_int(
                pick("MR_PUZZLES_TIMEOUT", "timeout_seconds", 600), 600, 30, 3600),
        )


def _display(cfg: VoiceConfig, path: Path) -> str:
    resolved = cfg.resolve(path)
    try:
        return str(resolved.relative_to(cfg.project_root))
    except ValueError:
        return resolved.name


def mr_puzzles_status(
    config: dict[str, Any] | None = None,
    environ: Any = None,
    project_root: str | Path | None = None,
    voice_config: VoiceConfig | None = None,
) -> dict[str, Any]:
    """Estado sin secretos: qué hay, qué falta y si puede sintetizar ya."""
    cfg = voice_config or VoiceConfig.from_config(config, environ, project_root)
    root_cfg = config if isinstance(config, dict) else {}
    voice_cfg = root_cfg.get("voice", {}) if isinstance(root_cfg.get("voice", {}), dict) else {}
    piper_exe = str(voice_cfg.get("piper_executable", "piper") or "piper")
    piper_model_raw = voice_cfg.get("piper_model", "models/es_ES-sharvard-medium.onnx")
    piper_model_path = Path(str(piper_model_raw)).expanduser()
    if not piper_model_path.is_absolute():
        piper_model_path = cfg.project_root / piper_model_path

    cli_present = cfg.cli_path.is_file() and not cfg.cli_path.is_symlink()
    model_present = cfg.resolve(cfg.model_path).is_file() and not cfg.resolve(cfg.model_path).is_symlink()
    index_present = cfg.resolve(cfg.index_path).is_file() and not cfg.resolve(cfg.index_path).is_symlink()
    def regular_project_file(raw_path: str | Path) -> bool:
        candidate = Path(raw_path).expanduser()
        if not candidate.is_absolute():
            candidate = cfg.project_root / candidate
        return candidate.is_file() and not candidate.is_symlink()

    reference_present = regular_project_file(cfg.reference_wav)
    xtts_model_path = cfg.resolve(cfg.xtts_model_path)
    xtts_config_path = cfg.resolve(cfg.xtts_config_path)
    xtts_model_present = regular_project_file(xtts_model_path)
    xtts_config_present = regular_project_file(xtts_config_path)
    xtts_installed = importlib.util.find_spec("TTS") is not None \
        and importlib.util.find_spec("torch") is not None
    piper_executable_present = shutil.which(piper_exe) is not None
    piper_model_present = piper_model_path.is_file() and not piper_model_path.is_symlink()
    piper_ready = piper_executable_present and piper_model_present
    xtts_ready = (xtts_installed and reference_present
                  and xtts_model_present and xtts_config_present)
    base_tts_ready = xtts_ready or piper_ready
    rvc_ready = cli_present and model_present
    ready = bool(cfg.enabled and rvc_ready and base_tts_ready)

    missing: list[str] = []
    if not cli_present:
        missing.append(f"Motor RVC en {_display(cfg, cfg.rvc_root)} (clona Retrieval-based-Voice-Conversion-WebUI ahí)")
    if not model_present:
        missing.append(f"Modelo .pth en {_display(cfg, cfg.model_path)}")
    if not base_tts_ready:
        if not xtts_ready and not piper_executable_present:
            missing.append("Motor TTS local (XTTS/PyTorch o ejecutable Piper)")
        if not xtts_ready and piper_executable_present and not piper_model_present:
            missing.append(f"Modelo Piper ONNX en {piper_model_path} (el ejecutable por sí solo no basta)")
        if xtts_installed:
            if not xtts_model_present:
                missing.append(f"Modelo XTTS local en {_display(cfg, cfg.xtts_model_path)}")
            if not xtts_config_present:
                missing.append(f"Configuración XTTS en {_display(cfg, cfg.xtts_config_path)}")
            if not reference_present:
                missing.append(f"WAV de referencia XTTS en {_display(cfg, cfg.reference_wav)}")

    return {
        "enabled": cfg.enabled,
        "ready": ready,
        "rvc_present": cli_present,
        "model_present": model_present,
        "index_present": index_present,
        "reference_present": reference_present,
        "xtts_installed": xtts_installed,
        "xtts_model_present": xtts_model_present,
        "xtts_config_present": xtts_config_present,
        "piper_executable_present": piper_executable_present,
        "piper_model_present": piper_model_present,
        "piper_ready": piper_ready,
        "base_tts": "xtts" if xtts_ready else ("piper" if piper_ready else None),
        "device": cfg.device,
        "language": cfg.language,
        "pitch": cfg.pitch,
        "index_rate": cfg.index_rate,
        "f0_method": cfg.f0_method,
        "missing": missing,
        "paths": {
            "rvc_root": _display(cfg, cfg.rvc_root),
            "model": _display(cfg, cfg.model_path),
            "index": _display(cfg, cfg.index_path),
            "xtts_model": _display(cfg, cfg.xtts_model_path),
            "xtts_config": _display(cfg, cfg.xtts_config_path),
            "reference": _display(cfg, cfg.reference_wav),
            "work_dir": _display(cfg, cfg.work_dir),
            "piper_model": str(piper_model_path),
        },
    }
