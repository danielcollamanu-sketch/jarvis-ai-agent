from __future__ import annotations

import ipaddress
import os
import re
import shutil
import subprocess
import webbrowser
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit


class AppControlError(ValueError):
    pass


class AppControl:
    """Allowlisted desktop launcher. No shell, no arbitrary command arguments."""
    APP_ID = re.compile(r"^[a-z][a-z0-9_-]{1,39}$")

    @staticmethod
    def _canonical_host(value: str) -> str | None:
        if not isinstance(value, str) or not value or len(value) > 253 or any(ord(ch) < 33 for ch in value):
            return None
        try:
            host = value.strip().rstrip(".").encode("idna").decode("ascii").lower()
        except (UnicodeError, ValueError):
            return None
        labels = host.split(".")
        if (not labels or any(not label or len(label) > 63
                              or not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", label)
                              for label in labels)):
            return None
        try:
            ipaddress.ip_address(host)
        except ValueError:
            return host
        return None

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        cfg = (config or {}).get("pc_control", {})
        self.apps = cfg.get("applications", {}) if isinstance(cfg.get("applications", {}), dict) else {}
        allowed = cfg.get("allowed_web_hosts", [])
        self.allowed_hosts = {canonical for item in allowed if isinstance(item, str)
                              if (canonical := self._canonical_host(item)) is not None}
        self.enabled = cfg.get("enabled", False) is True

    def list_apps(self) -> list[dict[str, Any]]:
        result = []
        for app_id, spec in self.apps.items():
            if not isinstance(app_id, str) or not self.APP_ID.fullmatch(app_id) or not isinstance(spec, dict): continue
            command = spec.get("command")
            available = False
            if isinstance(command, list) and command and all(isinstance(x, str) and "\x00" not in x for x in command):
                executable = os.path.expandvars(os.path.expanduser(command[0]))
                available = Path(executable).is_file() if (os.path.isabs(executable) or os.sep in executable) else shutil.which(executable) is not None
            result.append({"id": app_id, "label": str(spec.get("label", app_id))[:80], "available": available,
                           "description": str(spec.get("description", ""))[:180]})
        return result

    def launch(self, app_id: str) -> dict[str, Any]:
        if not self.enabled: raise PermissionError("PC Control está desactivado en config/config.yaml.")
        if not isinstance(app_id, str) or not self.APP_ID.fullmatch(app_id): raise AppControlError("Identificador de aplicación inválido.")
        spec = self.apps.get(app_id)
        if not isinstance(spec, dict): raise PermissionError("La aplicación no está en la lista autorizada.")
        command = spec.get("command")
        if not isinstance(command, list) or not command or len(command) > 8 or any(not isinstance(x, str) or "\x00" in x for x in command):
            raise AppControlError("La definición de aplicación no es válida.")
        executable = os.path.expandvars(os.path.expanduser(command[0]))
        resolved = executable if (os.path.isabs(executable) or os.sep in executable) else shutil.which(executable)
        if not resolved: raise AppControlError("No se encontró el ejecutable configurado.")
        if os.path.isabs(resolved) and not Path(resolved).is_file(): raise AppControlError("El ejecutable configurado no existe.")
        args = [resolved, *command[1:]]
        if os.name == "nt":
            kwargs = {"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)}
        else:
            kwargs = {"start_new_session": True}
        process = subprocess.Popen(args, shell=False, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, close_fds=True, **kwargs)
        return {"status": "launched", "app_id": app_id, "pid": process.pid, "approved_allowlist": True}

    def open_url(self, url: str) -> dict[str, Any]:
        if not self.enabled:
            raise PermissionError("PC Control está desactivado en config/config.yaml.")
        if (not isinstance(url, str) or len(url) > 2048 or not url
                or "\\" in url or any(ord(ch) < 32 or ord(ch) == 127 for ch in url)):
            raise AppControlError("URL inválida.")
        try:
            parsed = urlsplit(url)
            raw_host = parsed.hostname or ""
            port = parsed.port
        except ValueError as exc:
            raise AppControlError("La URL contiene un puerto o una autoridad inválida.") from exc
        host = self._canonical_host(raw_host)
        if parsed.scheme.lower() not in {"http", "https"} or not host or parsed.username or parsed.password:
            raise AppControlError("Solo se admiten URLs HTTP/HTTPS sin credenciales embebidas.")
        expected_port = 443 if parsed.scheme.lower() == "https" else 80
        if port is not None and port != expected_port:
            raise AppControlError("El puerto debe coincidir con el protocolo (80 para HTTP o 443 para HTTPS).")
        if (host in {"localhost", "localhost.localdomain"} or host.endswith((".localhost", ".local", ".internal"))
                or host not in self.allowed_hosts):
            raise PermissionError("El dominio exacto no está en pc_control.allowed_web_hosts.")
        # Rebuild from the parsed safe authority so unusual userinfo/host encodings
        # cannot be preserved when opening the browser.
        safe_netloc = host + (f":{port}" if port is not None else "")
        safe_url = parsed._replace(netloc=safe_netloc).geturl()
        opened = webbrowser.open(safe_url, new=2, autoraise=True)
        return {"status": "opened" if opened else "browser_launch_requested", "host": host,
                "allowlist_match": "exact", "shell_used": False}

