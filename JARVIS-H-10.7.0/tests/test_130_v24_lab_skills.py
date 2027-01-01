"""v24: metodo de laboratorio integrado como habilidades puras
(deep_task_scaffold, memory_recall_rank), directiva de criterios de
aceptacion/evidencia en prompt_craft para tareas multiparte, y modo
--check (dry-run) del reconstructor. Conteos: 238 total / 236 seguras."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from core.brain.prompt_craft import craft_prompt_profile
from core.brain.tools import SAFE_AGENT_SKILLS
from core.skills import v24_tools
from core.skills.registry import SkillRegistry

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")
RECONSTRUCTOR = ROOT / "tools" / "reconstruir_jarvis.py"


@pytest.fixture(scope="module")
def registry():
    return SkillRegistry()


# ---------------------------------------------------------------- counts/tools

def test_counts_190_188(registry):
    assert len(registry.list_skills()) == 268
    assert len(SAFE_AGENT_SKILLS) == 266
    for skill_id in ("deep_task_scaffold", "memory_recall_rank"):
        assert skill_id in SAFE_AGENT_SKILLS


def test_v24_skills_registered_with_hints(registry):
    by_id = {s["id"]: s for s in registry.list_skills()}
    for skill_id in ("deep_task_scaffold", "memory_recall_rank"):
        assert skill_id in by_id
        hint = json.loads(by_id[skill_id]["input_hint"])
        assert isinstance(hint, dict) and hint
        assert "calcul" not in by_id[skill_id]["description"].lower()


# ------------------------------------------------------------ deep_task_scaffold

def test_scaffold_four_stages_criteria_and_notes():
    out = v24_tools.deep_task_scaffold({
        "objective": "Disena el juego y sus pruebas de aceptacion",
        "context": "Cliente casual; debe correr en el navegador.",
        "notes": [
            {"id": 1, "text": "Para el juego, priorizar HTML5 sin dependencias."},
            {"id": 2, "text": "El cliente prefiere tonos morados en la interfaz."},
        ],
    })
    assert [s["name"] for s in out["stages"]] == ["plan", "draft", "review", "final"]
    assert "Define entregable" in out["stages"][0]["prompt"]
    assert "Elabora el entregable" in out["stages"][1]["prompt"]
    assert "Contrasta el borrador" in out["stages"][2]["prompt"]
    assert "versión corregida" in out["stages"][3]["prompt"]
    criteria = out["acceptance_criteria"]
    assert any("usable tal cual" in c for c in criteria)
    assert any("comprobables" in c for c in criteria)
    assert any("evidencia, inferencias" in c for c in criteria)
    assert out["evidence_labels"] == ["evidencia", "inferencia", "dato faltante"]
    assert out["relevant_notes"][0]["id"] == 1
    assert len(out["limits"]) == 3


def test_scaffold_alias_and_generic_criteria_only():
    out = v24_tools.deep_task_scaffold({"objetivo": "Resume este tema para mi"})
    assert out["objective"] == "Resume este tema para mi"
    assert len(out["acceptance_criteria"]) == 3  # solo las genericas
    assert out["relevant_notes"] == []


def test_scaffold_invalid_inputs():
    with pytest.raises(ValueError):
        v24_tools.deep_task_scaffold({})
    with pytest.raises(ValueError):
        v24_tools.deep_task_scaffold({"objective": "x", "context": 123})
    with pytest.raises(ValueError):
        v24_tools.deep_task_scaffold({"objective": "x", "notes": [42]})
    with pytest.raises(ValueError):
        v24_tools.deep_task_scaffold({"objective": "x", "notes": ["n"] * 51})


# ------------------------------------------------------------- memory_recall_rank

def test_memory_recall_ranking_and_limit():
    out = v24_tools.memory_recall_rank({
        "objective": "disena el juego HTML5",
        "notes": [
            {"id": 1, "text": "Para el juego, priorizar HTML5 sin dependencias."},
            {"id": 2, "text": "El cliente prefiere tonos morados en la interfaz."},
            "Receta de cocina: pasta con tomate y albahaca.",
        ],
    })
    assert out["total_notes"] == 3
    assert out["returned"] == 1
    assert out["matches"][0]["id"] == 1
    assert out["matches"][0]["matched_terms"] == ["html5", "juego"]
    assert "juego" in out["query_terms"]

    limited = v24_tools.memory_recall_rank({
        "objective": "juego html5 morados cliente",
        "notes": [
            {"id": 1, "text": "Para el juego, priorizar HTML5 sin dependencias."},
            {"id": 2, "text": "El cliente prefiere tonos morados."},
        ],
        "limit": 1,
    })
    assert limited["returned"] == 1
    assert limited["matches"][0]["score"] >= 2


def test_memory_recall_invalid_inputs():
    with pytest.raises(ValueError):
        v24_tools.memory_recall_rank({"objective": "x"})
    with pytest.raises(ValueError):
        v24_tools.memory_recall_rank({"objective": "x", "notes": []})
    for bad_limit in (0, 21, True, float("inf"), "abc"):
        with pytest.raises(ValueError):
            v24_tools.memory_recall_rank(
                {"objective": "x juego", "notes": ["juego"], "limit": bad_limit})


# --------------------------------------------------------------- prompt_craft v24

def test_prompt_craft_multipart_acceptance_directive():
    prof = craft_prompt_profile(
        "Haz esto:\n1. Lee el archivo\n2. Extrae los totales\n3. Escribe el cierre")
    assert prof["multipart"] is True
    joined = "\n".join(prof["directives"])
    assert "criterios de aceptación observables" in joined
    assert "etiqueta cada afirmación clave" in joined
    assert "criterios de aceptación observables" in prof["brief"]

    simple = craft_prompt_profile("Primero dime la hora.")
    assert simple["multipart"] is False
    assert not any("criterios de aceptación" in d for d in simple["directives"])


# --------------------------------------------------------- reconstructor --check

def test_reconstructor_check_mode_writes_nothing(tmp_path):
    doc = tmp_path / "mini.txt"
    doc.write_text(
        "===== ARCHIVO: JARVIS-H-10.7.0/main.py =====\nprint(1)\n"
        "\n===== ARCHIVO: JARVIS-H-10.7.0/core/x.py =====\ny = 2\n",
        encoding="utf-8",
    )
    out = tmp_path / "salida"
    result = subprocess.run(
        [sys.executable, str(RECONSTRUCTOR), str(doc), "--salida", str(out), "--check"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert "Documento válido: 2 archivos" in result.stdout
    assert "main.py" in result.stdout and "core/x.py" in result.stdout
    assert not out.exists()  # dry-run: no escribe nada


# --------------------------------------------------------------------- frontend

def test_html_v24_cards_and_counts():
    assert "268 SKILLS" in HTML
    assert "LABORATORIO · V24" in HTML
    # v30: las tarjetas abren la herramienta (data-tool), no un prompt.
    assert 'data-tool="deep_task_scaffold"' in HTML
    assert 'data-tool="memory_recall_rank"' in HTML
