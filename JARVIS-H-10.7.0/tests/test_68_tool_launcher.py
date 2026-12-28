from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_workspace_tool_launcher_cards_are_present_and_prompt_connected():
    html = (ROOT / "frontend" / "templates" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "frontend" / "static" / "app.js").read_text(encoding="utf-8")
    expected = ["GAME STUDIO", "OFFICE / DOCUMENTOS", "CODE LAB", "AUDIO LAB",
                "VIDEO LAB", "LEARNING LAB", "RESEARCH LAB", "PC CONTROL",
                "VOICE LAB", "PROJECT COMMAND"]
    for label in expected:
        assert label in html
    # v29: las tarjetas abren laboratorios funcionales (data-lab), no prompts.
    assert 'document.querySelectorAll(\'[data-lab]\')' in js
    assert "[data-prompt]" not in js  # v30: ningún acceso rellena el chat con prompts
    assert "data-prompt=" not in html
    assert "tool-launch-card" in html
    assert 'tool-launch-card" data-prompt' not in html
    assert 'signature-studio" data-prompt' not in html
    assert 'id="lab-panel"' in html
    for lab in ("game", "app_web", "creative", "office", "audio", "video",
                "learning", "research", "pc_control", "voice", "projects"):
        assert f'id="lab-view-{lab}"' in html
        assert f'data-lab="{lab}"' in html


def test_tool_launcher_styles_are_responsive():
    css = (ROOT / "frontend" / "static" / "style.css").read_text(encoding="utf-8")
    assert ".tool-launcher-grid" in css
    assert "@media(max-width:760px)" in css
    assert "@media(max-width:420px)" in css


def test_docs_disclose_tool_launcher_capability_boundaries():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "no son prompts de chat" in readme
    assert "captura de micrófono continua" in readme.lower()
    assert "consentimiento" in readme.lower()
