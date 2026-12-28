from __future__ import annotations

import json
import math
import os
import re
import secrets
import tempfile
from pathlib import Path
from typing import Any

from core.settings import PROJECT_ROOT


class DesktopTools:
    """Control limitado a regiones de pantalla elegidas explícitamente por el usuario."""

    def __init__(self, config: dict[str, Any]) -> None:
        desktop = config.get("actions", {}).get("desktop_control", {})
        self.enabled = desktop.get("enabled", False) is True
        self.allow_click = desktop.get("allow_click", False) is True
        try:
            configured_duration = float(desktop.get("max_move_duration", 1.5))
        except (TypeError, ValueError, OverflowError):
            configured_duration = 1.5
        if not math.isfinite(configured_duration):
            configured_duration = 1.5
        self.max_duration = max(0.1, min(configured_duration, 2.0))
        self.scope_path = PROJECT_ROOT / "data" / "desktop_scope.json"

    @staticmethod
    def _valid_region(region: Any) -> bool:
        if not isinstance(region, dict):
            return False
        region_id = region.get("id")
        label = region.get("label")
        if not isinstance(region_id, str) or not re.fullmatch(r"[a-f0-9]{12}", region_id):
            return False
        if not isinstance(label, str) or not label.strip() or len(label) > 60:
            return False
        values = (region.get("x"), region.get("y"), region.get("width"), region.get("height"))
        if any(isinstance(value, bool) or not isinstance(value, int) for value in values):
            return False
        x, y, width, height = values
        return 0 <= x <= 100000 and 0 <= y <= 100000 and 20 <= width <= 10000 and 20 <= height <= 10000

    def _scope_path_is_safe(self) -> bool:
        """Reject symlinked scope file or parent components before any I/O."""
        try:
            lexical = Path(os.path.abspath(str(self.scope_path)))
            current = Path(lexical.anchor)
            for component in lexical.parts[1:]:
                current = current / component
                if current.is_symlink():
                    return False
            return True
        except (OSError, RuntimeError, ValueError):
            return False

    def _load_regions(self) -> list[dict[str, Any]]:
        if not self._scope_path_is_safe():
            return []
        try:
            data = json.loads(self.scope_path.read_text(encoding="utf-8"))
            regions = data.get("regions", []) if isinstance(data, dict) else []
            if not isinstance(regions, list):
                return []
            # Ignore malformed entries rather than allowing corrupt persisted data
            # to crash coordinate checks or silently expand an authorized area.
            return [region for region in regions if self._valid_region(region)]
        except (OSError, json.JSONDecodeError, AttributeError, UnicodeDecodeError):
            return []

    def list_regions(self) -> list[dict[str, Any]]:
        return self._load_regions()

    def add_region(self, label: str, x: int, y: int, width: int, height: int) -> dict[str, Any]:
        if not isinstance(label, str):
            raise ValueError("Nombre de región inválido.")
        label = label.strip()
        if not label or len(label) > 60 or not re.fullmatch(r"[\w áéíóúÁÉÍÓÚñÑ.-]+", label):
            raise ValueError("Nombre de región inválido.")
        values = (x, y, width, height)
        if any(isinstance(v, bool) or not isinstance(v, int) for v in values):
            raise ValueError("Las coordenadas y dimensiones deben ser números enteros.")
        if x < 0 or y < 0 or x > 100000 or y > 100000 or width < 20 or height < 20 or width > 10000 or height > 10000:
            raise ValueError("La región debe tener coordenadas positivas y dimensiones entre 20 y 10000 px.")
        regions = self._load_regions()
        if any(item["label"].casefold() == label.casefold() for item in regions):
            raise ValueError("Ya existe una región con ese nombre.")
        region = {"id": secrets.token_hex(6), "label": label,
                  "x": x, "y": y, "width": width, "height": height}
        regions.append(region)
        self._save_regions(regions)
        return region

    def delete_region(self, region_id: str) -> bool:
        if not isinstance(region_id, str) or not re.fullmatch(r"[a-f0-9]{12}", region_id):
            return False
        regions = self._load_regions()
        filtered = [region for region in regions if region["id"] != region_id]
        if len(filtered) == len(regions):
            return False
        self._save_regions(filtered)
        return True

    def _save_regions(self, regions: list[dict[str, Any]]) -> None:
        if not self._scope_path_is_safe():
            raise PermissionError("La ruta de zonas autorizadas contiene un enlace simbólico.")
        if any(not self._valid_region(region) for region in regions):
            raise ValueError("No se puede guardar una región inválida.")
        self.scope_path.parent.mkdir(parents=True, exist_ok=True)
        # Recheck after creating the directory and use an unpredictable, atomic temp file.
        if not self._scope_path_is_safe():
            raise PermissionError("La ruta de zonas autorizadas no es segura.")
        fd, temporary_name = tempfile.mkstemp(prefix=".jarvis-scope-", suffix=".tmp", dir=str(self.scope_path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
                json.dump({"regions": regions}, handle, ensure_ascii=False, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            if self.scope_path.is_symlink():
                raise PermissionError("No se permite reemplazar una ruta de zonas simbólica.")
            os.replace(temporary_name, self.scope_path)
        finally:
            try:
                os.unlink(temporary_name)
            except FileNotFoundError:
                pass

    def _pyautogui(self):
        if not self.enabled:
            raise PermissionError("El control del escritorio está desactivado en config/config.yaml.")
        try:
            import pyautogui
            pyautogui.FAILSAFE = True
            pyautogui.PAUSE = 0.08
            return pyautogui
        except ImportError as exc:
            raise RuntimeError("Instala el extra opcional con: pip install -r requirements-automation.txt") from exc

    @staticmethod
    def _inside_region(x: int, y: int, region: dict[str, Any]) -> bool:
        if not DesktopTools._valid_region(region):
            return False
        if isinstance(x, bool) or isinstance(y, bool) or not isinstance(x, int) or not isinstance(y, int):
            return False
        return (region["x"] <= x < region["x"] + region["width"] and
                region["y"] <= y < region["y"] + region["height"])

    def _check_scope(self, x: int, y: int) -> None:
        if isinstance(x, bool) or isinstance(y, bool) or not isinstance(x, int) or not isinstance(y, int):
            raise PermissionError("Las coordenadas deben ser números enteros.")
        regions = self._load_regions()
        if not regions:
            raise PermissionError("No hay zonas autorizadas. Registra una región desde Sistema > Control delimitado de PC.")
        if not any(self._inside_region(x, y, region) for region in regions):
            raise PermissionError("Coordenadas fuera de las zonas que autorizaste.")

    def validate_target(self, x: int, y: int, *, click: bool = False) -> None:
        if not self.enabled:
            raise PermissionError("El control del escritorio está desactivado en config/config.yaml.")
        if click and not self.allow_click:
            raise PermissionError("Los clics están desactivados en config/config.yaml.")
        self._check_scope(x, y)

    def screen_info(self) -> dict[str, Any]:
        gui = self._pyautogui()
        width, height = gui.size()
        return {"width": int(width), "height": int(height)}

    def move_cursor(self, x: int, y: int, duration: float = 0.25, easing: str = "smooth") -> dict:
        try:
            gui = self._pyautogui()
            width, height = gui.size()
            if isinstance(x, bool) or isinstance(y, bool) or not isinstance(x, int) or not isinstance(y, int):
                return {"error": "Las coordenadas deben ser números enteros."}
            if not (0 <= x < width and 0 <= y < height):
                return {"error": "Las coordenadas están fuera de la pantalla."}
            self._check_scope(x, y)
            if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not math.isfinite(float(duration)):
                return {"error": "La duración del movimiento no es válida."}
            duration = max(0.0, min(float(duration), self.max_duration))
            easing_functions = {
                "linear": gui.linear,
                "smooth": gui.easeInOutQuad,
                "ease_in": gui.easeInQuad,
                "ease_out": gui.easeOutQuad,
            }
            if not isinstance(easing, str) or easing not in easing_functions:
                return {"error": "Perfil de movimiento no permitido."}
            gui.moveTo(x, y, duration=duration, tween=easing_functions[easing])
            return {"status": "ok", "x": x, "y": y, "duration": duration,
                    "easing": easing, "scope_checked": True}
        except Exception as exc:
            return {"error": str(exc)[:240]}

    def click(self, x: int, y: int, button: str = "left") -> dict:
        try:
            if not self.allow_click:
                raise PermissionError("Los clics están desactivados en config/config.yaml.")
            if not isinstance(button, str) or button not in {"left", "right", "middle"}:
                return {"error": "Tipo de clic no válido."}
            gui = self._pyautogui()
            width, height = gui.size()
            if isinstance(x, bool) or isinstance(y, bool) or not isinstance(x, int) or not isinstance(y, int):
                return {"error": "Las coordenadas deben ser números enteros."}
            if not (0 <= x < width and 0 <= y < height):
                return {"error": "Las coordenadas están fuera de la pantalla."}
            self._check_scope(x, y)
            gui.click(x=x, y=y, button=button)
            return {"status": "ok", "x": x, "y": y, "button": button, "scope_checked": True}
        except Exception as exc:
            return {"error": str(exc)[:240]}
