from __future__ import annotations

import hashlib
import os
import re
import shutil
import stat
import subprocess
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

from core.settings import PROJECT_ROOT


class FileImportError(ValueError): pass


class FileImportService:
    ALLOWED_EXTENSIONS = {
        ".pdf", ".docx", ".csv", ".md", ".markdown", ".txt", ".json", ".xlsx", ".pptx",
        ".mp3", ".wav", ".ogg", ".flac", ".m4a", ".aac", ".mp4", ".mkv", ".mov", ".webm", ".avi",
        ".apk", ".png", ".jpg", ".jpeg", ".webp", ".svg", ".py", ".js", ".ts", ".html", ".css", ".yaml", ".yml", ".zip",
    }
    MAX_BYTES = 30 * 1024 * 1024

    def __init__(self, root: Path | None = None) -> None:
        self.root = root or PROJECT_ROOT / "workspace" / "uploads"
        self.root.mkdir(parents=True, exist_ok=True)

    def upload(self, filename: str, raw: bytes) -> dict[str, Any]:
        if not isinstance(filename, str) or len(filename) > 180 or Path(filename).name != filename:
            raise FileImportError("Nombre de archivo inválido.")
        if not re.fullmatch(r"[\w áéíóúÁÉÍÓÚñÑ()._-]{1,180}", filename):
            raise FileImportError("El nombre contiene caracteres no permitidos.")
        suffix = Path(filename).suffix.lower()
        if suffix not in self.ALLOWED_EXTENSIONS:
            raise FileImportError("Tipo de archivo no permitido.")
        if not isinstance(raw, bytes) or not raw or len(raw) > self.MAX_BYTES:
            raise FileImportError("El archivo está vacío o supera 30 MB.")
        if self.root.is_symlink(): raise PermissionError("La carpeta de importación no puede ser un enlace simbólico.")
        digest = hashlib.sha256(raw).hexdigest()
        target = self.root / filename
        if target.exists():
            if target.is_symlink(): raise PermissionError("No se permite sobrescribir enlaces simbólicos.")
            if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == digest:
                return {"status": "already_exists", "filename": filename, "size_bytes": len(raw), "sha256": digest,
                        "executed": False, "path": f"workspace/uploads/{filename}"}
            target = self.root / f"{Path(filename).stem}-{digest[:8]}{suffix}"
        fd, temp_name = tempfile.mkstemp(prefix=".jarvis-upload-", dir=self.root)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(raw); handle.flush(); os.fsync(handle.fileno())
            if target.exists() or target.is_symlink(): raise FileImportError("El archivo de destino ya existe.")
            os.replace(temp_name, target)
        finally:
            try: os.unlink(temp_name)
            except FileNotFoundError: pass
        return {"status": "uploaded", "filename": target.name, "size_bytes": len(raw), "sha256": digest,
                "executed": False, "path": f"workspace/uploads/{target.name}"}

    def path_for_download(self, filename: str) -> Path:
        if not isinstance(filename, str) or Path(filename).name != filename or not re.fullmatch(r"[\w áéíóúÁÉÍÓÚñÑ()._-]{1,180}", filename):
            raise FileImportError("Nombre de archivo inválido.")
        if self.root.is_symlink(): raise PermissionError("La carpeta de importación no es segura.")
        target = self.root / filename
        if target.is_symlink() or not target.is_file(): raise FileImportError("Archivo no encontrado.")
        resolved = target.resolve(strict=True)
        if self.root.resolve() not in resolved.parents: raise PermissionError("Ruta fuera de la biblioteca.")
        return resolved

    def list_uploads(self, limit: int = 200) -> list[dict[str, Any]]:
        if self.root.is_symlink(): raise PermissionError("La carpeta de importación no es segura.")
        items = []
        for path in sorted(self.root.iterdir(), key=lambda p: p.lstat().st_mtime if p.exists() or p.is_symlink() else 0, reverse=True):
            if path.is_symlink() or not path.is_file() or path.name.startswith("."): continue
            try: stat_result = path.stat()
            except OSError: continue
            items.append({"filename": path.name, "size_bytes": stat_result.st_size,
                          "extension": path.suffix.lower(), "modified_at": stat_result.st_mtime})
            if len(items) >= max(1, min(int(limit), 500)): break
        return items

    def inspect_apk(self, filename: str) -> dict[str, Any]:
        path = self.root / filename
        if Path(filename).name != filename or Path(filename).suffix.lower() != ".apk" or path.is_symlink() or not path.is_file():
            raise FileImportError("Indica un APK regular dentro de workspace/uploads.")
        permissions: list[str] = []
        dex: list[str] = []
        native: list[str] = []
        cert_files: list[str] = []
        count = total = 0
        try:
            with zipfile.ZipFile(path) as archive:
                infos = archive.infolist()
                if len(infos) > 20000: raise FileImportError("APK con demasiadas entradas.")
                # Do not call ZipFile.testzip(): it decompresses every entry before
                # limits are checked. Read only the bounded manifest below.
                for info in infos:
                    member = PurePosixPath(info.filename)
                    mode = (info.external_attr >> 16) & 0xFFFF
                    if member.is_absolute() or ".." in member.parts or "\\" in info.filename or stat.S_ISLNK(mode):
                        raise FileImportError("El APK contiene una ruta no válida.")
                    if info.is_dir(): continue
                    count += 1; total += info.file_size
                    if total > 500 * 1024 * 1024: raise FileImportError("El APK supera el límite descomprimido de 500 MB.")
                    if info.compress_size and info.file_size / info.compress_size > 200:
                        raise FileImportError("El APK contiene una entrada con compresión anómala.")
                    name = info.filename
                    if name == "AndroidManifest.xml":
                        if info.file_size > 2 * 1024 * 1024:
                            raise FileImportError("AndroidManifest.xml supera 2 MB.")
                        manifest = archive.read(info)
                        # Plain-text XML is parsed only when readable; Android binary XML is reported as unavailable.
                        if manifest.lstrip().startswith(b"<"):
                            import xml.etree.ElementTree as ET
                            try:
                                root = ET.fromstring(manifest)
                                for node in root.iter():
                                    if node.tag.endswith("uses-permission") or node.tag.endswith("uses-permission-sdk-23"):
                                        value = next((v for k, v in node.attrib.items() if k.endswith("name")), "")
                                        if value: permissions.append(value[:180])
                            except ET.ParseError: pass
                    elif name.startswith("classes") and name.endswith(".dex"):
                        dex.append(name)
                    elif name.startswith("lib/") and name.endswith(".so"):
                        native.append(name[:180])
                    elif name.startswith("META-INF/") and name.lower().endswith((".rsa", ".dsa", ".ec", ".mf")):
                        cert_files.append(name[:180])
                names = set(archive.namelist())
                if "AndroidManifest.xml" not in names: raise FileImportError("No se encontró AndroidManifest.xml; quizá no es un APK.")
        except zipfile.BadZipFile as exc: raise FileImportError("El archivo APK no es un ZIP válido.") from exc
        apksigner = shutil.which("apksigner")
        signature = "not_checked"
        if apksigner:
            try:
                result = subprocess.run([apksigner, "verify", "--verbose", str(path)], capture_output=True,
                                        text=True, timeout=20, check=False, shell=False)
                signature = "valid" if result.returncode == 0 else "invalid_or_untrusted"
            except (OSError, subprocess.TimeoutExpired): signature = "verification_failed"
        return {"filename": filename, "size_bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "entries": count, "uncompressed_bytes": total, "dex_files": dex[:30], "native_libraries": native[:100],
                "manifest_type": "plain_xml" if permissions else "binary_or_permissions_unavailable",
                "permissions": permissions[:250], "signature_files": cert_files[:50], "signature_status": signature,
                "installation_performed": False, "execution_performed": False,
                "warning": "Inspección estática básica; no demuestra que el APK sea seguro. No se instala ni ejecuta."}
