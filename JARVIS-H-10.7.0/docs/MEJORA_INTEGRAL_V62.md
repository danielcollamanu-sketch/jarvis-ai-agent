# JARVIS-H 10.7.0 — Mejora integral v62: API propia y tareas pesadas en paralelo

Fecha de trabajo: 2026-12-31 (según el reloj del entorno).
Base: v61 publicada (`da20665`, tag `v61-liviano`).
Suite: **978 passed, 1 warning** (5 pruebas nuevas en `tests/test_170_v62_api.py`).

## El encargo

El usuario preguntó si la IA tenía su propio API y pidió: «haz que
tenga su api propia y que sea mas eficiente en tareas pesadas y
complejas». La API interna de la sesión web ya existía (`/api/*` con
token + CSRF, que usa la propia interfaz), pero no era una superficie
pensada para clientes externos. Esta versión la construye y pone la
cola de trabajos a trabajar en paralelo.

## API propia: `/api/v1` con claves dedicadas

Nueva superficie versionada en `backend/api_v1.py`, documentada por
FastAPI en `/docs` con su propio tag «API pública v1»:

- `GET /api/v1/health` — estado, versión, uptime y pool de jobs.
- `GET /api/v1/capabilities` — catálogo real (238 totales, 236
  seguras), categorías y contadores de la cola (en cola/ejecutando).
- `POST /api/v1/chat` — el mismo agente (threadpool, perfil,
  memoria explícita y estilos de respuesta), con `session_id`
  generado si se omite.
- `POST /api/v1/jobs` (202) y `GET /api/v1/jobs/{id}` — trabajos
  pesados asíncronos con polling, para no bloquear al cliente.

**Autenticación**: claves dedicadas en cabecera `X-API-Key` o
`Authorization: Bearer <clave>`, configuradas con la variable
`JARVIS_API_KEYS` (lista por comas, **leídas en cada petición**:
rotar una clave no requiere reiniciar). El token maestro
`JARVIS_API_TOKEN` también se acepta como equivalente en v1. La
verificación vive en `ApiTokenMiddleware` y **solo** se aplica a
`/api/v1/*`: con claves configuradas, v1 sin clave devuelve 401; sin
claves, v1 sigue el modelo local histórico (abierta en loopback o
protegida por el token maestro). Las mutaciones v1 no usan
`require_csrf` a propósito: la credencial viaja en cabecera, no es un
secreto ambiental del navegador, y ese es precisamente el vector que
CSRF protege. La API de sesión web conserva token + CSRF intactos
(pines conductuales verdes en `test_security_hardening_62`,
`test_new_api_modules` y `test_api_runtime`).

**Rate limit por clave**: cada clave (o IP en modo abierto) tiene su
bucket (60/min) identificado por la huella SHA-256 de la clave —
nunca la clave en claro en memoria de buckets ni en logs. El 429 del
limitador existente se reutiliza tal cual.

## Eficiencia en tareas pesadas y complejas

- **Pool de workers de jobs** (`core/runtime/hybrid_runtime.py`):
  `JobWorker` pasa de un hilo fijo a `workers` hilos (1..8, defecto 1
  vía `JARVIS_JOB_WORKERS`). Es seguro porque el claim ya era
  transaccional (`BEGIN IMMEDIATE` + `UPDATE ... WHERE
  status='queued'` con rowcount comprobado): cada trabajo lo reclama
  un único worker y la ejecución ocurre fuera de la transacción, en
  paralelo real. Con `workers=1` el comportamiento histórico es
  idéntico (lo fija `test_hybrid_runtime`).
- **Lo que ya era eficiente se conserva**: el chat y el resto de
  handlers pesados ya corrían en threadpool (`run_in_threadpool`)
  sin bloquear el event loop, y los endpoints de trabajo devuelven
  202 + polling. `health`/`capabilities` ahora exponen el tamaño del
  pool y la profundidad de la cola para observarlo.
- La descripción OpenAPI de la app se corrige: decía «186
  herramientas» y el catálogo real es de 238.

## Honestidad y contratos

- DOM: 500 ids intactos (sin cambios de frontend; los assets siguen
  en `?v=61`). Sin `backdrop-filter` ni `transition:all`.
- Sin cambios en `/api/*` de sesión: mismos contratos, mismos pines.
- El chat v1 es la ruta directa del agente (con memoria explícita y
  estilos); no incluye la preparación de intenciones de escritorio
  propia de la sesión web, y así queda documentado en el módulo.
- Hueco previo conocido, no introducido aquí: la ruta de agente no
  normaliza aritmética en palabras («calcula 6 por 7» lo rechaza la
  skill `calculator`); el cerebro offline sí la resuelve. Se deja
  registrado en vez de maquillado.

## Verificación

Suite **978 passed** (5 nuevas en `test_170`). MANIFEST **311
entradas** con limpieza verificada; ZIP
`JARVIS-H-10.7.0-v62-eficiente.zip` y TXT gemelo en raíz,
`descargas/` y `docs/`.
