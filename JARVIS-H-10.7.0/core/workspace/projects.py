from __future__ import annotations

import json
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.settings import PROJECT_ROOT


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_text(value: Any, limit: int, field: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} debe ser texto.")
    value = value.strip()
    if not value or len(value) > limit:
        raise ValueError(f"{field} debe contener entre 1 y {limit} caracteres.")
    return value


class ProjectStore:
    """SQLite-backed project board with UUID-only folders and bounded metadata."""

    STATUSES = {"active", "paused", "completed", "archived"}
    TASK_STATUSES = {"todo", "doing", "blocked", "done"}
    PRIORITIES = {"low", "normal", "high", "urgent"}

    def __init__(self, db_path: str | Path = "data/projects.db", root: str | Path | None = None) -> None:
        db = Path(db_path)
        self.db_path = db if db.is_absolute() else PROJECT_ROOT / db
        self.root = Path(root) if root else PROJECT_ROOT / "workspace" / "projects"
        self.root.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @contextmanager
    def _connect(self):
        """Yield a short-lived SQLite connection and always close it.

        sqlite3.Connection's built-in context manager commits/rolls back but does
        not close the handle. This wrapper makes the lifecycle explicit.
        """
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA busy_timeout=10000")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS projects(
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, goal TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'active', tags_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS project_tasks(
                    id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                    title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', priority TEXT NOT NULL DEFAULT 'normal',
                    status TEXT NOT NULL DEFAULT 'todo', due_at TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_project_tasks_project ON project_tasks(project_id, status, priority);
                CREATE TABLE IF NOT EXISTS project_artifacts(
                    id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                    filename TEXT NOT NULL, artifact_type TEXT NOT NULL, size_bytes INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                );
            """)

    def project_dir(self, project_id: str) -> Path:
        if not isinstance(project_id, str) or not re.fullmatch(r"[a-f0-9]{32}", project_id):
            raise ValueError("Identificador de proyecto inválido.")
        root = self.root.resolve()
        candidate = (root / project_id).resolve()
        if candidate.parent != root or candidate.is_symlink():
            raise PermissionError("La ruta del proyecto no es segura.")
        return candidate

    @staticmethod
    def _decode(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["tags"] = json.loads(item.pop("tags_json", "[]"))
        return item

    def create(self, name: str, goal: str = "", tags: list[str] | None = None) -> dict[str, Any]:
        name = _safe_text(name, 100, "name")
        if not isinstance(goal, str) or len(goal) > 4000:
            raise ValueError("goal supera 4000 caracteres.")
        tags = tags or []
        if not isinstance(tags, list) or len(tags) > 20 or any(not isinstance(x, str) or len(x) > 40 for x in tags):
            raise ValueError("tags debe ser una lista de hasta 20 etiquetas de 40 caracteres.")
        project_id = uuid.uuid4().hex
        now = _now()
        directory = self.project_dir(project_id)
        directory.mkdir(parents=True, exist_ok=False)
        (directory / "artifacts").mkdir()
        (directory / "README.md").write_text(f"# {name}\n\n{goal}\n", encoding="utf-8")
        try:
            with self._connect() as db:
                db.execute("INSERT INTO projects(id,name,goal,status,tags_json,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                           (project_id, name, goal, "active", json.dumps(tags, ensure_ascii=False), now, now))
        except Exception:
            import shutil
            shutil.rmtree(directory, ignore_errors=True)
            raise
        return self.get(project_id)

    def list(self, status: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 200))
        if status is not None and status not in self.STATUSES:
            raise ValueError("Estado de proyecto inválido.")
        with self._connect() as db:
            if status:
                rows = db.execute("SELECT * FROM projects WHERE status=? ORDER BY updated_at DESC LIMIT ?", (status, limit)).fetchall()
            else:
                rows = db.execute("SELECT * FROM projects ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
        return [self._decode(row) for row in rows]

    def get(self, project_id: str) -> dict[str, Any]:
        with self._connect() as db:
            row = db.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        if not row:
            raise KeyError("Proyecto no encontrado.")
        item = self._decode(row)
        item["directory"] = f"workspace/projects/{project_id}"
        item["tasks"] = self.list_tasks(project_id)
        item["artifacts"] = self.list_artifacts(project_id)
        return item

    def update(self, project_id: str, *, name: str | None = None, goal: str | None = None,
               status: str | None = None, tags: list[str] | None = None) -> dict[str, Any]:
        self.project_dir(project_id)
        fields, values = [], []
        if name is not None:
            fields.append("name=?"); values.append(_safe_text(name, 100, "name"))
        if goal is not None:
            if not isinstance(goal, str) or len(goal) > 4000: raise ValueError("goal supera 4000 caracteres.")
            fields.append("goal=?"); values.append(goal)
        if status is not None:
            if status not in self.STATUSES: raise ValueError("Estado de proyecto inválido.")
            fields.append("status=?"); values.append(status)
        if tags is not None:
            if not isinstance(tags, list) or len(tags) > 20 or any(not isinstance(x, str) or len(x) > 40 for x in tags):
                raise ValueError("tags inválidas.")
            fields.append("tags_json=?"); values.append(json.dumps(tags, ensure_ascii=False))
        if not fields: return self.get(project_id)
        fields.append("updated_at=?"); values.append(_now()); values.append(project_id)
        with self._connect() as db:
            cursor = db.execute(f"UPDATE projects SET {', '.join(fields)} WHERE id=?", values)
            if cursor.rowcount == 0: raise KeyError("Proyecto no encontrado.")
        return self.get(project_id)

    def add_task(self, project_id: str, title: str, description: str = "", priority: str = "normal",
                 due_at: str | None = None) -> dict[str, Any]:
        self.get(project_id)
        title = _safe_text(title, 180, "title")
        if not isinstance(description, str) or len(description) > 2000: raise ValueError("description inválida.")
        if priority not in self.PRIORITIES: raise ValueError("priority inválida.")
        if due_at is not None and (not isinstance(due_at, str) or len(due_at) > 40): raise ValueError("due_at inválida.")
        task_id, now = uuid.uuid4().hex, _now()
        with self._connect() as db:
            db.execute("INSERT INTO project_tasks(id,project_id,title,description,priority,status,due_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
                       (task_id, project_id, title, description, priority, "todo", due_at, now, now))
        return next(item for item in self.list_tasks(project_id) if item["id"] == task_id)

    def list_tasks(self, project_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM project_tasks WHERE project_id=? ORDER BY CASE priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'normal' THEN 2 ELSE 3 END, created_at", (project_id,)).fetchall()
        return [dict(row) for row in rows]

    def update_task(self, project_id: str, task_id: str, *, status: str | None = None,
                    priority: str | None = None) -> dict[str, Any]:
        if status is not None and status not in self.TASK_STATUSES: raise ValueError("Estado de tarea inválido.")
        if priority is not None and priority not in self.PRIORITIES: raise ValueError("Prioridad inválida.")
        fields, values = [], []
        if status is not None: fields.append("status=?"); values.append(status)
        if priority is not None: fields.append("priority=?"); values.append(priority)
        if not fields: raise ValueError("No hay cambios solicitados.")
        fields.append("updated_at=?"); values.append(_now()); values.extend([task_id, project_id])
        with self._connect() as db:
            cur = db.execute(f"UPDATE project_tasks SET {', '.join(fields)} WHERE id=? AND project_id=?", values)
            if cur.rowcount == 0: raise KeyError("Tarea no encontrada.")
            row = db.execute("SELECT * FROM project_tasks WHERE id=?", (task_id,)).fetchone()
        return dict(row)

    def register_artifact(self, project_id: str, filename: str, artifact_type: str, size_bytes: int) -> dict[str, Any]:
        self.get(project_id)
        if Path(filename).name != filename or len(filename) > 180: raise ValueError("Nombre de artefacto inválido.")
        if artifact_type not in {"txt", "md", "json", "csv", "docx", "xlsx", "pptx", "pdf", "zip"}:
            raise ValueError("Tipo de artefacto no permitido.")
        artifact_id, created = uuid.uuid4().hex, _now()
        with self._connect() as db:
            db.execute("INSERT INTO project_artifacts(id,project_id,filename,artifact_type,size_bytes,created_at) VALUES(?,?,?,?,?,?)",
                       (artifact_id, project_id, filename, artifact_type, max(0, int(size_bytes)), created))
        return {"id": artifact_id, "project_id": project_id, "filename": filename,
                "artifact_type": artifact_type, "size_bytes": int(size_bytes), "created_at": created}

    def list_artifacts(self, project_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM project_artifacts WHERE project_id=? ORDER BY created_at DESC", (project_id,)).fetchall()
        return [dict(row) for row in rows]

    def import_zip_bytes(self, name: str, goal: str, raw: bytes) -> dict[str, Any]:
        """Import inert project files from a bounded ZIP; never executes imported content."""
        import io
        import shutil
        import stat
        import zipfile
        from pathlib import PurePosixPath
        name = _safe_text(name, 100, "name")
        if not isinstance(goal, str) or len(goal) > 4000: raise ValueError("goal supera 4000 caracteres.")
        if not isinstance(raw, bytes) or not raw or len(raw) > 15 * 1024 * 1024:
            raise ValueError("El ZIP está vacío o supera 15 MB.")
        project_id = uuid.uuid4().hex
        final_dir = self.project_dir(project_id)
        staging = self.root / f".import-{project_id}"
        staging.mkdir(mode=0o700, exist_ok=False)
        extracted_total = 0
        file_count = 0
        try:
            try: archive = zipfile.ZipFile(io.BytesIO(raw), "r")
            except zipfile.BadZipFile as exc: raise ValueError("El archivo no es un ZIP válido.") from exc
            with archive:
                infos = archive.infolist()
                if len(infos) > 400: raise ValueError("El ZIP contiene demasiadas entradas.")
                for info in infos:
                    raw_name = info.filename
                    if not raw_name or "\\" in raw_name or "\x00" in raw_name:
                        raise ValueError("El ZIP contiene una ruta no válida.")
                    member = PurePosixPath(raw_name)
                    if member.is_absolute() or any(part in {"", ".", ".."} for part in member.parts) or ":" in raw_name:
                        raise ValueError("El ZIP contiene una ruta fuera del proyecto.")
                    mode = (info.external_attr >> 16) & 0xFFFF
                    if stat.S_ISLNK(mode): raise ValueError("No se permiten enlaces simbólicos en ZIP importados.")
                    if info.flag_bits & 0x1: raise ValueError("No se admiten ZIP cifrados.")
                    if info.is_dir(): continue
                    file_count += 1
                    extracted_total += int(info.file_size)
                    if file_count > 350 or info.file_size > 25 * 1024 * 1024 or extracted_total > 80 * 1024 * 1024:
                        raise ValueError("El ZIP supera los límites de archivos o tamaño descomprimido.")
                    if info.compress_size > 0 and info.file_size / info.compress_size > 150:
                        raise ValueError("El ZIP contiene una entrada con relación de compresión anómala.")
                    target = staging.joinpath(*member.parts)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    resolved = target.resolve()
                    if staging.resolve() not in resolved.parents: raise ValueError("Ruta extraída fuera del proyecto.")
                    with archive.open(info, "r") as source, target.open("xb") as output:
                        shutil.copyfileobj(source, output, length=1024 * 1024)
            if file_count == 0: raise ValueError("El ZIP no contiene archivos.")
            (staging / "artifacts").mkdir(exist_ok=True)
            if not (staging / "README.md").exists():
                (staging / "README.md").write_text(f"# {name}\n\n{goal}\n\nProyecto importado como datos; ningún archivo fue ejecutado.\n", encoding="utf-8")
            staging.replace(final_dir)
            now = _now()
            with self._connect() as db:
                db.execute("INSERT INTO projects(id,name,goal,status,tags_json,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                           (project_id, name, goal, "active", json.dumps(["importado"], ensure_ascii=False), now, now))
            return self.get(project_id)
        except Exception:
            shutil.rmtree(staging, ignore_errors=True)
            shutil.rmtree(final_dir, ignore_errors=True)
            raise

    def export_zip(self, project_id: str, output_root: str | Path | None = None) -> Path:
        import zipfile
        directory = self.project_dir(project_id)
        if not directory.is_dir(): raise KeyError("Proyecto no encontrado.")
        output = Path(output_root) if output_root else PROJECT_ROOT / "workspace" / "exports"
        output.mkdir(parents=True, exist_ok=True)
        if output.is_symlink(): raise PermissionError("La carpeta de exportación no puede ser un enlace simbólico.")
        output = output.resolve(strict=True)
        target = output / f"project-{project_id}.zip"
        staging = target.with_suffix(".zip.tmp")
        if staging.is_symlink() or target.is_symlink():
            raise PermissionError("No se exporta sobre enlaces simbólicos.")
        with zipfile.ZipFile(staging, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(directory.rglob("*")):
                if path.is_symlink(): raise PermissionError("El proyecto contiene un enlace simbólico; exportación cancelada.")
                if path.is_file():
                    resolved = path.resolve()
                    if directory.resolve() not in resolved.parents: raise PermissionError("Ruta fuera del proyecto.")
                    archive.write(path, path.relative_to(directory).as_posix())
        staging.replace(target)
        return target
