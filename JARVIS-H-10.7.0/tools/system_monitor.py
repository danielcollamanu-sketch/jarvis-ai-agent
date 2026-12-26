from __future__ import annotations

from datetime import datetime
import platform
import shutil
import time
from pathlib import Path
from typing import Any
import os

from core.settings import PROJECT_ROOT


class SystemMonitor:
    """Diagnóstico pasivo. No mata procesos ni cambia la configuración del equipo."""

    def __init__(self) -> None:
        self.project_root = PROJECT_ROOT

    def snapshot(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "platform": platform.platform(),
            "system": platform.system(),
            "release": platform.release(),
            "python": platform.python_version(),
            "cpu_count": os.cpu_count() or 0,
            "captured_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        }
        try:
            import psutil
            memory = psutil.virtual_memory()
            swap = psutil.swap_memory()
            data.update({
                "cpu_percent": psutil.cpu_percent(interval=0.1),
                "memory_percent": memory.percent,
                "memory_total_gb": round(memory.total / (1024 ** 3), 2),
                "memory_available_gb": round(memory.available / (1024 ** 3), 2),
                "memory_used_gb": round(memory.used / (1024 ** 3), 2),
                "swap_percent": swap.percent,
                "swap_total_gb": round(swap.total / (1024 ** 3), 2),
                "process_count": len(psutil.pids()),
                "uptime_seconds": max(0, int(time.time() - psutil.boot_time())),
                "boot_time": datetime.fromtimestamp(psutil.boot_time()).astimezone().isoformat(timespec="seconds"),
                "psutil_available": True,
            })
            try:
                frequency = psutil.cpu_freq()
                data["cpu_frequency_mhz"] = round(frequency.current, 0) if frequency else None
            except (AttributeError, OSError):
                data["cpu_frequency_mhz"] = None
            try:
                battery = psutil.sensors_battery()
                if battery is not None:
                    data["battery_percent"] = round(battery.percent, 1)
                    data["battery_plugged"] = bool(battery.power_plugged)
            except (AttributeError, OSError):
                pass
        except ImportError:
            data["psutil_available"] = False
            data["note"] = "Instala psutil para obtener uso de CPU, memoria, procesos y tiempo activo."
        try:
            disk = shutil.disk_usage(self.project_root)
            data.update({
                "disk_total_gb": round(disk.total / (1024 ** 3), 2),
                "disk_free_gb": round(disk.free / (1024 ** 3), 2),
                "disk_used_percent": round((disk.used / disk.total) * 100, 1) if disk.total else 0,
            })
        except OSError:
            data["disk_status"] = "unavailable"
        return data
