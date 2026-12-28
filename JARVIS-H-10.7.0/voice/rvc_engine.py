"""Conversor RVC local (adaptado del módulo aportado por el usuario).

Envuelve la CLI oficial `infer/cli.py` de Retrieval-based-Voice-
Conversion-WebUI con las defensas de la casa: argv fijo construido en
Python (shell=False siempre), intérprete configurable (`RVC_PYTHON`
para entornos separados), timeout acotado, salida acotada en errores y
mensajes accionables cuando falta el motor o el modelo. Nunca ejecuta
nada que no sea esa CLI concreta con esos argumentos concretos.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from .rvc_config import VoiceConfig


class VoiceEngineError(RuntimeError):
    """Falta de motor/modelo o fallo de síntesis, con guía para el usuario."""


class RVCConverter:
    """Wrapper de `infer/cli.py` del proyecto RVC clonado localmente."""

    def __init__(self, config: VoiceConfig):
        self.config = config
        self.rvc_root = config.resolve(config.rvc_root)
        self.model = config.resolve(config.model_path)
        self.index = config.resolve(config.index_path)
        self.cli = config.cli_path
        self.pitch = config.pitch
        self.f0_method = config.f0_method
        self.index_rate = config.index_rate
        self.protect = config.protect
        self.rms_mix_rate = config.rms_mix_rate

    @property
    def interpreter(self) -> str:
        return self.config.rvc_python.strip() or sys.executable

    def command_for(self, input_wav: Path, output_wav: Path,
                    pitch_override: int | None = None) -> list[str]:
        """Argv exacto de la conversión (testeable sin ejecutar nada)."""
        pitch = self.pitch if pitch_override is None else int(pitch_override)
        use_index = self.index.is_file() and self.index_rate > 0
        command = [
            self.interpreter, str(self.cli),
            "--model", str(self.model),
            "--input", str(Path(input_wav)),
            "--output", str(Path(output_wav)),
            "--pitch", str(pitch),
            "--f0-method", self.f0_method,
            "--index-rate", str(self.index_rate if use_index else 0),
            "--rms-mix-rate", str(self.rms_mix_rate),
            "--protect", str(self.protect),
        ]
        if use_index:
            command.extend(["--index", str(self.index)])
        return command

    def _require(self) -> None:
        if not self.cli.is_file():
            raise VoiceEngineError(
                f"No se encuentra el motor RVC en {self.cli}. Clona "
                "Retrieval-based-Voice-Conversion-WebUI en esa ruta "
                "(ver docs/V27_MR_PUZZLES_VOICE.md).")
        if not self.model.is_file():
            raise VoiceEngineError(
                f"No se encuentra el modelo RVC en {self.model}. "
                "Coloca tu archivo .pth ahí (no se descarga solo).")

    def convert(self, input_wav: Path, output_wav: Path,
                pitch_override: int | None = None) -> Path:
        input_wav, output_wav = Path(input_wav), Path(output_wav)
        self._require()
        if not input_wav.is_file() or input_wav.is_symlink():
            raise VoiceEngineError(f"No se encuentra un audio de entrada regular: {input_wav}")
        if output_wav.is_symlink():
            raise VoiceEngineError("La ruta de salida RVC no puede ser un enlace simbólico.")
        try:
            with input_wav.open("rb") as handle:
                input_header = handle.read(12)
        except OSError as exc:
            raise VoiceEngineError(f"No se pudo leer el WAV de entrada ({type(exc).__name__}).") from exc
        if (len(input_header) < 12 or input_header[:4] != b"RIFF"
                or input_header[8:12] != b"WAVE"):
            raise VoiceEngineError("El audio de entrada no tiene una cabecera WAV RIFF/WAVE válida.")
        output_wav.parent.mkdir(parents=True, exist_ok=True)
        command = self.command_for(input_wav, output_wav, pitch_override)
        try:
            result = subprocess.run(
                command, cwd=str(self.rvc_root), shell=False,
                capture_output=True, text=True,
                timeout=self.config.timeout_seconds, check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise VoiceEngineError(
                f"RVC superó el límite de {self.config.timeout_seconds} s al convertir.") from exc
        except OSError as exc:
            raise VoiceEngineError(
                f"No se pudo ejecutar RVC con {command[0]}: {type(exc).__name__}. "
                "Revisa RVC_PYTHON y la instalación del entorno RVC.") from exc
        if result.returncode != 0:
            tail = (result.stdout or result.stderr or "")[-2000:]
            raise VoiceEngineError(
                "Falló la conversión RVC. Comprueba las dependencias del entorno "
                f"RVC (`{command[0]} infer/cli.py --help` dentro de la carpeta RVC).\n{tail}")
        if not output_wav.is_file() or output_wav.is_symlink() \
                or output_wav.stat().st_size <= 44:
            raise VoiceEngineError(f"RVC terminó sin crear un WAV válido: {output_wav}")
        try:
            with output_wav.open("rb") as handle:
                output_header = handle.read(12)
        except OSError as exc:
            raise VoiceEngineError(f"No se pudo leer el WAV de salida ({type(exc).__name__}).") from exc
        if (len(output_header) < 12 or output_header[:4] != b"RIFF"
                or output_header[8:12] != b"WAVE"):
            raise VoiceEngineError(f"RVC generó una salida que no es WAV RIFF/WAVE: {output_wav}")
        return output_wav
