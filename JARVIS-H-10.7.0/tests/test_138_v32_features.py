"""v32: paleta de comandos, persistencia de vista/lab y badge vivo.

- Paleta Ctrl+K: overlay con input/resultados; se construye desde
  LAB_INFO + pestañas + catálogo de skills y ejecuta las mismas
  acciones reales (openLab/openTool/click de pestaña), con ↑↓/Enter/Esc.
- Persistencia: la pestaña activa y el laboratorio abierto se guardan
  y se restauran al recargar (openLab admite {silent} para no
  desplazar la página al restaurar).
- Badge del header: refleja /api/connectivity (en línea / sin modelo)
  con clases CSS propias; se actualiza al cargar y cada 20 s.
- Ejecutor: Ctrl+Enter en el textarea de argumentos ejecuta la
  herramienta sin salir del editor.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend" / "templates" / "index.html").read_text(encoding="utf-8")
JS = (ROOT / "frontend" / "static" / "app.js").read_text(encoding="utf-8")
CSS = (ROOT / "frontend" / "static" / "style.css").read_text(encoding="utf-8")


def test_command_palette_markup():
    for element_id in ("command-palette", "command-palette-input",
                       "command-palette-results", "btn-command-palette"):
        assert f'id="{element_id}"' in HTML
    assert "Ctrl+K" in HTML


def test_command_palette_logic():
    assert "function openCommandPalette" in JS
    assert "function paletteEntries" in JS
    assert "function renderPaletteResults" in JS
    assert "event.key === 'Escape'" in JS
    assert "ArrowDown" in JS and "ArrowUp" in JS
    assert "openTool(skill.id)" in JS
    assert "openLab(id)" in JS


def test_view_and_lab_persistence():
    assert "jarvis_active_view" in JS
    assert "jarvis_active_lab" in JS
    assert "writeLocalSetting('jarvis_active_view'" in JS
    assert "restoreActiveView" in JS
    assert "opts.silent" in JS
    assert "openLab(savedLab, { silent: true })" in JS


def test_backend_badge_is_live():
    assert 'id="backend-badge"' in HTML
    assert "/api/connectivity" in JS
    assert "MODELO EN LÍNEA" in JS
    assert "MODO LOCAL · SIN MODELO" in JS
    assert ".badge-online" in CSS
    assert ".command-palette[hidden]" in CSS


def test_runner_ctrl_enter_executes():
    assert "skill-runner-args" in JS
    assert "btn-skill-runner" in JS
    assert "ctrlKey" in JS
    assert "event.key === 'Enter'" in JS
