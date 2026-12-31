"""v38: reacomodo total de la interfaz desde 0, sin borrar nada.

- El DOM no cambia: mismos ids (468, únicos), mismas tarjetas, mismas
  vistas; el orden del documento se conserva (otros tests lo fijan).
  Lo que cambia es el orden VISUAL por CSS:
  · Chat: bienvenida (arrival) y protocolo (executive) suben arriba;
    luego labs, cognición, guía, conversación y el prompt cierra (7).
    Antes la bienvenida y el protocolo quedaban DEBAJO del prompt.
  · Riel izquierdo: HISTORIAL primero, luego ESTADO y CAPACIDADES.
  · Riel derecho: TV del Showrunner, SEÑALES y REGISTRO; después
    SESIÓN ACTIVA y EVOLUCIÓN.
  · La barra HERRAMIENTAS queda fija bajo la superior y la pestaña
    activa se marca (desde v36 no tenía estilo propio).
- Tanda de tests recibida: los 7 .cjs de frontend y test_67/68/70/81/90
  llegaron idénticos (mismo md5); test_75/80/91/102/103 traían la cifra
  inflada de 190 skills frente a las 186 reales y no se adoptaron.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend" / "templates" / "index.html").read_text(encoding="utf-8")
CSS = (ROOT / "frontend" / "static" / "style.css").read_text(encoding="utf-8")


def test_nothing_deleted_dom_inventory_intact():
    ids = re.findall(r'id="([^"]+)"', HTML)
    assert len(ids) == 500, ids  # 468 (v38) + 6 observador (v40) + 9 opciones/recuerdo (v41) + 2 autoconocimiento (v42) + 1 skip-link (v47) + 1 lab-game-frame (v48) + 13 estudio v54 (marquesina, bolsillo x5, nota, escenario, acentos x3, calma, sonido)
    assert len(ids) == len(set(ids)), "ids duplicados"
    assert len(re.findall(r"data-tool=", HTML)) >= 82
    assert len(re.findall(r"data-objective=", HTML)) == 12
    assert len(re.findall(r'data-lab="', HTML)) >= 13
    # orden del documento intacto: izquierdo < centro < derecho
    assert HTML.index('<aside class="left-rail">') < HTML.index('<section class="main-stage">') < HTML.index('<aside class="right-rail">')


def test_chat_visual_order_hero_first_prompt_last():
    # v52 (orden expresa del usuario: reconstruir la interfaz): el chat se
    # convierte en transcript protagonista y el prompt queda anclado justo
    # debajo de la conversación; cabecera compacta arriba y el resto debajo.
    for fragment, order in (
        ("#chat-view .arrival-stage{order:1}", 1),
        ("#chat-view .chat-window{order:2}", 2),
        ("#chat-view .composer-wrap{order:3}", 3),
        ("#chat-view .executive-deck{order:4}", 4),
        ("#chat-view .cognition-console{order:5}", 5),
        ("#chat-view .tool-launcher{order:6}", 6),
        ("#chat-view .quick-guide{order:7}", 7),
    ):
        assert fragment in CSS, fragment


def test_rails_visual_order():
    assert ".left-rail .historial-panel{order:1}" in CSS
    assert ".left-rail .status-panel{order:2}" in CSS
    assert ".left-rail .quick-panel{order:3}" in CSS
    assert ".right-rail .showrunner-face-panel{order:1}" in CSS
    assert ".right-rail .decision-panel{order:2}" in CSS
    assert ".right-rail .activity-panel{order:3}" in CSS
    assert ".right-rail .active-panel{order:4}" in CSS
    assert ".right-rail .evolution-mini-panel{order:5}" in CSS
    # etiquetas de zona de cada riel
    assert "HISTORIAL · ESTADO · CAPACIDADES" in CSS
    assert "SHOWRUNNER · SEÑALES · REGISTRO" in CSS


def test_tools_bar_sticky_with_active_tab():
    assert ".tools-bar{position:sticky;top:76px;z-index:35}" in CSS
    assert ".tools-bar .nav-tab.active{" in CSS
    assert ".tools-bar .nav-tab{" in CSS
    # la rejilla de 4 zonas v38
    assert "grid-template-columns:264px minmax(0,1fr) 344px 292px" in CSS
    # foco visible para teclado
    assert ":focus-visible" in CSS


def test_received_test_batch_already_present():
    # la tanda recibida ya estaba integrada e idéntica (verificado por md5)
    frontend = ROOT / "tests" / "frontend"
    for name in ("test_emotion_voice.cjs", "test_engine_canvas.cjs",
                 "test_face_autonomy.cjs", "test_face_expressions.cjs",
                 "test_face_original_assets.cjs", "test_face_request_emotion.cjs",
                 "test_face_sheet_pack.cjs"):
        assert (frontend / name).is_file(), name
    for name in ("test_67_toolbox_and_attachments.py", "test_68_tool_launcher.py",
                 "test_70_workspace.py", "test_81_complex_work.py",
                 "test_90_advanced_cognitive.py"):
        assert (ROOT / "tests" / name).is_file(), name
    # catálogo vivo: 191 (la skill de autoconciencia llegó en la v42)
    assert "191 SKILLS" in HTML
