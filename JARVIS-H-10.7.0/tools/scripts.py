from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

from core.settings import PROJECT_ROOT


class ScriptTools:
    """Ejecuta únicamente archivos Python concretos de una lista blanca. Nunca usa shell=True."""

    def __init__(self, config: dict[str, Any]) -> None:
        actions = config.get("actions", {})
        root = Path(actions.get("scripts_root", "workspace/scripts")).expanduser()
        self.scripts_root = (root if root.is_absolute() else PROJECT_ROOT / root).resolve()
        self.scripts_root.mkdir(parents=True, exist_ok=True)
        configured = actions.get("allowed_scripts", [])
        self.allowed_scripts = {name for name in configured if isinstance(name, str)} if isinstance(configured, list) else set()
        self.timeout = 20
        self.max_output = 12000

    def run_script(self, script_name: str, args: list[str] | None = None) -> dict:
        if not isinstance(script_name, str) or not script_name or len(script_name) > 120:
            return {"error": "Nombre de script inválido."}
        if script_name not in self.allowed_scripts:
            return {"error": "El script no está en la lista blanca de config/config.yaml."}
        if Path(script_name).name != script_name or not script_name.endswith(".py") or script_name in {".", ".."}:
            return {"error": "Solo se admiten nombres de archivos .py sin rutas."}
        if args is None:
            args = []
        if not isinstance(args, list) or len(args) > 20 or any(not isinstance(a, str) or len(a) > 500 for a in args):
            return {"error": "Argumentos inválidos o demasiado largos."}
        candidate = self.scripts_root / script_name
        try:
            # Check the lexical entry before resolve(); resolve alone hides symlinks.
            if candidate.is_symlink():
                return {"error": "No se permite ejecutar scripts mediante enlaces simbólicos."}
            script_path = candidate.resolve(strict=True)
            if self.scripts_root not in script_path.parents or not script_path.is_file():
                return {"error": "El script no existe dentro de la carpeta scripts autorizada."}
            if candidate != script_path:
                return {"error": "La ruta del script no coincide con un archivo normal autorizado."}
        except (OSError, RuntimeError, ValueError):
            return {"error": "No se pudo validar el archivo de script."}
        try:
            result = subprocess.run(
                [sys.executable, str(script_path), *args],
                cwd=str(self.scripts_root),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout,
                check=False,
                shell=False,
            )
            return {
                "status": "ok" if result.returncode == 0 else "failed",
                "returncode": result.returncode,
                "stdout": result.stdout[:self.max_output],
                "stderr": result.stderr[:self.max_output],
                "truncated": len(result.stdout) > self.max_output or len(result.stderr) > self.max_output,
            }
        except subprocess.TimeoutExpired:
            return {"error": f"El script superó el límite de {self.timeout} segundos."}
        except OSError as exc:
            return {"error": f"No se pudo iniciar el script: {type(exc).__name__}."}
