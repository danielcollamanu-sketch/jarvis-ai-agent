from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def main() -> int:
    if not shutil.which("pip-compile"):
        print("Falta pip-tools. Instálalo con: python -m pip install pip-tools", file=sys.stderr)
        return 2
    command = [
        "pip-compile", "--generate-hashes", "--resolver=backtracking",
        "--strip-extras", "--output-file", str(ROOT / "requirements-6.lock"),
        str(ROOT / "requirements-6.lock.in"),
    ]
    result = subprocess.run(command, cwd=ROOT, check=False)
    if result.returncode:
        return result.returncode
    lock = ROOT / "requirements-6.lock"
    content = lock.read_text(encoding="utf-8")
    if "--hash=sha256:" not in content:
        print("El lock generado no contiene hashes SHA-256; se rechaza.", file=sys.stderr)
        lock.unlink(missing_ok=True)
        return 3
    print(f"Lock verificado: {lock.name}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
