"""Tests for the v14 toolset (16th expansion batch) and registry ranking cache."""
from __future__ import annotations

import json

import pytest

from core.brain.tools import SAFE_AGENT_SKILLS, build_catalog
from core.skills import v14_tools
from core.skills.registry import SkillRegistry

V14_IDS = ("levenshtein_distance", "summarize_text", "case_convert", "config_parse",
           "timezone_convert", "cron_describe", "xml_pretty", "log_filter",
           "integer_tools", "business_days", "markdown_table", "json_to_csv")


def _run(registry, skill_id, args):
    return registry.run(skill_id, args)["result"]


def test_v14_skills_registered_safe_and_hints_run() -> None:
    registry = SkillRegistry()
    by_id = {s["id"]: s for s in registry.list_skills()}
    assert len(by_id) == 157
    for skill_id in V14_IDS:
        assert skill_id in by_id and skill_id in SAFE_AGENT_SKILLS
        result = _run(registry, skill_id, json.loads(by_id[skill_id]["input_hint"]))
        assert isinstance(result, dict)


def test_levenshtein_distance_known_values() -> None:
    registry = SkillRegistry()
    out = _run(registry, "levenshtein_distance", {"a": "kitten", "b": "sitting"})
    assert out["distance"] == 3 and out["equal"] is False
    same = _run(registry, "levenshtein_distance", {"a": "casa", "b": "casa"})
    assert same["distance"] == 0 and same["similarity"] == 1.0


def test_case_convert_styles() -> None:
    registry = SkillRegistry()
    assert _run(registry, "case_convert", {"text": "Hola Mundo Bonito", "style": "snake"})["result"] == "hola_mundo_bonito"
    assert _run(registry, "case_convert", {"text": "hola mundo bonito", "style": "camel"})["result"] == "holaMundoBonito"
    assert _run(registry, "case_convert", {"text": "hola-mundo", "style": "pascal"})["result"] == "HolaMundo"
    assert _run(registry, "case_convert", {"text": "holaMundo", "style": "kebab"})["result"] == "hola-mundo"
    with pytest.raises(ValueError):
        v14_tools.case_convert({"text": "hola", "style": "wat"})


def test_summarize_text_extracts_top_sentences_and_keywords() -> None:
    registry = SkillRegistry()
    text = ("Los gatos duermen muchas horas cada día. "
            "Los gatos domésticos pueden dormir más de doce horas seguidas. "
            "El mercado abrió hoy con buenas cifras. "
            "Los gatos sueñan mientras duermen profundamente. "
            "La bolsa cerró en verde esta tarde.")
    out = _run(registry, "summarize_text", {"text": text, "sentences": 2})
    assert out["sentences_total"] == 5 and out["sentences_selected"] == 2
    assert out["compression_ratio"] < 1.0
    assert "gatos" in {kw["word"] for kw in out["keywords"]}


def test_config_parse_masks_secrets_in_all_formats() -> None:
    registry = SkillRegistry()
    toml = _run(registry, "config_parse", {"format": "toml", "content": 'host = "localhost"\npassword = "secreto123"\n'})
    assert toml["data"]["host"] == "localhost"
    assert toml["data"]["password"] == "••••••" and toml["masked_values"] == 1
    assert "secreto123" not in json.dumps(toml, ensure_ascii=False)
    ini = _run(registry, "config_parse", {"format": "ini", "content": "[db]\nhost=localhost\napi_key=abc123\n"})
    assert ini["data"]["db"]["api_key"] == "••••••"
    yaml_out = _run(registry, "config_parse", {"format": "yaml", "content": "user: ana\ntoken: xyz789\n"})
    assert yaml_out["data"]["token"] == "••••••"
    with pytest.raises(ValueError):
        v14_tools.config_parse({"format": "toml", "content": "esto no es = = toml"})


def test_timezone_convert_lima_to_madrid_winter() -> None:
    registry = SkillRegistry()
    out = _run(registry, "timezone_convert", {"datetime": "2026-12-26T15:30:00",
                                              "from_zone": "America/Lima", "to_zone": "Europe/Madrid"})
    assert out["converted"].startswith("2026-12-26T21:30:00")
    assert out["utc"].startswith("2026-12-26T20:30:00")
    with pytest.raises(ValueError):
        v14_tools.timezone_convert({"datetime": "2026-12-26T15:30:00",
                                    "from_zone": "Marte/Olympus", "to_zone": "UTC"})


def test_cron_describe_cases_and_validation() -> None:
    registry = SkillRegistry()
    work = _run(registry, "cron_describe", {"expression": "0 9 * * MON-FRI"})
    assert "a las 09" in work["description"] and "lunes" in work["description"] and "viernes" in work["description"]
    every15 = _run(registry, "cron_describe", {"expression": "*/15 * * * *"})
    assert "cada 15 minutos" in every15["description"]
    monthly = _run(registry, "cron_describe", {"expression": "0 0 1 * *"})
    assert "el día 1 del mes" in monthly["description"]
    both = _run(registry, "cron_describe", {"expression": "0 0 15 * MON"})
    assert both["note"] and "OR" in both["note"]
    with pytest.raises(ValueError):
        v14_tools.cron_describe({"expression": "61 * * * *"})
    with pytest.raises(ValueError):
        v14_tools.cron_describe({"expression": "0 9 * *"})


def test_xml_pretty_stats_and_error() -> None:
    registry = SkillRegistry()
    out = _run(registry, "xml_pretty", {"xml": '<root><hijo a="1">x</hijo></root>'})
    assert out["root_tag"] == "root" and out["elements"] == 2
    assert out["attributes"] == 1 and out["max_depth"] == 2
    assert "\n  <hijo" in out["xml"]
    with pytest.raises(ValueError):
        v14_tools.xml_pretty({"xml": "<root><sin cerrar>"})


def test_log_filter_levels_and_keyword() -> None:
    registry = SkillRegistry()
    log = "INFO arranque\nDEBUG detalle interno\nERROR fallo grave\nCRITICAL caída total\nWARN aviso importante"
    out = _run(registry, "log_filter", {"log_text": log, "min_level": "WARN"})
    assert out["matched"] == 3 and out["counts_by_level"]["DEBUG"] == 1
    only_error = _run(registry, "log_filter", {"log_text": log, "min_level": "ERROR", "keyword": "grave"})
    assert only_error["matched"] == 1 and "grave" in only_error["returned"][0]


def test_integer_tools_operations() -> None:
    registry = SkillRegistry()
    assert _run(registry, "integer_tools", {"operation": "is_prime", "value": 97})["is_prime"] is True
    assert _run(registry, "integer_tools", {"operation": "is_prime", "value": 561})["is_prime"] is False  # Carmichael
    assert _run(registry, "integer_tools", {"operation": "factors", "value": 60})["factorization"] == [[2, 2], [3, 1], [5, 1]]
    gcd = _run(registry, "integer_tools", {"operation": "gcd_lcm", "value": 12, "second_value": 18})
    assert gcd["gcd"] == 6 and gcd["lcm"] == 36
    assert _run(registry, "integer_tools", {"operation": "next_prime", "value": 14})["next_prime"] == 17
    assert _run(registry, "integer_tools", {"operation": "prev_prime", "value": 14})["prev_prime"] == 13
    assert _run(registry, "integer_tools", {"operation": "factorial", "value": 5})["factorial"] == 120
    assert _run(registry, "integer_tools", {"operation": "fibonacci", "value": 7})["terms"] == [0, 1, 1, 2, 3, 5, 8]


def test_business_days_add_between_and_holiday() -> None:
    registry = SkillRegistry()
    added = _run(registry, "business_days", {"operation": "add", "date": "2026-12-24", "days": 2})
    assert added["result"] == "2026-12-28"  # Fri 25th = 1, Mon 28th = 2
    between = _run(registry, "business_days", {"operation": "between", "start": "2026-12-24", "end": "2026-12-28"})
    assert between["business_days"] == 2 and between["calendar_days"] == 4 and between["weekend_days"] == 2
    holiday = _run(registry, "business_days", {"operation": "add", "date": "2026-12-24", "days": 2,
                                               "holidays": ["2026-12-25"]})
    assert holiday["result"] == "2026-12-29"


def test_markdown_table_and_json_to_csv() -> None:
    registry = SkillRegistry()
    table = _run(registry, "markdown_table", {"headers": ["Nombre", "Edad"],
                                              "rows": [["Ana", 30], ["Luis", 25]],
                                              "align": ["left", "center"]})
    assert "| Ana | 30 |" in table["table"] and ":--:" in table["table"] and table["rows"] == 2
    csv_out = _run(registry, "json_to_csv", {"data": [{"nombre": "Ana", "edad": 30}, {"nombre": "Luis"}]})
    lines = csv_out["csv"].splitlines()
    assert lines[0] == "nombre,edad" and lines[1] == "Ana,30" and lines[2] == "Luis,"
    assert csv_out["columns"] == ["nombre", "edad"]


def test_ranking_token_cache_is_stable_and_core_tools_visible() -> None:
    registry = SkillRegistry()
    first = [r["skill_id"] for r in registry.rank_skills("crea un videojuego godot", limit=5)]
    second = [r["skill_id"] for r in registry.rank_skills("crea un videojuego godot", limit=5)]
    assert first == second
    catalog = [t.name for t in build_catalog(registry, "Necesito que me ayudes con un proyecto", 18)]
    assert "skill.calculator" in catalog
