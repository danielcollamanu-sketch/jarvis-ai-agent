from __future__ import annotations

import hashlib
import hmac
import secrets
import json
import os
import shutil
import sqlite3
import tempfile
import time
import zipfile
from contextlib import closing
from pathlib import Path, PurePosixPath
from typing import Iterable


class BackupError(ValueError):
    pass


class BackupService:
    """Atomic SQLite snapshots with a SHA-256 manifest and verification support."""

    DEFAULT_DBS = (
        "memory.db", "tasks.db", "security.db", "jobs.db", "notifications.db",
        "reminders.db", "knowledge.db", "workflows.db", "learning.db", "profiles.db", "usage.db", "projects.db",
    )

    def __init__(self, data_dir: str | Path, backup_dir: str | Path, keep_last: int = 10,
                 db_paths: Iterable[str | Path] | None = None, signing_key_path: str | Path | None = None) -> None:
        self.data_dir = Path(data_dir).resolve()
        self.backup_dir = Path(backup_dir).resolve()
        self.keep_last = max(1, min(int(keep_last), 100))
        self.db_paths = tuple(Path(p) for p in db_paths) if db_paths else tuple(Path(n) for n in self.DEFAULT_DBS)
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        # The HMAC key is deliberately stored beside data, never inside the archive.
        self.signing_key_path = Path(signing_key_path) if signing_key_path else self.data_dir / "backup-signing.key"
        self.signing_key = self._load_or_create_signing_key()

    def _load_or_create_signing_key(self) -> bytes:
        path = self.signing_key_path
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_symlink():
            raise BackupError("La clave de firma no puede ser un enlace simbólico.")
        try:
            raw = path.read_bytes() if path.exists() else None
        except OSError as exc:
            raise BackupError("No se pudo leer la clave de firma de backups.") from exc
        if raw is None:
            candidate = secrets.token_bytes(32)
            try:
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                with os.fdopen(fd, "wb") as handle:
                    handle.write(candidate)
                    handle.flush()
                    os.fsync(handle.fileno())
                raw = candidate
            except FileExistsError:
                raw = path.read_bytes()
            except OSError as exc:
                raise BackupError("No se pudo crear la clave de firma de backups.") from exc
        if len(raw) != 32:
            raise BackupError("La clave de firma de backups tiene una longitud inválida.")
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        return raw

    @staticmethod
    def _snapshot(source_path: Path, target_path: Path) -> None:
        src = sqlite3.connect(f"file:{source_path.as_posix()}?mode=ro", uri=True, timeout=10)
        try:
            dst = sqlite3.connect(str(target_path), timeout=10)
            try:
                src.backup(dst)
                check = dst.execute("PRAGMA quick_check").fetchone()
                if not check or check[0] != "ok":
                    raise BackupError(f"La instantánea de {source_path.name} no superó quick_check.")
            finally:
                dst.close()
        finally:
            src.close()

    def create(self, *, rotate: bool = True) -> dict:
        stamp = time.strftime("%Y%m%d-%H%M%S") + f"-{time.time_ns() % 1_000_000_000:09d}"
        final_path = self.backup_dir / f"jarvis-{stamp}.zip"
        temp_path = self.backup_dir / f".{final_path.name}.tmp"
        manifest: dict = {"format": 2, "created_at": time.time(), "files": {}}
        try:
            with tempfile.TemporaryDirectory(prefix="jarvis-backup-") as td:
                temp_dir = Path(td)
                snapshots: list[Path] = []
                seen: set[str] = set()
                for relative in self.db_paths:
                    relative_path = Path(relative)
                    if relative_path.is_absolute() or not relative_path.parts or any(
                        part in {"", ".", ".."} for part in relative_path.parts
                    ):
                        raise BackupError("La lista de bases de datos contiene una ruta no permitida.")
                    candidate = self.data_dir
                    for part in relative_path.parts:
                        candidate = candidate / part
                        # Check the path before resolving it: resolve() would hide the symlink.
                        if candidate.is_symlink():
                            raise BackupError("No se admiten enlaces simbólicos en las rutas de backup.")
                    try:
                        source = candidate.resolve(strict=False)
                    except OSError as exc:
                        raise BackupError("No se pudo resolver una ruta de base de datos.") from exc
                    if not source.is_relative_to(self.data_dir) or source.name in seen:
                        raise BackupError("La lista de bases de datos contiene una ruta no permitida.")
                    seen.add(source.name)
                    if not source.exists():
                        continue
                    if not source.is_file() or source.stat().st_size > 512_000_000:
                        raise BackupError(f"Archivo de base de datos no válido o mayor a 512 MB: {source.name}.")
                    target = temp_dir / source.name
                    self._snapshot(source, target)
                    snapshots.append(target)
                for snap in snapshots:
                    digest = hashlib.sha256()
                    measured = 0
                    with snap.open("rb") as handle:
                        for block in iter(lambda: handle.read(1024 * 1024), b""):
                            measured += len(block)
                            if measured > 512_000_000:
                                raise BackupError(f"La instantánea supera 512 MB: {snap.name}.")
                            digest.update(block)
                    manifest["files"][snap.name] = {
                        "sha256": digest.hexdigest(), "bytes": measured
                    }
                manifest_bytes = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
                manifest_digest = hashlib.sha256(manifest_bytes).hexdigest()
                manifest["manifest_sha256"] = manifest_digest
                manifest["manifest_hmac_sha256"] = hmac.new(self.signing_key, manifest_bytes, hashlib.sha256).hexdigest()
                with zipfile.ZipFile(temp_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
                    for snap in snapshots:
                        archive.write(snap, arcname=f"data/{snap.name}")
                    archive.writestr("manifest.json", json.dumps(manifest, indent=2, sort_keys=True).encode("utf-8"))
            with zipfile.ZipFile(temp_path, "r") as archive:
                bad = archive.testzip()
                if bad:
                    raise BackupError(f"El ZIP creado no superó la verificación: {bad}.")
            os.replace(temp_path, final_path)
        except Exception:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        if rotate:
            self._rotate()
        return {"path": str(final_path), "name": final_path.name, "size": final_path.stat().st_size,
                "files": sorted(manifest["files"]), "manifest_sha256": manifest["manifest_sha256"],
                "authenticated": True}

    def verify(self, archive_path: str | Path) -> dict:
        candidate = Path(archive_path)
        if not candidate.is_absolute():
            candidate = self.backup_dir / candidate
        if candidate.is_symlink():
            raise BackupError("No se admiten enlaces simbólicos para verificar backups.")
        try:
            path = candidate.resolve(strict=True)
        except OSError as exc:
            raise BackupError("No se pudo resolver el archivo de backup.") from exc
        if not path.is_relative_to(self.backup_dir) or not path.is_file():
            raise BackupError("La ruta del backup no pertenece al directorio autorizado.")
        try:
            with zipfile.ZipFile(path, "r") as archive:
                infos = archive.infolist()
                expanded_total = sum(info.file_size for info in infos)
                if len(infos) > 100 or expanded_total > 1_000_000_000 or any(
                    info.file_size > 512_000_000 for info in infos
                ):
                    raise BackupError("El archivo de backup supera los límites permitidos.")
                names = [info.filename for info in infos]
                if len(names) != len(set(names)):
                    raise BackupError("El ZIP contiene nombres duplicados.")
                for name in names:
                    member = PurePosixPath(name)
                    if member.is_absolute() or ".." in member.parts or "\\" in name:
                        raise BackupError("El ZIP contiene una ruta interna insegura.")
                if "manifest.json" not in names:
                    raise BackupError("No existe manifest.json.")
                manifest_raw = archive.read("manifest.json")
                if len(manifest_raw) > 1_000_000:
                    raise BackupError("El manifiesto del backup supera el tamaño permitido.")
                manifest = json.loads(manifest_raw)
                if not isinstance(manifest, dict):
                    raise BackupError("El manifiesto debe ser un objeto JSON.")
                manifest_format = manifest.get("format", 1)
                if not isinstance(manifest_format, int) or isinstance(manifest_format, bool) or manifest_format not in {1, 2}:
                    raise BackupError("El formato del manifiesto no es compatible.")
                files = manifest.get("files")
                if not isinstance(files, dict) or not files or len(files) > 100:
                    raise BackupError("La lista de archivos del manifiesto no es válida.")
                supplied_digest = manifest.pop("manifest_sha256", None)
                supplied_hmac = manifest.pop("manifest_hmac_sha256", None)
                canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
                calculated_digest = hashlib.sha256(canonical).hexdigest()
                if not isinstance(supplied_digest, str) or not hmac.compare_digest(supplied_digest, calculated_digest):
                    raise BackupError("La huella del manifiesto no coincide.")
                authenticated = False
                if supplied_hmac is None and manifest_format >= 2:
                    raise BackupError("Falta la firma HMAC obligatoria del backup.")
                if supplied_hmac is not None:
                    expected_hmac = hmac.new(self.signing_key, canonical, hashlib.sha256).hexdigest()
                    authenticated = isinstance(supplied_hmac, str) and hmac.compare_digest(supplied_hmac, expected_hmac)
                    if not authenticated:
                        raise BackupError("La firma HMAC del backup no es válida o la clave local cambió.")
                checked = {}
                expected_members = set()
                for filename, expected in files.items():
                    if not isinstance(filename, str) or Path(filename).name != filename or filename in {"", ".", ".."}:
                        raise BackupError("El manifiesto contiene un nombre de archivo no válido.")
                    if not isinstance(expected, dict):
                        raise BackupError(f"Metadatos inválidos para {filename}.")
                    expected_hash = expected.get("sha256")
                    expected_bytes = expected.get("bytes")
                    if (not isinstance(expected_hash, str) or len(expected_hash) != 64
                            or any(ch not in "0123456789abcdef" for ch in expected_hash.lower())
                            or not isinstance(expected_bytes, int) or isinstance(expected_bytes, bool)
                            or expected_bytes < 0 or expected_bytes > 512_000_000):
                        raise BackupError(f"Metadatos inválidos para {filename}.")
                    member_name = f"data/{filename}"
                    expected_members.add(member_name)
                    info = archive.getinfo(member_name) if member_name in names else None
                    if info is None or info.file_size != expected_bytes:
                        raise BackupError(f"Falta una base o su tamaño no coincide: {filename}.")
                    digest = hashlib.sha256()
                    measured = 0
                    with archive.open(info, "r") as member_stream:
                        while True:
                            chunk = member_stream.read(1024 * 1024)
                            if not chunk:
                                break
                            measured += len(chunk)
                            if measured > 512_000_000:
                                raise BackupError(f"El archivo supera el límite permitido: {filename}.")
                            digest.update(chunk)
                    ok = digest.hexdigest() == expected_hash and measured == expected_bytes
                    checked[filename] = ok
                actual_data_members = {name for name in names if name.startswith("data/")}
                if actual_data_members != expected_members:
                    raise BackupError("El ZIP contiene archivos de datos no declarados en el manifiesto.")
                return {"valid": all(checked.values()) and bool(checked), "authenticated": authenticated,
                        "legacy_untrusted": not authenticated, "files": checked,
                        "manifest_sha256": supplied_digest}
        except BackupError:
            raise
        except (OSError, zipfile.BadZipFile, json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError, KeyError) as exc:
            raise BackupError(f"No se pudo verificar el backup: {type(exc).__name__}.") from exc


    def _apply_verified_archive(self, archive_path: str | Path) -> dict:
        verification = self.verify(archive_path)
        if not verification.get("valid"):
            raise BackupError("El backup contiene una o más bases de datos inválidas.")
        if not verification.get("authenticated"):
            raise BackupError("No se restauran backups legacy sin autenticación HMAC.")
        candidate = Path(archive_path)
        if not candidate.is_absolute():
            candidate = self.backup_dir / candidate
        candidate = candidate.resolve(strict=True)
        allowed = {Path(item).name for item in self.db_paths}
        filenames = set(verification.get("files", {}))
        if not filenames or not filenames.issubset(allowed):
            raise BackupError("El backup incluye bases de datos fuera de la lista autorizada.")

        staging_root = Path(tempfile.mkdtemp(prefix="jarvis-restore-", dir=self.data_dir))
        stage_dir = staging_root / "stage"
        rollback_dir = staging_root / "rollback"
        stage_dir.mkdir()
        rollback_dir.mkdir()
        moved_originals: list[str] = []
        installed: list[str] = []
        try:
            with zipfile.ZipFile(candidate, "r") as archive:
                for filename in sorted(filenames):
                    member_name = f"data/{filename}"
                    staged = stage_dir / filename
                    digest = hashlib.sha256()
                    measured = 0
                    with archive.open(member_name, "r") as source, staged.open("xb") as target:
                        while True:
                            block = source.read(1024 * 1024)
                            if not block:
                                break
                            measured += len(block)
                            if measured > 512_000_000:
                                raise BackupError(f"La base {filename} supera el tamaño permitido.")
                            digest.update(block)
                            target.write(block)
                        target.flush()
                        os.fsync(target.fileno())
                    expected = verification["files"][filename]
                    if not expected or digest.hexdigest() != self._manifest_hash(candidate, filename):
                        raise BackupError(f"El hash de {filename} cambió durante la restauración.")
                    uri = f"file:{staged.as_posix()}?mode=ro"
                    with closing(sqlite3.connect(uri, uri=True, timeout=5)) as db:
                        check = db.execute("PRAGMA quick_check").fetchone()
                    if not check or check[0] != "ok":
                        raise BackupError(f"La base {filename} no superó quick_check.")

            for filename in sorted(filenames):
                target = self.data_dir / filename
                if target.is_symlink() or (target.exists() and not target.is_file()):
                    raise BackupError(f"La ruta de destino no es un archivo normal: {filename}.")
                # SQLite sidecars are stale once the runtime lock guarantees the service is offline.
                for source in (target, Path(str(target) + "-wal"), Path(str(target) + "-shm")):
                    if source.exists():
                        if source.is_symlink() or not source.is_file():
                            raise BackupError(f"No se puede reemplazar el archivo lateral de {filename}.")
                        os.replace(source, rollback_dir / source.name)
                        moved_originals.append(source.name)
                os.replace(stage_dir / filename, target)
                installed.append(filename)
            self._fsync_directory(self.data_dir)
            return {"restored_files": sorted(filenames)}
        except Exception:
            for filename in installed:
                try:
                    (self.data_dir / filename).unlink(missing_ok=True)
                except OSError:
                    pass
            rollback_errors = []
            for name in reversed(moved_originals):
                try:
                    source = rollback_dir / name
                    if source.exists():
                        os.replace(source, self.data_dir / name)
                except OSError as exc:
                    rollback_errors.append(f"{name}:{type(exc).__name__}")
            self._fsync_directory(self.data_dir)
            if rollback_errors:
                raise BackupError("Falló la restauración y el rollback requiere intervención: "
                                  + ", ".join(rollback_errors))
            raise
        finally:
            shutil.rmtree(staging_root, ignore_errors=True)

    @staticmethod
    def _fsync_directory(path: Path) -> None:
        if os.name == "nt":
            return
        try:
            descriptor = os.open(path, os.O_RDONLY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
        except OSError:
            pass

    def _manifest_hash(self, archive_path: Path, filename: str) -> str:
        # Re-read only the signed manifest field; verify() has already authenticated it.
        with zipfile.ZipFile(archive_path, "r") as archive:
            manifest = json.loads(archive.read("manifest.json"))
        return str(manifest["files"][filename]["sha256"])

    def restore(self, archive_path: str | Path) -> dict:
        """Restore an authenticated backup offline, with an automatic pre-restore rollback point."""
        # Verify before creating a pre-restore point so invalid input changes nothing.
        verification = self.verify(archive_path)
        if not verification.get("valid") or not verification.get("authenticated"):
            raise BackupError("Solo se restauran backups válidos y autenticados con HMAC.")
        pre_restore = self.create(rotate=False)
        try:
            restored = self._apply_verified_archive(archive_path)
        except Exception as restore_error:
            try:
                self._apply_verified_archive(pre_restore["path"])
            except Exception as rollback_error:
                raise BackupError(
                    f"Falló la restauración ({type(restore_error).__name__}) y también el rollback "
                    f"({type(rollback_error).__name__}). Conserva {pre_restore['name']} para recuperación manual."
                ) from rollback_error
            raise BackupError(
                f"Restauración cancelada; el estado previo fue recuperado. Respaldo: {pre_restore['name']}"
            ) from restore_error
        self._rotate()
        return {**restored, "authenticated": True, "pre_restore_backup": pre_restore["name"],
                "restart_required": True}

    def list(self, limit: int = 20) -> list[dict]:
        limit = max(1, min(int(limit), 100))
        items = sorted(self.backup_dir.glob("jarvis-*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
        return [{"name": p.name, "size": p.stat().st_size, "mtime": p.stat().st_mtime}
                for p in items[:limit] if p.is_file() and not p.is_symlink()]

    def _rotate(self) -> None:
        items = sorted(self.backup_dir.glob("jarvis-*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
        for stale in items[self.keep_last:]:
            try:
                if not stale.is_symlink():
                    stale.unlink()
            except OSError:
                pass
