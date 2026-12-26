from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.runtime.backup import BackupService, BackupError
from core.runtime.process_lock import RuntimeProcessLock, ProcessLockError
from core.settings import get_config


def main() -> int:
    parser = argparse.ArgumentParser(description="Restauración offline autenticada de JARVIS-H.")
    parser.add_argument("backup", help="Nombre del ZIP dentro de data/backups/ (no una ruta arbitraria).")
    args = parser.parse_args()
    config = get_config("config/config.yaml")
    data_dir = ROOT / "data"
    backup_dir = ROOT / config.get("backup", {}).get("dir", "data/backups")
    lock = RuntimeProcessLock(data_dir / ".jarvis-runtime.lock")
    try:
        lock.acquire()
    except ProcessLockError as exc:
        print(f"ERROR: {exc} Detén el backend y vuelve a intentarlo.", file=sys.stderr)
        return 2
    try:
        service = BackupService(data_dir, backup_dir, keep_last=int(config.get("backup", {}).get("keep_last", 10)))
        result = service.restore(args.backup)
        print("Restauración completada.")
        print("Bases restauradas:", ", ".join(result["restored_files"]))
        print("Backup previo:", result["pre_restore_backup"])
        print("Reinicia JARVIS-H antes de volver a utilizarlo.")
        return 0
    except (BackupError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    finally:
        lock.release()


if __name__ == "__main__":
    raise SystemExit(main())
