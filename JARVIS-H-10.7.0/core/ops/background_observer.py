"""Observador en segundo plano SUPERVISADO (v40) — aprender sin espiar.

Pedido del usuario: que JARVIS siga aprendiendo cuando minimiza la
ventana. Implementado con las reglas de seguridad del propio proyecto
(misma filosofía que ``voice/background_listener.py``):

- **Opt-in doble**: exige ``background_observer.enabled: true`` en
  ``config/config.yaml`` Y un inicio explícito (botón INICIAR, con
  token CSRF). Nunca arranca solo al abrir el programa.
- **Qué anota** (cada N segundos): solo el **nombre del proceso en
  primer plano** (la aplicación activa; en Windows vía la ventana
  activa con ctypes, sin dependencias extra) y su consumo aprox.
  de CPU/RAM. Nada más.
- **Qué NUNCA hace**: capturas de pantalla, registro de teclas,
  micrófono, títulos de ventana/documentos, URLs, ni enviar nada a
  la red. Los datos quedan en ``data/background_observer.db`` en este
  equipo, con retención acotada (días y filas máximas) y borrado total
  desde la interfaz.
- **Para qué sirve**: agregar patrones de uso (apps más frecuentes,
  horarios) que se muestran en SISTEMA para que el usuario decida qué
  guardar como recuerdo. Aprender ≠ espiar: el piloto está a la vista
  y el botón DETENER siempre funciona.
- **Auto-mejora**: este módulo no edita código ni aplica cambios. Las
  propuestas siguen el flujo de AUTOEVOLUCIÓN (propuesta → revisión →
  aprobación → copia de seguridad → pruebas). El control del PC sigue
  limitado a las zonas autorizadas y a acciones confirmadas una a una.

Lo fijan ``tests/test_146_v40_observer.py`` y la documentación en
``docs/BACKGROUND_OBSERVER_V40.md``.
"""
from __future__ import annotations

import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Callable

from core.settings import PROJECT_ROOT

_DEFAULT_DB = PROJECT_ROOT / "data" / "background_observer.db"
_SCHEMA = """
CREATE TABLE IF NOT EXISTS observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    process TEXT NOT NULL,
    cpu_percent REAL NOT NULL DEFAULT 0,
    mem_mb REAL NOT NULL DEFAULT 0,
    system_cpu_percent REAL NOT NULL DEFAULT 0,
    system_mem_percent REAL NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_obs_ts ON observations(ts);
CREATE INDEX IF NOT EXISTS idx_obs_process ON observations(process);
"""
_MAX_PROCESS_CHARS = 120


def _clean_process(raw: object) -> str:
    name = str(raw or "").strip()
    return (name or "desconocido")[:_MAX_PROCESS_CHARS]


class ObserverStore:
    """Almacén SQLite local y acotado de observaciones de uso."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path else _DEFAULT_DB
        self._lock = threading.Lock()

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=10)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(_SCHEMA)
        cols = {row[1] for row in conn.execute("PRAGMA table_info(observations)")}
        if "system_cpu_percent" not in cols:  # migración v41 sobre bases v40
            conn.execute("ALTER TABLE observations ADD COLUMN system_cpu_percent REAL NOT NULL DEFAULT 0")
        if "system_mem_percent" not in cols:
            conn.execute("ALTER TABLE observations ADD COLUMN system_mem_percent REAL NOT NULL DEFAULT 0")
        conn.commit()
        return conn

    @staticmethod
    def _prune(conn: sqlite3.Connection, now: float, retention_days: int, max_rows: int) -> None:
        if retention_days and retention_days > 0:
            conn.execute("DELETE FROM observations WHERE ts < ?",
                         (float(now) - retention_days * 86_400,))
        if max_rows and max_rows > 0:
            conn.execute(
                "DELETE FROM observations WHERE id NOT IN "
                "(SELECT id FROM observations ORDER BY id DESC LIMIT ?)",
                (int(max_rows),),
            )

    def prune(self, *, retention_days: int = 30, max_rows: int = 5000,
              now: float | None = None) -> int:
        """Aplica la retención ya (al cambiar opciones en caliente)."""
        with self._lock, self._connect() as conn:
            self._prune(conn, float(now if now is not None else time.time()),
                        retention_days, max_rows)
            conn.commit()
            return int(conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0])

    def record(self, ts: float, process: str, cpu_percent: float = 0.0,
               mem_mb: float = 0.0, *, retention_days: int = 30,
               max_rows: int = 5000, system_cpu_percent: float = 0.0,
               system_mem_percent: float = 0.0) -> int:
        """Guarda una muestra y aplica la retención (días y filas)."""
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO observations(ts, process, cpu_percent, mem_mb, "
                "system_cpu_percent, system_mem_percent) VALUES (?, ?, ?, ?, ?, ?)",
                (float(ts), _clean_process(process), float(cpu_percent or 0),
                 float(mem_mb or 0), float(system_cpu_percent or 0),
                 float(system_mem_percent or 0)),
            )
            self._prune(conn, float(ts), retention_days, max_rows)
            conn.commit()
            return int(conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0])

    def count(self) -> int:
        if not self.db_path.exists():
            return 0
        with self._lock, self._connect() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0])

    def purge(self) -> int:
        """Borra TODAS las observaciones (botón BORRAR DATOS)."""
        with self._lock, self._connect() as conn:
            cursor = conn.execute("DELETE FROM observations")
            conn.commit()
            return int(cursor.rowcount or 0)

    def insights(self, *, top_n: int = 8) -> dict[str, Any]:
        """Patrones agregados: apps más frecuentes, horas, rango de fechas."""
        if not self.db_path.exists():
            return {"total": 0, "top_apps": [], "by_hour": [], "first_seen": None, "last_seen": None, "system": {"samples": 0, "avg_cpu_percent": None, "avg_mem_percent": None}}
        with self._lock, self._connect() as conn:
            total = int(conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0])
            if total == 0:
                return {"total": 0, "top_apps": [], "by_hour": [], "first_seen": None, "last_seen": None, "system": {"samples": 0, "avg_cpu_percent": None, "avg_mem_percent": None}}
            first_seen, last_seen = conn.execute(
                "SELECT MIN(ts), MAX(ts) FROM observations").fetchone()
            top = conn.execute(
                "SELECT process, COUNT(*), AVG(mem_mb) FROM observations "
                "GROUP BY process ORDER BY COUNT(*) DESC LIMIT ?",
                (int(top_n),),
            ).fetchall()
            sys_row = conn.execute(
                "SELECT COUNT(*), AVG(system_cpu_percent), AVG(system_mem_percent) "
                "FROM observations WHERE system_cpu_percent > 0 OR system_mem_percent > 0").fetchone()
            by_hour_rows = conn.execute(
                "SELECT CAST(strftime('%H', ts, 'unixepoch', 'localtime') AS INTEGER) AS h, COUNT(*) "
                "FROM observations GROUP BY h ORDER BY h"
            ).fetchall()
        return {
            "total": total,
            "top_apps": [
                {"process": name, "samples": int(n), "avg_mem_mb": round(float(mem or 0), 1)}
                for name, n, mem in top
            ],
            "by_hour": [{"hour": int(h), "samples": int(n)} for h, n in by_hour_rows],
            "first_seen": float(first_seen) if first_seen else None,
            "last_seen": float(last_seen) if last_seen else None,
            "system": {
                "samples": int(sys_row[0] or 0),
                "avg_cpu_percent": round(float(sys_row[1]), 1) if sys_row[1] is not None else None,
                "avg_mem_percent": round(float(sys_row[2]), 1) if sys_row[2] is not None else None,
            },
        }


def _foreground_process_windows() -> str | None:
    """Nombre del proceso de la ventana activa en Windows (ctypes, stdlib)."""
    try:
        import ctypes

        user32 = ctypes.windll.user32  # type: ignore[attr-defined]
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None
        pid = ctypes.c_ulong(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return None
        handle = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return None
        try:
            size = ctypes.c_ulong(260)
            buffer = ctypes.create_unicode_buffer(260)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
                return Path(buffer.value).name
            return None
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        return None


def _sample_process_fallback() -> dict[str, Any]:
    """Sin ventana activa detectable: proceso propio más activo (psutil)."""
    sample: dict[str, Any] = {"process": "desconocido", "cpu_percent": 0.0, "mem_mb": 0.0}
    try:
        import psutil

        me = os.getpid()
        best: tuple[float, str, float] | None = None
        for info in psutil.process_iter(["name", "cpu_percent", "memory_info"]):
            if info.pid == me:
                continue
            try:
                cpu = float(info.info.get("cpu_percent") or 0)
                mem = float((info.info.get("memory_info").rss if info.info.get("memory_info") else 0) or 0)
                name = str(info.info.get("name") or "desconocido")
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
            if best is None or cpu > best[0]:
                best = (cpu, name, mem / (1024 * 1024))
        if best:
            sample = {"process": best[1], "cpu_percent": round(best[0], 1), "mem_mb": round(best[2], 1)}
    except Exception:
        pass
    return sample


def _system_sample() -> dict[str, float]:
    """Consumo total del sistema (psutil); ceros si no está disponible."""
    try:
        import psutil

        return {"system_cpu_percent": round(float(psutil.cpu_percent(interval=0.1)), 1),
                "system_mem_percent": round(float(psutil.virtual_memory().percent), 1)}
    except Exception:
        return {"system_cpu_percent": 0.0, "system_mem_percent": 0.0}


def default_sampler() -> dict[str, Any]:
    """Muestra actual: proceso en primer plano (Windows) o el más activo."""
    if os.name == "nt":
        name = _foreground_process_windows()
        if name:
            return {"process": _clean_process(name), "cpu_percent": 0.0, "mem_mb": 0.0}
    return _sample_process_fallback()


class BackgroundObserver:
    """Servicio opt-in: anota el proceso activo cada N segundos en local.

    Espejo del contrato de ``BackgroundVoiceListener``: requiere
    habilitación en config Y arranque explícito; nunca empieza solo.
    """

    def __init__(self, config: dict[str, Any] | None = None,
                 db_path: str | Path | None = None,
                 sampler: Callable[[], dict[str, Any]] | None = None) -> None:
        cfg = (config or {}).get("background_observer", {})
        if not isinstance(cfg, dict):
            cfg = {}
        self.enabled = cfg.get("enabled", False) is True
        self.interval_seconds = max(10, min(int(cfg.get("interval_seconds", 30) or 30), 600))
        self.retention_days = max(0, min(int(cfg.get("retention_days", 30) or 0), 365))
        self.max_rows = max(100, min(int(cfg.get("max_rows", 5000) or 5000), 100_000))
        self._system_metrics = cfg.get("system_metrics") is True  # v41, opcional
        self.store = ObserverStore(db_path)
        self._sampler = sampler or default_sampler
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._state = "stopped"
        self._last_error: str | None = None
        self._last_sample: dict[str, Any] | None = None
        self._started_at: float | None = None

    # -- estado -----------------------------------------------------------
    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "enabled_by_config": self.enabled,
                "state": self._state,
                "running": self._state == "running",
                "requires_explicit_start": True,
                "interval_seconds": self.interval_seconds,
                "retention_days": self.retention_days,
                "max_rows": self.max_rows,
                "system_metrics_enabled": self._system_metrics,
                "observations": self.store.count(),
                "started_at": self._started_at,
                "last_sample": self._last_sample,
                "last_error": self._last_error,
                # Invariantes de privacidad (fijados por tests):
                "captures": "solo nombre de proceso activo y su consumo",
                "screen_capture": False,
                "keystrokes": False,
                "window_titles": False,
                "audio": False,
                "network_upload": False,
                "auto_starts": False,
                "self_edits_code": False,
            }

    # -- ciclo de vida ------------------------------------------------------
    def start(self) -> dict[str, Any]:
        if not self.enabled:
            raise RuntimeError(
                "El observador está desactivado. Configura "
                "background_observer.enabled: true en config/config.yaml "
                "y reinicia el servicio.")
        if self._thread and self._thread.is_alive():
            return self.status()
        self._stop.clear()
        self._last_error = None
        with self._lock:
            self._state = "running"
            self._started_at = time.time()
        self._thread = threading.Thread(target=self._run, name="jarvis-background-observer", daemon=True)
        self._thread.start()
        return self.status()

    def stop(self) -> dict[str, Any]:
        self._stop.set()
        thread = self._thread
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=3)
        with self._lock:
            self._state = "stopped"
            self._started_at = None
        self._thread = None
        return self.status()

    def update_options(self, *, interval_seconds: Any = None, retention_days: Any = None,
                       max_rows: Any = None, system_metrics: Any = None) -> dict[str, Any]:
        """Ajusta opciones en caliente (valen ya; al reiniciar manda config/config.yaml)."""
        with self._lock:
            if interval_seconds is not None:
                self.interval_seconds = max(10, min(int(interval_seconds), 600))
            if retention_days is not None:
                self.retention_days = max(0, min(int(retention_days), 365))
            if max_rows is not None:
                self.max_rows = max(100, min(int(max_rows), 100_000))
            if system_metrics is not None:
                self._system_metrics = bool(system_metrics)
        self.store.prune(retention_days=self.retention_days, max_rows=self.max_rows)
        return self.status()

    # -- muestreo -------------------------------------------------------------
    def collect_once(self, ts: float | None = None) -> dict[str, Any]:
        """Una muestra inmediata (la usa el hilo y los tests)."""
        sample = self._sampler() or {}
        system_cpu = sample.get("system_cpu_percent")
        system_mem = sample.get("system_mem_percent")
        if self._system_metrics and system_cpu is None:
            measured = _system_sample()
            system_cpu, system_mem = measured["system_cpu_percent"], measured["system_mem_percent"]
        when = float(ts if ts is not None else time.time())
        total = self.store.record(
            when, _clean_process(sample.get("process")),
            float(sample.get("cpu_percent") or 0), float(sample.get("mem_mb") or 0),
            retention_days=self.retention_days, max_rows=self.max_rows,
            system_cpu_percent=float(system_cpu or 0),
            system_mem_percent=float(system_mem or 0),
        )
        record = {
            "ts": when, "process": _clean_process(sample.get("process")),
            "cpu_percent": float(sample.get("cpu_percent") or 0),
            "mem_mb": float(sample.get("mem_mb") or 0),
            "system_cpu_percent": float(system_cpu or 0),
            "system_mem_percent": float(system_mem or 0),
            "observations": total,
        }
        with self._lock:
            self._last_sample = record
            self._last_error = None
        return record

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.collect_once()
            except Exception as exc:  # el hilo nunca muere en silencio
                with self._lock:
                    self._last_error = str(exc)[:220]
            if self._stop.wait(self.interval_seconds):
                break

    # -- datos ---------------------------------------------------------------
    def insights(self) -> dict[str, Any]:
        return self.store.insights()

    def purge(self) -> dict[str, Any]:
        deleted = self.store.purge()
        with self._lock:
            self._last_sample = None
        return {"purged": deleted, "observations": 0, "state": self._state}
