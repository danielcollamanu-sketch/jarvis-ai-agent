from __future__ import annotations

import re
import os
from pathlib import Path
from typing import Any


class GameAuditError(ValueError):
    """Raised when a game-code audit request is malformed or too large."""


class GameCodeAuditor:
    """Bounded static checks for common game-loop, input, lifecycle and safety issues.

    This analyzer never executes project code and does not claim to prove that a game
    works. Its findings are heuristics intended to help JARVIS plan a useful next fix.
    """

    MAX_SOURCE_CHARS = 100_000
    ENGINES = {"auto", "html_canvas", "javascript", "pygame", "godot", "generic"}

    @classmethod
    def audit(cls, source: str, engine: str = "auto") -> dict[str, Any]:
        if not isinstance(source, str) or not source.strip():
            raise GameAuditError("El código del juego está vacío.")
        if len(source) > cls.MAX_SOURCE_CHARS:
            raise GameAuditError("El código supera el límite de 100 000 caracteres.")
        if not isinstance(engine, str) or engine not in cls.ENGINES:
            raise GameAuditError("Motor no admitido. Usa auto, html_canvas, javascript, pygame, godot o generic.")

        code = source
        lowered = code.lower()
        detected = engine
        if detected == "auto":
            if "pygame" in lowered or "pygame." in lowered:
                detected = "pygame"
            elif "extends node" in lowered or "extends characterbody" in lowered or "@export" in lowered:
                detected = "godot"
            elif "requestanimationframe" in lowered or "getcontext('2d')" in lowered or 'getcontext("2d")' in lowered:
                detected = "html_canvas"
            elif re.search(r"\b(function|const|let)\s+\w+", code):
                detected = "javascript"
            else:
                detected = "generic"

        findings: list[dict[str, str]] = []

        def add(severity: str, code_id: str, message: str, recommendation: str) -> None:
            findings.append({"severity": severity, "code": code_id,
                             "message": message, "recommendation": recommendation})

        # Cross-engine dangerous constructs: static detection only.
        if re.search(r"\b(eval|exec)\s*\(|new\s+Function\s*\(", code, re.I):
            add("critical", "dynamic_code_execution", "Se detectó ejecución dinámica de código.",
                "Elimina eval/exec/Function y usa datos declarativos y funciones explícitas.")
        if re.search(r"subprocess\.(?:run|Popen|call)\s*\([^\n]{0,300}shell\s*=\s*True", code, re.I):
            add("critical", "shell_execution", "El código construye un proceso con shell=True.",
                "Evita shell=True; usa argumentos separados, rutas permitidas y permisos explícitos.")

        if detected in {"html_canvas", "javascript"}:
            has_loop = bool(re.search(r"requestAnimationFrame\s*\(|setInterval\s*\(", code))
            if not has_loop:
                add("high", "missing_game_loop", "No se detectó un bucle de actualización/renderizado habitual.",
                    "Implementa un bucle estable con requestAnimationFrame y separa update(dt) de draw().")
            if has_loop and not re.search(r"\b(dt|delta|deltaTime|elapsed)\b", code, re.I):
                add("medium", "frame_rate_dependent", "El bucle no parece usar delta time.",
                    "Multiplica movimiento y animaciones por delta time para evitar depender de los FPS.")
            if has_loop and not re.search(r"Math\.min\s*\(|Math\.max\s*\(|clamp", code, re.I):
                add("low", "unbounded_frame_delta", "No se encontró un límite visible para saltos de tiempo.",
                    "Limita delta time tras pausas o cambios de pestaña para evitar teletransportes.")
            if not re.search(r"addEventListener\s*\(\s*['\"]key(?:down|up)", code, re.I):
                add("medium", "keyboard_input_missing", "No se detectó gestión de teclado.",
                    "Añade controles con keydown/keyup y documenta las teclas admitidas.")
            if not re.search(r"pointer|touch|coarse|ontouch|touchstart", code, re.I):
                add("low", "touch_input_missing", "No se detectó entrada táctil o alternativa móvil.",
                    "Añade Pointer Events o controles táctiles para móviles, si la plataforma los requiere.")
            if "canvas" in lowered and not re.search(r"resize|devicepixelratio|aspect-ratio|viewport", code, re.I):
                add("low", "canvas_responsive_missing", "El canvas no parece adaptarse a distintos tamaños de pantalla.",
                    "Conserva la relación de aspecto y escala el lienzo al tamaño disponible.")
            if re.search(r"\.innerHTML\s*=", code):
                add("medium", "unsafe_html_sink", "Se encontró una asignación a innerHTML.",
                    "Usa textContent o nodos DOM creados explícitamente para datos del jugador.")
            if not re.search(r"(?:restart|reset|reiniciar|reinicio)", code, re.I):
                add("low", "restart_flow_missing", "No se detectó una ruta clara para reiniciar la partida.",
                    "Añade una función de reinicio que restaure puntuación, estado y entidades.")

        elif detected == "pygame":
            checks = (
                (r"pygame\.event\.get\s*\(", "high", "event_loop_missing", "No se detecta lectura de eventos de ventana.", "Procesa pygame.event.get() y atiende QUIT en cada iteración."),
                (r"clock\.tick\s*\(", "medium", "frame_cap_missing", "No se detecta limitación de FPS.", "Usa Clock.tick() y un objetivo de FPS definido."),
                (r"pygame\.quit\s*\(", "medium", "shutdown_missing", "No se detecta cierre de Pygame.", "Asegura pygame.quit() al salir, incluso si ocurre un error."),
                (r"\b(dt|delta|elapsed)\b", "low", "delta_time_missing", "No se detecta delta time.", "Usa el tiempo entre fotogramas para movimiento independiente de FPS."),
            )
            for pattern, severity, code_id, message, recommendation in checks:
                if not re.search(pattern, code, re.I):
                    add(severity, code_id, message, recommendation)
            if "pygame.init" not in lowered:
                add("high", "pygame_init_missing", "No se detecta pygame.init().", "Inicializa Pygame antes de crear la ventana y recursos.")
            if "try:" not in code or "finally:" not in code:
                add("low", "cleanup_not_guarded", "El cierre no parece estar protegido por finally.",
                    "Cierra recursos en finally para que la ventana no quede colgada si ocurre una excepción.")

        elif detected == "godot":
            if not re.search(r"func\s+_(?:physics_process|process)\s*\(", code):
                add("high", "godot_loop_missing", "No se detecta _process o _physics_process.",
                    "Usa _physics_process(delta) para movimiento físico y colisiones.")
            if not re.search(r"\bInput\.", code):
                add("medium", "godot_input_missing", "No se detecta lectura de entrada del jugador.",
                    "Define acciones en Input Map y lee Input.get_vector() o Input.is_action_pressed().")
            if not re.search(r"\b(delta|velocity)\b", code):
                add("medium", "godot_delta_missing", "No se detecta movimiento basado en delta o velocity.",
                    "Usa delta en Node2D o velocity/move_and_slide() en CharacterBody2D.")
            if "move_and_slide" not in lowered and "queue_redraw" not in lowered and "_draw" not in lowered:
                add("low", "godot_render_or_physics_missing", "No se aprecia una ruta de movimiento/renderizado.",
                    "Implementa movimiento en CharacterBody2D o una rutina _draw() apropiada.")

        score = 100
        weights = {"critical": 35, "high": 20, "medium": 10, "low": 4}
        for finding in findings:
            score -= weights.get(finding["severity"], 0)
        score = max(0, score)
        return {
            "engine": detected,
            "score": score,
            "grade": "A" if score >= 90 else "B" if score >= 78 else "C" if score >= 60 else "D" if score >= 40 else "F",
            "finding_count": len(findings),
            "findings": findings[:40],
            "executed": False,
            "limitations": ["Análisis estático heurístico; no ejecuta el juego ni prueba su jugabilidad.",
                            "El resultado depende del fragmento proporcionado y puede contener falsos positivos."],
        }
    @classmethod
    def audit_project(cls, project_root: str | Path, *, max_files: int = 30, max_total_chars: int = 300_000) -> dict[str, Any]:
        """Audit game source files inside one already-authorized project directory.

        Symlinks are ignored, resolved paths must remain inside the project root, and
        file-count/size limits bound the work. Project code is read as data and never run.
        """
        try:
            max_files = max(1, min(int(max_files), 50))
            max_total_chars = max(1_000, min(int(max_total_chars), 500_000))
        except (TypeError, ValueError, OverflowError) as exc:
            raise GameAuditError("Los límites de auditoría deben ser enteros válidos.") from exc
        root = Path(project_root)
        if root.is_symlink():
            raise GameAuditError("La raíz del proyecto no puede ser un enlace simbólico.")
        try:
            resolved_root = root.resolve(strict=True)
        except OSError as exc:
            raise GameAuditError("No se pudo resolver la carpeta del proyecto.") from exc
        if not resolved_root.is_dir():
            raise GameAuditError("La ruta del proyecto no es una carpeta.")

        allowed_suffixes = {".html", ".htm", ".js", ".mjs", ".cjs", ".py", ".gd"}
        ignored_dirs = {".git", ".venv", "venv", "node_modules", "__pycache__", ".godot", "build", "dist"}
        results: list[dict[str, Any]] = []
        total_chars = 0
        truncated = False
        for current, directories, filenames in os.walk(resolved_root, topdown=True, followlinks=False):
            current_path = Path(current)
            directories[:] = [name for name in directories
                               if name not in ignored_dirs and not (current_path / name).is_symlink()]
            for filename in sorted(filenames):
                source_path = current_path / filename
                if source_path.suffix.lower() not in allowed_suffixes or source_path.is_symlink():
                    continue
                try:
                    resolved = source_path.resolve(strict=True)
                    resolved.relative_to(resolved_root)
                    if not resolved.is_file() or resolved.stat().st_size > cls.MAX_SOURCE_CHARS * 4:
                        continue
                    source = resolved.read_text(encoding="utf-8", errors="replace")
                except (OSError, ValueError):
                    continue
                if not source.strip():
                    continue
                if len(results) >= max_files or total_chars + len(source) > max_total_chars:
                    truncated = True
                    break
                total_chars += len(source)
                suffix = resolved.suffix.lower()
                engine = {".gd": "godot", ".py": "pygame" if "pygame" in source.lower() else "generic",
                          ".html": "html_canvas"}.get(suffix, "javascript")
                try:
                    report = cls.audit(source, engine)
                except GameAuditError:
                    continue
                relative = resolved.relative_to(resolved_root).as_posix()
                report["file"] = relative
                results.append(report)
            if truncated:
                break

        scores = [int(item["score"]) for item in results]
        average = round(sum(scores) / len(scores)) if scores else None
        combined_findings = [
            {"file": item["file"], **finding}
            for item in results for finding in item.get("findings", [])
        ][:120]
        return {
            "files_scanned": len(results), "total_chars_scanned": total_chars,
            "average_score": average,
            "grade": "N/A" if average is None else "A" if average >= 90 else "B" if average >= 78 else "C" if average >= 60 else "D" if average >= 40 else "F",
            "finding_count": sum(int(item.get("finding_count", 0)) for item in results),
            "findings": combined_findings, "files": results,
            "truncated": truncated, "executed": False,
            "limitations": ["Análisis estático heurístico; no ejecuta el juego ni valida su jugabilidad.",
                            "Puede haber falsos positivos y falsos negativos; ejecuta pruebas en el motor objetivo."],
        }

