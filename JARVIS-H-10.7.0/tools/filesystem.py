from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any

from core.settings import PROJECT_ROOT


class FileSystemTools:
    """Herramientas de archivos confinadas a raíces permitidas y protegidas contra traversal."""

    def __init__(self, config: dict[str, Any]) -> None:
        actions = config.get("actions", {})
        roots = actions.get("allowed_roots", ["./workspace"])
        self.allowed_roots = []
        for root in roots:
            candidate = Path(root).expanduser()
            if not candidate.is_absolute():
                candidate = PROJECT_ROOT / candidate
            resolved = candidate.resolve()
            # Solo se crea automáticamente el workspace del proyecto; otras raíces externas
            # permanecen intactas hasta que el usuario ordene una operación concreta.
            if resolved == (PROJECT_ROOT / "workspace").resolve():
                resolved.mkdir(parents=True, exist_ok=True)
            self.allowed_roots.append(resolved)
        if not self.allowed_roots:
            raise ValueError("Debe existir al menos una raíz de archivos autorizada.")
        self.default_root = next((r for r in self.allowed_roots if r == (PROJECT_ROOT / "workspace").resolve()),
                                 self.allowed_roots[0])
        self.max_size = int(actions.get("max_file_size_mb", 5)) * 1024 * 1024
        self.max_entries = max(10, min(int(actions.get("max_directory_entries", 200)), 1000))

    def _candidate_paths(self, value: str) -> list[Path]:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("La ruta está vacía.")
        normalized = value.strip()
        if "\x00" in normalized:
            raise ValueError("La ruta contiene caracteres no permitidos.")
        # No aceptar traversal ni siquiera si su normalización termina dentro de
        # una raíz autorizada. Se consideran ambos separadores por compatibilidad.
        if ".." in normalized.replace("\\", "/").split("/"):
            raise PermissionError("No se permiten segmentos '..' en las rutas.")
        raw = Path(normalized).expanduser()
        return [raw] if raw.is_absolute() else [root / raw for root in self.allowed_roots]

    @staticmethod
    def _contains_symlink(candidate: Path, boundary: Path) -> bool:
        """Comprueba los componentes léxicos; resolve() por sí solo oculta symlinks."""
        lexical = Path(os.path.abspath(str(candidate)))
        try:
            relative = lexical.relative_to(boundary)
        except ValueError:
            return True
        current = boundary
        for part in relative.parts:
            current = current / part
            if current.is_symlink():
                return True
        return False

    def resolve_allowed(self, value: str, *, for_write: bool = False, reject_symlinks: bool = False) -> Path:
        candidates = self._candidate_paths(value)
        last_error = "Ruta fuera de las carpetas autorizadas."
        for candidate in candidates:
            try:
                resolved = candidate.resolve(strict=False)
                matching_root = next((root for root in self.allowed_roots
                                      if resolved == root or root in resolved.parents), None)
                if matching_root is None:
                    continue
                if reject_symlinks and self._contains_symlink(candidate, matching_root):
                    raise PermissionError("No se permiten enlaces simbólicos en esta operación.")
                if for_write:
                    parent = resolved.parent.resolve(strict=False)
                    if not (parent == matching_root or matching_root in parent.parents):
                        continue
                return resolved
            except PermissionError:
                raise
            except (OSError, RuntimeError) as exc:
                last_error = f"No se pudo resolver la ruta: {type(exc).__name__}."
        raise PermissionError(last_error)

    def list_files(self, directory: str = "") -> dict:
        try:
            path = self.resolve_allowed(directory or str(self.default_root))
            if not path.exists() or not path.is_dir():
                return {"error": "Directorio no encontrado."}
            entries = []
            all_items = sorted(path.iterdir(), key=lambda p: p.name.lower())
            for item in all_items[: self.max_entries]:
                try:
                    # No seguir enlaces simbólicos que apunten fuera de la raíz.
                    safe_item = self.resolve_allowed(str(item))
                    stat = item.lstat()
                    entries.append({
                        "name": item.name,
                        "is_dir": item.is_dir(),
                        "is_symlink": item.is_symlink(),
                        "size": stat.st_size if item.is_file() and not item.is_symlink() else None,
                        "accessible": safe_item.exists(),
                    })
                except (OSError, PermissionError):
                    entries.append({"name": item.name, "is_dir": False, "is_symlink": item.is_symlink(),
                                    "size": None, "accessible": False})
            return {"directory": str(path), "entries": entries, "truncated": len(all_items) > self.max_entries}
        except (PermissionError, ValueError) as exc:
            return {"error": str(exc)}
        except OSError as exc:
            return {"error": f"No se pudo listar el directorio: {type(exc).__name__}."}

    def read_file(self, file_path: str) -> dict:
        try:
            path = self.resolve_allowed(file_path, reject_symlinks=True)
            if not path.exists() or not path.is_file():
                return {"error": "Archivo no encontrado."}
            if path.is_symlink():
                return {"error": "No se permite leer enlaces simbólicos."}
            if path.stat().st_size > self.max_size:
                return {"error": "Archivo excede el tamaño máximo configurado."}
            try:
                content = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                return {"error": "El archivo no es texto UTF-8 legible."}
            return {"path": str(path), "content": content, "bytes": path.stat().st_size}
        except (PermissionError, ValueError) as exc:
            return {"error": str(exc)}
        except OSError as exc:
            return {"error": f"No se pudo leer el archivo: {type(exc).__name__}."}

    def write_file(self, file_path: str, content: str) -> dict:
        if not isinstance(content, str):
            return {"error": "El contenido debe ser texto."}
        encoded = content.encode("utf-8")
        if len(encoded) > self.max_size:
            return {"error": "El contenido supera el tamaño máximo configurado."}
        try:
            path = self.resolve_allowed(file_path, for_write=True, reject_symlinks=True)
            path.parent.mkdir(parents=True, exist_ok=True)
            # Escritura atómica: evita dejar el archivo truncado si falla la operación.
            fd, temp_name = tempfile.mkstemp(prefix=".jarvis-", dir=str(path.parent))
            try:
                with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
                    handle.write(content)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(temp_name, path)
            finally:
                if os.path.exists(temp_name):
                    os.unlink(temp_name)
            return {"status": "ok", "path": str(path), "bytes": len(encoded)}
        except (PermissionError, ValueError) as exc:
            return {"error": str(exc)}
        except OSError as exc:
            return {"error": f"No se pudo escribir el archivo: {type(exc).__name__}."}

    def create_folder(self, folder_path: str) -> dict:
        try:
            path = self.resolve_allowed(folder_path, for_write=True, reject_symlinks=True)
            path.mkdir(parents=True, exist_ok=True)
            return {"status": "ok", "path": str(path)}
        except (PermissionError, ValueError) as exc:
            return {"error": str(exc)}
        except OSError as exc:
            return {"error": f"No se pudo crear la carpeta: {type(exc).__name__}."}

    def delete_file(self, file_path: str) -> dict:
        try:
            path = self.resolve_allowed(file_path, reject_symlinks=True)
            if path.is_symlink() or not path.is_file():
                return {"error": "Solo se permite eliminar archivos normales, no carpetas ni enlaces."}
            path.unlink()
            return {"status": "ok", "deleted": str(path)}
        except (PermissionError, ValueError) as exc:
            return {"error": str(exc)}
        except OSError as exc:
            return {"error": f"No se pudo eliminar el archivo: {type(exc).__name__}."}
