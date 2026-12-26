from __future__ import annotations

import csv
import multiprocessing
import io
import re
import zipfile
from pathlib import Path
from typing import Any, Iterable

CHUNK = 1200
OVERLAP = 200
MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_EXTRACTED_CHARS = 1_000_000
MAX_PDF_PAGES = 500


class IngestError(ValueError):
    pass


def _chunk(text: str, chunk_size: int = CHUNK, overlap: int = OVERLAP) -> list[str]:
    text = re.sub(r"\r\n?", "\n", str(text)).strip()
    if not text:
        return []
    if not 200 <= chunk_size <= 5000 or not 0 <= overlap < chunk_size:
        raise ValueError("Configuración de fragmentación no válida.")
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + chunk_size)
        if end < len(text):
            candidate = text[start:end]
            cut = max(candidate.rfind("\n\n"), candidate.rfind(". "), candidate.rfind("\n"))
            if cut >= chunk_size // 2:
                end = start + cut + 1
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(text):
            break
        start = max(start + 1, end - overlap)
    return chunks


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="replace")


def _from_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise IngestError("Para PDF instala pypdf desde requirements-6.txt.") from exc
    try:
        reader = PdfReader(str(path), strict=True)
        if reader.is_encrypted:
            try:
                if reader.decrypt("") == 0:
                    raise IngestError("No se admiten PDF cifrados o protegidos por contraseña.")
            except Exception as exc:
                if isinstance(exc, IngestError):
                    raise
                raise IngestError("No se admiten PDF cifrados o protegidos por contraseña.") from exc
        if len(reader.pages) > MAX_PDF_PAGES:
            raise IngestError(f"El PDF supera el límite de {MAX_PDF_PAGES} páginas.")
        pieces: list[str] = []
        total = 0
        for page in reader.pages:
            extracted = page.extract_text() or ""
            total += len(extracted)
            if total > MAX_EXTRACTED_CHARS:
                raise IngestError("El texto extraído supera el límite de 1 MB.")
            pieces.append(extracted)
        return "\n\n".join(pieces)
    except IngestError:
        raise
    except Exception as exc:
        raise IngestError(f"No se pudo leer el PDF ({type(exc).__name__}).") from exc


def _from_docx(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
            if len(infos) > 2000 or sum(i.file_size for i in infos) > MAX_EXTRACTED_CHARS * 4:
                raise IngestError("El DOCX supera los límites de extracción.")
            if any(i.file_size > 0 and i.compress_size == 0 for i in infos):
                raise IngestError("El DOCX contiene una entrada comprimida no válida.")
            if any(i.compress_size and i.file_size / i.compress_size > 200 for i in infos):
                raise IngestError("El DOCX supera la relación de compresión permitida.")
    except zipfile.BadZipFile as exc:
        raise IngestError("El DOCX no es un paquete Office válido.") from exc
    try:
        import docx
    except ImportError as exc:
        raise IngestError("Para DOCX instala python-docx desde requirements-6.txt.") from exc
    try:
        document = docx.Document(str(path))
        text = "\n".join(paragraph.text for paragraph in document.paragraphs)
        if len(text) > MAX_EXTRACTED_CHARS:
            raise IngestError("El texto extraído supera el límite de 1 MB.")
        return text
    except IngestError:
        raise
    except Exception as exc:
        raise IngestError(f"No se pudo leer el DOCX ({type(exc).__name__}).") from exc


def _from_csv(path: Path) -> str:
    try:
        with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as handle:
            reader = csv.reader(handle)
            output: list[str] = []
            total = 0
            for row_index, row in enumerate(reader):
                if row_index >= 5000:
                    break
                line = " | ".join(cell[:2000] for cell in row[:50])
                total += len(line)
                if total > MAX_EXTRACTED_CHARS:
                    raise IngestError("El CSV supera el límite de texto extraído.")
                output.append(line)
            return "\n".join(output)
    except csv.Error as exc:
        raise IngestError("El CSV contiene filas no válidas.") from exc


def extract(path: Path) -> Iterable[tuple[str, dict[str, Any]]]:
    if not isinstance(path, Path) or path.is_symlink() or not path.is_file():
        raise IngestError("La ruta del documento no es un archivo normal autorizado.")
    size = path.stat().st_size
    if size <= 0 or size > MAX_FILE_BYTES:
        raise IngestError("El documento debe ocupar entre 1 byte y 20 MB.")
    suffix = path.suffix.lower()
    if suffix in {".txt", ".md", ".markdown"}:
        raw = _read_text(path)
    elif suffix == ".pdf":
        raw = _from_pdf(path)
    elif suffix == ".docx":
        raw = _from_docx(path)
    elif suffix == ".csv":
        raw = _from_csv(path)
    else:
        raise IngestError(f"Formato no soportado: {suffix or '(sin extensión)'}.")
    if len(raw) > MAX_EXTRACTED_CHARS:
        raise IngestError("El documento supera el límite de 1 MB de texto extraído.")
    for index, chunk in enumerate(_chunk(raw)):
        yield chunk, {"source": path.name, "chunk_index": index, "suffix": suffix}


def _extract_child(path_text: str, sender) -> None:
    try:
        sender.send((True, list(extract(Path(path_text)))))
    except BaseException as exc:
        try:
            sender.send((False, f"{type(exc).__name__}: {str(exc)[:400]}"))
        except Exception:
            pass
    finally:
        sender.close()


def extract_isolated(path: Path, timeout_seconds: float = 30.0) -> list[tuple[str, dict[str, Any]]]:
    """Parse an untrusted document in a spawned child process with a hard wall-clock timeout."""
    if not isinstance(path, Path):
        raise IngestError("La ruta del documento no es válida.")
    if not 1.0 <= float(timeout_seconds) <= 120.0:
        raise ValueError("El timeout de ingesta debe estar entre 1 y 120 segundos.")
    context = multiprocessing.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(target=_extract_child, args=(str(path), sender), daemon=True)
    try:
        process.start()
        sender.close()
        if not receiver.poll(float(timeout_seconds)):
            if process.is_alive():
                process.terminate()
                process.join(timeout=2.0)
                if process.is_alive() and hasattr(process, "kill"):
                    process.kill()
                    process.join(timeout=1.0)
            raise IngestError("La extracción superó el límite de tiempo y fue interrumpida.")
        ok, payload = receiver.recv()
        process.join(timeout=2.0)
        if process.is_alive():
            process.terminate()
            process.join(timeout=1.0)
        if not ok:
            raise IngestError(str(payload)[:500])
        if not isinstance(payload, list):
            raise IngestError("El proceso de extracción devolvió datos no válidos.")
        return payload
    except (EOFError, OSError) as exc:
        raise IngestError("El proceso aislado de extracción terminó inesperadamente.") from exc
    finally:
        try:
            sender.close()
            receiver.close()
        except OSError:
            pass
        if process.pid is not None and process.is_alive():
            process.terminate()
            process.join(timeout=1.0)
