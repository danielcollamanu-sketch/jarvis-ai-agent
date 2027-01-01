# JARVIS-H 10.7.0 — Mejora integral v65: la IA aprende (API, procesamiento y memoria)

Fecha de trabajo: 2026-12-31 (según el reloj del entorno).
Base: v64 publicada (`8d778f4`, tag `v64-liviano`).
Suite: **1037 passed, 1 warning** (12 pruebas nuevas en `tests/test_173_v65.py`).

## El encargo

«Mejora la API, y mejora el procesamiento de la IA y su capacidad de
APRENDER, mejoralo». La auditoría encontró que el aprendizaje ya
existía en la sesión web (feedback supervisado, registro de uso con
`recent_outcomes` y `last_used`, memoria explícita), pero con tres
huecos: la API v1 no podía enseñar nada, el ranking registraba los
resultados recientes sin usarlos, y la memoria rechazaba por diseño
aprender de lo declarado en la conversación. La v65 cierra los tres.

## La IA aprende de verdad (tres bucles)

1. **Ranking con recencia** (`core/skills/registry.py`): la calidad
   de cada herramienta ahora mezcla el histórico con la tasa de
   éxito de sus **últimos 20 resultados** (si hay ≥5), y la
   confianza se enfría a la mitad si la herramienta no se usa hace
   más de 45 días (vuelve hacia el prior bayesiano). Antes,
   `recent_outcomes` se guardaba y no influía en nada. Verificado
   con filas de uso sintéticas: peores recientes ⇒ peor puntuación;
   dato viejo ⇒ puntuación menor que el mismo dato fresco.
2. **Memoria declarativa** (`MemoryEngine.learn_from_message`):
   patrones estrictos en primera persona —«me llamo X», «tengo N
   años», «vivo en…», «soy de…», «trabajo como…», «mi X favorito
   es…»— se guardan como hechos con confianza **0.6** (la orden
   explícita «recuerda que…» sigue valiendo 1.0), con la misma red
   anti-secretos de `add_fact` y deduplicación por clave (repetir
   refuerza). Un saludo no aprende nada; un nombre con una clave al
   lado se guarda limpio («Ana», sin la clave). Cableado en los
   chats de sesión web y en la API v1 (incluido el streaming):
   verificado en vivo —«me llamo Daniel y tengo 40 años» →
   `memory_saved: true`—.
3. **Feedback también por API**: `POST /api/v1/feedback` (201)
   acepta el ejemplo supervisado y los `skill_ids` valorados, y
   alimenta el mismo almacén que la web (`runtime.learning` +
   `record_feedback` del registro), con el contrato honesto de
   siempre: `"model_weights_changed": false` — aprende por
   recuperación y por resultados, no reentrena pesos.

## API v1 ampliada

- `GET /api/v1/skills?q=&category=&safe_only=&limit=&offset=` —
  catálogo buscable y paginado (antes solo había conteos).
- `POST /api/v1/chat/stream` — SSE con el mismo agente que `/chat`
  (eventos start/cognition/phase/tool/chunk/end), rate limit por
  clave aplicado al abrir el flujo.
- `GET /api/v1/learning/stats` y `GET|POST /api/v1/learning/examples`
  — el estado del aprendizaje supervisado, visible para clientes.
- Jobs: `GET /jobs` acepta ya `offset` (la cola lo soporta con
  `LIMIT/OFFSET`; las llamadas viejas no cambian).
- Nueva skill `usage_insights` (Sistema): retrato del uso real —
  más usadas, éxito reciente, feedback y tiempos — con sugerencias
  de qué revisar. Catálogo: **268 herramientas, 266 seguras**. Su
  descripción se ajustó al detectar que la palabra «recientes» se
  aliasa al token `search` y secuestraba `web_search` (pin de
  `test_80` verde tras el arreglo).

## Procesamiento más rápido

- **Caché corta de respuestas offline** en el LLM
  (`_cached_offline`, 60 s / 256 entradas): las respuestas locales
  deterministas se repiten al instante en la segunda vez. Las
  preguntas con hora/fecha quedan fuera a propósito (no se sirve
  hora caducada), y solo se cachean aciertos (nunca `None`). La
  clave incluye modelo y mensaje normalizado; los stubs de tests
  construidos con `__new__` siguen funcionando (atributo perezoso).

## Conteos y assets

Barrido 267 → 268 / 265 → 266 y assets a `?v=64`; DOM 500 ids y
sesión web token+CSRF intactos. Durante el barrido se enmendó una
constante π corrupta por el reemplazo masivo de «265» (restaurada y
re-verificada: 180.000421° exactos).

## Límites honestos

Aprender aquí significa: ranking que pondera lo reciente, memoria
declarativa con confianza graduada y recuperación supervisada de
ejemplos validados. **No** hay reentrenamiento de pesos (el campo
`model_weights_changed: false` lo declara en cada feedback), ni
inferencia de datos personales más allá de lo declarado con patrón
estricto —los saludos y el ruido no se guardan—.
