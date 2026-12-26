"""Headless JARVIS-H backend lifecycle for Windows and POSIX desktops.

The UI can connect to this separately-running local backend. The backend remains
bound to loopback; this command does not expose it to the network.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from core.settings import PROJECT_ROOT, get_config

DATA_DIR = PROJECT_ROOT / "data"
PID_FILE = DATA_DIR / "jarvis-background.json"
LOG_DIR = DATA_DIR / "logs"
LOG_FILE = LOG_DIR / "background.log"


def _settings() -> tuple[str, int, str]:
    config = get_config("config/config.yaml")
    app = config.get("app", {})
    host = str(app.get("host", "127.0.0.1"))
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise RuntimeError("El modo segundo plano solo permite loopback; no se expondrá el backend a la LAN.")
    port = int(app.get("port", 8000))
    if not 1 <= port <= 65535:
        raise RuntimeError("Puerto de backend no válido.")
    return host, port, str(app.get("log_level", "info")).lower()


def _health(port: int, timeout: float = 1.0) -> dict | None:
    request = urllib.request.Request(f"http://127.0.0.1:{port}/api/health", headers={"Accept": "application/json"})
    try:
        response = urllib.request.urlopen(request, timeout=timeout)
    except urllib.error.HTTPError as exc:
        # A degraded health response is still proof that this exact backend is alive.
        if exc.code != 503:
            return None
        response = exc
    except (OSError, urllib.error.URLError):
        return None
    try:
        with response:
            payload = json.loads(response.read(16384).decode("utf-8"))
        return payload if isinstance(payload, dict) and payload.get("status") in {"ok", "degraded"} else None
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None


def _read_pid() -> dict | None:
    try:
        payload = json.loads(PID_FILE.read_text(encoding="utf-8"))
        if isinstance(payload, dict) and isinstance(payload.get("pid"), int) and isinstance(payload.get("port"), int):
            return payload
    except (OSError, ValueError, TypeError):
        return None
    return None


def start() -> int:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    host, port, log_level = _settings()
    current = _health(port)
    if current:
        print(f"JARVIS-H ya está activo en http://127.0.0.1:{port}/ (PID {current.get('pid', 'desconocido')}).")
        return 0
    previous = _read_pid()
    if previous and previous.get("port") == port:
        PID_FILE.unlink(missing_ok=True)

    python = Path(sys.executable)
    # If this launcher was started by pythonw.exe, reuse it for a console-free child.
    command = [str(python), "-m", "uvicorn", "backend.main:app", "--host", host,
               "--port", str(port), "--log-level", log_level]
    log_handle = LOG_FILE.open("a", encoding="utf-8")
    kwargs = {"cwd": str(PROJECT_ROOT), "stdin": subprocess.DEVNULL,
              "stdout": log_handle, "stderr": subprocess.STDOUT, "close_fds": True}
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "DETACHED_PROCESS", 0x00000008) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200) | getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    else:
        kwargs["start_new_session"] = True
    try:
        process = subprocess.Popen(command, **kwargs)
    finally:
        log_handle.close()

    try:
        version = (PROJECT_ROOT / "VERSION").read_text(encoding="utf-8").strip() or "unknown"
    except OSError:
        version = "unknown"
    PID_FILE.write_text(json.dumps({"pid": process.pid, "port": port,
                                    "started_at": time.time(), "version": version}, indent=2), encoding="utf-8")
    for _ in range(35):
        if process.poll() is not None:
            PID_FILE.unlink(missing_ok=True)
            print(f"El backend terminó durante el arranque. Revisa {LOG_FILE}.")
            return 1
        health = _health(port, timeout=0.5)
        if health and int(health.get("pid", -1)) == process.pid:
            print(f"JARVIS-H activo en segundo plano: http://127.0.0.1:{port}/ (PID {process.pid}).")
            return 0
        time.sleep(0.25)
    print(f"No se confirmó el arranque dentro del plazo. Revisa {LOG_FILE}.")
    return 1


def stop() -> int:
    record = _read_pid()
    if not record:
        print("No existe un registro válido del backend en segundo plano.")
        return 0
    pid, port = record["pid"], record["port"]
    health = _health(port)
    if not health or int(health.get("pid", -1)) != pid:
        PID_FILE.unlink(missing_ok=True)
        print("El backend registrado ya no está activo; se limpió el registro obsoleto.")
        return 0
    try:
        if os.name == "nt":
            # PID is cross-checked against this application's local health response.
            subprocess.run(["taskkill", "/PID", str(pid), "/T"], check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8)
        else:
            os.kill(pid, signal.SIGTERM)
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"No se pudo solicitar el cierre: {type(exc).__name__}.")
        return 1
    for _ in range(40):
        health = _health(port, timeout=0.25)
        if not health or int(health.get("pid", -1)) != pid:
            PID_FILE.unlink(missing_ok=True)
            print("JARVIS-H se ha detenido.")
            return 0
        time.sleep(0.25)
    print("El proceso no confirmó el cierre. Comprueba el registro antes de forzar su finalización.")
    return 1


def status() -> int:
    record = _read_pid()
    if not record:
        print("JARVIS-H no tiene un registro de segundo plano.")
        return 1
    health = _health(record["port"])
    if health and int(health.get("pid", -1)) == record["pid"]:
        print(f"ACTIVO · PID {record['pid']} · http://127.0.0.1:{record['port']}/")
        return 0
    print("INACTIVO · registro obsoleto o backend no disponible.")
    return 1


def install_startup() -> int:
    if os.name != "nt":
        print("Instalación automática de inicio disponible solo en Windows.")
        return 1
    startup = Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs/Startup"
    if not str(startup) or not startup.parent.exists():
        print("No se encontró la carpeta de inicio del usuario.")
        return 1
    startup.mkdir(parents=True, exist_ok=True)
    pythonw = PROJECT_ROOT / ".venv" / "Scripts" / "pythonw.exe"
    if not pythonw.exists():
        print("No existe .venv\\Scripts\\pythonw.exe. Ejecuta primero install_windows.bat.")
        return 1
    script = PROJECT_ROOT / "background_service.py"
    vbs = startup / "JARVIS-H Background.vbs"
    python_q = str(pythonw).replace('"', '""')
    script_q = str(script).replace('"', '""')
    vbs_content = (
        'Set sh = CreateObject("WScript.Shell")\r\n'
        f'sh.Run """{python_q}"" """{script_q}"" start", 0, False\r\n'
    )
    vbs.write_text(vbs_content, encoding="utf-8")
    print(f"Inicio automático configurado: {vbs}")
    return 0


def remove_startup() -> int:
    if os.name != "nt":
        print("No se encontró soporte de inicio automático para este sistema.")
        return 1
    startup = Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs/Startup" / "JARVIS-H Background.vbs"
    startup.unlink(missing_ok=True)
    print("Inicio automático eliminado.")
    return 0


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in {"start", "stop", "status", "install-startup", "remove-startup"}:
        print("Uso: python background_service.py start|stop|status|install-startup|remove-startup")
        return 2
    try:
        return {"start": start, "stop": stop, "status": status,
                "install-startup": install_startup, "remove-startup": remove_startup}[sys.argv[1]]()
    except Exception as exc:
        print(f"No se pudo completar la operación: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
