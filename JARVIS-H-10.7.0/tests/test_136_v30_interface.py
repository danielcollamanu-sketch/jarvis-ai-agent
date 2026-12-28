"""v30: navegación real, cero prompts y renovación de interfaz.

Arreglos que fija esta suite:
- El bug que hacía parecer decorativas las pestañas: la regla de id
  `#chat-view{display:flex}` ganaba a `.view{display:none}`, así que
  la vista de chat nunca se ocultaba y las demás se apilaban debajo.
  Ahora solo `.active-view` muestra cada vista, el cambio de pestaña
  sube al inicio y no rompe si falta un destino.
- El universo de herramientas ya no rellena el chat: cada tarjeta
  abre su panel dedicado (18 herramientas) o el EJECUTOR con la
  herramienta precargada (`POST /api/skills/run` vía `runSkill`).
- Los atajos del hero preparan el objetivo en el panel de
  especialistas en vez de pegar texto en el chat.
- Auditoría estática: todo `$(...)` del JS existe en el HTML.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend" / "templates" / "index.html").read_text(encoding="utf-8")
JS = (ROOT / "frontend" / "static" / "app.js").read_text(encoding="utf-8")
CSS = (ROOT / "frontend" / "static" / "style.css").read_text(encoding="utf-8")


def test_chat_view_css_bug_fixed():
    assert "#chat-view.active-view{display:flex" in CSS
    assert "#chat-view{display:flex" not in CSS
    assert ".view{display:none" in CSS


def test_every_tab_points_to_a_real_view():
    buttons = set(re.findall(r'data-view="([^"]+)"', HTML))
    views = set(re.findall(r'<section id="([^"]+)" class="view[ "]', HTML))
    assert buttons, "sin pestañas"
    assert buttons <= views, f"pestañas sin vista: {sorted(buttons - views)}"


def test_tab_switching_is_guarded_and_scrolls_top():
    assert "document.getElementById(button.dataset.view" in JS
    assert "if (targetView) targetView.classList.add('active-view')" in JS
    assert "window.scrollTo({ top: 0" in JS
    # Los cargadores perezosos por vista se conservan.
    for loader in ("loadWorkspace()", "loadSkills()", "loadTasks()"):
        assert loader in JS


def test_no_prompt_buttons_remain_anywhere():
    assert "data-prompt=" not in HTML
    assert "[data-prompt]" not in JS
    assert HTML.count("data-tool=") >= 82
    assert 'data-tool="workflow_compose"' in HTML


def test_tool_cards_open_dedicated_panels_or_runner():
    assert "SKILL_PANEL_FOCUS" in JS
    assert "openTool" in JS and "openSkillRunner" in JS
    assert "document.querySelectorAll('[data-tool]')" in JS
    for skill in ("calculator", "unit_converter", "text_analyzer", "web_search"):
        assert f"{skill}:" in JS


def test_skill_runner_panel_exists_and_runs():
    for element_id in ("skill-runner-panel", "skill-runner-select", "skill-runner-args",
                       "skill-runner-output", "skill-runner-info", "btn-skill-runner"):
        assert f'id="{element_id}"' in HTML
    assert "btn-skill-runner" in JS
    assert "/api/skills/run" in JS  # vía el helper runSkill existente


def test_hero_shortcuts_prepare_specialist_objective():
    assert HTML.count("data-objective=") >= 6
    arrival = HTML[HTML.index("arrival-stage"):HTML.index("executive-deck")]
    assert arrival.count("data-objective=") == 2
    assert "specialist-objective" in JS
    assert "DISEÑAR EQUIPO" in JS


def test_interface_renewal_markers():
    assert "@keyframes viewIn" in CSS
    assert ".view.active-view{animation:viewIn" in CSS
    assert ".left-rail .nav-tab::before" in CSS
    assert ".panel-flash" in CSS
    assert ".tool-universe-card::after" in CSS


def test_no_dead_dom_references():
    html_ids = set(re.findall(r'id="([^"]+)"', HTML))
    refs = set(re.findall(r"\$\('([A-Za-z0-9_-]+)'\)", JS))
    assert refs, "sin referencias DOM analizadas"
    assert refs <= html_ids, f"refs JS sin elemento: {sorted(refs - html_ids)}"


def _headers(client) -> dict[str, str]:
    page = client.get("/")
    token = re.search(r'<meta name="jarvis-token" content="([^"]+)"', page.text).group(1)
    return {"X-Jarvis-Token": token}


def test_skill_runner_backend_executes_safe_skill():
    from fastapi.testclient import TestClient
    from backend.main import app
    with TestClient(app, base_url="http://127.0.0.1") as client:
        headers = _headers(client)
        denied = client.post("/api/skills/run", json={"skill_id": "calculator",
                                                      "arguments": {"expression": "2+2"}})
        assert denied.status_code == 403
        response = client.post("/api/skills/run", headers=headers,
                               json={"skill_id": "calculator", "arguments": {"expression": "2+2"}})
        assert response.status_code == 200
        body = response.json()
        assert "result" in body
        assert "4" in str(body["result"])
