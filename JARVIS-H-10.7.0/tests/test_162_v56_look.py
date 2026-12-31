"""v56 — la interfaz como la version amada: el usuario pidio que la
interfaz fuera mas parecida a la captura del estudio, no solo anadirle
paneles. Esta capa final re-identifica toda la superficie: pestanas
pildora CHAT/HABILIDADES/LABS/MEMORIA/TAREAS/SISTEMA (las demas vistas
quedan como secundarias), fondo ink-950 con resplandores, paneles
ink-850, burbujas de 20px con la cola del estudio, composer redondeado
con boton rojo «Enviar ↑» y marquesina con mascara de desvanecido.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")
CSS = (ROOT / "frontend/static/style.css").read_text(encoding="utf-8")
JS = (ROOT / "frontend/static/app.js").read_text(encoding="utf-8")


def test_pestanas_del_estudio():
    for label in (">CHAT<", ">HABILIDADES<", ">LABS<", ">MEMORIA<", ">TAREAS<", ">SISTEMA<"):
        assert label in HTML, label
    order = [HTML.index(f">{name}<") for name in ("CHAT", "HABILIDADES", "LABS", "MEMORIA", "TAREAS", "SISTEMA")]
    assert order == sorted(order), order
    assert ">CONVERSACIÓN<" not in HTML
    assert ">HERRAMIENTAS<" not in HTML
    assert 'data-lab-jump="1"' in HTML
    # Las vistas extra siguen accesibles como secundarias.
    for view in ("workspace-view", "actions-view", "automation-view",
                 "knowledge-view", "workflows-view", "evolution-view"):
        assert f'data-view="{view}"' in HTML, view
    assert 'class="nav-tab nav-tab-secondary" data-view="workspace-view"' in HTML


def test_cabecera_showrunner():
    assert "SHOWRUNNER <span>10.7.0</span>" in HTML
    assert "PUZZLE SHOWRUNNER / ADVANCED COGNITIVE CORE" not in HTML
    assert '.brand-name{font-family:"Anton"' in CSS
    assert ".brand-subtitle{" in CSS and "#e5b95f" in CSS


def test_capa_visual_del_estudio():
    assert "body{background-color:#09070a" in CSS
    assert ".panel{background-color:#141017" in CSS
    assert ".nav-tab.active{background-image:linear-gradient(180deg,#ff5a3c,#d92b1e)" in CSS
    assert ".nav-tab{border-radius:999px" in CSS
    assert ".message-bubble{border-radius:20px" in CSS
    assert ".message.user .message-bubble{" in CSS
    assert ".composer{background-image:linear-gradient(180deg,#1c1526" in CSS
    assert ".send-button{border-radius:999px" in CSS
    assert "mask-image:linear-gradient(90deg,transparent,#000 4%,#000 96%,transparent)" in CSS
    assert ".studio-marquee-track:hover{animation-play-state:paused}" in CSS


def test_labs_salta_a_su_rejilla_y_assets():
    assert "data-lab-jump" in JS
    assert "#skills-view [data-lab]" in JS
    assert "Enviar <span>↑</span>" in HTML
    assert HTML.count("?v=59") == 4
    # La marquesina de la v54 sigue siendo la del estudio.
    assert 'id="studio-marquee"' in HTML and "EL TELÓN SUBE" in HTML
