from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import hashlib
import json
import secrets
import threading
import time
from typing import Any


class PermissionLevel(str, Enum):
    SAFE = "safe"
    RESTRICTED = "restricted"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class ToolPolicy:
    level: PermissionLevel
    description: str


class PermissionChecker:
    """Lista blanca explícita. Todo lo no registrado queda bloqueado."""

    POLICIES = {
        "list_files": ToolPolicy(PermissionLevel.SAFE, "Listar archivos dentro de carpetas autorizadas"),
        "read_file": ToolPolicy(PermissionLevel.SAFE, "Leer un archivo de texto autorizado"),
        "write_file": ToolPolicy(PermissionLevel.RESTRICTED, "Crear o sobrescribir un archivo autorizado"),
        "create_folder": ToolPolicy(PermissionLevel.RESTRICTED, "Crear una carpeta autorizada"),
        "delete_file": ToolPolicy(PermissionLevel.RESTRICTED, "Eliminar un archivo autorizado"),
        "run_script": ToolPolicy(PermissionLevel.RESTRICTED, "Ejecutar un script incluido en la lista blanca"),
        "move_cursor": ToolPolicy(PermissionLevel.RESTRICTED, "Mover el cursor del equipo"),
        "click": ToolPolicy(PermissionLevel.RESTRICTED, "Realizar un clic con el cursor"),
    }

    @classmethod
    def policy(cls, tool_name: str) -> ToolPolicy:
        if not isinstance(tool_name, str):
            return ToolPolicy(PermissionLevel.BLOCKED, "Herramienta no autorizada")
        return cls.POLICIES.get(
            tool_name.strip(), ToolPolicy(PermissionLevel.BLOCKED, "Herramienta no autorizada")
        )

    @classmethod
    def check(cls, tool_name: str) -> PermissionLevel:
        return cls.policy(tool_name).level


class ApprovalManager:
    """Tokens aleatorios, efímeros, de un solo uso y ligados a argumentos exactos."""

    def __init__(self, ttl_seconds: int = 90) -> None:
        self.ttl_seconds = max(15, min(int(ttl_seconds), 300))
        self._approvals: dict[str, tuple[str, float]] = {}
        self._lock = threading.Lock()

    @staticmethod
    def fingerprint(tool_name: str, arguments: dict[str, Any]) -> str:
        packed = json.dumps({"tool": tool_name, "arguments": arguments}, sort_keys=True,
                            separators=(",", ":"), ensure_ascii=False, default=str)
        return hashlib.sha256(packed.encode("utf-8")).hexdigest()

    def issue(self, tool_name: str, arguments: dict[str, Any]) -> str:
        token = secrets.token_urlsafe(32)
        fingerprint = self.fingerprint(tool_name, arguments)
        now = time.monotonic()
        with self._lock:
            self._purge(now)
            self._approvals[token] = (fingerprint, now + self.ttl_seconds)
        return token

    def consume(self, token: str, tool_name: str, arguments: dict[str, Any]) -> bool:
        if not isinstance(token, str) or not token or len(token) > 200:
            return False
        if not isinstance(tool_name, str) or not isinstance(arguments, dict):
            return False
        now = time.monotonic()
        expected = self.fingerprint(tool_name, arguments)
        with self._lock:
            stored = self._approvals.pop(token, None)  # siempre se consume, incluso si falla
        if not stored:
            return False
        fingerprint, expires = stored
        return now <= expires and secrets.compare_digest(fingerprint, expected)

    def _purge(self, now: float) -> None:
        expired = [key for key, (_, expiry) in self._approvals.items() if expiry < now]
        for key in expired:
            self._approvals.pop(key, None)
