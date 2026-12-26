from __future__ import annotations

from datetime import datetime
from typing import Any, Callable


class OperationalAwareness:
    """Estado operativo verificable; no representa consciencia ni experiencia subjetiva."""

    def __init__(self, status_provider: Callable[[], dict[str, Any]] | None = None) -> None:
        self.status_provider = status_provider

    def snapshot(self) -> dict[str, Any]:
        now = datetime.now().astimezone()
        state: dict[str, Any] = {
            "local_datetime": now.isoformat(timespec="seconds"),
            "timezone": str(now.tzinfo),
            "assistant_mode": "local_supervised",
            "actions_policy": "No ejecutar acciones sobre el equipo sin una orden explícita y los permisos requeridos.",
            "microphone_policy": "Activación manual; no existe escucha permanente.",
        }
        if self.status_provider:
            try:
                extra = self.status_provider()
                if isinstance(extra, dict):
                    state.update(extra)
            except Exception as exc:
                state["status_note"] = f"El estado adicional no está disponible ({type(exc).__name__})."
        return state
