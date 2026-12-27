from __future__ import annotations
import os
import uvicorn
from core.settings import get_config


if __name__ == "__main__":
    config = get_config("config/config.yaml")
    app_cfg = config.get("app", {})
    # Solo loopback por defecto: la interfaz no se expone a la red local
    # salvo que se pida explícitamente con JARVIS_HOST / JARVIS_PORT.
    # Vista previa en iframe (Arena): JARVIS_HOST=0.0.0.0 más
    # JARVIS_ALLOW_PREVIEW_HOSTS=1 (hosts *.e2b.app + framing SAMEORIGIN).
    host = os.environ.get("JARVIS_HOST") or str(app_cfg.get("host", "127.0.0.1"))
    port = int(os.environ.get("JARVIS_PORT") or app_cfg.get("port", 8000))
    uvicorn.run(
        "backend.main:app",
        host=host,
        port=port,
        reload=False,
        log_level=str(app_cfg.get("log_level", "info")).lower(),
    )
