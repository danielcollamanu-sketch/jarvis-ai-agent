import pytest
from core.evolution.self_improvement import SelfImprovementEngine


class NoopLLM:
    def chat(self, *args, **kwargs):
        return "{}"


def test_self_improvement_path_allowlist():
    engine = SelfImprovementEngine(NoopLLM())
    assert engine._safe_relative_path("frontend/static/app.js").as_posix() == "frontend/static/app.js"
    for blocked in ("engine/permissions.py", "backend/main.py", "config/config.yaml", "../main.py"):
        with pytest.raises(ValueError):
            engine._safe_relative_path(blocked)


def test_proposal_is_review_only_until_approved_and_creates_backup(tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace
    import core.evolution.self_improvement as evolution_module

    monkeypatch.setattr(evolution_module, "PROJECT_ROOT", tmp_path)
    target = tmp_path / "frontend/static/app.js"
    target.parent.mkdir(parents=True)
    target.write_text("const answer = 1;\n", encoding="utf-8")
    new_content = "const answer = 2;\n"

    class ProposalLLM:
        def chat(self, *args, **kwargs):
            return json.dumps({
                "summary": "Mejora pequeña de prueba",
                "files": [{"path": "frontend/static/app.js", "content": new_content}],
            })

    monkeypatch.setattr(
        evolution_module.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout="20 passed", stderr=""),
    )
    engine = SelfImprovementEngine(ProposalLLM())
    proposal = engine.create_proposal("Mejora la interfaz")
    assert proposal["status"] == "proposal_ready"
    assert target.read_text(encoding="utf-8") == "const answer = 1;\n"

    result = engine.apply_proposal(proposal["proposal_id"], proposal["approval_token"])
    assert result["status"] == "applied"
    assert target.read_text(encoding="utf-8") == new_content
    assert (tmp_path / result["backup"] / "frontend/static/app.js").is_file()


def test_stale_self_improvement_proposal_does_not_overwrite_newer_work(tmp_path, monkeypatch):
    import json
    import core.evolution.self_improvement as evolution_module

    monkeypatch.setattr(evolution_module, "PROJECT_ROOT", tmp_path)
    target = tmp_path / "frontend/static/app.js"
    target.parent.mkdir(parents=True)
    target.write_text("old", encoding="utf-8")

    class ProposalLLM:
        def chat(self, *args, **kwargs):
            return json.dumps({"summary": "test", "files": [
                {"path": "frontend/static/app.js", "content": "model version"}
            ]})

    engine = SelfImprovementEngine(ProposalLLM())
    proposal = engine.create_proposal("Mejora la interfaz")
    target.write_text("newer user changes", encoding="utf-8")
    result = engine.apply_proposal(proposal["proposal_id"], proposal["approval_token"])
    assert result["status"] == "stale"
    assert target.read_text(encoding="utf-8") == "newer user changes"


@pytest.mark.parametrize("raw, expected", [
    ("Prefacio\n```json\n{\"summary\":\"texto con {llaves} y } dentro\", \"files\": []}\n```\nFin",
     {"summary": "texto con {llaves} y } dentro", "files": []}),
    ('Resultado: {"summary":"válido", "files": []} gracias',
     {"summary": "válido", "files": []}),
])
def test_parse_json_handles_fences_extra_text_and_braces_inside_strings(raw, expected):
    assert SelfImprovementEngine._parse_json(raw) == expected


def test_parse_json_rejects_duplicate_keys_and_arrays():
    with pytest.raises(ValueError):
        SelfImprovementEngine._parse_json('{"summary":"primero","summary":"segundo"}')
    with pytest.raises(ValueError):
        SelfImprovementEngine._parse_json('[{"summary":"no es objeto"}]')


def test_self_improvement_rejects_symlinked_parent(tmp_path, monkeypatch):
    import core.evolution.self_improvement as evolution_module

    monkeypatch.setattr(evolution_module, "PROJECT_ROOT", tmp_path)
    real_frontend = tmp_path / "real_frontend"
    (real_frontend / "static").mkdir(parents=True)
    (real_frontend / "static" / "app.js").write_text("safe", encoding="utf-8")
    try:
        (tmp_path / "frontend").symlink_to(real_frontend, target_is_directory=True)
    except (OSError, NotImplementedError):
        return
    with pytest.raises(ValueError, match="enlaces simbólicos"):
        SelfImprovementEngine._safe_relative_path("frontend/static/app.js")


def test_wrong_approval_token_does_not_consume_valid_proposal(tmp_path, monkeypatch):
    import json
    import core.evolution.self_improvement as evolution_module
    from types import SimpleNamespace

    monkeypatch.setattr(evolution_module, "PROJECT_ROOT", tmp_path)
    target = tmp_path / "frontend/static/app.js"
    target.parent.mkdir(parents=True)
    target.write_text("old", encoding="utf-8")

    class ProposalLLM:
        def chat(self, *args, **kwargs):
            return json.dumps({"summary": "safe", "files": [
                {"path": "frontend/static/app.js", "content": "new"}
            ]})

    monkeypatch.setattr(
        evolution_module.subprocess, "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout="1 passed", stderr=""),
    )
    engine = SelfImprovementEngine(ProposalLLM())
    proposal = engine.create_proposal("Mejora la interfaz")
    denied = engine.apply_proposal(proposal["proposal_id"], "incorrecto")
    assert denied["status"] == "denied"
    assert proposal["proposal_id"] in engine.pending
    applied = engine.apply_proposal(proposal["proposal_id"], proposal["approval_token"])
    assert applied["status"] == "applied"
    assert target.read_text(encoding="utf-8") == "new"


def test_parse_json_rejects_duplicate_keys_even_when_nested_object_exists():
    with pytest.raises(ValueError, match="duplicada"):
        SelfImprovementEngine._parse_json('{"summary":"a","summary":{"files":[]}}')


def test_failed_self_improvement_is_atomically_rolled_back(tmp_path, monkeypatch):
    import json
    import core.evolution.self_improvement as evolution_module
    from types import SimpleNamespace

    monkeypatch.setattr(evolution_module, "PROJECT_ROOT", tmp_path)
    target = tmp_path / "frontend/static/app.js"
    target.parent.mkdir(parents=True)
    original = "const original = true;\n"
    target.write_text(original, encoding="utf-8")

    class ProposalLLM:
        def chat(self, *args, **kwargs):
            return json.dumps({"summary": "will fail", "files": [
                {"path": "frontend/static/app.js", "content": "const changed = true;\n"}
            ]})

    monkeypatch.setattr(
        evolution_module.subprocess, "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=1, stdout="FAILED", stderr="test failure"),
    )
    engine = SelfImprovementEngine(ProposalLLM())
    proposal = engine.create_proposal("Mejora la interfaz")
    result = engine.apply_proposal(proposal["proposal_id"], proposal["approval_token"])
    assert result["status"] == "rolled_back"
    assert target.read_text(encoding="utf-8") == original
    assert not list(target.parent.glob("*.jarvis-*"))


def test_parse_json_rejects_multiple_objects():
    with pytest.raises(ValueError, match="más de una"):
        SelfImprovementEngine._parse_json('{"summary":"primero"} y luego {"files":[]}')



def test_parse_json_preserves_code_fence_text_inside_json_strings():
    raw = '```json\n{"summary":"literal ``` marcador {ok}","files":[]}\n```'
    assert SelfImprovementEngine._parse_json(raw) == {
        "summary": "literal ``` marcador {ok}", "files": []
    }
