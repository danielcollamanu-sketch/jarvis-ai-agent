"""Advanced HTML5 Canvas 2D engine starter template, embedded for project export."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_DIR = ROOT / "assets" / "project_templates" / "html5_2d_engine"
GAME_ENGINE_TEMPLATE = {
    "name": "Motor gráfico 2D · HTML5 Engine Lab",
    "description": "Motor 2D didáctico y modular con paso fijo, entidades/componentes, escenas, cámara, input, colisiones AABB, tilemap, partículas, carga de recursos y diagnóstico visual. Incluye un nivel de ejemplo jugable.",
    "files": {path.name: path.read_text(encoding="utf-8") for path in sorted(TEMPLATE_DIR.iterdir()) if path.is_file()},
}
