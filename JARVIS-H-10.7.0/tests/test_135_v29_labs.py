"""v29: los labs son herramientas con interfaz propia, no prompts.

Las tarjetas del launcher ya no rellenan el chat con texto: abren el
panel #lab-panel con la vista funcional de cada laboratorio conectado
a endpoints reales (estudios/proyectos, documentos, media FFmpeg,
aprendizaje, PC, voz, tareas). Research suma POST /api/research, que
reutiliza el buscador web configurado (Brave, requiere
BRAVE_SEARCH_API_KEY) y siempre consulta conocimiento y memoria
locales sin inventar resultados.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend" / "templates" / "index.html").read_text(encoding="utf-8")
JS = (ROOT / "frontend" / "static" / "app.js").read_text(encoding="utf-8")

LABS = ("game", "app_web", "creative", "office", "audio", "video",
        "learning", "research", "pc_control", "voice", "projects")


def test_launcher_cards_open_labs_not_prompts():
    assert HTML.count("data-lab=") >= 13
    assert 'tool-launch-card" data-prompt' not in HTML
    assert 'signature-studio" data-prompt' not in HTML
    for lab in LABS:
        assert f'data-lab="{lab}"' in HTML


def test_no_prompt_buttons_anywhere_on_page():
    # v30: ni el launcher ni el universo rellenan el chat con prompts;
    # las herramientas se abren en su interfaz (data-tool / data-lab).
    assert "data-prompt=" not in HTML
    assert "data-tool=" in HTML


def test_lab_panel_and_views_exist():
    assert 'id="lab-panel"' in HTML
    assert 'id="btn-lab-close"' in HTML
    for lab in LABS:
        assert f'id="lab-view-{lab}"' in HTML


def test_lab_control_ids_are_unique():
    ids = re.findall(r'id="(lab-[a-z0-9_-]+)"', HTML)
    assert ids, "sin ids de lab"
    assert len(ids) == len(set(ids)), "ids de laboratorio duplicados"
    for required in ("lab-audio-filename", "lab-video-extract-btn", "lab-office-create-btn",
                     "lab-learn-add-btn", "lab-research-btn", "lab-pc-open-btn",
                     "lab-voice-goto-mrp", "lab-proj-add-btn", "lab-game-plan-btn",
                     "lab-appweb-create-btn", "lab-creative-plan-btn"):
        assert f'id="{required}"' in HTML


def test_lab_js_wires_real_endpoints():
    assert "function openLab" in JS
    assert "document.querySelectorAll('[data-lab]')" in JS
    for endpoint in ("/api/studios/plan", "/api/projects", "/api/project-templates",
                     "/api/media/inspect", "/api/media/convert", "/api/media/extract-audio",
                     "/api/learning/stats", "/api/learning/examples", "/api/learning/feedback",
                     "/api/learning/export", "/api/research", "/api/system/apps",
                     "/api/system/open-url", "/api/voice/profiles",
                     "/api/voice/mr-puzzles/status"):
        assert endpoint in JS


def _headers(client) -> dict[str, str]:
    page = client.get("/")
    token = re.search(r'<meta name="jarvis-token" content="([^"]+)"', page.text).group(1)
    return {"X-Jarvis-Token": token}


def test_research_requires_csrf_and_validates_query():
    from fastapi.testclient import TestClient
    from backend.main import app
    with TestClient(app, base_url="http://127.0.0.1") as client:
        headers = _headers(client)
        assert client.post("/api/research", json={"query": "documentación FastAPI"}).status_code == 403
        assert client.post("/api/research", headers=headers, json={"query": "x"}).status_code == 422
        assert client.post("/api/research", headers=headers,
                           json={"query": "FastAPI", "count": 99}).status_code == 422


def test_research_returns_web_and_local_shapes():
    from fastapi.testclient import TestClient
    from backend.main import app
    with TestClient(app, base_url="http://127.0.0.1") as client:
        headers = _headers(client)
        response = client.post("/api/research", headers=headers,
                               json={"query": "FastAPI", "count": 3})
        assert response.status_code == 200
        body = response.json()
        assert body["query"] == "FastAPI"
        assert isinstance(body["knowledge"], list)
        assert isinstance(body["memory"], list)
        web = body["web"]
        assert isinstance(web["available"], bool)
        assert isinstance(web["results"], list)
        if web["available"]:
            for item in web["results"]:
                assert item["url"].startswith(("http://", "https://"))
        else:
            assert web["results"] == []
            assert isinstance(web["error"], str) and web["error"]
