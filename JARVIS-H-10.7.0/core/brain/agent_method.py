"""Folder-agent method (video: create your first AI agent in 15 minutes).

The method: an agent lives in a folder with four working spaces —
`contexto/` (how things work here), `habilidades/` (step-by-step recipes
called skills), `memoria/` (what was learned) and `proyectos/` (one
subfolder per case/project) — governed by an `AGENTS.md` manual whose two
golden rules are: *if information is missing, ask instead of guessing* and
*take notes on anything useful to remember*. You first do the task manually,
correcting with criteria («always apply this»); those criteria are noted in
memory and then consolidated into an ordered skill so the agent does it
right the first time next time. The same folder is reusable in any tool.

JARVIS-H already owns the backing stores (knowledge vault, memory DB,
skills registry, projects). This module adds the *method layer* on top:
per-agent workspaces under `data/agent_workspaces/<slug>/` with a manual,
a criteria memory, skill recipes as ordered markdown, and per-project
context folders — plus deterministic helpers to extract criteria from a
correction and consolidate them into a skill. No LLM call is made here;
when a model is available it may refine the drafts, but the storage and
loading contract works without one. Loading for prompts is read-only and
failure-safe (missing files simply contribute no context).
"""
from __future__ import annotations

import os
import re
import unicodedata
from datetime import date
from pathlib import Path
from typing import Any

from core.settings import PROJECT_ROOT

GLOBAL_SLUG = "_global"
FOLDERS = ("contexto", "habilidades", "memoria", "proyectos")
MANUAL_NAME = "AGENTS.md"
CRITERIA_NAME = "criterios.md"
MAX_MANUAL_CHARS = 20000

GOLDEN_RULES_TEXT = """## Reglas de oro
1. Si falta información necesaria, pregunta en vez de inventar. Declara los supuestos en lugar de presentarlos como hechos.
2. Toma nota de todo criterio útil que diga el usuario («siempre…», «nunca…») y aplícalo en adelante.
3. Distingue hechos, inferencias y supuestos; cita la fuente (URL o documento local) de las afirmaciones importantes.
4. No afirmes haber ejecutado, buscado ni verificado algo que no hayas hecho realmente."""

_CRITERION_MARKERS = re.compile(
    r"\b(siempre|nunca|jam[aá]s|debe|debes|hay que|tienes que|criterio|regla|"
    r"recuerda|ten en cuenta|a partir de ahora|en adelante|no incluyas|no excluyas|"
    r"no olvides|no separes|no mezcles|separa por|agrupa por|ordena por|prioriza|"
    r"evita|utiliza siempre|usa siempre|mant[eé]n|mantener|always|never|must|"
    r"remember|from now on|make sure|de ahora en adelante)\b", re.I)
_IMPERATIVE_NO = re.compile(r"^\s*no\s+\w+", re.I)
_NOT_CRITERION = re.compile(
    r"^\s*no\s+(pude|puedo|tengo|s[eé]|hay|est[aá]|fue|es|quiero|entiendo)\b", re.I)


# --------------------------------------------------------------------- paths

def base_dir(base: str | Path | None = None) -> Path:
    if base:
        return Path(base)
    env = os.environ.get("JARVIS_AGENT_WORKSPACES_DIR", "").strip()
    if env:
        return Path(env)
    return PROJECT_ROOT / "data" / "agent_workspaces"


def slugify(text: str, fallback: str = "general") -> str:
    raw = str(text or "").strip().lower()
    if raw.strip("_") == "global":
        return GLOBAL_SLUG
    normalized = unicodedata.normalize("NFKD", raw)
    ascii_text = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")[:48].strip("-")
    return slug or fallback


def workspace_path(slug: str, base: str | Path | None = None) -> Path:
    return base_dir(base) / slugify(slug)


def default_manual(slug: str) -> str:
    return f"""# AGENTS.md — Manual del agente JARVIS-H ({slug})

Eres JARVIS-H, el asistente personal del usuario. Este manual es tu
identidad y tu forma de trabajar; el usuario puede editarlo y se aplica
en cada conversación, como las instrucciones permanentes de un proyecto.

## Cómo trabajas (método carpeta-agente)
- `contexto/`: cómo funcionan las cosas aquí (tarifas, criterios, documentos base). En JARVIS-H se complementa con la biblioteca local.
- `habilidades/`: recetas comprobadas paso a paso. Cada habilidad es un `SKILL.md` con criterios obligatorios ordenados; síguelas tal cual.
- `memoria/`: criterios aprendidos de las correcciones del usuario (`criterios.md`); se aplican siempre.
- `proyectos/`: una subcarpeta por caso con su información propia; lee el contexto del proyecto antes de trabajar en él.

GOLDEN_MARKER
## Seguridad
- Nunca guardes contraseñas, claves ni datos bancarios.
- Pide confirmación antes de acciones externas o irreversibles.
- Si una herramienta falla, dilo; no disimules el fallo con texto inventado.

## Criterios permanentes del usuario
_(Edita esta sección o usa el panel «lo que la IA quiere aprender» para agregar criterios.)_
""".replace("GOLDEN_MARKER", GOLDEN_RULES_TEXT)


# ------------------------------------------------------------------- ensure

def ensure_workspace(slug: str = "general", base: str | Path | None = None) -> dict[str, Any]:
    """Create the four folders + AGENTS.md if missing. Never overwrites edits."""
    root = workspace_path(slug, base)
    created: list[str] = []
    for folder in FOLDERS:
        path = root / folder
        if not path.exists():
            path.mkdir(parents=True, exist_ok=True)
            created.append(folder)
    manual = root / MANUAL_NAME
    manual_created = False
    if not manual.exists():
        manual.parent.mkdir(parents=True, exist_ok=True)
        manual.write_text(default_manual(root.name), encoding="utf-8")
        manual_created = True
    criteria = root / "memoria" / CRITERIA_NAME
    if not criteria.exists():
        criteria.write_text(
            "# Memoria de criterios aprendidos\n\n"
            "Criterios enunciados por el usuario durante correcciones; se aplican siempre.\n",
            encoding="utf-8")
    return {"slug": root.name, "path": str(root), "created_folders": created,
            "manual_created": manual_created, **workspace_summary(root.name, base)}


def workspace_summary(slug: str, base: str | Path | None = None) -> dict[str, Any]:
    root = workspace_path(slug, base)
    manual = root / MANUAL_NAME

    def names(folder: str) -> list[str]:
        path = root / folder
        if not path.is_dir():
            return []
        return sorted(p.name for p in path.iterdir() if p.is_dir())

    criteria_file = root / "memoria" / CRITERIA_NAME
    criteria_count = 0
    if criteria_file.exists():
        criteria_count = sum(1 for line in criteria_file.read_text(encoding="utf-8", errors="ignore").splitlines()
                             if line.startswith("- ["))
    return {
        "slug": root.name,
        "exists": root.exists(),
        "has_manual": manual.exists(),
        "manual_chars": len(manual.read_text(encoding="utf-8", errors="ignore")) if manual.exists() else 0,
        "criteria_count": criteria_count,
        "skills": names("habilidades"),
        "projects": names("proyectos"),
        "folders": {folder: (root / folder).is_dir() for folder in FOLDERS},
    }


def list_workspaces(base: str | Path | None = None) -> dict[str, Any]:
    root_base = base_dir(base)
    workspaces: list[dict[str, Any]] = []
    if root_base.is_dir():
        for path in sorted(p for p in root_base.iterdir() if p.is_dir()):
            workspaces.append(workspace_summary(path.name, base))
    return {"base": str(root_base), "workspaces": workspaces}


# ------------------------------------------------------------------- manual

def read_manual(slug: str = GLOBAL_SLUG, base: str | Path | None = None) -> str | None:
    manual = workspace_path(slug, base) / MANUAL_NAME
    if not manual.exists():
        return None
    return manual.read_text(encoding="utf-8", errors="ignore")


def save_manual(slug: str, content: str, base: str | Path | None = None) -> dict[str, Any]:
    text = str(content or "")
    if len(text) > MAX_MANUAL_CHARS:
        raise ValueError(f"El manual supera el máximo de {MAX_MANUAL_CHARS} caracteres.")
    ensure_workspace(slug, base)
    root = workspace_path(slug, base)
    (root / MANUAL_NAME).write_text(text, encoding="utf-8")
    return {"slug": root.name, "chars": len(text), "saved": True}


def load_manual_excerpt(slug: str = GLOBAL_SLUG, base: str | Path | None = None,
                        max_chars: int = 3000) -> str:
    text = read_manual(slug, base)
    if not text:
        return ""
    text = text.strip()
    return text[:max_chars]


def load_criteria(slug: str = GLOBAL_SLUG, base: str | Path | None = None,
                  max_chars: int = 1500) -> str:
    path = workspace_path(slug, base) / "memoria" / CRITERIA_NAME
    if not path.exists():
        return ""
    lines = [line for line in path.read_text(encoding="utf-8", errors="ignore").splitlines()
             if line.startswith("- [")]
    if not lines:
        return ""
    tail: list[str] = []
    total = 0
    for line in reversed(lines):
        total += len(line) + 1
        if total > max_chars and tail:
            break
        tail.append(line)
    return "\n".join(reversed(tail))


def load_project_context(message: str, base: str | Path | None = None,
                         max_chars: int = 3000) -> tuple[str, str]:
    """If the message names an existing workspace/project, pack its context."""
    root_base = base_dir(base)
    if not root_base.is_dir():
        return "", ""
    decomposed = unicodedata.normalize("NFKD", str(message or "").lower())
    text = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    candidates = sorted((p for p in root_base.iterdir() if p.is_dir() and p.name != GLOBAL_SLUG),
                        key=lambda p: len(p.name), reverse=True)
    for path in candidates:
        variants = {path.name, path.name.replace("-", " ")}
        if not any(variant in text for variant in variants):
            continue
        chunks: list[str] = []
        manual = path / MANUAL_NAME
        if manual.exists():
            chunks.append(manual.read_text(encoding="utf-8", errors="ignore")[:2000])
        contexto = path / "contexto"
        if contexto.is_dir():
            for file in sorted(contexto.iterdir()):
                if file.is_file() and file.suffix.lower() in {".md", ".txt"}:
                    chunks.append(file.read_text(encoding="utf-8", errors="ignore"))
        combined = "\n\n".join(chunk.strip() for chunk in chunks if chunk.strip())
        if combined:
            return path.name, combined[:max_chars]
    return "", ""


# ------------------------------------------------------- criteria -> skills

def _clean_sentence(sentence: str) -> str:
    cleaned = sentence.strip().strip("\"«»")
    cleaned = re.sub(r"^[-*•]\s*", "", cleaned)
    cleaned = re.sub(r"^\d{1,3}[.)]\s*", "", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def extract_criteria(text: str, max_items: int = 12) -> list[str]:
    """Deterministically mine criterion-like sentences from a correction."""
    found: list[str] = []
    seen: set[str] = set()
    parts = re.split(r"(?<=[.!?])\s+|\n+", str(text or ""))
    for part in parts:
        sentence = _clean_sentence(part)
        if len(sentence) < 12 or len(sentence) > 500:
            continue
        is_criterion = bool(_CRITERION_MARKERS.search(sentence))
        if not is_criterion and _IMPERATIVE_NO.match(sentence) and not _NOT_CRITERION.match(sentence):
            is_criterion = True
        if not is_criterion:
            continue
        key = re.sub(r"\s+", " ", sentence.lower()).strip(" .")
        if key in seen:
            continue
        seen.add(key)
        found.append(sentence.rstrip("."))
        if len(found) >= max_items:
            break
    return found


def append_criteria(slug: str, criteria: list[str], base: str | Path | None = None) -> dict[str, Any]:
    ensure_workspace(slug, base)
    path = workspace_path(slug, base) / "memoria" / CRITERIA_NAME
    existing = path.read_text(encoding="utf-8", errors="ignore").lower()
    today = date.today().isoformat()
    added: list[str] = []
    for criterion in criteria:
        clean = _clean_sentence(str(criterion))
        if not clean:
            continue
        if clean.lower()[:80] in existing:
            continue
        added.append(clean)
    if added:
        with path.open("a", encoding="utf-8") as handle:
            for clean in added:
                handle.write(f"- [{today}] {clean}\n")
    return {"slug": slugify(slug), "added": len(added), "criteria": added,
            "total_count": workspace_summary(slug, base)["criteria_count"]}


def consolidate_skill(workspace_slug: str, name: str, objective: str = "",
                      criteria: list[str] | None = None, steps: list[str] | None = None,
                      base: str | Path | None = None) -> dict[str, Any]:
    """Write (or revise) an ordered SKILL.md recipe inside the workspace."""
    ensure_workspace(workspace_slug, base)
    skill_slug = slugify(name, fallback="habilidad")
    skill_dir = workspace_path(workspace_slug, base) / "habilidades" / skill_slug
    skill_dir.mkdir(parents=True, exist_ok=True)
    skill_file = skill_dir / "SKILL.md"
    clean_criteria = [_clean_sentence(str(c)) for c in (criteria or [])]
    clean_criteria = [c for c in clean_criteria if c]
    if not skill_file.exists():
        procedure = [s.strip() for s in (steps or []) if str(s).strip()] or [
            "Lee `AGENTS.md` y, si existe, la carpeta del proyecto en `proyectos/`.",
            "Reúne el contexto necesario de `contexto/` antes de trabajar.",
            "Aplica los criterios obligatorios en orden; si falta un dato, pregunta en vez de inventar.",
            "Entrega el resultado y anota cualquier criterio nuevo en `memoria/criterios.md`.",
        ]
        lines = [
            f"# Habilidad: {name}", "",
            "## Objetivo", objective.strip() or "(describe aquí el objetivo de esta habilidad)", "",
            "## Cuándo usarla",
            "Cuando el usuario pida una tarea de este tipo; sigue este procedimiento tal cual.", "",
            "## Criterios obligatorios",
        ]
        lines += [f"{i}. {c}" for i, c in enumerate(clean_criteria, 1)] or ["1. (sin criterios consolidados todavía)"]
        lines += ["", "## Procedimiento"]
        lines += [f"{i}. {s}" for i, s in enumerate(procedure, 1)]
        lines += ["", "## Al terminar",
                  "- Anota en `memoria/criterios.md` cualquier criterio nuevo que haya aparecido.", ""]
        skill_file.write_text("\n".join(lines), encoding="utf-8")
        return {"slug": skill_slug, "name": name, "path": str(skill_file),
                "created": True, "revised": False, "criteria_applied": len(clean_criteria)}
    existing = skill_file.read_text(encoding="utf-8", errors="ignore")
    fresh = [c for c in clean_criteria if c.lower()[:80] not in existing.lower()]
    if fresh:
        today = date.today().isoformat()
        revision = [f"\n## Revisión {today}", *[f"- {c}" for c in fresh], ""]
        with skill_file.open("a", encoding="utf-8") as handle:
            handle.write("\n".join(revision))
    return {"slug": skill_slug, "name": name, "path": str(skill_file),
            "created": False, "revised": bool(fresh), "criteria_applied": len(fresh)}


def learn_correction(workspace_slug: str, correction: str, skill_name: str | None = None,
                     objective: str = "", base: str | Path | None = None) -> dict[str, Any]:
    """Video step 2→3 in one call: note criteria, optionally version a skill."""
    extracted = extract_criteria(correction)
    appended = append_criteria(workspace_slug, extracted, base) if extracted else {
        "slug": slugify(workspace_slug), "added": 0, "criteria": [], "total_count": 0}
    skill = None
    if skill_name and extracted:
        skill = consolidate_skill(workspace_slug, skill_name, objective=objective,
                                  criteria=extracted, base=base)
    return {"criteria_extracted": len(extracted), "criteria_added": appended["added"],
            "criteria": extracted, "skill": skill}
