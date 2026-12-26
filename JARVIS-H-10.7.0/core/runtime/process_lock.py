from __future__ import annotations

import os
from pathlib import Path


class ProcessLockError(RuntimeError):
    """Raised when another JARVIS-H runtime owns the data directory."""


class RuntimeProcessLock:
    """Small standard-library, cross-platform advisory lock for one runtime per data dir."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._handle = None
        self._locked = False

    def acquire(self) -> None:
        if self._locked:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._handle = self.path.open("a+b")
        try:
            self._handle.seek(0, os.SEEK_END)
            if self._handle.tell() == 0:
                self._handle.write(b"\0")
                self._handle.flush()
            self._handle.seek(0)
            if os.name == "nt":
                import msvcrt
                try:
                    msvcrt.locking(self._handle.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError as exc:
                    raise ProcessLockError("JARVIS-H ya está usando este directorio de datos.") from exc
            else:
                import fcntl
                try:
                    fcntl.flock(self._handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError as exc:
                    raise ProcessLockError("JARVIS-H ya está usando este directorio de datos.") from exc
            self._locked = True
        except Exception:
            self._handle.close()
            self._handle = None
            raise

    def release(self) -> None:
        if not self._handle:
            return
        try:
            if self._locked:
                self._handle.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(self._handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(self._handle.fileno(), fcntl.LOCK_UN)
        finally:
            self._locked = False
            self._handle.close()
            self._handle = None

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
