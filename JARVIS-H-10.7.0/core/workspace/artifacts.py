from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any

from core.workspace.projects import ProjectStore


class ArtifactError(ValueError):
    pass


class ArtifactFactory:
    FORMATS = {"txt", "md", "json", "csv", "docx", "xlsx", "pptx", "pdf"}

    def __init__(self, projects: ProjectStore) -> None:
        self.projects = projects

    @staticmethod
    def _slug(title: str) -> str:
        value = re.sub(r"[^a-zA-Z0-9áéíóúÁÉÍÓÚñÑ_-]+", "-", title.strip()).strip("-_")[:70]
        return value or "artefacto"

    @staticmethod
    def _safe_cell(value: Any) -> Any:
        if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
            return "'" + value
        if value is None or isinstance(value, (str, int, float, bool)):
            return value
        return json.dumps(value, ensure_ascii=False, default=str)[:32000]

    def create(self, project_id: str, fmt: str, title: str, content: str = "",
               rows: list[list[Any]] | None = None,
               slides: list[dict[str, str]] | None = None) -> dict[str, Any]:
        if fmt not in self.FORMATS: raise ArtifactError("Formato no permitido.")
        if not isinstance(title, str) or not title.strip() or len(title) > 140: raise ArtifactError("Título inválido.")
        if not isinstance(content, str) or len(content) > 1_500_000: raise ArtifactError("Contenido demasiado grande.")
        if rows is not None and (not isinstance(rows, list) or len(rows) > 10000): raise ArtifactError("La tabla debe tener hasta 10.000 filas.")
        if slides is not None and (not isinstance(slides, list) or not 1 <= len(slides) <= 80): raise ArtifactError("La presentación debe tener de 1 a 80 diapositivas.")
        project_dir = self.projects.project_dir(project_id)
        if not project_dir.is_dir(): raise KeyError("Proyecto no encontrado.")
        target_dir = project_dir / "artifacts"
        target_dir.mkdir(parents=True, exist_ok=True)
        if target_dir.is_symlink(): raise PermissionError("La carpeta de artefactos no puede ser un enlace simbólico.")
        filename = f"{self._slug(title)}.{fmt}"
        target = target_dir / filename
        if target.exists():
            from datetime import datetime, timezone
            filename = f"{self._slug(title)}-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}.{fmt}"
            target = target_dir / filename
        if fmt in {"txt", "md"}:
            target.write_text(content, encoding="utf-8")
        elif fmt == "json":
            try: parsed = json.loads(content)
            except json.JSONDecodeError as exc: raise ArtifactError("El contenido JSON no es válido.") from exc
            target.write_text(json.dumps(parsed, ensure_ascii=False, indent=2), encoding="utf-8")
        elif fmt == "csv":
            if rows is None: raise ArtifactError("CSV requiere rows (una lista de filas).")
            import io
            buffer = io.StringIO(newline="")
            writer = csv.writer(buffer)
            for row in rows:
                if not isinstance(row, list) or len(row) > 200: raise ArtifactError("Cada fila debe contener hasta 200 celdas.")
                writer.writerow([self._safe_cell(value) for value in row])
            target.write_text(buffer.getvalue(), encoding="utf-8-sig", newline="")
        elif fmt == "docx":
            try: from docx import Document
            except ImportError as exc: raise ArtifactError("Instala el extra: pip install -r requirements-office.txt") from exc
            document = Document(); document.add_heading(title, 0)
            for line in content.splitlines(): document.add_paragraph(line)
            document.save(target)
        elif fmt == "xlsx":
            if rows is None: raise ArtifactError("XLSX requiere rows (una lista de filas).")
            try: from openpyxl import Workbook
            except ImportError as exc: raise ArtifactError("Instala el extra: pip install -r requirements-office.txt") from exc
            workbook = Workbook(); sheet = workbook.active; sheet.title = "Datos"
            for row in rows:
                if not isinstance(row, list) or len(row) > 200: raise ArtifactError("Cada fila debe contener hasta 200 celdas.")
                sheet.append([self._safe_cell(value) for value in row])
            sheet.freeze_panes = "A2" if rows else "A1"
            sheet.auto_filter.ref = sheet.dimensions
            workbook.save(target)
        elif fmt == "pptx":
            try: from pptx import Presentation
            except ImportError as exc: raise ArtifactError("Instala el extra: pip install -r requirements-office.txt") from exc
            presentation = Presentation()
            slide_data = slides or [{"title": title, "body": content}]
            for item in slide_data:
                if not isinstance(item, dict) or not isinstance(item.get("title", ""), str) or not isinstance(item.get("body", ""), str):
                    raise ArtifactError("Cada diapositiva necesita title y body de texto.")
                layout = presentation.slide_layouts[1 if len(presentation.slide_layouts) > 1 else 0]
                slide = presentation.slides.add_slide(layout)
                if slide.shapes.title: slide.shapes.title.text = item.get("title", "")[:200]
                placeholders = [shape for shape in slide.placeholders if shape != slide.shapes.title]
                if placeholders: placeholders[0].text = item.get("body", "")[:8000]
            presentation.save(target)
        elif fmt == "pdf":
            try:
                from reportlab.lib.pagesizes import A4
                from reportlab.lib.styles import getSampleStyleSheet
                from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
                from reportlab.lib.units import mm
                from xml.sax.saxutils import escape
            except ImportError as exc: raise ArtifactError("Instala el extra: pip install -r requirements-office.txt") from exc
            doc = SimpleDocTemplate(str(target), pagesize=A4, rightMargin=20*mm, leftMargin=20*mm, topMargin=18*mm, bottomMargin=18*mm)
            styles = getSampleStyleSheet(); story = [Paragraph(escape(title), styles["Title"]), Spacer(1, 8*mm)]
            for line in content.splitlines():
                story.append(Paragraph(escape(line) or "&nbsp;", styles["BodyText"])); story.append(Spacer(1, 2*mm))
            doc.build(story)
        size = target.stat().st_size
        record = self.projects.register_artifact(project_id, filename, fmt, size)
        return {**record, "download_path": f"/api/projects/{project_id}/artifacts/{filename}/download"}
