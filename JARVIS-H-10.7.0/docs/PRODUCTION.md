# JARVIS-H 10.7.0 — Edición Producción (v25)

Esta guía define qué separa a esta entrega de un prototipo y cómo se
despliega en serio. El número de build se conserva (10.7.0) porque el
contrato de la interfaz y la batería lo fijan; lo que cambia es la
disciplina operativa alrededor del mismo núcleo probado (680+ tests).

## Qué significa «salir del prototipo» aquí

| Área | Antes (prototipo) | Ahora (producción v25) |
|---|---|---|
| Arranque | Arrancaba aunque el puerto fuera inválido (traceback) | `main.py` valida y se niega con código 2 y mensajes accionables; `python main.py --doctor` audita antes de abrir el puerto |
| Logs | `jarvis.log` crecía sin límite | Rotación acotada (5 MB × 5, configurable), JSON opcional por entorno y `X-Request-ID` por petición con log de acceso sin cuerpos ni secretos |
| Salud | Solo `/api/health` | `/healthz` (liveness, sin dependencias) + `/readyz` (readiness con subsistemas) + `/api/health` compatible |
| Despliegue | `.bat` locales sin contrato | Dockerfile con usuario sin privilegios y HEALTHCHECK, `docker-compose.yml` con puerto solo-loopback y volúmenes, unidad systemd con preflight `--doctor` obligatorio y endurecimiento (`ProtectSystem`, `NoNewPrivileges`), ejemplo nginx con TLS |
| Seguridad en red | «No expongas 0.0.0.0» como consejo | Modo `JARVIS_ENV=production` lo hace cumplir: sin hosts de preview, token de API obligatorio fuera de loopback, documentación OpenAPI cerrada salvo apertura explícita |
| Calidad continua | Tests manuales locales | CI en GitHub (Python 3.11/3.12): doctor + pytest + tests de frontend `.cjs`; pyflakes y pip-audit como asesorías |
| Configuración | Variables dispersas sin inventario | `.env.example` completo y validado; `pyproject.toml` con metadatos del proyecto |

Pendiente honesto (no se maquilla): autenticación multiusuario con
cuentas y sesiones (hoy el modelo es de un solo usuario local con
CSRF por ejecución y token de API opcional), terminación TLS propia
(se hace en el reverse proxy), y la elección de licencia queda en manos
del propietario del proyecto.

## Instalación (patrón venv, recomendado en tu máquina)

```bash
cd JARVIS-H-10.7.0
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1   ·   Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python main.py --doctor          # preflight: debe salir «apto»
python main.py --doctor --llm    # opcional: sonda tu Ollama local
python main.py                   # http://127.0.0.1:8000
```

«Apto sin avisos» es el estándar; el aviso de entorno de desarrollo
desaparece al fijar `JARVIS_ENV=production` en tu `.env`. Los avisos se
corrigen, no se ignoran: cada uno trae la acción concreta.

## Despliegue con Docker

```bash
cd JARVIS-H-10.7.0
docker compose up -d --build
docker compose logs -f jarvis
```

El contenedor ejecuta sin privilegios, los datos viven en volúmenes
nombrados (`jarvis-data`, `jarvis-workspace`) y el puerto del host se
publica únicamente en `127.0.0.1:8000`. La imagen NO incluye tus bases
ni secretos (`.dockerignore`).

## Despliegue con systemd (Linux)

```bash
sudo cp deploy/jarvis-h.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now jarvis-h
# El servicio corre `--doctor` como ExecStartPre: configuración inválida = no arranca.
```

## Publicar en red real (cuando de verdad lo necesites)

1. El backend escucha solo en loopback (`JARVIS_HOST=127.0.0.1`).
2. Delante va un reverse proxy con TLS y tu autenticación (ver
   `deploy/nginx-jarvis-h.conf.example`): él termina HTTPS y reenvía a
   `127.0.0.1:8000`, inyecta `X-Request-ID` y, si activas el token,
   `X-Jarvis-Api-Token` solo tras su propia autenticación.
3. Activa `JARVIS_ENV=production` y `JARVIS_API_TOKEN=<secreto largo>`
   en el `.env` privado del backend. Con ambos, la API rechaza (401)
   cualquier llamada sin token salvo `/api/health`.
4. Nunca publiques el puerto 8000 directamente a internet: el modelo de
   confianza actual es «un usuario, una máquina» (hosts confiables +
   CSRF por ejecución), no una plataforma multiusuario.

## Variables de entorno (inventario completo)

| Variable | Defecto | Efecto |
|---|---|---|
| `JARVIS_ENV` | `development` | `production` activa todas las guardas |
| `JARVIS_HOST` / `JARVIS_PORT` | YAML o 127.0.0.1:8000 | Enlace del servidor |
| `JARVIS_ALLOWED_HOSTS` | — | Hosts confiables extra (coma) |
| `JARVIS_ALLOW_PREVIEW_HOSTS` | — | Solo vista previa embebida; prohibido en producción |
| `JARVIS_API_TOKEN` | vacío | Si se fija, `/api/*` exige `X-Jarvis-Api-Token` (salvo salud) |
| `JARVIS_ENABLE_DOCS` | — | Reabre /docs en producción solo si `=1` |
| `JARVIS_LOG_LEVEL` | YAML/`INFO` | Nivel de log |
| `JARVIS_LOG_FORMAT` | text (json en producción) | Formato de líneas de log |
| `JARVIS_LOG_MAX_MB` / `JARVIS_LOG_BACKUPS` | 5 / 5 | Rotación del log |
| `JARVIS_LLM_BASE_URL`, `JARVIS_LLM_API_KEY`, `JARVIS_MODEL_*` | Ollama local | Proveedor y modelos |
| `BRAVE_SEARCH_API_KEY`, `OPENAI_API_KEY` | vacías | Integraciones opcionales |
| `MR_PUZZLES_*`, `RVC_ROOT`, `RVC_PYTHON`, `JARVIS_TTS_*`, `JARVIS_VOICE_*` | apagado | Voz RVC local (v27); detalle en `docs/V27_MR_PUZZLES_VOICE.md` |

## Operación diaria

- **Estado**: `GET /healthz` (¿vivo?), `GET /readyz` (¿puede servir?),
  `GET /api/system/capabilities` (qué hay configurado, sin secretos).
- **Logs**: `data/logs/jarvis.log` (rotativo). Cada respuesta lleva
  `X-Request-ID`; en JSON, cada línea lo incluye para correlacionar.
- **Preflight tras tocar config**: `python main.py --doctor`
  (`--json` para scripts, `--strict` convierte avisos en fallo,
  `--llm` sonda el proveedor, `--bind` prueba el puerto).
- **Backups**: el servicio ya trae BackupService de SQLite; exporta
  además `workspace/` porque los binarios de proyecto no van dentro de
  las bases (ver SECURITY.md).
- **Actualización**: detén el servicio, copia la nueva versión, ejecuta
  `--doctor`, y arranca. Las bases SQLite migran solas por
  `CREATE TABLE IF NOT EXISTS` en sus almacenes.
- **CI**: cada push/PR corre doctor + pytest + frontend en GitHub
  Actions (`.github/workflows/ci.yml` en la raíz del repo).

## Verificación de esta entrega

`tests/test_131_v25_production.py` (15 tests): validación fail-fast,
guardas de producción, rotación y JSON de logs, middlewares ASGI
(request-id y token con 401/200/exenciones), doctor sobre proyecto
mínimo (config inválida y base corrupta detectadas), CLI del doctor y
rechazo de arranque inválido en subproceso, healthz/readyz reales y
existencia/contenido de los artefactos de despliegue y CI.
