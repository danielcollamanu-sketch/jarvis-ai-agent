from __future__ import annotations

import json
import difflib
import hashlib
import logging
import os
import py_compile
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.settings import PROJECT_ROOT

logger = logging.getLogger(__name__)


@dataclass
class PendingProposal:
    proposal_id: str
    token: str
    summary: str
    changes: dict[str, str]
    original_hashes: dict[str, str]
    created_at: float
    expires_at: float


class SelfImprovementEngine:
    """Self-editing controlled by proposals, allowlists, backups, tests and rollback.

    The model never writes files directly. It only drafts a proposal. The user must
    approve the exact proposal before it is applied.
    """

    ALLOWED_FILES = {
        "core/brain/planner.py",
        "core/brain/agent.py",
        "core/personality/jarvis_homelander.py",
        "voice/stubs.py",
        "voice/local_voice.py",
        "frontend/templates/index.html",
        "frontend/static/app.js",
        "frontend/static/style.css",
        "tools/system_monitor.py",
        "core/skills/registry.py",
        "core/brain/cognition.py",
        "core/brain/awareness.py",
    }
    PROTECTED_PREFIXES = (
        "engine/", "backend/", "core/evolution/", "tests/", "config/",
        "data/", "workspace/", ".git/",
    )
    MAX_FILES = 4
    MAX_FILE_CHARS = 45_000
    MAX_MODEL_RESPONSE_CHARS = 300_000
    PROPOSAL_TTL_SECONDS = 300

    def __init__(self, llm: Any) -> None:
        self.llm = llm
        self.pending: dict[str, PendingProposal] = {}
        self.backup_root = PROJECT_ROOT / "data" / "evolution" / "backups"
        probe = self.backup_root
        while probe != PROJECT_ROOT and PROJECT_ROOT in probe.parents:
            if probe.is_symlink():
                raise RuntimeError("La carpeta de copias de seguridad atraviesa un enlace simbólico.")
            probe = probe.parent
        self.backup_root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _atomic_write(path: Path, content: bytes, *, preserve_mode: bool = True) -> None:
        """Reemplaza un archivo usando un temporal exclusivo en el mismo directorio."""
        fd, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.jarvis-", dir=str(path.parent))
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            if preserve_mode and path.exists():
                try:
                    os.chmod(temporary_name, path.stat().st_mode & 0o777)
                except OSError:
                    logger.debug("No se pudo preservar el modo del archivo %s.", path, exc_info=True)
            os.replace(temporary_name, path)
        finally:
            try:
                os.unlink(temporary_name)
            except FileNotFoundError:
                pass

    def _purge(self) -> None:
        now = time.time()
        expired = [key for key, item in self.pending.items() if item.expires_at < now]
        for key in expired:
            self.pending.pop(key, None)

    @classmethod
    def _safe_relative_path(cls, raw: str) -> Path:
        if not isinstance(raw, str) or not raw.strip():
            raise ValueError("La propuesta contiene una ruta vacía.")
        normalized_raw = raw.replace("\\", "/")
        if "\x00" in normalized_raw or ".." in normalized_raw.split("/"):
            raise ValueError("La propuesta contiene una ruta no segura.")
        candidate = Path(normalized_raw)
        if candidate.is_absolute():
            raise ValueError("La propuesta intenta salir del proyecto.")
        normal = candidate.as_posix()
        if normal not in cls.ALLOWED_FILES:
            raise ValueError(f"Archivo no editable por autoevolución: {normal}")
        if any(normal.startswith(prefix) for prefix in cls.PROTECTED_PREFIXES):
            raise ValueError("La propuesta apunta a una zona protegida.")
        resolved = (PROJECT_ROOT / candidate).resolve(strict=False)
        if PROJECT_ROOT not in resolved.parents:
            raise ValueError("La ruta propuesta está fuera del proyecto.")
        current = PROJECT_ROOT / candidate
        # Rechaza enlaces simbólicos en cualquier componente, no solo en el archivo
        # final. Un directorio padre enlazado podría redirigir un nombre permitido.
        probe = current
        while probe != PROJECT_ROOT and PROJECT_ROOT in probe.parents:
            if probe.is_symlink():
                raise ValueError("No se editan rutas que atraviesen enlaces simbólicos.")
            probe = probe.parent
        return candidate

    def _context_files(self, objective: str) -> dict[str, str]:
        text = objective.lower()
        groups = {
            "voz": ["voice/stubs.py", "voice/local_voice.py", "frontend/static/app.js"],
            "interfaz": ["frontend/static/app.js"],
            "diseño": ["frontend/static/style.css"],
            "estilo": ["frontend/static/style.css"],
            "colores": ["frontend/static/style.css"],
            "estructura": ["frontend/templates/index.html"],
            "componentes": ["frontend/templates/index.html"],
            "memoria": ["core/personality/jarvis_homelander.py"],
            "personalidad": ["core/personality/jarvis_homelander.py"],
            "plan": ["core/brain/planner.py", "core/brain/agent.py"],
            "razonamiento": ["core/brain/agent.py", "core/brain/planner.py"],
            "agente": ["core/brain/agent.py"],
            "inteligencia": ["core/brain/agent.py", "core/brain/planner.py"],
            "planificación": ["core/brain/planner.py", "core/brain/agent.py"],
            "diagnóstico": ["tools/system_monitor.py"],
            "sistema": ["tools/system_monitor.py"],
            "habilidades": ["core/skills/registry.py"],
            "herramientas": ["core/skills/registry.py"],
            "automejora": ["core/brain/cognition.py", "core/brain/awareness.py"],
        }
        chosen: list[str] = []
        for keyword, files in groups.items():
            if keyword in text:
                chosen.extend(files)
        if not chosen:
            chosen = ["core/brain/planner.py", "core/personality/jarvis_homelander.py", "frontend/static/app.js"]
        unique = list(dict.fromkeys(chosen))[:self.MAX_FILES]
        context: dict[str, str] = {}
        remaining = 36_000
        for name in unique:
            path = PROJECT_ROOT / name
            if path.is_file() and not path.is_symlink():
                content = path.read_text(encoding="utf-8")
                # Never pass a truncated source file to the model: it could return
                # an incomplete replacement and unintentionally remove the tail.
                if len(content) > remaining:
                    continue
                context[name] = content
                remaining -= len(content)
                if remaining <= 0:
                    break
        return context

    @staticmethod
    def _parse_json(text: str) -> dict[str, Any]:
        """Extrae un objeto JSON completo sin confundir llaves dentro de cadenas.

        La salida del modelo se considera entrada no confiable. Se admiten fences
        Markdown y texto introductorio/final, pero nunca comentarios, NaN/Infinity
        ni claves duplicadas que puedan hacer ambiguo el contenido.
        """
        if not isinstance(text, str) or not text.strip():
            raise ValueError("El modelo no devolvió una propuesta JSON válida.")
        if len(text) > SelfImprovementEngine.MAX_MODEL_RESPONSE_CHARS:
            raise ValueError("La respuesta del modelo supera el tamaño máximo permitido.")

        # No recortar fences con regex: un contenido válido puede contener
        # literalmente ``` dentro de una cadena JSON. raw_decode ya ignora el
        # envoltorio Markdown y encuentra el objeto completo sin modificarlo.
        cleaned = text.strip().lstrip("\ufeff")

        def reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
            result: dict[str, Any] = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError(f"Clave JSON duplicada: {key}")
                result[key] = value
            return result

        def reject_constant(value: str) -> None:
            raise ValueError(f"Constante JSON no permitida: {value}")

        decoder = json.JSONDecoder(
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=reject_constant,
        )
        # raw_decode respeta comillas y escapes; a diferencia de find/rfind,
        # no se rompe por llaves que aparezcan dentro de strings.
        for index, char in enumerate(cleaned):
            if char not in "{[":
                continue
            try:
                payload, _end = decoder.raw_decode(cleaned, index)
            except json.JSONDecodeError:
                continue
            except ValueError:
                raise
            if isinstance(payload, dict):
                # No aceptar una segunda estructura JSON en el texto residual:
                # dos objetos pueden representar propuestas contradictorias.
                for trailing_index in range(_end, len(cleaned)):
                    if cleaned[trailing_index] not in "{[":
                        continue
                    try:
                        trailing_payload, _ = decoder.raw_decode(cleaned, trailing_index)
                    except json.JSONDecodeError:
                        continue
                    except ValueError:
                        raise
                    if isinstance(trailing_payload, (dict, list)):
                        raise ValueError("La respuesta contiene más de una estructura JSON.")
                return payload
            if isinstance(payload, list):
                raise ValueError("La propuesta debe ser un objeto JSON, no una lista.")
        raise ValueError("El modelo no devolvió un objeto JSON válido y completo.")

    def create_proposal(self, objective: str) -> dict[str, Any]:
        self._purge()
        if not isinstance(objective, str):
            raise ValueError("El objetivo debe ser texto.")
        objective = objective.strip()
        if not objective or len(objective) > 4000:
            raise ValueError("Describe una mejora de entre 1 y 4000 caracteres.")
        context_files = self._context_files(objective)
        if not context_files:
            raise RuntimeError("No encontré archivos editables para analizar.")
        # Capture the exact on-disk versions before calling the model. If a human
        # edits a file while the model is thinking, the proposal will become stale.
        base_hashes = {
            name: hashlib.sha256((PROJECT_ROOT / name).read_bytes()).hexdigest()
            for name in context_files
        }

        prompt = (
            "Actúa como ingeniero de software responsable de mejorar JARVIS-H. "
            "Tu tarea es PROPONER cambios, no ejecutarlos. El usuario revisará y aprobará la propuesta.\n"
            "REGLAS: modifica únicamente archivos existentes de la lista recibida; no añadas dependencias; "
            "no cambies autenticación, permisos, ejecución de acciones, rutas de seguridad, configuración, "
            "scripts, ni mecanismos de parada; no introduzcas shell, persistencia oculta, telemetría ni "
            "captura de credenciales. Conserva funciones existentes y compatibilidad. Limita el cambio a "
            f"{self.MAX_FILES} archivos y devuelve contenido COMPLETO para cada archivo cambiado. "
            "Si la mejora requiere tocar zonas protegidas o no puedes garantizar el cambio, devuelve files=[] "
            "y explica por qué. Responde SOLO JSON con la forma: "
            '{"summary":"...","files":[{"path":"ruta/permitida","content":"contenido completo"}]}\n\n'
            f"SOLICITUD DEL USUARIO:\n{objective}\n\nARCHIVOS DISPONIBLES:\n"
            + json.dumps(context_files, ensure_ascii=False)
        )
        answer = self.llm.chat(
            prompt, task_type="technical", temperature=0.1,
            max_tokens=10000,
        )
        if isinstance(answer, str) and answer.startswith(("No está instalada", "No pude conectar", "No se obtuvo")):
            raise RuntimeError(answer)
        payload = self._parse_json(answer)
        files = payload.get("files", [])
        if not isinstance(files, list) or not files:
            raise RuntimeError(str(payload.get("summary") or "No se ha podido elaborar una mejora fiable."))
        if len(files) > self.MAX_FILES:
            raise ValueError("La propuesta contiene demasiados archivos.")

        changes: dict[str, str] = {}
        for item in files:
            if not isinstance(item, dict):
                raise ValueError("Formato de archivo propuesto no válido.")
            rel = self._safe_relative_path(item.get("path", ""))
            content = item.get("content")
            if not isinstance(content, str) or len(content) > self.MAX_FILE_CHARS:
                raise ValueError("El contenido propuesto es inválido o demasiado grande.")
            rel_name = rel.as_posix()
            if rel_name not in context_files:
                raise ValueError("El modelo intentó editar un archivo que no recibió como contexto.")
            if rel_name in changes:
                raise ValueError("La propuesta repite una ruta.")
            original = context_files[rel_name]
            if content == original:
                continue
            changes[rel_name] = content

        if not changes:
            raise RuntimeError("El modelo no propuso cambios efectivos. No se ha modificado ningún archivo.")

        original_hashes = {name: base_hashes[name] for name in changes}
        proposal_id = secrets.token_hex(8)
        token = secrets.token_urlsafe(32)
        now = time.time()
        proposal = PendingProposal(
            proposal_id=proposal_id,
            token=token,
            summary=str(payload.get("summary", "Mejora propuesta"))[:1000],
            changes=changes,
            original_hashes=original_hashes,
            created_at=now,
            expires_at=now + self.PROPOSAL_TTL_SECONDS,
        )
        previews = []
        preview_budget = 24000
        for name, content in changes.items():
            old = context_files[name].splitlines()
            new = content.splitlines()
            diff_text = "\n".join(difflib.unified_diff(
                old, new, fromfile=f"original/{name}", tofile=f"propuesta/{name}", lineterm=""
            ))
            if len(diff_text) > preview_budget:
                raise ValueError(
                    "La propuesta genera demasiados cambios para revisarlos por completo. "
                    "Pide una mejora más pequeña; no se ha creado ni aplicado nada."
                )
            previews.append(diff_text)
            preview_budget -= len(diff_text)
        self.pending[proposal_id] = proposal
        return {
            "status": "proposal_ready",
            "proposal_id": proposal_id,
            "approval_token": token,
            "summary": proposal.summary,
            "files": [{"path": path, "old_chars": len(context_files[path]),
                       "new_chars": len(content)} for path, content in changes.items()],
            "expires_in_seconds": self.PROPOSAL_TTL_SECONDS,
            "preview": "\n\n".join(previews),
            "note": "Nada ha sido editado. Revisa la vista previa y aprueba explícitamente para aplicar.",
        }

    def apply_proposal(self, proposal_id: str, approval_token: str) -> dict[str, Any]:
        self._purge()
        if not isinstance(proposal_id, str) or not isinstance(approval_token, str):
            return {"status": "denied", "error": "Identificador o token de aprobación no válido."}
        proposal = self.pending.get(proposal_id)
        if proposal is None or not secrets.compare_digest(proposal.token, approval_token):
            return {"status": "denied", "error": "Propuesta inexistente, vencida o token incorrecto."}
        # Un intento con token incorrecto no invalida una propuesta legítima.
        self.pending.pop(proposal_id, None)

        for name, expected_hash in proposal.original_hashes.items():
            target = PROJECT_ROOT / self._safe_relative_path(name)
            if not target.is_file() or target.is_symlink():
                return {"status": "stale", "error": f"El archivo cambió o desapareció desde la propuesta: {name}. Genera otra."}
            current_hash = hashlib.sha256(target.read_bytes()).hexdigest()
            if not secrets.compare_digest(current_hash, expected_hash):
                return {"status": "stale", "error": f"El archivo fue modificado desde que se generó la propuesta: {name}. Genera otra."}

        backup_dir = self.backup_root / f"{proposal.proposal_id}_{int(time.time())}"
        backup_dir.mkdir(parents=True, exist_ok=False)
        originals: dict[str, bytes] = {}
        written: list[str] = []
        try:
            for name, content in proposal.changes.items():
                rel = self._safe_relative_path(name)
                target = PROJECT_ROOT / rel
                if not target.is_file() or target.is_symlink():
                    raise ValueError(f"El archivo ya no existe o cambió de forma inesperada: {name}")
                originals[name] = target.read_bytes()
                backup = backup_dir / rel
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, backup)

            # Writes atomically, one file at a time. The complete original set is already backed up.
            for name, content in proposal.changes.items():
                target = PROJECT_ROOT / self._safe_relative_path(name)
                self._atomic_write(target, content.encode("utf-8"), preserve_mode=True)
                written.append(name)

            for name in written:
                if name.endswith(".py"):
                    py_compile.compile(str(PROJECT_ROOT / name), doraise=True)

            # This fixed test command is not user-controlled and does not invoke a shell.
            test_result = subprocess.run(
                [sys.executable, "-m", "pytest", "-q"],
                cwd=str(PROJECT_ROOT), capture_output=True, text=True,
                timeout=120, check=False,
            )
            if test_result.returncode != 0:
                raise RuntimeError(
                    "Las pruebas no pasaron. Cambios revertidos.\n"
                    + (test_result.stdout + "\n" + test_result.stderr)[-5000:]
                )

            logger.info("Automejora aplicada y validada: %s", proposal.proposal_id)
            return {
                "status": "applied",
                "proposal_id": proposal.proposal_id,
                "files": written,
                "tests": (test_result.stdout or "Pruebas superadas.")[-3000:],
                "backup": str(backup_dir.relative_to(PROJECT_ROOT)),
                "restart_required": True,
                "message": "Cambios aplicados. Reinicia JARVIS-H para cargar el código nuevo.",
            }
        except Exception as exc:
            logger.exception("Automejora revertida: %s", proposal.proposal_id)
            rollback_errors: list[str] = []
            for name, original in originals.items():
                try:
                    target = PROJECT_ROOT / self._safe_relative_path(name)
                    self._atomic_write(target, original, preserve_mode=True)
                except Exception as rollback_exc:
                    rollback_errors.append(f"{name}: {type(rollback_exc).__name__}: {rollback_exc}")
                    logger.exception("No se pudo restaurar %s", name)
            rollback_ok = not rollback_errors
            return {
                "status": "rolled_back" if rollback_ok else "rollback_failed",
                "proposal_id": proposal.proposal_id,
                "error": str(exc)[:6000],
                "rollback_errors": rollback_errors,
                "backup": str(backup_dir.relative_to(PROJECT_ROOT)),
                "message": (
                    "La comprobación falló; restauré los archivos originales."
                    if rollback_ok else
                    "La comprobación falló y la restauración encontró errores. Conserva la copia de seguridad indicada."
                ),
            }

    def list_pending(self) -> list[dict[str, Any]]:
        self._purge()
        return [{"proposal_id": item.proposal_id, "summary": item.summary,
                 "files": list(item.changes), "expires_in_seconds": max(0, int(item.expires_at - time.time()))}
                for item in self.pending.values()]
