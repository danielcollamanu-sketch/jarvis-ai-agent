from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable


class WorkflowError(ValueError):
    pass


_VAR_RE = re.compile(r"\{\{\s*([a-zA-Z0-9_.]+)\s*\}\}")


class WorkflowEngine:
    """Compositor de flujos locales limitados a habilidades puras de bajo riesgo."""

    def __init__(self, db_path: str | Path,
                 skill_runner: Callable[[str, dict[str, Any]], dict[str, Any]],
                 allowed_skills: set[str] | frozenset[str]) -> None:
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.skill_runner = skill_runner
        self.allowed_skills = frozenset(allowed_skills)
        self._lock = threading.RLock()
        self._closed = False
        self._db = sqlite3.connect(str(self.path), check_same_thread=False, isolation_level=None, timeout=10)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute("PRAGMA busy_timeout=10000")
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS workflows (
                workflow_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT NOT NULL,
                steps_json TEXT NOT NULL,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS workflow_runs (
                run_id TEXT PRIMARY KEY,
                workflow_id TEXT NOT NULL,
                workflow_name TEXT NOT NULL,
                status TEXT NOT NULL,
                steps_json TEXT NOT NULL,
                results_json TEXT,
                error TEXT,
                started_at REAL NOT NULL,
                finished_at REAL
            );
            CREATE INDEX IF NOT EXISTS idx_workflow_runs_started ON workflow_runs(started_at DESC);
        """)
        # Migration: early preview builds may have enforced NOT NULL workflow IDs.
        self._db.execute("PRAGMA foreign_keys=ON")

    def _ensure_open(self) -> None:
        if self._closed:
            raise WorkflowError("El motor de flujos está cerrado.")

    def _validate_steps(self, steps: Any) -> list[dict[str, Any]]:
        if not isinstance(steps, list) or not 1 <= len(steps) <= 8:
            raise WorkflowError("El flujo debe contener entre 1 y 8 pasos.")
        clean: list[dict[str, Any]] = []
        total = 0
        for index, step in enumerate(steps, 1):
            if not isinstance(step, dict):
                raise WorkflowError(f"El paso {index} debe ser un objeto.")
            skill_id = step.get("skill_id")
            arguments = step.get("arguments", {})
            label = str(step.get("label", f"Paso {index}")).strip()
            if not isinstance(skill_id, str) or skill_id not in self.allowed_skills:
                raise WorkflowError(f"La habilidad del paso {index} no está autorizada para flujos.")
            if not isinstance(arguments, dict) or len(arguments) > 20:
                raise WorkflowError(f"Los argumentos del paso {index} deben ser un objeto de hasta 20 campos.")
            if not label or len(label) > 80:
                raise WorkflowError(f"La etiqueta del paso {index} no es válida.")
            try:
                payload = json.dumps(arguments, ensure_ascii=False, allow_nan=False)
            except (TypeError, ValueError, RecursionError) as exc:
                raise WorkflowError(f"Los argumentos del paso {index} no son JSON válido.") from exc
            total += len(payload.encode("utf-8"))
            for expression in _VAR_RE.findall(payload):
                self._validate_expression(expression, index - 1)
            # Remove each complete token and reject any unmatched template delimiters.
            remainder = _VAR_RE.sub("", payload)
            if "{{" in remainder or "}}" in remainder:
                raise WorkflowError(f"El paso {index} contiene una variable mal formada.")
            clean.append({"label": label, "skill_id": skill_id, "arguments": arguments})
        if total > 100_000:
            raise WorkflowError("Los argumentos del flujo superan 100 KB.")
        return clean

    @staticmethod
    def _validate_expression(expression: str, current_step: int) -> None:
        if not expression or any(part.startswith("_") or "__" in part for part in expression.split(".")):
            raise WorkflowError(f"Variable no permitida: {expression}")
        parts = expression.split(".")
        if parts[0] == "input":
            if len(parts) > 6:
                raise WorkflowError("La ruta de input es demasiado profunda.")
            return
        if len(parts) < 3 or parts[0] != "steps" or not parts[1].isdigit() or parts[2] != "result":
            raise WorkflowError(f"Variable no permitida: {expression}")
        if int(parts[1]) >= current_step:
            raise WorkflowError(f"Un paso solo puede usar resultados de pasos anteriores: {expression}")
        if len(parts) > 8:
            raise WorkflowError("La ruta de resultado es demasiado profunda.")
        if any(not (part.isdigit() or re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", part)) for part in parts[2:]):
            raise WorkflowError(f"Ruta de variable no válida: {expression}")

    @staticmethod
    def _resolve_expression(expression: str, context: dict[str, Any]) -> Any:
        node: Any = context
        for part in expression.split("."):
            if part.startswith("_") or "__" in part:
                raise WorkflowError("Acceso a variable interna bloqueado.")
            try:
                if isinstance(node, dict):
                    if part not in node:
                        raise WorkflowError(f"No existe el campo '{part}' en {expression}.")
                    node = node[part]
                elif isinstance(node, list) and part.isdigit():
                    node = node[int(part)]
                else:
                    raise WorkflowError(f"No se puede resolver la variable {expression}.")
            except IndexError as exc:
                raise WorkflowError(f"Índice fuera de rango en {expression}.") from exc
        return node

    @classmethod
    def _interpolate(cls, value: Any, context: dict[str, Any], depth: int = 0) -> Any:
        if depth > 12:
            raise WorkflowError("La estructura de argumentos es demasiado profunda.")
        if isinstance(value, str):
            matches = list(_VAR_RE.finditer(value))
            if not matches:
                if "{{" in value or "}}" in value:
                    raise WorkflowError("Variable de flujo mal formada.")
                return value
            if len(matches) == 1 and matches[0].span() == (0, len(value)):
                return cls._resolve_expression(matches[0].group(1), context)
            out, cursor = [], 0
            for match in matches:
                out.append(value[cursor:match.start()])
                resolved = cls._resolve_expression(match.group(1), context)
                out.append(resolved if isinstance(resolved, str) else json.dumps(resolved, ensure_ascii=False, allow_nan=False))
                cursor = match.end()
            out.append(value[cursor:])
            return "".join(out)
        if isinstance(value, dict):
            return {key: cls._interpolate(item, context, depth + 1) for key, item in value.items()}
        if isinstance(value, list):
            return [cls._interpolate(item, context, depth + 1) for item in value]
        return value

    @staticmethod
    def _decode(row: sqlite3.Row) -> dict[str, Any]:
        return {"id": row["workflow_id"], "name": row["name"], "description": row["description"],
                "steps": json.loads(row["steps_json"]), "created_at": row["created_at"],
                "updated_at": row["updated_at"]}

    def create(self, name: str, description: str, steps: Any) -> dict[str, Any]:
        name, description = str(name).strip(), str(description).strip()
        if not name or len(name) > 100 or len(description) > 1000:
            raise WorkflowError("Nombre o descripción fuera de los límites permitidos.")
        clean = self._validate_steps(steps)
        now, workflow_id = time.time(), str(uuid.uuid4())
        with self._lock:
            self._ensure_open()
            self._db.execute("""INSERT INTO workflows
                (workflow_id,name,description,steps_json,created_at,updated_at) VALUES(?,?,?,?,?,?)""",
                (workflow_id, name, description, json.dumps(clean, ensure_ascii=False, allow_nan=False), now, now))
            row = self._db.execute("SELECT * FROM workflows WHERE workflow_id=?", (workflow_id,)).fetchone()
        return self._decode(row)

    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            self._ensure_open()
            rows = self._db.execute("SELECT * FROM workflows ORDER BY updated_at DESC").fetchall()
        return [self._decode(row) for row in rows]

    def get(self, workflow_id: str) -> dict[str, Any]:
        with self._lock:
            self._ensure_open()
            row = self._db.execute("SELECT * FROM workflows WHERE workflow_id=?", (workflow_id,)).fetchone()
        if row is None:
            raise WorkflowError("Flujo no encontrado.")
        return self._decode(row)

    def delete(self, workflow_id: str) -> bool:
        with self._lock:
            self._ensure_open()
            return self._db.execute("DELETE FROM workflows WHERE workflow_id=?", (workflow_id,)).rowcount == 1

    def run(self, workflow_id: str, input_payload: dict[str, Any] | None = None) -> dict[str, Any]:
        workflow = self.get(workflow_id)
        if input_payload is None:
            input_payload = {}
        if not isinstance(input_payload, dict) or len(input_payload) > 20:
            raise WorkflowError("La entrada del flujo debe ser un objeto de hasta 20 campos.")
        try:
            input_json = json.dumps(input_payload, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError, RecursionError) as exc:
            raise WorkflowError("La entrada del flujo debe ser JSON válido.") from exc
        if len(input_json.encode("utf-8")) > 32_000:
            raise WorkflowError("La entrada del flujo supera 32 KB.")
        run_id, started = str(uuid.uuid4()), time.time()
        step_results: list[dict[str, Any]] = []
        status, error = "running", None
        with self._lock:
            self._ensure_open()
            self._db.execute("""INSERT INTO workflow_runs
                (run_id,workflow_id,workflow_name,status,steps_json,started_at)
                VALUES(?,?,?,'running',?,?)""",
                (run_id, workflow_id, workflow["name"], json.dumps(workflow["steps"], ensure_ascii=False), started))
        context: dict[str, Any] = {"steps": [], "input": input_payload}
        try:
            # No hay ejecución de shell, archivos ni acciones del escritorio en esta ruta.
            for index, step in enumerate(workflow["steps"]):
                args = self._interpolate(step["arguments"], context)
                result = self.skill_runner(step["skill_id"], args)
                if not isinstance(result, dict) or "error" in result:
                    raise WorkflowError(f"El paso {index + 1} ({step['label']}) no se completó correctamente.")
                actual = result.get("result", result)
                step_record = {"index": index, "label": step["label"],
                               "skill_id": step["skill_id"], "result": actual}
                step_results.append(step_record)
                context["steps"].append({"result": actual})
                # Bound context growth; workflow output is data and cannot change permissions.
                if len(json.dumps(context, ensure_ascii=False, default=str)) > 100_000:
                    raise WorkflowError("Los resultados del flujo superan 100 KB.")
            status = "succeeded"
        except Exception as exc:
            status, error = "failed", f"{type(exc).__name__}: {str(exc)[:240]}"
        finished = time.time()
        with self._lock:
            self._db.execute("""UPDATE workflow_runs SET status=?,results_json=?,error=?,finished_at=?
                WHERE run_id=?""",
                (status, json.dumps(step_results, ensure_ascii=False, allow_nan=False, default=str), error, finished, run_id))
        return {"run_id": run_id, "workflow_id": workflow_id, "workflow_name": workflow["name"],
                "status": status, "success": status == "succeeded", "steps": step_results, "error": error,
                "started_at": started, "finished_at": finished}

    def recent_runs(self, limit: int = 30) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 100))
        with self._lock:
            self._ensure_open()
            rows = self._db.execute("SELECT * FROM workflow_runs ORDER BY started_at DESC LIMIT ?", (limit,)).fetchall()
        return [{"run_id": row["run_id"], "workflow_id": row["workflow_id"],
                 "workflow_name": row["workflow_name"], "status": row["status"],
                 "steps": json.loads(row["steps_json"]),
                 "results": json.loads(row["results_json"]) if row["results_json"] else [],
                 "error": row["error"], "started_at": row["started_at"], "finished_at": row["finished_at"]}
                for row in rows]

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._db.close()
                self._closed = True
