from __future__ import annotations
import logging
import os
import uvicorn
from core.settings import get_config


if __name__ == "__main__":
    config = get_config("config/config.yaml")
    app_cfg = config.get("app", {})
    # Solo loopback por defecto: la interfaz no se expone a la red local
    # salvo que se pida explícitamente con JARVIS_HOST / JARVIS_PORT
    # (p. ej. JARVIS_HOST=0.0.0.0 en un contenedor o entorno de vista previa).
    host = os.environ.get("JARVIS_HOST") or str(app_cfg.get("host", "127.0.0.1"))
    port = int(os.environ.get("JARVIS_PORT") or app_cfg.get("port", 8000))
    uvicorn.run(
        "backend.main:app",
        host=host,
        port=port,
        reload=False,
        log_level=str(app_cfg.get("log_level", "info")).lower(),
    )
