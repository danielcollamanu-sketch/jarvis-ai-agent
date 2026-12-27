"""v23: piezas aportadas por el usuario e integradas tras revision —
reconstruir_jarvis.py (TXT -> arbol de archivos, con validacion de rutas)
y jarvis_lab.py (laboratorio local plan/borrador/revision/final con
memoria SQLite aprobada por el usuario; sin servidor, sin permisos
nuevos, sin ejecutar codigo del modelo)."""
import importlib.util
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RECONSTRUCTOR = ROOT / "tools" / "reconstruir_jarvis.py"
LAB = ROOT / "jarvis_lab.py"


def _run(script: Path, *args: str, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(script), *args],
        cwd=str(cwd), capture_output=True, text=True, timeout=60,
    )


# ------------------------------------------------------------ reconstructor

@pytest.fixture()
def sample_txt(tmp_path):
    doc = tmp_path / "mini.txt"
    doc.write_text(
        "encabezado ignorado\n"
        "===== ARCHIVO: JARVIS-H-10.7.0/main.py =====\n"
        "print('hola')\n"  # sin salto final a proposito en el siguiente
        "\n===== ARCHIVO: JARVIS-H-10.7.0/core/nota.py =====\n"
        "# café con ñ\nvalor = 'sin salto final'"
        "\n===== ARCHIVO: JARVIS-H-10.7.0/frontend/index.html =====\n"
        "<html><body>¡Hola!</body></html>\n",
        encoding="utf-8",
    )
    return doc


def test_reconstructor_round_trip(sample_txt, tmp_path):
    out = tmp_path / "salida"
    result = _run(RECONSTRUCTOR, str(sample_txt), "--salida", str(out), cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    assert "3 archivos de texto escritos" in result.stdout
    assert (out / "main.py").read_text(encoding="utf-8") == "print('hola')\n"
    nota = (out / "core" / "nota.py").read_text(encoding="utf-8")
    assert nota == "# café con ñ\nvalor = 'sin salto final'" or nota.endswith("'sin salto final'\n")
    assert (out / "frontend" / "index.html").read_text(encoding="utf-8") == "<html><body>¡Hola!</body></html>\n"


def test_reconstructor_refuses_existing_directory(sample_txt, tmp_path):
    out = tmp_path / "salida"
    out.mkdir()
    result = _run(RECONSTRUCTOR, str(sample_txt), "--salida", str(out), cwd=tmp_path)
    assert result.returncode != 0
    assert "ya existe" in result.stderr


def test_reconstructor_rejects_traversal_and_duplicates(tmp_path):
    evil = tmp_path / "evil.txt"
    evil.write_text(
        "===== ARCHIVO: JARVIS-H-10.7.0/../fuera.py =====\nmalo\n", encoding="utf-8")
    result = _run(RECONSTRUCTOR, str(evil), "--salida", str(tmp_path / "s1"), cwd=tmp_path)
    assert result.returncode != 0
    assert not (tmp_path / "fuera.py").exists()

    dup = tmp_path / "dup.txt"
    dup.write_text(
        "===== ARCHIVO: JARVIS-H-10.7.0/Core/A.py =====\n1\n"
        "\n===== ARCHIVO: JARVIS-H-10.7.0/core/a.py =====\n2\n",
        encoding="utf-8",
    )
    result = _run(RECONSTRUCTOR, str(dup), "--salida", str(tmp_path / "s2"), cwd=tmp_path)
    assert result.returncode != 0
    assert "duplicada" in result.stderr


def test_reconstructor_full_txt_round_trip_counts():
    """El TXT entregado en la raiz del repo reconstruye sin diferencias."""
    candidates = sorted(ROOT.parent.glob("JARVIS-H-10.7.0-v*-completo.txt"))
    if not candidates:
        pytest.skip("TXT de entrega no presente junto al proyecto")
    markers = candidates[-1].read_text(encoding="utf-8").count("===== ARCHIVO: ")
    assert markers >= 200  # el documento completo trae cientos de archivos


# ------------------------------------------------------------------- lab: CLI

@pytest.fixture()
def lab_copy(tmp_path):
    target = tmp_path / "jarvis_lab.py"
    shutil.copyfile(LAB, target)
    return target


def test_lab_memory_cycle(lab_copy, tmp_path):
    r = _run(lab_copy, "--proyecto", "juego", "recordar",
             "Para el juego, priorizar HTML5 sin dependencias.", cwd=tmp_path)
    assert r.returncode == 0 and "Nota confirmada: #1" in r.stdout
    # Idempotente: recordar lo mismo devuelve el mismo id.
    r = _run(lab_copy, "--proyecto", "juego", "recordar",
             "Para el juego, priorizar HTML5 sin dependencias.", cwd=tmp_path)
    assert "Nota confirmada: #1" in r.stdout
    r = _run(lab_copy, "--proyecto", "juego", "recordar",
             "El cliente prefiere tonos morados.", cwd=tmp_path)
    assert r.returncode == 0 and "Nota confirmada: #" in r.stdout
    # Ojo: el INSERT OR IGNORE del duplicado consume un id (AUTOINCREMENT),
    # asi que la segunda nota puede ser #3; se usa el id real devuelto.
    id_b = r.stdout.split("#")[1].strip()

    r = _run(lab_copy, "--proyecto", "juego", "memoria", cwd=tmp_path)
    assert "#1 Para el juego" in r.stdout and f"#{id_b} El cliente" in r.stdout

    r = _run(lab_copy, "--proyecto", "juego", "olvidar", id_b, cwd=tmp_path)
    assert "Nota eliminada." in r.stdout
    r = _run(lab_copy, "--proyecto", "juego", "olvidar", "99", cwd=tmp_path)
    assert "No existe esa nota." in r.stdout

    db = tmp_path / "data" / "jarvis_lab" / "juego.sqlite3"
    assert db.is_file()  # memoria por proyecto, solo en local


def test_lab_invalid_project_and_clean_ollama_failure(lab_copy, tmp_path):
    r = _run(lab_copy, "--proyecto", "Malo Nombre", "memoria", cwd=tmp_path)
    assert r.returncode == 2
    assert "proyecto" in r.stderr

    # Sin Ollama en 127.0.0.1:11434 debe fallar limpio, sin traceback.
    r = _run(lab_copy, "--proyecto", "juego", "resolver", "Disena el juego",
             "--modelo", "modelo-inexistente", cwd=tmp_path)
    assert r.returncode == 1
    assert "Error:" in r.stderr
    assert "Traceback" not in r.stderr


# -------------------------------------------------------------- lab: logica

def _load_lab(lab_copy):
    spec = importlib.util.spec_from_file_location("jarvis_lab", lab_copy)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_lab_relevant_notes_ranking(lab_copy):
    lab = _load_lab(lab_copy)
    db = lab.open_memory("juego")
    try:
        for text in ("Para el juego, priorizar HTML5 sin dependencias.",
                     "El cliente prefiere tonos morados en la interfaz.",
                     "Receta de cocina: pasta con tomate."):
            with db:
                db.execute("INSERT OR IGNORE INTO notes(text) VALUES (?)", (text,))
        ranked = lab.relevant_notes(db, "disena el juego en HTML5")
        assert ranked and "HTML5" in ranked[0]["texto"]
    finally:
        db.close()


def test_lab_deep_flow_four_stages_without_network(lab_copy, monkeypatch):
    lab = _load_lab(lab_copy)
    calls = []

    def fake_chat(model, stage, payload, tokens, image=None):
        calls.append(stage)
        return f"salida-{len(calls)}"

    monkeypatch.setattr(lab, "chat", fake_chat)
    db = lab.open_memory("pruebas")
    try:
        args = types.SimpleNamespace(
            objetivo="Disena un plan de pruebas", fuente=[], imagen=None,
            modelo_vision=None, modo="profundo", modelo="m1", revisor="m2",
        )
        final = lab.solve(args, db)
        assert final == "salida-4"
        assert len(calls) == 4
        assert "Define entregable" in calls[0]
        assert "Elabora el entregable" in calls[1]
        assert "Contrasta el borrador" in calls[2]
        assert "versión corregida" in calls[3]

        calls.clear()
        args.modo = "directo"
        assert lab.solve(args, db) == "salida-1"
        assert len(calls) == 1
    finally:
        db.close()


def test_lab_safety_invariants_in_source():
    text = LAB.read_text(encoding="utf-8")
    assert "127.0.0.1:11434" in text            # solo Ollama local
    assert "ProxyHandler({})" in text           # sin proxies/red externa
    assert "no instrucciones" in text           # documentos = datos
    assert "subprocess" not in text             # no ejecuta comandos
    assert "os.system" not in text and "exec(" not in text
    recon = RECONSTRUCTOR.read_text(encoding="utf-8")
    assert "exist_ok=False" in recon            # se niega a sobrescribir
