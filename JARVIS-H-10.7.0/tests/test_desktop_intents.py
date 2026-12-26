from backend.main import _requested_desktop_action


def test_only_explicit_positive_desktop_commands_are_parsed():
    assert _requested_desktop_action("Mueve el cursor a 500, 300") == (
        "move_cursor", {"x": 500, "y": 300, "duration": 0.25}
    )
    assert _requested_desktop_action("Haz clic en 700, 400") == (
        "click", {"x": 700, "y": 400, "button": "left"}
    )
    assert _requested_desktop_action("No muevas el cursor a 500, 300") is None
    assert _requested_desktop_action("Explícame cómo mover el cursor a 500, 300") is None
    assert _requested_desktop_action("Me preocupa que haga clic en 700, 400") is None
