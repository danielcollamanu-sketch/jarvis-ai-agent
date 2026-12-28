from pathlib import Path
from tools.filesystem import FileSystemTools


def test_filesystem_is_confined_and_atomic(tmp_path: Path):
    root = tmp_path / "workspace"
    root.mkdir()
    tool = FileSystemTools({"actions": {"allowed_roots": [str(root)], "max_file_size_mb": 1}})
    result = tool.write_file("note.txt", "hola")
    assert result["status"] == "ok"
    assert tool.read_file("note.txt")["content"] == "hola"
    outside = tmp_path / "outside.txt"
    outside.write_text("secreto", encoding="utf-8")
    assert "error" in tool.read_file(str(outside))


def test_filesystem_blocks_parent_traversal(tmp_path: Path):
    root = tmp_path / "workspace"
    root.mkdir()
    tool = FileSystemTools({"actions": {"allowed_roots": [str(root)]}})
    assert "error" in tool.write_file("../escape.txt", "no")


def test_filesystem_rejects_symlinks(tmp_path: Path):
    root = tmp_path / "workspace"
    root.mkdir()
    target = root / "real.txt"
    target.write_text("contenido", encoding="utf-8")
    link = root / "link.txt"
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        return  # Windows sin privilegios para crear symlinks.
    tool = FileSystemTools({"actions": {"allowed_roots": [str(root)]}})
    assert "error" in tool.read_file("link.txt")
    assert "error" in tool.write_file("link.txt", "modificado")


def test_filesystem_rejects_symlinked_parent_even_when_target_stays_inside_root(tmp_path: Path):
    root = tmp_path / "workspace"
    root.mkdir()
    real = root / "real"
    real.mkdir()
    (real / "note.txt").write_text("safe", encoding="utf-8")
    alias = root / "alias"
    try:
        alias.symlink_to(real, target_is_directory=True)
    except (OSError, NotImplementedError):
        return
    tool = FileSystemTools({"actions": {"allowed_roots": [str(root)]}})
    assert "error" in tool.read_file("alias/note.txt")
    assert "error" in tool.write_file("alias/new.txt", "blocked")


def test_filesystem_rejects_normalized_parent_traversal(tmp_path: Path):
    root = tmp_path / "workspace"
    root.mkdir()
    tool = FileSystemTools({"actions": {"allowed_roots": [str(root)]}})
    assert "error" in tool.read_file("sub/../note.txt")
