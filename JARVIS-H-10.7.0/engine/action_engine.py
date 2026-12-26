from __future__ import annotations

from pathlib import Path
from typing import Any
import logging
import math

from core.settings import get_config, PROJECT_ROOT
from engine.permissions import PermissionChecker, PermissionLevel
from engine.security_ledger import SecurityLedger
from tools.filesystem import FileSystemTools
from tools.scripts import ScriptTools
from tools.desktop import DesktopTools

logger = logging.getLogger(__name__)


class ActionEngine:
    """Único punto de entrada a herramientas. No ofrece shell arbitrario ni autoaprobación."""

    def __init__(self, config_path: str | Path = "config/config.yaml") -> None:
        config_file = Path(config_path)
        if not config_file.is_absolute():
            config_file = PROJECT_ROOT / config_file
        self.config = get_config(config_file)
        self.fs = FileSystemTools(self.config)
        self.scripts = ScriptTools(self.config)
        self.desktop = DesktopTools(self.config)
        actions_cfg = self.config.get("actions", {})
        self.autonomy_mode = str(self.config.get("autonomy", {}).get("mode", "supervised")).lower()
        stop_file = Path(actions_cfg.get("emergency_stop_file", "data/emergency.stop"))
        self.emergency_stop_file = (stop_file if stop_file.is_absolute() else PROJECT_ROOT / stop_file).resolve()
        security_cfg = self.config.get("security", {})
        ttl = security_cfg.get("approval_ttl_seconds", 90)
        ledger_path = Path(security_cfg.get("db_path", "data/security.db"))
        if not ledger_path.is_absolute():
            ledger_path = PROJECT_ROOT / ledger_path
        self.ledger = SecurityLedger(ledger_path, ttl_seconds=ttl)
        # Compatibility name for callers that used the former in-memory manager.
        self.approvals = self.ledger

    def is_emergency_stopped(self) -> bool:
        return self.emergency_stop_file.exists()

    def trigger_emergency_stop(self) -> None:
        self.emergency_stop_file.parent.mkdir(parents=True, exist_ok=True)
        self.emergency_stop_file.write_text("STOP\n", encoding="utf-8")

    def clear_emergency_stop(self) -> None:
        try:
            self.emergency_stop_file.unlink(missing_ok=True)
        except OSError as exc:
            raise RuntimeError("No se pudo cancelar la parada de emergencia.") from exc

    def _audit(self, tool_name: str, status: str, permission: str = "unknown", *, warning: bool = False) -> None:
        """Registra metadatos mínimos de una acción; nunca serializa argumentos."""
        level = logging.WARNING if warning else logging.INFO
        logger.log(level, "Auditoría de acción: tool=%s status=%s permission=%s", tool_name, status, permission)
        ledger = getattr(self, "ledger", None)
        if ledger is not None:
            # Do not persist arguments, file contents, approval tokens, or secrets.
            ledger.record(f"action.{status}", {
                "tool": str(tool_name)[:80], "status": str(status)[:80],
                "permission": str(permission)[:40], "warning": bool(warning),
            })

    def verify_audit(self) -> dict[str, Any]:
        ledger = getattr(self, "ledger", None)
        return ledger.verify() if ledger is not None else {"intact": True, "entries": 0, "available": False}

    def close(self) -> None:
        ledger = getattr(self, "ledger", None)
        if ledger is not None:
            ledger.close()

    @staticmethod
    def _validate_arguments(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(tool_name, str) or not tool_name.strip():
            raise ValueError("Nombre de herramienta no válido.")
        tool_name = tool_name.strip()
        if not isinstance(arguments, dict):
            raise ValueError("Los argumentos deben ser un objeto JSON.")
        if len(arguments) > 12 or any(not isinstance(key, str) for key in arguments):
            raise ValueError("Las claves de argumentos deben ser textos y no superar 12 campos.")
        schemas = {
            "list_files": ({"directory"}, set()),
            "read_file": ({"path"}, {"path"}),
            "write_file": ({"path", "content"}, {"path", "content"}),
            "create_folder": ({"path"}, {"path"}),
            "delete_file": ({"path"}, {"path"}),
            "run_script": ({"script", "args"}, {"script"}),
            "move_cursor": ({"x", "y", "duration", "easing"}, {"x", "y"}),
            "click": ({"x", "y", "button"}, {"x", "y"}),
        }
        if tool_name not in schemas:
            raise PermissionError("Herramienta no autorizada.")
        allowed, required = schemas[tool_name]
        unknown = set(arguments) - allowed
        missing = required - set(arguments)
        if unknown:
            raise ValueError(f"Argumentos no reconocidos: {', '.join(sorted(unknown))}")
        if missing:
            raise ValueError(f"Faltan argumentos obligatorios: {', '.join(sorted(missing))}")
        result = dict(arguments)
        for key, value in result.items():
            if isinstance(value, str) and len(value) > 5_500_000:
                raise ValueError("Un argumento de texto supera el tamaño permitido.")
        if tool_name in {"read_file", "write_file", "create_folder", "delete_file"}:
            if not isinstance(result.get("path"), str):
                raise ValueError("path debe ser texto.")
        if tool_name == "write_file" and not isinstance(result.get("content"), str):
            raise ValueError("content debe ser texto.")
        if tool_name == "list_files" and not isinstance(result.get("directory", ""), str):
            raise ValueError("directory debe ser texto.")
        if tool_name == "run_script":
            if not isinstance(result.get("script"), str):
                raise ValueError("script debe ser texto.")
            script_args = result.get("args", [])
            if not isinstance(script_args, list) or len(script_args) > 50 or any(
                not isinstance(item, str) or len(item) > 500 for item in script_args
            ):
                raise ValueError("args debe ser una lista de hasta 50 textos cortos.")
        if tool_name in {"move_cursor", "click"}:
            for axis in ("x", "y"):
                if isinstance(result[axis], bool) or not isinstance(result[axis], int):
                    raise ValueError(f"{axis} debe ser un entero.")
            if tool_name == "move_cursor" and "duration" in result:
                if isinstance(result["duration"], bool) or not isinstance(result["duration"], (int, float)):
                    raise ValueError("duration debe ser un número.")
                try:
                    duration = float(result["duration"])
                except (OverflowError, TypeError, ValueError) as exc:
                    raise ValueError("duration debe ser un número finito.") from exc
                if not math.isfinite(duration):
                    raise ValueError("duration debe ser un número finito.")
                result["duration"] = max(0.0, min(duration, 2.0))
            if tool_name == "move_cursor":
                easing = result.get("easing", "smooth")
                if not isinstance(easing, str) or easing not in {"linear", "smooth", "ease_in", "ease_out"}:
                    raise ValueError("easing debe ser linear, smooth, ease_in o ease_out.")
                result["easing"] = easing
            if tool_name == "click":
                button = result.get("button", "left")
                if not isinstance(button, str) or button not in {"left", "right", "middle"}:
                    raise ValueError("button debe ser left, right o middle.")
        return result

    def prepare(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(tool_name, str) or not tool_name.strip():
            self._audit("<invalid>", "invalid", warning=True)
            return {"status": "invalid", "error": "Nombre de herramienta no válido."}
        tool_name = tool_name.strip()
        if not isinstance(arguments, dict):
            self._audit(tool_name, "invalid_arguments", warning=True)
            return {"status": "invalid", "error": "Los argumentos deben ser un objeto JSON."}
        if self.autonomy_mode == "planning_only":
            self._audit(tool_name, "blocked_planning_only")
            return {"status": "blocked", "error": "Modo planning_only: JARVIS-H puede planificar, pero no ejecutar herramientas."}
        policy = PermissionChecker.policy(tool_name)
        if policy.level == PermissionLevel.BLOCKED:
            self._audit(tool_name, "blocked_policy", warning=True)
            return {"status": "blocked", "error": f"{tool_name}: herramienta bloqueada por política."}
        try:
            safe_args = self._validate_arguments(tool_name, arguments)
        except (ValueError, PermissionError) as exc:
            self._audit(tool_name, "invalid_arguments", warning=True)
            return {"status": "invalid", "error": str(exc)}
        if self.is_emergency_stopped() and policy.level == PermissionLevel.RESTRICTED:
            self._audit(tool_name, "stopped_emergency", warning=True)
            return {"status": "stopped", "error": "Parada de emergencia activa. No se ejecutan acciones modificadoras."}
        if tool_name in {"move_cursor", "click"}:
            try:
                self.desktop.validate_target(
                    safe_args["x"], safe_args["y"], click=(tool_name == "click")
                )
            except PermissionError as exc:
                self._audit(tool_name, "blocked_desktop_region", warning=True)
                return {"status": "blocked", "error": str(exc)}
        if policy.level == PermissionLevel.SAFE:
            self._audit(tool_name, "started", "safe")
            result = self._run(tool_name, safe_args)
            status = "error" if isinstance(result, dict) and "error" in result else "success"
            self._audit(tool_name, status, "safe", warning=(status == "error"))
            return {"status": "executed", "tool": tool_name, "result": result, "permission": "safe"}
        token = self.approvals.issue(tool_name, safe_args)
        self._audit(tool_name, "approval_required", "restricted")
        return {
            "status": "approval_required",
            "tool": tool_name,
            "description": policy.description,
            "arguments": safe_args,
            "approval_token": token,
            "expires_in_seconds": self.approvals.ttl_seconds,
            "warning": "La aprobación se aplica solo a esta acción y a estos argumentos exactos.",
        }

    def confirm(self, token: str, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(tool_name, str) or not tool_name.strip():
            self._audit("<invalid>", "invalid_confirmation", warning=True)
            return {"status": "invalid", "error": "Nombre de herramienta no válido."}
        tool_name = tool_name.strip()
        if not isinstance(token, str) or not token or len(token) > 200:
            self._audit(tool_name, "denied_invalid_token", warning=True)
            return {"status": "denied", "error": "Token de aprobación no válido."}
        if not isinstance(arguments, dict):
            self._audit(tool_name, "invalid_arguments", warning=True)
            return {"status": "invalid", "error": "Los argumentos deben ser un objeto JSON."}
        if self.autonomy_mode == "planning_only":
            self._audit(tool_name, "blocked_planning_only")
            return {"status": "blocked", "error": "Modo planning_only: no se pueden confirmar ni ejecutar herramientas."}
        policy = PermissionChecker.policy(tool_name)
        if policy.level != PermissionLevel.RESTRICTED:
            self._audit(tool_name, "invalid_confirmation_policy", warning=True)
            return {"status": "invalid", "error": "La confirmación no corresponde a una acción restringida."}
        if self.is_emergency_stopped():
            self._audit(tool_name, "stopped_emergency", warning=True)
            return {"status": "stopped", "error": "Parada de emergencia activa."}
        try:
            safe_args = self._validate_arguments(tool_name, arguments)
        except (ValueError, PermissionError) as exc:
            self._audit(tool_name, "invalid_arguments", warning=True)
            return {"status": "invalid", "error": str(exc)}
        if not self.approvals.consume(token, tool_name, safe_args):
            self._audit(tool_name, "denied_approval", warning=True)
            return {"status": "denied", "error": "Aprobación inválida, vencida, reutilizada o modificada."}
        self._audit(tool_name, "started", "approved")
        if tool_name in {"move_cursor", "click"}:
            try:
                self.desktop.validate_target(
                    safe_args["x"], safe_args["y"], click=(tool_name == "click")
                )
            except PermissionError as exc:
                self._audit(tool_name, "blocked_desktop_region", warning=True)
                return {"status": "blocked", "error": str(exc)}
        result = self._run(tool_name, safe_args)
        status = "error" if isinstance(result, dict) and "error" in result else "success"
        self._audit(tool_name, status, "approved", warning=(status == "error"))
        return {"status": "executed", "tool": tool_name, "result": result}

    def _run(self, tool_name: str, args: dict[str, Any]) -> dict:
        try:
            if tool_name == "list_files":
                return self.fs.list_files(args.get("directory", ""))
            if tool_name == "read_file":
                return self.fs.read_file(args["path"])
            if tool_name == "write_file":
                return self.fs.write_file(args["path"], args["content"])
            if tool_name == "create_folder":
                return self.fs.create_folder(args["path"])
            if tool_name == "delete_file":
                return self.fs.delete_file(args["path"])
            if tool_name == "run_script":
                return self.scripts.run_script(args["script"], args.get("args", []))
            if tool_name == "move_cursor":
                return self.desktop.move_cursor(args["x"], args["y"], args.get("duration", 0.25), args.get("easing", "smooth"))
            if tool_name == "click":
                return self.desktop.click(args["x"], args["y"], args.get("button", "left"))
            return {"error": "Herramienta no reconocida."}
        except Exception as exc:
            logger.exception("Error ejecutando herramienta %s", tool_name)
            return {"error": f"Fallo controlado en {tool_name}: {type(exc).__name__}."}
