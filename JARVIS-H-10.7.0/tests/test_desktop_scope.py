from tools.desktop import DesktopTools


def test_desktop_scope_requires_user_defined_region(tmp_path, monkeypatch):
    # Redirect the scope file to an isolated test location.
    tool = DesktopTools({"actions": {"desktop_control": {"enabled": True, "allow_click": True}}})
    monkeypatch.setattr(tool, "scope_path", tmp_path / "scope.json")
    try:
        tool._check_scope(100, 100)
    except PermissionError as exc:
        assert "No hay zonas autorizadas" in str(exc)
    else:
        raise AssertionError("No debe permitirse control sin una región definida")


def test_desktop_scope_allows_only_coordinates_inside_registered_region(tmp_path, monkeypatch):
    tool = DesktopTools({"actions": {"desktop_control": {"enabled": True, "allow_click": True}}})
    monkeypatch.setattr(tool, "scope_path", tmp_path / "scope.json")
    region = tool.add_region("Navegador", 100, 100, 500, 400)
    tool._check_scope(150, 150)
    try:
        tool._check_scope(900, 900)
    except PermissionError as exc:
        assert "fuera de las zonas" in str(exc)
    else:
        raise AssertionError("No debe permitirse control fuera de la región")
    assert tool.delete_region(region["id"]) is True
    assert tool.list_regions() == []


def test_desktop_scope_ignores_malformed_regions_without_crashing(tmp_path, monkeypatch):
    tool = DesktopTools({"actions": {"desktop_control": {"enabled": True, "allow_click": True}}})
    scope = tmp_path / "scope.json"
    monkeypatch.setattr(tool, "scope_path", scope)
    scope.write_text('{"regions": [{"id": "bad", "x": "0", "y": 0, "width": 500, "height": 500}]}', encoding="utf-8")
    assert tool.list_regions() == []
    try:
        tool._check_scope(10, 10)
    except PermissionError as exc:
        assert "No hay zonas autorizadas" in str(exc)
    else:
        raise AssertionError("Los datos corruptos no deben autorizar coordenadas")


def test_desktop_scope_rejects_symlinked_scope_file(tmp_path, monkeypatch):
    tool = DesktopTools({"actions": {"desktop_control": {"enabled": True, "allow_click": True}}})
    target = tmp_path / "outside.json"
    target.write_text('{"regions": []}', encoding="utf-8")
    scope = tmp_path / "scope.json"
    try:
        scope.symlink_to(target)
    except (OSError, NotImplementedError):
        return
    monkeypatch.setattr(tool, "scope_path", scope)
    assert tool.list_regions() == []
    try:
        tool._save_regions([])
    except PermissionError:
        pass
    else:
        raise AssertionError("No debe escribir a través de una ruta simbólica")
    assert target.read_text(encoding="utf-8") == '{"regions": []}'


def test_desktop_scope_rejects_non_integer_coordinates(tmp_path, monkeypatch):
    tool = DesktopTools({"actions": {"desktop_control": {"enabled": True, "allow_click": True}}})
    monkeypatch.setattr(tool, "scope_path", tmp_path / "scope.json")
    for coordinates in ((True, 10, 30, 30), (1.5, 10, 30, 30), (-1, 10, 30, 30)):
        try:
            tool.add_region("Ventana", *coordinates)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Coordenadas inválidas aceptadas: {coordinates}")
