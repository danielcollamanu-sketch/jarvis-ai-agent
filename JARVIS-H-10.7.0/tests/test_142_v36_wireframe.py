"""v36: layout segun el boceto v3 (interface-wireframe-v3.png).

- HERRAMIENTAS: la navegacion deja la columna izquierda y pasa a una
  barra horizontal superior (.tools-bar) bajo el encabezado.
- HISTORIAL: el panel de sesiones crece para ocupar la columna
  izquierda (historial -> centro -> TV -> aprender, como el boceto).
- SUGERENCIAS: fila de chips de un clic sobre el puerto del prompt,
  enchufados al manejador data-objective existente.
- AJUSTES: el pie suma accesos directos a los labs de voz y juegos.
- Se conserva del paquete externo: la auditoria v32 (con nota), el
  boceto como referencia y el workflow de escritorio Windows
  adaptado a la raiz del repo. action_engine/permissions/
  emotion_voice/streaming llegaron identicos (mismo md5): sin cambios.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
HTML = (ROOT / "frontend" / "templates" / "index.html").read_text(encoding="utf-8")
CSS = (ROOT / "frontend" / "static" / "style.css").read_text(encoding="utf-8")


def test_tools_bar_on_top():
    assert 'class="nav-tabs tools-bar"' in HTML
    assert 'aria-label="Herramientas"' in HTML
    # la barra va antes que la columna izquierda y el chat
    assert HTML.index("tools-bar") < HTML.index("left-rail") < HTML.index('id="chat-view"')
    # y la navegacion ya no vive dentro de la columna izquierda
    left_segment = HTML[HTML.index("left-rail"):HTML.index('id="chat-view"')]
    assert "nav-tabs" not in left_segment
    assert ".tools-bar" in CSS


def test_historial_tall():
    assert 'id="session-list"' in HTML
    assert ".historial-panel{flex:1" in CSS


def test_suggestions_bar():
    assert "suggestions-bar" in HTML
    segment = HTML[HTML.index("suggestions-bar"):HTML.index('<div class="composer">')]
    assert segment.count("data-objective=") >= 6


def test_footer_labs():
    footer = HTML[HTML.index("<footer"):]
    assert 'data-lab="voice"' in footer
    assert 'data-lab="game"' in footer
    assert 'id="btn-goto-settings"' in footer


def test_external_assets_kept():
    assert (ROOT / "docs" / "REPAIR_AUDIT_V32.md").is_file()
    assert (ROOT / "docs" / "interface-wireframe-v3.png").is_file()
    workflow = REPO / ".github" / "workflows" / "windows-desktop.yml"
    assert workflow.is_file()
    text = workflow.read_text(encoding="utf-8")
    assert "PyInstaller" in text
    assert "working-directory: JARVIS-H-10.7.0" in text
    # segunda tanda investigada: pyproject y requisitos de navegador ya
    # coherentes; main.py adopta el arranque tolerante (doctor antes
    # de cargar la config, --version con respaldo en el archivo VERSION)
    assert (ROOT / "pyproject.toml").is_file()
    assert (ROOT / "requirements-browser.txt").is_file()
    main_py = (ROOT / "main.py").read_text(encoding="utf-8")
    assert "El doctor se ejecuta antes de cargar config.yaml" in main_py
