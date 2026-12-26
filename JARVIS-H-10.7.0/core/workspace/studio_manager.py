from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from core.workspace.game_quality import GameCodeAuditor, GameAuditError


class StudioError(ValueError):
    pass


STUDIOS: dict[str, dict[str, Any]] = {
    "game": {
        "id": "game", "name": "GAME STUDIO", "subtitle": "Diseñar, construir y probar videojuegos",
        "description": "De la idea al prototipo: mecánicas, personajes, niveles, controles, HUD, balance, audio, optimización y exportación.",
        "deliverables": ["Documento de diseño (GDD)", "Mapa de escenas y niveles", "Prototipo ejecutable", "Pruebas de mecánicas", "Plan de exportación"],
        "workflow": ["Concepto y género", "Bucle principal y controles", "Prototipo jugable", "Niveles, enemigos y progreso", "Arte, audio y accesibilidad", "Balance, QA y exportación"],
        "templates": ["html_canvas_game", "html_canvas_platformer", "html_canvas_topdown", "html_visual_novel", "pygame_2d", "godot_2d", "godot_platformer_2d", "phaser_3_arcade"],
        "skills": ["game_design_document", "game_balance_audit", "level_grid_audit", "dialogue_tree_audit", "game_code_audit", "game_save_schema_audit", "game_wave_balance_audit", "game_input_action_audit", "game_progression_curve_audit", "game_achievement_audit", "game_dialogue_localization_audit", "project_test_plan", "scope_estimator", "creative_asset_manifest", "export_preflight_audit"],
        "outputs": ["Juego web HTML5", "Proyecto Python/Pygame", "Proyecto Godot 4", "Starter Phaser 3"],
    },
    "app_web": {
        "id": "app_web", "name": "APP & WEB STUDIO", "subtitle": "Aplicaciones, páginas web y software",
        "description": "Diseño de producto, UI/UX, arquitectura, frontend, backend, bases de datos, APIs, seguridad, pruebas y despliegue.",
        "deliverables": ["Especificación funcional", "Arquitectura y modelo de datos", "Interfaz responsive", "API y validación", "Pruebas y guía de despliegue"],
        "workflow": ["Requisitos y usuarios", "Wireframes y flujo UX", "Arquitectura y stack", "Implementación por módulos", "Seguridad, accesibilidad y QA", "Empaquetado y despliegue"],
        "templates": ["web_portfolio", "web_app_dashboard", "fastapi_service", "fastapi_fullstack", "desktop_pyside6"],
        "skills": ["web_accessibility_audit", "frontend_quality_audit", "api_contract_audit", "dependency_health_audit", "contrast_audit", "localization_audit", "code_review_static", "html_form_security_audit", "sql_schema_audit", "security_headers_audit", "api_route_security_matrix", "environment_config_audit", "json_schema_diff_audit", "test_case_matrix_builder", "project_test_plan", "export_preflight_audit"],
        "outputs": ["Sitio web responsive", "Dashboard o aplicación web", "API REST", "Herramienta de escritorio"],
    },
    "creative": {
        "id": "creative", "name": "CREATIVE STUDIO", "subtitle": "Contenido visual, narrativo y multimedia",
        "description": "Concepto, guion, storyboard, diseño de recursos, planificación de audio/video, subtítulos, organización de assets y exportación.",
        "deliverables": ["Brief creativo", "Guion y storyboard", "Lista de planos y recursos", "Subtítulos", "Paquete de exportación"],
        "workflow": ["Brief y audiencia", "Dirección visual y narrativa", "Storyboard y shot list", "Producción y edición", "Subtítulos, mezcla y accesibilidad", "Exportación y control de calidad"],
        "templates": ["creative_storyboard_pack", "creative_asset_pack", "subtitle_production_pack"],
        "skills": ["storyboard_builder", "subtitle_srt_audit", "creative_asset_manifest", "audio_cue_sheet_builder", "shot_list_builder", "video_timeline_audit", "audio_mix_loudness_audit", "media_delivery_audit", "creative_rights_manifest_audit", "contrast_audit", "project_test_plan", "export_preflight_audit"],
        "outputs": ["Guion y storyboard", "Paquete de producción", "Plan de edición", "Subtítulos SRT", "Manifiesto de recursos"],
    },
}


class CreatorStudioService:
    """Guided production plans and bounded read-only audits for the three creator studios."""

    def __init__(self, projects: Any, templates: Any) -> None:
        self.projects = projects
        self.templates = templates

    @staticmethod
    def catalog() -> list[dict[str, Any]]:
        return [{key: (list(value) if isinstance(value, list) else value) for key, value in studio.items()}
                for studio in STUDIOS.values()]

    @staticmethod
    def build_brief(studio: str, goal: str, platform: str = "", engine: str = "", scope: str = "standard") -> dict[str, Any]:
        if not isinstance(studio, str):
            raise StudioError("Estudio no reconocido. Usa game, app_web o creative.")
        key = studio.strip().lower()
        if key not in STUDIOS:
            raise StudioError("Estudio no reconocido. Usa game, app_web o creative.")
        if not isinstance(goal, str) or not goal.strip() or len(goal) > 5000:
            raise StudioError("Describe el objetivo con texto de hasta 5000 caracteres.")
        if not isinstance(scope, str) or scope not in {"prototype", "standard", "advanced", "production"}:
            raise StudioError("scope debe ser prototype, standard, advanced o production.")
        if not isinstance(platform, str) or len(platform) > 100 or not isinstance(engine, str) or len(engine) > 100:
            raise StudioError("Plataforma o tecnología demasiado larga.")
        studio_data = STUDIOS[key]
        # Scope levels must add genuinely different work, not merely request a
        # longer slice of the same six-phase workflow. Previously advanced and
        # production silently collapsed to standard because the source list ended.
        extra_phases = {
            "game": {
                "advanced": ["Instrumentación, telemetría y accesibilidad", "Optimización por plataforma y pruebas de regresión"],
                "production": ["Pipeline reproducible de builds", "Pruebas de compatibilidad y rendimiento", "Preparación de publicación y cumplimiento", "Plan de mantenimiento y parches"],
            },
            "app_web": {
                "advanced": ["Observabilidad, métricas y trazabilidad", "Pruebas de carga, recuperación y accesibilidad"],
                "production": ["Pipeline CI/CD y despliegue repetible", "Gestión de secretos, copias y recuperación", "Pruebas de seguridad y carga previas a producción", "Operación, alertas y mantenimiento"],
            },
            "creative": {
                "advanced": ["Control de continuidad, accesibilidad y revisión editorial", "Pruebas de reproducción y consistencia de medios"],
                "production": ["Gestión de versiones y derechos de distribución", "Mastering y control técnico por destino", "Paquete de publicación y metadatos", "Archivo maestro y plan de revisiones"],
            },
        }
        phases = list(studio_data["workflow"])
        if scope == "prototype":
            phases = phases[:3]
        elif scope == "advanced":
            phases.extend(extra_phases[key]["advanced"])
        elif scope == "production":
            phases.extend(extra_phases[key]["advanced"])
            phases.extend(extra_phases[key]["production"])
        tasks = []
        previous = None
        for index, phase in enumerate(phases, 1):
            item = {"id": f"S{index:02d}", "name": phase,
                    "depends_on": [previous] if previous else [],
                    "acceptance": f"Entregable comprobable para: {phase.lower()}.",
                    "status": "proposed",
                    "deliverable": f"Evidencia o artefacto de {phase.lower()}.",
                    "quality_gate": "Revisión documentada antes de avanzar."}
            tasks.append(item); previous = item["id"]
        recommended = studio_data["templates"]
        text = goal.lower()
        if key == "game":
            if any(word in text for word in ("plataformas", "platformer", "saltar", "saltos")):
                primary_template = "html_canvas_platformer"
            elif any(word in text for word in ("aventura", "mazmorra", "top-down", "desplazamiento")):
                primary_template = "html_canvas_topdown"
            elif any(word in text for word in ("novela", "diálogo", "dialogo", "historia ramificada")):
                primary_template = "html_visual_novel"
            else:
                primary_template = "html_canvas_game"
        elif key == "app_web":
            primary_template = "fastapi_fullstack" if any(word in text for word in ("api", "backend", "servidor")) else "web_app_dashboard"
        else:
            primary_template = "creative_storyboard_pack"
        return {
            "studio": key, "name": studio_data["name"], "goal": goal.strip(),
            "platform": platform.strip() or "Por decidir", "engine": engine.strip() or "Recomendación automática según el alcance",
            "scope": scope, "recommended_template": primary_template,
            "alternative_templates": [item for item in recommended if item != primary_template][:4],
            "deliverables": list(studio_data["deliverables"]), "workflow": tasks,
            "recommended_tools": list(studio_data["skills"]),
            "quality_gates": ["requisitos cubiertos", "archivos organizados", "casos de error probados", "seguridad revisada", "exportación reproducible"],
            "warnings": ["El plan es una propuesta; no crea archivos ni ejecuta programas.",
                         "La ejecución de motores, herramientas externas o despliegues depende de que estén instalados y autorizados."],
            "next_step": f"Crea o selecciona un proyecto y aplica la plantilla {primary_template} para iniciar el trabajo.",
        }

    @staticmethod
    def _safe_scan(root: Path, max_files: int = 100, max_bytes: int = 2_000_000) -> tuple[list[tuple[str, str]], bool]:
        if isinstance(max_files, bool) or not isinstance(max_files, int) or not 1 <= max_files <= 1000:
            raise StudioError("max_files debe estar entre 1 y 1000.")
        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or not 1024 <= max_bytes <= 20_000_000:
            raise StudioError("max_bytes debe estar entre 1024 y 20000000.")
        root = Path(root)
        if root.is_symlink(): raise StudioError("La carpeta de proyecto no puede ser un enlace simbólico.")
        resolved = root.resolve(strict=True)
        if not resolved.is_dir(): raise StudioError("La ruta del proyecto no es una carpeta.")
        ignored = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build", ".godot"}
        accepted = {".html", ".htm", ".css", ".js", ".mjs", ".ts", ".tsx", ".jsx", ".py", ".gd", ".json", ".md", ".srt", ".csv", ".toml", ".yaml", ".yml", ".ini", ".txt", ".xml"}
        files=[]; total=0; truncated=False
        for current, directories, filenames in os.walk(resolved, topdown=True, followlinks=False):
            current_path=Path(current)
            directories[:] = [name for name in directories if name not in ignored and not (current_path/name).is_symlink()]
            for filename in sorted(filenames):
                path=current_path/filename
                if path.is_symlink() or path.suffix.lower() not in accepted: continue
                try:
                    actual=path.resolve(strict=True); actual.relative_to(resolved)
                    if not actual.is_file() or actual.stat().st_size > 300_000: continue
                    body=actual.read_text(encoding="utf-8",errors="replace")
                except (OSError,ValueError): continue
                if len(body.encode("utf-8")) + total > max_bytes or len(files) >= max_files:
                    truncated=True; return files,truncated
                files.append((actual.relative_to(resolved).as_posix(),body)); total += len(body.encode("utf-8"))
        return files,truncated

    @staticmethod
    def _hygiene_audit(files: list[tuple[str, str]], studio: str) -> dict[str, Any]:
        """Cross-studio project checks; static only and never executes imported code."""
        paths = {name.lower() for name, _ in files}
        findings: list[dict[str, str]] = []
        if not any(Path(name).name.lower() in {"readme.md", "readme.txt"} for name in paths):
            findings.append({"severity": "low", "code": "project_readme_missing",
                             "message": "Falta una guía README para explicar el proyecto y cómo validarlo."})
        test_markers = ("/tests/", "/test/", "test_", ".test.", ".spec.", "_test.")
        if not any(any(marker in f"/{name}" for marker in test_markers) for name in paths):
            findings.append({"severity": "medium", "code": "test_suite_not_detected",
                             "message": "No se detectó una carpeta o archivo de pruebas reconocible."})
        if studio in {"game", "app_web"}:
            manifests = {"package.json", "pyproject.toml", "requirements.txt", "project.godot",
                         "composer.json", "cargo.toml", "go.mod", "pom.xml", "build.gradle"}
            if not any(Path(name).name.lower() in manifests for name in paths):
                findings.append({"severity": "low", "code": "dependency_manifest_not_detected",
                                 "message": "No se detectó un manifiesto de dependencias o motor."})
        secret_patterns = (
            re.compile(r"(?i)\b(?:api[_-]?key|access[_-]?token|client[_-]?secret|password)\b\s*[:=]\s*[\"']?([A-Za-z0-9_./+=-]{18,})"),
            re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
            re.compile(r"(?i)\bgh[pousr]_[A-Za-z0-9]{30,}\b"),
        )
        placeholder = re.compile(r"(?i)(example|sample|changeme|change_me|replace_me|your[_ -]|<[^>]+>|xxx+|dummy|placeholder)")
        for relative, body in files:
            if Path(relative).name.lower() in {".env.example", "example.env"}:
                continue
            if placeholder.search(body[:2000]):
                # Skip the broad credential assignment scan for files dominated by
                # explicit example placeholders; dedicated secret tools remain available.
                lines = body.splitlines()
            else:
                lines = body.splitlines()
            for line_number, line in enumerate(lines[:5000], 1):
                if placeholder.search(line):
                    continue
                if any(pattern.search(line) for pattern in secret_patterns):
                    findings.append({"severity": "critical", "code": "possible_hardcoded_secret",
                                     "message": f"Posible secreto incrustado en {relative}, línea {line_number}; valor omitido."})
                    break
        weights = {"critical": 30, "high": 18, "medium": 8, "low": 3}
        score = max(0, 100 - sum(weights.get(item["severity"], 0) for item in findings))
        return {"score": score, "findings": findings[:50], "finding_count": len(findings),
                "executed": False, "scope": "static_project_hygiene"}

    def audit_project(self, project_id: str, studio: str) -> dict[str, Any]:
        key=str(studio or "").strip().lower()
        if key not in STUDIOS: raise StudioError("Estudio no reconocido.")
        root=self.projects.project_dir(project_id)
        if not root.is_dir(): raise KeyError("Proyecto no encontrado.")
        files,truncated=self._safe_scan(root)
        hygiene = self._hygiene_audit(files, key)
        if key == "game":
            game_audit = GameCodeAuditor.audit_project(root)
            game_audit["project_hygiene"] = hygiene
            return {"project_id":project_id,"studio":key,"audit":game_audit}
        findings=[]; by_ext={}; bytes_total=0
        for relative, body in files:
            suffix=Path(relative).suffix.lower(); by_ext[suffix]=by_ext.get(suffix,0)+1
            bytes_total += len(body.encode("utf-8"))
            lower=body.lower()
            if key == "app_web":
                if suffix in {".html", ".htm"}:
                    if "<html" in lower and re.search(r"<html(?![^>]*\blang=)",lower): findings.append({"file":relative,"severity":"medium","code":"html_lang_missing","message":"Falta lang en el elemento html."})
                    if "<meta name=\"viewport\"" not in lower and "name='viewport'" not in lower: findings.append({"file":relative,"severity":"medium","code":"viewport_missing","message":"Falta meta viewport."})
                    if re.search(r"<img\b(?![^>]*\balt=)[^>]*>",body,re.I): findings.append({"file":relative,"severity":"high","code":"image_alt_missing","message":"Hay imágenes sin alt."})
                    if re.search(r"<input\b(?![^>]*(?:aria-label|id=))[^>]*>",body,re.I): findings.append({"file":relative,"severity":"high","code":"input_label_missing","message":"Hay campos que pueden carecer de etiqueta accesible."})
                if suffix in {".js", ".mjs", ".ts", ".tsx", ".jsx"}:
                    if re.search(r"\beval\s*\(|new\s+Function\s*\(",body): findings.append({"file":relative,"severity":"high","code":"dynamic_code_execution","message":"Se detectó evaluación dinámica de código."})
                    if "innerhtml" in lower: findings.append({"file":relative,"severity":"medium","code":"innerhtml_review","message":"Revisa asignaciones de innerHTML y su procedencia."})
                if suffix == ".py":
                    if re.search(r"\beval\s*\(|\bexec\s*\(",body): findings.append({"file":relative,"severity":"high","code":"dynamic_code_execution","message":"Se detectó eval/exec."})
                    if "shell=true" in lower: findings.append({"file":relative,"severity":"high","code":"shell_true","message":"Se detectó shell=True."})
            else:
                if suffix in {".srt"} and not re.search(r"\d{2}:\d{2}:\d{2},\d{3}\s+-->\s+\d{2}:\d{2}:\d{2},\d{3}",body):
                    findings.append({"file":relative,"severity":"medium","code":"subtitle_timestamps_missing","message":"No se detectan marcas de tiempo SRT válidas."})
                if suffix in {".json"}:
                    try: parsed=__import__("json").loads(body)
                    except ValueError: findings.append({"file":relative,"severity":"high","code":"invalid_json","message":"JSON no válido."})
                    else:
                        if "license" not in body.lower() and "licencia" not in body.lower(): findings.append({"file":relative,"severity":"low","code":"asset_license_untracked","message":"Revisa si este manifiesto registra las licencias de recursos."})
        severity_weight={"critical":30,"high":18,"medium":8,"low":3}
        score=max(0,100-sum(severity_weight.get(item["severity"],0) for item in findings))
        return {"project_id":project_id,"studio":key,"files_scanned":len(files),"bytes_scanned":bytes_total,
                "files_by_extension":by_ext,"findings":findings[:100],"finding_count":len(findings),
                "score":score,"grade":"A" if score>=90 else "B" if score>=78 else "C" if score>=60 else "D" if score>=40 else "F",
                "truncated":truncated,"executed":False,"project_hygiene":hygiene,
                "limitations":["Análisis estático acotado; no ejecuta código ni medios.","Puede haber falsos positivos y falsos negativos.","La detección de secretos es heurística y no sustituye un escáner dedicado."]}
