from tools.scripts import ScriptTools


def test_script_tools_runs_only_allowlisted_script(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "hello.py").write_text("print('ok')\n", encoding="utf-8")
    tool = ScriptTools({"actions": {"scripts_root": str(scripts), "allowed_scripts": ["hello.py"]}})
    result = tool.run_script("hello.py")
    assert result["status"] == "ok"
    assert result["stdout"].strip() == "ok"
    assert tool.run_script("other.py").get("error")


def test_script_tools_rejects_symlinked_allowed_script(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    target = scripts / "target.py"
    target.write_text("print('should not run')\n", encoding="utf-8")
    link = scripts / "alias.py"
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        return
    tool = ScriptTools({"actions": {"scripts_root": str(scripts), "allowed_scripts": ["alias.py"]}})
    result = tool.run_script("alias.py")
    assert "enlaces simbólicos" in result["error"]


def test_script_tools_rejects_malformed_names_and_arguments(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    tool = ScriptTools({"actions": {"scripts_root": str(scripts), "allowed_scripts": ["hello.py"]}})
    assert tool.run_script(None).get("error")
    assert tool.run_script("../hello.py").get("error")
    assert tool.run_script("hello.py", ["x" * 501]).get("error")
