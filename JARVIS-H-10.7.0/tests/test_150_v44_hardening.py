"""v44: endurecimiento tras auditoría externa de la v43.

Hallazgos verificados contra el repo (no todos eran ciertos tal cual):

- Datos personales en el paquete: el ZIP v43 NO contenía `data/*.db`
  (exclusión ya activa en el build; el revisor las generó al ejecutar
  la app). Aun así, v44 añade doble candado: exclusión por extensión
  en cualquier punto del árbol + telemetría fuera + verificación al
  empaquetar, y esta guarda en la suite.
- `--doctor` trataba `openai`/`psutil` como obligatorias (error duro).
  Ahora: obligatorias (fastapi, uvicorn, yaml, pydantic) = error;
  opcionales = aviso con la consecuencia exacta.
- Faltaban en el ZIP `.github/workflows/*` y `requirements-6.lock`
  (el instalador de Windows ya toleraba la ausencia). Ahora van en
  el paquete; el lock se genera con hashes (pip-tools) y pasa la
  verificación del propio generador.
- `desktop_app.py` leía el puerto de config.yaml ignorando
  `JARVIS_PORT`; ahora usa el mismo `resolve_bind()` que el servidor.
- El preflight de voz decía «no configurado o incompleto» en
  genérico; ahora nombra la pieza que falta.
- `VALIDATION.txt` declaraba 461 pruebas (heredado); se regenera
  con la cuenta real.
"""
import importlib.util
import re
from pathlib import Path

from core.ops import doctor
from core.ops.runtime_capabilities import build_voice_preflight

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent


def _deps_check(monkeypatch, tmp_path, missing_name):
    real = importlib.util.find_spec

    def fake(name, *args, **kwargs):
        return None if name == missing_name else real(name, *args, **kwargs)

    monkeypatch.setattr(importlib.util, "find_spec", fake)
    report = doctor.run_doctor(project_root=tmp_path, config={}, environ={})
    return next(c for c in report["checks"] if c["id"] == "dependencies")


def test_doctor_optional_openai_warns_with_consequence(monkeypatch, tmp_path):
    assert "openai" not in doctor._REQUIRED_DEPS
    assert "openai" in doctor._OPTIONAL_DEPS and "psutil" in doctor._OPTIONAL_DEPS
    check = _deps_check(monkeypatch, tmp_path, "openai")
    assert check["status"] == "warn"
    assert "modo local" in check["detail"]  # dice qué sigue funcionando


def test_doctor_required_missing_is_error(monkeypatch, tmp_path):
    check = _deps_check(monkeypatch, tmp_path, "fastapi")
    assert check["status"] == "error"
    assert "obligatorias" in check["detail"]


def test_desktop_app_uses_shared_resolve_bind():
    src = (ROOT / "desktop_app.py").read_text(encoding="utf-8")
    assert "resolve_bind(config)" in src
    assert 'app_config.get("port"' not in src  # ya no lee el puerto a mano


def test_voice_preflight_names_missing_pieces(tmp_path):
    report = build_voice_preflight(project_root=tmp_path, voice_status={
        "enabled": True, "ready": False,
        "model_present": False, "index_present": True,
        "xtts_model_present": False, "xtts_config_present": False,
        "piper_model_present": True, "piper_ready": True,
    })
    by_id = {c["id"]: c for c in report["checks"]}
    assert by_id["rvc"]["status"] == "warn" and ".pth" in by_id["rvc"]["detail"]
    assert "faltan" in by_id["xtts"]["detail"] and "config.json" in by_id["xtts"]["detail"]
    assert by_id["piper"]["status"] == "ok" and "presente" in by_id["piper"]["detail"]


def test_packaging_hygiene_gitignore_workflows_lock():
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "data/*.db" in gitignore
    assert (REPO / ".github" / "workflows" / "windows-desktop.yml").is_file()
    assert (REPO / ".github" / "workflows" / "ci.yml").is_file()
    lock = ROOT / "requirements-6.lock"
    assert lock.is_file()
    text = lock.read_text(encoding="utf-8")
    assert "--hash=sha256:" in text
    assert "/home/user" not in text  # sin rutas absolutas del entorno de build


def test_validation_report_is_current():
    text = (ROOT / "VALIDATION.txt").read_text(encoding="utf-8")
    assert "461 passed" not in text
    match = re.search(r"(\d{3,}) passed", text)
    assert match and int(match.group(1)) >= 830
