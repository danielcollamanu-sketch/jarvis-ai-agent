from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class BestOfProfile:
    """Specialist processing profile inspired by the best AI for each task.

    Inspired by the ranking in the Short "La mejor IA para cada cosa"
    (Jose Siles): its winners (Claude, Perplexity, Replit, NotebookLM,
    Claude Code) are *references* whose strengths JARVIS-H applies inside
    its own pipeline. No external service is called by this router.
    """

    id: str
    label: str
    inspired_by: str
    grounding: str
    verification: str
    strengths: tuple[str, ...]
    processing_steps: tuple[str, ...]
    quality_checks: tuple[str, ...]
    signals: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "inspired_by": self.inspired_by,
            "grounding": self.grounding,
            "verification": self.verification,
            "strengths": list(self.strengths),
            "processing_steps": list(self.processing_steps),
            "quality_checks": list(self.quality_checks),
            "signals": list(self.signals),
        }


_PROFILES: dict[str, BestOfProfile] = {
    "investigacion": BestOfProfile(
        id="investigacion",
        label="Investigación con fuentes",
        inspired_by="Perplexity (ganadora en investigar)",
        grounding="web_or_local_sources_required",
        verification="rigorous",
        strengths=(
            "responder con fuentes y fechas, no de memoria",
            "sintetizar varias fuentes y declarar desacuerdos",
            "separar hechos, inferencias e incertidumbre",
            "citar solo URLs realmente recuperadas; nunca inventarlas",
        ),
        processing_steps=(
            "descomponer la pregunta en subpreguntas comprobables",
            "recuperar fuentes (búsqueda web o biblioteca local si están disponibles)",
            "construir fichas: título, fecha y qué afirma cada fuente",
            "sintetizar citando cada afirmación o marcándola como no verificada",
            "declarar huecos de información en vez de rellenarlos",
            "cerrar con 2-3 preguntas sugeridas para profundizar la investigación",
        ),
        quality_checks=("citations_present_or_declared_gap", "source_dates", "no_invented_urls", "uncertainty_declared", "follow_up_questions"),
    ),
    "apps_web": BestOfProfile(
        id="apps_web",
        label="Crear apps y webs",
        inspired_by="Replit (ganadora en crear apps y webs)",
        grounding="repo_workspace",
        verification="rigorous",
        strengths=(
            "ciclo completo construir → ejecutar → probar → iterar",
            "trabajar en un proyecto aislado con estructura clara",
            "verificar en tiempo de ejecución real, no por inspección",
            "entregar cómo ejecutar y qué se probó",
        ),
        processing_steps=(
            "concretar alcance, pantallas y datos",
            "crear la estructura del proyecto en su workspace",
            "implementar la porción vertical funcional",
            "ejecutar y probar en el entorno real y corregir",
            "entregar resumen, archivos y cómo ejecutarlo",
        ),
        quality_checks=("runnable_evidence", "scope_complete", "preview_or_run_instructions"),
    ),
    "codigo": BestOfProfile(
        id="codigo",
        label="Programación",
        inspired_by="Claude Code (ganadora en programar)",
        grounding="repo",
        verification="rigorous",
        strengths=(
            "leer el contexto del repo antes de tocar nada",
            "cambios mínimos y bien delimitados",
            "ejecutar tests/compilación y reportar la evidencia",
            "diffs claros: qué archivo cambió y por qué",
        ),
        processing_steps=(
            "leer los archivos relevantes y sus dependencias",
            "plan mínimo de cambio con criterios de aceptación",
            "editar solo lo necesario",
            "ejecutar tests o compilación y corregir fallos",
            "reportar archivos, pruebas ejecutadas y limitaciones",
        ),
        quality_checks=("tests_run_or_declared", "minimal_diff", "no_fake_execution", "edge_cases_named"),
    ),
    "estudio": BestOfProfile(
        id="estudio",
        label="Estudio desde tus fuentes",
        inspired_by="NotebookLM (ganadora en estudiar)",
        grounding="local_first",
        verification="rigorous",
        strengths=(
            "responder primero desde los documentos del usuario",
            "esquema-guía antes que respuesta suelta",
            "explicación progresiva con práctica y autoevaluación",
            "citar el fragmento fuente usado",
        ),
        processing_steps=(
            "recuperar fragmentos de la biblioteca local / documentos aportados",
            "responder con respaldo en esas fuentes o marcar el vacío",
            "organizar en esquema con definiciones",
            "cerrar con preguntas de autoevaluación y práctica graduada",
        ),
        quality_checks=("grounded_in_sources_or_flagged", "self_check_questions", "progressive_explanation"),
    ),
    "escritura": BestOfProfile(
        id="escritura",
        label="Escritura y redacción",
        inspired_by="Claude (ganadora en escribir)",
        grounding="none",
        verification="standard",
        strengths=(
            "prosa clara con tono sostenido de principio a fin",
            "estructura deliberada: apertura, desarrollo, cierre",
            "reescritura en pasadas: estructura → claridad → tono",
            "obedecer audiencia, registro y longitud pedidas",
        ),
        processing_steps=(
            "fijar audiencia, tono, formato y longitud",
            "borrador completo",
            "pasada de revisión: estructura, claridad y tono",
            "entregar la versión final lista para usar",
        ),
        quality_checks=("tone_consistency", "structure", "requested_length", "no_unrequested_filler"),
    ),
    "negocios": BestOfProfile(
        id="negocios",
        label="Negocio y monetización",
        inspired_by="Claude (ganadora en ganar dinero con IA)",
        grounding="none",
        verification="standard",
        strengths=(
            "definir oferta, cliente y problema en una frase",
            "números con supuestos explícitos, nunca ingresos garantizados",
            "validación barata antes de invertir",
            "riesgos y siguiente acción concreta",
        ),
        processing_steps=(
            "definir oferta, cliente y dolor que resuelve",
            "listar supuestos económicos (precio, canal, costes)",
            "proponer validación rápida y medible",
            "riesgos, límites y plan de acción de 7 días",
        ),
        quality_checks=("assumptions_explicit", "no_income_guarantees", "concrete_next_step"),
    ),
    "documentos": BestOfProfile(
        id="documentos",
        label="Análisis de documentos largos",
        inspired_by="Gemini (contexto amplio para devorar documentos sin atragantarse)",
        grounding="document_sections",
        verification="rigorous",
        strengths=(
            "recorrer documentos extensos por secciones sin perder el hilo",
            "sintetizar cruzando secciones y detectando contradicciones entre partes",
            "citar la sección exacta de cada afirmación importante",
            "declarar los huecos que el documento no cubre",
        ),
        processing_steps=(
            "dividir el documento en secciones con text_sections",
            "resumir y anotar cada sección con summarize_text",
            "sintetizar cruzando secciones y resolviendo contradicciones",
            "entregar síntesis con citas por sección y huecos declarados",
        ),
        quality_checks=("section_coverage", "cross_section_consistency", "cited_sections", "declared_gaps"),
    ),
    "general": BestOfProfile(
        id="general",
        label="General adaptativo",
        inspired_by="ChatGPT (bueno en casi todo, ganadora en ninguna)",
        grounding="adaptive",
        verification="standard",
        strengths=(
            "equilibrio entre conversación, análisis y ejecución",
            "adaptar profundidad y tono a la petición",
            "resolver en una sola respuesta cuando basta",
        ),
        processing_steps=(
            "clasificar la tarea y fijar el contrato de calidad",
            "recuperar contexto relevante y priorizarlo",
            "resolver con el pipeline adaptativo de JARVIS-H",
            "verificar contra los criterios antes de cerrar",
        ),
        quality_checks=("coverage", "consistency", "declared_limits"),
    ),
}

_KEYWORD_PATTERNS: dict[str, tuple[str, int]] = {
    "investigacion": (r"\b(investiga\w*|búsqueda|busca fuentes|buscar|fuentes|actualidad|noticias|última versión|recientes?|tendencias|deep research|estado del arte|qué está pasando)\b", 2),
    "apps_web": (r"\b(crea|construye|diseña|desarrolla|programa)\b[^.\n]{0,50}?\b(app|aplicación|página web|pagina web|sitio web|web|landing|prototipo)\b|\b(app|página web|pagina web|sitio web|landing page|web app)\b", 2),
    "codigo": (r"\b(programa\w*|código|codigo|bug|depura\w*|refactoriza\w*|arregla|corrige el error|error de|sintaxis|tests?|pruebas unitarias|python|javascript|typescript|función|script|api|sql)\b", 2),
    "estudio": (r"\b(estudia\w*|aprende\w*|examen|clase|tutor|ejercicio\w*|practica|enséñame|explícame|aprender|curso)\b|\b(mis documentos|mis archivos|mis notas|según mis|con mis documentos|en base a mis)\b", 2),
    "escritura": (r"\b(redacta\w*|reescrib\w*|escribe|escribir|mejora (este|el) texto|corrige (este|el) texto|correo formal|carta formal|discurso|ensayo)\b", 2),
    "negocios": (r"\b(negocio|dinero|ganar dinero|vender|ventas|ingresos|monetiz\w+|emprendimiento|emprende\w*|startup|clientes|oferta comercial|precios?|marketing|freelance)\b", 2),
    "documentos": (r"\b(documento largo|documentos largos|informe extenso|memoria anual|contrato largo|analiza (este|el) (documento|pdf|informe)|resume (este|el) (documento|informe)|tesis)\b", 2),
}

_CATEGORY_BOOSTS: dict[str, tuple[str, int]] = {
    "research": ("investigacion", 3),
    "coding": ("codigo", 3),
    "game_dev": ("codigo", 2),
    "technical": ("codigo", 2),
    "study": ("estudio", 3),
    "summary": ("estudio", 1),
    "creative": ("escritura", 2),
    "decision": ("negocios", 1),
    "reasoning": ("negocios", 1),
}

# Deterministic tie-breaking: build-a-web-app keeps the Replit loop even
# though it is also code; research wins ties because grounding matters most.
_PRIORITY = ("investigacion", "documentos", "apps_web", "codigo", "estudio", "escritura", "negocios")
_MIN_SCORE = 3


def _copy_with_signals(profile_id: str, signals: tuple[str, ...]) -> BestOfProfile:
    base = _PROFILES[profile_id]
    return BestOfProfile(
        id=base.id, label=base.label, inspired_by=base.inspired_by,
        grounding=base.grounding, verification=base.verification,
        strengths=base.strengths, processing_steps=base.processing_steps,
        quality_checks=base.quality_checks, signals=signals,
    )


def best_of_profile(message: str, cognitive: dict[str, Any] | None = None,
                    task_type: str = "") -> BestOfProfile:
    """Route a request to the specialist profile that fits it best.

    Deterministic and inspectable: keyword hits plus the cognitive
    classification vote; below the minimum score the adaptive general
    profile applies (the video's all-rounder). Pure function, no I/O.
    """
    text = str(message or "").lower()
    scores: dict[str, int] = {}
    signals: dict[str, list[str]] = {}

    for domain, (pattern, weight) in _KEYWORD_PATTERNS.items():
        hits = re.findall(pattern, text, re.I)
        if hits:
            scores[domain] = scores.get(domain, 0) + weight * min(len(hits), 3)
            flat = [hit if isinstance(hit, str) else " ".join(hit) for hit in hits]
            signals.setdefault(domain, []).extend(f"keyword:{hit.strip()}" for hit in flat[:3])

    hints: list[str] = []
    if isinstance(cognitive, dict):
        category = str(cognitive.get("category") or "")
        if category:
            hints.append(category)
        for secondary in cognitive.get("secondary_categories") or []:
            hints.append(str(secondary))
    effective_task = str(task_type or "").lower()
    if effective_task:
        hints.append(effective_task)
    for hint in hints:
        boost = _CATEGORY_BOOSTS.get(hint)
        if boost:
            domain, weight = boost
            scores[domain] = scores.get(domain, 0) + weight
            signals.setdefault(domain, []).append(f"categoria:{hint}")

    # Grounding in the user's own documents is the NotebookLM trait: it
    # outranks generic "explain to me" study wording.
    if re.search(r"\b(mis documentos|mis archivos|mis notas|según mis|con mis documentos|en base a mis)\b", text):
        scores["estudio"] = scores.get("estudio", 0) + 2
        signals.setdefault("estudio", []).append("grounding:documentos_propios")

    # Long-document work is its own specialist (Gemini lesson): an explicit
    # long-document request outranks generic study/writing wording.
    if re.search(r"\b(documento largo|documentos largos|informe extenso|memoria anual|contrato largo|analiza (este|el) (documento|pdf|informe)|resume (este|el) (documento|informe))\b", text):
        scores["documentos"] = scores.get("documentos", 0) + 4
        signals.setdefault("documentos", []).append("grounding:documento_extenso")

    best_id = "general"
    best_score = _MIN_SCORE - 1
    for domain in _PRIORITY:
        if scores.get(domain, 0) > best_score:
            best_id, best_score = domain, scores[domain]
    found = tuple(dict.fromkeys(signals.get(best_id, ())))
    return _copy_with_signals(best_id, found)


def best_of_brief(profile: BestOfProfile) -> str:
    """Compact prompt section applying the profile inside JARVIS-H."""
    if profile.id == "general":
        return (
            "MEJOR IA PARA ESTA TAREA — General adaptativo (referencia: ChatGPT, "
            "buena en casi todo): aplica el pipeline adaptativo habitual de JARVIS-H "
            "con contexto priorizado y verificación según la complejidad."
        )
    steps = " → ".join(profile.processing_steps)
    checks = ", ".join(profile.quality_checks)
    signals = ", ".join(profile.signals) or "inferida por la tarea"
    return (
        f"MEJOR IA PARA ESTA TAREA — {profile.label} (cualidades de referencia: "
        f"{profile.inspired_by}; no se llama a ese servicio externo, se aplican sus "
        f"fortalezas dentro de JARVIS-H):\n"
        f"- Fortalezas a aplicar: {'; '.join(profile.strengths)}.\n"
        f"- Procesamiento: {steps}.\n"
        f"- Fundamento: {profile.grounding}; verificación: {profile.verification}; "
        f"controles de calidad: {checks}.\n"
        f"- Señales que activaron este perfil: {signals}."
    )
