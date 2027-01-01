# IA — JARVIS-H 10.7.0 (restaurada desde Google Drive)

La IA de tu carpeta **IA** de Google Drive ya está creada y ejecutándose en este
repositorio, en la carpeta [`JARVIS-H-10.7.0/`](JARVIS-H-10.7.0/).

## Instrucciones permanentes del usuario

- **«Mejóralo» = mejora integral.** Cuando el usuario diga «mejoralo»
  (o equivalente), perfeccionar y mejorar **absolutamente todo** el
  proyecto: código, infraestructura, interfaz, voz, memoria, skills,
  seguridad, documentación y empaque — en una pasada completa, con el
  proceso habitual (implementar, probar, suite completa, docs, ZIP/TXT,
  commit, tag, Release, comentario en el PR y preview). Sin recortar el
  alcance a «lo más fácil»: todo lo verificable se mejora de verdad.
  Lo único que sigue fuera es lo que exige el hardware real del usuario
  (CUDA, Playwright/escritorio real, modelos de voz locales): eso se
  declara como fase siguiente, jamás se simula ni se afirma sin pruebas.

## Procedencia y verificación

- Origen: `JARVIS-H_10.7.0_Adaptive-Interaction-Showrunner-Tool-Workbench.zip`
  (carpeta **IA** de tu Drive, 2.489.829 bytes).
- **SHA-256 verificado** contra `JARVIS-H_10.7.0_SHA256.txt` de Drive:
  `26743aa2f5f49d865febfb8a35b8a6620283945b7193be179b72d3cb3a935d9e` ✔ coincide.
- Se revisó el código antes de ejecutarlo: sin claves hardcodeadas ni webhooks
  de exfiltración. Es un agente con herramientas (subprocess/eval en skills),
  con frenos por defecto: modo supervisado, aprobaciones, raíces permitidas,
  control de escritorio deshabilitado y superficie solo-loopback por defecto.

## Qué incluye (todo lo del proyecto)

- **Interacción adaptativa 10.7.0**: 4 estilos de comunicación (conversación
  natural, apoyo calmado, mentor paciente, anfitrión lúdico), profundidad
  explicativa por niveles y **director de expresiones** por puntuación de
  señales (filtra negaciones como «no hay ningún error»), con pack visual
  **fan-made** de Mr. Puzzles (el pin de Pinterest de referencia exacta no fue
  accesible; ver `JARVIS-H-10.7.0/docs/PINTEREST_REFERENCE_STATUS.md`).
- **Guías de herramientas**: cada skill expone caso de uso, pasos, verificación,
  recuperación ante fallos y límites; `tool_discover` transporta su guía.
- **Backend FastAPI** (`backend/main.py`): chat SSE, memoria SQLite, tareas,
  skills/registry, workflows, conocimiento, aprendizaje adaptativo,
  evolución con aprobación, proyectos/artefactos, jobs en segundo plano,
  notificaciones/recordatorios, diagnósticos de salud, perfiles y backups.
- **Frontend** (`frontend/`): `app.js`, `face_expressions.js`,
  `emotion_voice.js`, facepack showrunner (14 expresiones) y motor Canvas 2D.
- **Voz**: síntesis/reconocimiento del navegador y proveedores locales
  opcionales (Whisper/Piper/XTTS) desactivados por defecto.
- **Configuración** en `config/config.yaml` + `config/personalities.yaml`
  (personalidad `puzzle_showrunner`, voz `es-PE`).

## Validación ejecutada aquí (2026-12-26)

- `pytest -q` → **461 passed** (con extras de office: Pillow, openpyxl… y numpy).
- `node --check` en `app.js`, `face_expressions.js`, `emotion_voice.js` ✔
- Tests frontend `.cjs`: emotion_voice (10), canvas 2D smoke, face
  expressions y face assets (14) ✔
- Coincide con el `VALIDATION.txt` de tu paquete 10.7.0.

## Cómo ejecutarla

```bash
cd JARVIS-H-10.7.0
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt   # + extras si los quieres
.venv/bin/python main.py                          # http://127.0.0.1:8000
```

Por defecto escucha **solo en loopback** (127.0.0.1:8000). Solo para entornos
controlados puedes fijar `JARVIS_HOST=0.0.0.0`, `JARVIS_PORT=...` y hosts
extra en `JARVIS_ALLOWED_HOSTS=...` (parche mínimo aplicado en `main.py` y
`backend/main.py`; sin esas variables, el comportamiento original no cambia).

## Activar el motor de conversación (importante)

La interfaz, la memoria, las skills locales y el sistema de cognición funcionan
sin modelo, pero **las respuestas de chat necesitan un LLM** (OpenAI-compatible).
Por defecto apunta a Ollama local (`llama3:8b` en `http://127.0.0.1:11434/v1`).
En tu PC:

```bash
ollama pull llama3:8b
ollama serve
```

o configura en `.env` (ver `.env.example`): `JARVIS_LLM_BASE_URL`,
`JARVIS_LLM_API_KEY`, `JARVIS_MODEL_PRIMARY`, etc. Sin motor verás el aviso
«No pude conectar con el motor lingüístico…», tal como está diseñado.

## Relación con el agente anterior de este repo

La carpeta raíz (`core/`, `device/`, `network/`, `skills/`, `main.py`) es la
versión previa de `jarvis-ai-agent` y **se conserva intacta**. JARVIS-H 10.7.0
es la línea posterior (otra arquitectura: `backend/`, `frontend/`, `voice/`,
`tools/`, `engine/`) y vive en su propia carpeta para no mezclar ambas.

## Mejora de procesamiento «best-of» (aplicada después de la restauración)

A partir del ranking del Short «La mejor IA para cada cosa», el pipeline ahora
incluye un **router por dominio** (`core/brain/best_of.py`): escribir →
estilo Claude, investigar →Perplexity, apps/webs →Replit, estudiar →
NotebookLM (desde tus documentos), programar →Claude Code y negocios →
analista Claude, con ChatGPT como generalista de fallback. Sin llamadas
extra al modelo: la especialización viaja en el brief operativo y en
`cognitive_profile.best_of`. Además: caché LRU del análisis cognitivo
(se repetía 2–3 veces por turno) y empaquetado de contexto sin duplicados
(−52,8 % de caracteres en contexto solapado, benchmark local). Detalle y
mediciones en [`JARVIS-H-10.7.0/docs/BEST_OF_PROCESSING.md`](JARVIS-H-10.7.0/docs/BEST_OF_PROCESSING.md).
Tests: **473 passed** (461 originales + 12 nuevos en `tests/test_108_best_of_processing.py`).

## Nota sobre tu Drive

La reorganización de Drive quedó **propuesta y sin ejecutar** (esperando tu
confirmación). En esta sesión solo se leyó la carpeta IA y se descargó el ZIP
a este workspace para restaurarlo; no se movió, renombró, borró ni compartió
nada en tu Drive.


## Sprites del usuario e interfaz según boceto (aplicado)

Se usó la **hoja de sprites aportada por el usuario** (Mr. Puzzles, 1080×1080,
rejilla exacta de 60×60 px = 18×18 celdas, 201 tiles con contenido). De ella
se generaron **24 expresiones** normalizadas a 320×320 en
`JARVIS-H-10.7.0/frontend/static/facepacks/imported/` (+ `manifest.json` con
sha256 por archivo). La hoja completa quedó archivada en
`JARVIS-H-10.7.0/assets/characters/mr_puzzles/user-sprite-sheet.png`.
Prioridad de render del avatar TV en `face_expressions.js`:
**API `/api/face-assets` > pack de la hoja del usuario > pack incluido
fan-made**. Estados asignados visualmente, p. ej. `maniacal` (sonrisa de
terror, r0c5), `insane` (demonio, r2c13), `blushing` (corazones, r10c0),
`narcissistic` (ojos $ , r10c3), `scheming` (trollface, r3c16).

También se aplicó la **distribución del boceto del usuario**
(`JARVIS-H-10.7.0/assets/interface-wireframe-v3.png`): historial de
conversaciones en el rail izquierdo; herramientas en la barra superior;
botón **SEGUNDO PLANO** arriba a la derecha; sugerencias sobre el chat; la
respuesta de la IA como zona central principal; la TV con la expresión según
la emoción/personalidad a la derecha del centro; el puerto del prompt abajo
con el botón de hablar por audio integrado; botón **AJUSTES** en la franja
inferior; y el panel **«lo que la IA quiere aprender»** (entrenamiento
adaptativo) como rail vertical derecho extremo. Se conservaron todos los
IDs funcionales existentes (tests + JS no se rompen).

Tests tras este cambio: **478 passed** (pytest; +5 en
`tests/test_109_interface_wireframe.py`) y los 5 tests frontend `.cjs` en
verde (incl. `test_face_sheet_pack.cjs`, 10 assertions).


## Método carpeta-agente + esfuerzo/respaldo (de los videos, sin tocar la base)

Capa aditiva a partir de los videos «Crea tu primer AGENTE de IA en 15
minutos» (Xavier Mitjana) y «Guía Completa de CLAUDE: de Cero a Experto
2026» (Andrés Garza). Detalle en
[`JARVIS-H-10.7.0/docs/AGENT_METHOD_AND_GROUNDING.md`](JARVIS-H-10.7.0/docs/AGENT_METHOD_AND_GROUNDING.md):

- **Método carpeta-agente**: workspaces en `data/agent_workspaces/<slug>/`
  con `contexto/`, `habilidades/`, `memoria/`, `proyectos/` y manual
  `AGENTS.md` editable (en el panel «lo que la IA quiere aprender»). De una
  corrección tuya, JARVIS-H extrae los criterios («siempre…», «nunca…») a
  su memoria de criterios y puede consolidarlos en una **habilidad**
  `SKILL.md` ordenada — el paso «primero a mano, luego bien a la primera»
  del video. Si nombras un proyecto, su contexto del proyecto se carga solo.
- **Esfuerzo por tarea** (guía Claude): nivel rápido/equilibrado/profundo
  tipo Haiku/Sonnet/Opus según complejidad, evidencia y riesgo, con
  directivas para investigar con fuentes, entregar documentos listos y
  enseñar paso a paso. Tu elección de modo en la UI siempre manda.
- **Reglas de oro** en cada brief: si falta información, preguntar en vez
  de inventar; aplicar siempre los criterios del manual.
- **Auditoría de respaldo**: marca «RESPALDO DÉBIL» cuando afirma cifras o
  fechas sin citar fuentes (o con certeza absoluta sin evidencia); es
  consultiva y no bloquea respuestas. Cuenta fuentes, no verifica la verdad.

La base no se modificó: sin archivos de manual no hay contexto extra, y los
tests previos siguen verdes. Tests: **492 passed** (478 + 14 en
`tests/test_110_agent_method_processing.py`).


## Sprites reemplazados + TV autónoma (sin botones)

- Los 16 retratos del pack incluido (`facepacks/showrunner/`) fueron
  **reemplazados por tiles de tu hoja** (RGBA 320×320, sha256 nuevo en el
  manifiesto para invalidar caché; origen actualizado, sigue siendo
  fan-made no oficial). Ya no se ve ningún retrato anterior: API propia >
  tu hoja importada > pack incluido… y los tres son ahora tus sprites.
- **La cara actúa sola mientras JARVIS-H habla**: cada fragmento del
  streaming alimenta el detector de expresiones existente, así que la TV
  cambia de expresión según lo que se está diciendo (alegre ante «excelente»,
  preocupado ante un error, riendo ante una broma…) con un badge
  «HABLANDO · EXPRESIÓN AUTOMÁTICA» y un brillo pulsante en la TV. La voz
  (local o del navegador) también enciende ese modo sin tocar nada.
- **Un poco autónoma en espera**: tras 20 s sin interacción, deriva
  suavemente entre curiosidad/presunción/mofa/guiño cada ~14 s
  («MODO AUTÓNOMO»); se suspende al hablar o al interactuar, y respeta
  `prefers-reduced-motion`. Los botones de previsualización quedan como
  atajo opcional (ya no hacen falta).
- Interfaz: TV más grande y con panel fijo (sticky), y el rail derecho —
  donde vive la TV — ahora también se ve en pantallas medianas y móvil
  en lugar de ocultarse a ≤1180 px.

Tests: `test_face_autonomy.cjs` (hablando + idle + supresiones),
`tests/test_111_autonomous_face.py` (reemplazo píxel a píxel y hooks).
Suite total: **495 passed** + los 6 tests frontend `.cjs` en verde.

## Perfil del modelo adjunto: Qwen2.5-Coder-7B-Instruct replicado

De los archivos que adjuntaste (config/tokenizer/README de
**Qwen2.5-Coder-7B-Instruct**, Apache-2.0; los pesos de 15,2 GB no venían),
JARVIS-H replicó su “ADN” de procesamiento sin tocar la base:

- `config/model_profile.json` + `core/brain/model_profile.py`: arquitectura
  (7,61B, 28 capas, vocab 152064), contexto 32768 → 131072 con YaRN y
  **muestreo copiado verbatim** (temp 0.7, top_p 0.8, top_k 20, rep 1.1) con
  ajuste por dominio (código 0.3, razonamiento 0.35, investigación 0.5).
- `render_chatml()`: reimplementación fiel de su plantilla ChatML — system
  único primero, bloque `<tools>`, respuestas `<tool_call>`, resultados
  `<tool_response>` agrupados — para cuando se use su endpoint crudo.
- Cableado real: cada turno expone `model_profile` en la cognición y reenvía
  **`top_p=0.8` al proveedor** (chat y streaming) solo cuando el agente lo
  pasa; la temperatura sigue gobernada por `task_temperatures`. Directivas de
  “agente de código” y de contexto largo en el brief; `estimated_tokens` por
  mensaje en `prompt_craft`.
- El modelo quedó instalado como **cerebro técnico** en
  `config/config.yaml` (`models.technical: qwen2.5-coder:7b`): en tu PC solo
  falta `ollama pull qwen2.5-coder:7b` (o importar tu GGUF con el Modelfile
  del documento, con los parámetros copiados).

Detalle y límites honestos en
[`JARVIS-H-10.7.0/docs/QWEN_CODER_PROFILE.md`](JARVIS-H-10.7.0/docs/QWEN_CODER_PROFILE.md).
Tests: **502 passed** (495 + 7 en `tests/test_112_model_profile.py`).

## Capa v11 — herramientas coder, autonomía supervisada e interfaz nueva

Sobre el perfil Qwen: 3 herramientas nuevas (`js_syntax_check`,
`code_scaffold`, `text_sections`; registro en 96 skills / 94 seguras), el
agente acepta el protocolo nativo `<tool_call>{name,arguments}</tool_call>`
además de su JSON propio, andamiaje de razonamiento profundo
(descomponer → verificar → autocríticar) para el nivel `deep`,
semi-autonomía supervisada (planes de pasos seguros ante objetivos
abiertos, siempre con parada y permiso ante lo irreversible) e interfaz
reescrita desde cero (`style.css` único) siguiendo el boceto: historial,
herramientas, segundo plano, sugerencias, respuesta, TV con el sprite,
prompt + audio, ajustes y panel «lo que la IA quiere aprender».

Detalle en
[`JARVIS-H-10.7.0/docs/CODER_TOOLS_AUTONOMY_AND_INTERFACE.md`](JARVIS-H-10.7.0/docs/CODER_TOOLS_AUTONOMY_AND_INTERFACE.md).
Tests: **515 passed** (502 + 13 en `test_113/114/115`) + 6 `.cjs` frontend.

## Expansión v12 — 41 herramientas más, cerebro ampliado, interfaz agrandada

Registro: **96 → 137 skills** (135 seguras para el agente). Módulo nuevo
`core/skills/expansion_tools.py` con utilidades deterministas de texto,
codificación, datos, desarrollo (validador JSON Schema, SemVer, cron real),
red y fechas — todas acotadas, sin red ni efectos secundarios. El cerebro
crece: más verbos y mappings en la autonomía supervisada, checklists de
verificación por dominio en el razonamiento profundo (v1.1.0) y más
cobertura en la pasada de verificación. La interfaz se agranda: sección
«Universo de herramientas» con 36 accesos directos en la vista de
habilidades, TV del sprite de 216 → 254 px y tipografía mayor en todo el
escenario (IDs y ganchos del boceto intactos).

Detalle en
[`JARVIS-H-10.7.0/docs/EXPANSION_V12.md`](JARVIS-H-10.7.0/docs/EXPANSION_V12.md).
Tests: **524 passed** (515 + 9 en `test_116_expansion_tools.py`) + 6 `.cjs`.

- **Entrega completa + v13 (Opus 5.5)**: previsualización en vivo verificada y
  ZIP con todos los archivos de la IA (`JARVIS-H-10.7.0-completo.zip`). 8
  herramientas coder nuevas (`git_diff_parse`, `jwt_decode`, `sql_query_builder`,
  `env_file_audit`, `function_extract`, `http_status_info`, `uuid_parse`,
  `markdown_to_text`) → **145 skills** (143 seguras). Autocrítica
  (`verification_pass`) cableada en el agente solo en nivel profundo, pedido
  con el conteo de citas del grounding y expuesta en el evento `end`
  (consultiva). Corregido el bug de clave `tier`/`effort_tier` que impedía
  activar el razonamiento profundo en el flujo real, y añadido bonus de
  ranking para el núcleo cotidiano en consultas genéricas. Tests: **532
  passed** + 6 `.cjs`. Detalle en
  [`JARVIS-H-10.7.0/docs/HANDOVER_AND_V13.md`](JARVIS-H-10.7.0/docs/HANDOVER_AND_V13.md).
- **v14 «al tope»**: 12 herramientas deterministas nuevas (`levenshtein_distance`,
  `summarize_text`, `case_convert`, `config_parse` con secretos enmascarados,
  `timezone_convert`, `cron_describe`, `xml_pretty`, `log_filter`,
  `integer_tools`, `business_days`, `markdown_table`, `json_to_csv`) → **157
  skills** (155 seguras). Caché de tokens en el ranker (sin cambio de
  comportamiento) y auditoría de descripciones frente a la canonicalización de
  sinónimos del tokenizador («suma»/«raíz»→`calculator`). Interfaz: sección
  «DATOS Y DEV · V14» con 12 tarjetas y contadores a 157. Tests: **545 passed**
  + 6 `.cjs`. ZIP completo regenerado. Detalle en
  [`JARVIS-H-10.7.0/docs/V14_MAXIMUM.md`](JARVIS-H-10.7.0/docs/V14_MAXIMUM.md).
- **v15 «Perfección»**: 9 herramientas nuevas (`git_log_parse`, `yaml_pretty`
  con enmascarado, `word_diff`, `sparkline`, `iban_tools` mod-97,
  `phone_normalize` E.164, `binary_codec`, `text_wrap`, `moon_phase`) → **166
  skills** (164 seguras). Guardarraíles permanentes en `test_119`: auditoría
  anti-secuestro del token canónico `calculator` y consulta matemática en
  español. `deep_reasoning` v1.2.0: alias `code→coding`/`business→planning`
  (los checklists por dominio nunca se aplicaban con los nombres cortos de
  `prompt_craft`) + ítems enlazados a las herramientas recientes. Interfaz:
  sección «PERFECCIÓN · V15». Tests: **558 passed** + 6 `.cjs`; LOC 37.375.
  Detalle en
  [`JARVIS-H-10.7.0/docs/V15_PERFECTION.md`](JARVIS-H-10.7.0/docs/V15_PERFECTION.md).
- **v16 Procesamiento + cara + herramientas a prueba de errores**: métodos de
  las guías «stack de IAs» (Paco Vida), «así funciona la IA» (Luis René) y
  «cómo aprende una IA» (Sinaptik). Procesamiento: detección de información en
  vivo con búsqueda obligatoria, circuito de documentos largos
  (`text_sections`→`summarize_text`→síntesis) con perfil `documentos` estilo
  Gemini, preguntas de profundización estilo Perplexity, verificación de
  cifras/fechas sin fuente, `deep_reasoning` 1.3.0. Cara: `expressSweep` hace
  que la expresión siga el contenido frase a frase mientras la IA habla
  (audio local y síntesis del navegador), parado automático al terminar;
  léxico ES/EN ampliado. Herramientas: auditoría de mutación sobre las 166
  skills (2 crashes reales corregidos en `readability_score` y
  `bmi_calculator`; 0 crashes tras el arreglo) y potencia nueva en `time_now`
  (IANA), `uuid_generator` (v5), `json_path_query` (negativos y `[*]`) y
  `sentiment_analysis` (lexicón y negación). Tests: **572 passed** + 6 `.cjs`;
  LOC 37.820. Detalle en
  [`JARVIS-H-10.7.0/docs/V16_PROCESSING_FACE_AND_TOOLS.md`](JARVIS-H-10.7.0/docs/V16_PROCESSING_FACE_AND_TOOLS.md).
- **v17 Online/Offline + profundidad + herramientas complejas**: modo
  ONLINE/OFFLINE verdadero (`core/brain/connectivity.py` espejo de
  `BRAVE_SEARCH_API_KEY` + override `JARVIS_MODE`), endpoint
  `GET /api/connectivity`, directiva OFFLINE en el procesamiento y distintivo
  ●/○ en la interfaz con sondeo. Razonamiento más profundo: señal
  «varias preguntas» en el esfuerzo, `deep_reasoning` 1.4.0 (política de
  supuestos, doble verificación de cifras, extracción de supuestos en
  `verification_pass`). Herramientas: 6 complejas nuevas
  (`json_schema_generate`, `table_pivot`, `text_redact` con checksums,
  `log_analyze` por firmas, `markdown_report_builder`, `regex_explain`) →
  **172 skills** (170 seguras); `calculator` +5 funciones, `hash_text`
  +sha3_256. Cara autónoma re-verificada escribiendo por chunks. Tests:
  **591 passed** + 6 `.cjs`; re-auditoría de mutación: 0 crashes; LOC 38.808.
  Detalle en
  [`JARVIS-H-10.7.0/docs/V17_ONLINE_OFFLINE_DEPTH.md`](JARVIS-H-10.7.0/docs/V17_ONLINE_OFFLINE_DEPTH.md).
- **v18 Perfeccionamiento (auditoría profunda)**: guardia ReDoS única
  (`pattern_is_risky`/`run_bounded` en `expansion_tools`) aplicada a
  `regex_tester`, `regex_extract`, `regex_explain`, `pattern` de JSON Schema
  y la nueva `regex_replace` (antes `regex_tester` se colgaba >20 s con
  `(a+)+$`). `loan_schedule`: tope de tasa 1000 % y overflow → error claro
  (fallo real de fuzz). Frontera del agente documentada
  (`AGENT_EXCLUDED_SKILLS = {secure_token, task_create}` + pin). Auditoría
  CSRF: 0 rutas sin protección. Pyflakes limpio (~25 muertos fuera),
  `list_stats` O(n²)→Counter, test flaky de experiencias estabilizado
  (ventana de 100 filas). Procesamiento: señal de corrección del usuario en
  `prompt_craft`, marcas de sobreconfianza en `verification_pass`,
  `llm_configured` en conectividad/badge, pausa de la cara al ocultar la
  pestaña. Herramientas: `regex_replace`, `timestamp_parse`,
  `json_yaml_convert` → **175 skills** (173 seguras). Tests: **615 passed**
  + 6 `.cjs`; fuzz 0 crashes; LOC 39.610. Detalle en
  [`JARVIS-H-10.7.0/docs/V18_PERFECTION_PASS.md`](JARVIS-H-10.7.0/docs/V18_PERFECTION_PASS.md).
- **v19 Bucle pide→mira→corrige (estilo Opus 5.6)**: batería benchmark de
  16 tareas exactas (`test_124`, marcador perfecto) que duplica las pruebas
  de los vídeos a escala determinista. Herramientas: `code_verify_loop`
  (escribe→prueba→corrige estático, sin ejecutar: sintaxis con sugerencia,
  heurísticas de nombres/imports, conteo de asserts), `invoice_organizer`
  (facturas con duplicadas, totales y prioridad de pago) y `quiz_builder`
  (quiz jugable con rondas, dificultad ×1/×2/×3 y aprobado 60 %) →
  **178 skills** (176 seguras). Procesamiento: `deep_reasoning` 1.5.0
  (`self_review` «mira tu borrador como una pantalla», `completeness`
  anti-brevity), `verification_pass` con `review_score` 0-100 y acciones de
  auto-revisión, señal de corrección con verbos de ajuste iterativo.
  Interfaz: botón **DETENER** que aborta el streaming conservando el texto
  parcial y deteniendo la cara. Tests: **627 passed** + 6 `.cjs`; fuzz 0
  crashes; LOC 40.550. Detalle en
  [`JARVIS-H-10.7.0/docs/V19_OPUS56_LOOP.md`](JARVIS-H-10.7.0/docs/V19_OPUS56_LOOP.md).
- **v20 Tareas complejas**: `workflow_compose` gana pasos condicionales
  (`when` con `$ref`/`equals`: saltar sin romper el flujo) y opcionales
  (`optional`: su fallo ya no detiene las ramas independientes; el fallo
  duro conserva el comportamiento anterior). Herramientas: `csv_reconcile`
  (diff por clave de dos CSV), `schedule_conflicts` (solapes por
  persona/recurso con minutos) y `table_join` (JOIN SQL) → **181 skills**
  (179 seguras). `text_redact` suma DNI/NIE con checksum mod-23 y JWT.
  Procesamiento: señal multiparte en `prompt_craft` (pasos verificados) y
  bandera de texto largo sin estructura en `verification_pass`.
  Correcciones por fuzz agresivo: 8 puntos `int()` ya capturan
  `OverflowError` (uuid/secure_token/_integer/http_status…). Interfaz:
  Ctrl+K al buscador y grupo «COMPLEJAS · V20». Tests: **638 passed** + 6
  `.cjs`; fuzz 0 crashes; LOC 41.225. Detalle en
  [`JARVIS-H-10.7.0/docs/V20_COMPLEX_TASKS.md`](JARVIS-H-10.7.0/docs/V20_COMPLEX_TASKS.md).
- **v21 Previsualización visible + interfaz del boceto**: la preview de
  Arena no cargaba por dos bloqueos — bind a `127.0.0.1` y cabeceras
  anti-iframe (`X-Frame-Options: DENY`, `frame-ancestors 'none'`) más
  `TrustedHost` solo-loopback. Ahora: `_build_trusted_hosts()` pura
  (loopback por defecto; `*.e2b.app` solo con
  `JARVIS_ALLOW_PREVIEW_HOSTS=1`) y framing `SAMEORIGIN`/`'self'` solo con
  ese opt-in (por defecto DENY intacto, pins de seguridad verdes). Arranque
  preview: `JARVIS_HOST=0.0.0.0 JARVIS_ALLOW_PREVIEW_HOSTS=1`. Interfaz:
  icono de la IA (favicon + cara TV 254 px) con la leyenda del boceto
  «Expresión según su emoción y personalidad…» bajo la expresión, barra
  superior con HERRAMIENTAS y SEGUNDO PLANO en la esquina, buscador con
  pista de Ctrl+K. Tests: **646 passed** + 6 `.cjs`; LOC 41.464. Detalle en
  [`JARVIS-H-10.7.0/docs/V21_PREVIEW_AND_INTERFACE.md`](JARVIS-H-10.7.0/docs/V21_PREVIEW_AND_INTERFACE.md).
- **v22 Barra centrada + herramientas anchas + emoción por tu pedido y tu tono**:
  el puerto del prompt y la ventana de chat quedan centrados a 880 px; las
  rejillas laterales pasan de 205/320/270 a 252/336/288 (y 244/232 en
  pantallas ≤1180 px, el tamaño de la captura). La cara y la voz ahora leen
  la **entrega** de tu mensaje (`deliveryCues`: mayúsculas, `¡!`, `??`, emoji,
  urgencia) además de su contenido (`requestEmotion`), con `onRequest` al
  enviar, siembra del primer frame en `speakingText`/`expressSweep`,
  cierre empático ante tono negativo fuerte y prosodia que escucha tu tono
  (`JHVoice.detect(texto, pedido)`). Tres herramientas nuevas espejo en el
  servidor —`emotion_analyze`, `tone_rewrite` (7 tonos con registro de
  cambios) y `speech_script`— para **184/182**, con el secuestro de ranking
  `noticia→search` diagnosticado y corregido en las pistas. Tests:
  **661 passed** + 7 `.cjs`; fuzz 5.562 llamadas, 0 crashes. Detalle en
  [`JARVIS-H-10.7.0/docs/V22_CENTERED_EMOTION.md`](JARVIS-H-10.7.0/docs/V22_CENTERED_EMOTION.md).
- **v23 Reconstructor + laboratorio local**: dos piezas aportadas por el usuario
  (generadas con otra IA), revisadas y probadas antes de integrarlas.
  `tools/reconstruir_jarvis.py` convierte el `.txt` completo de vuelta en el
  árbol de archivos con validación estricta de rutas (sin `..`, sin nombres
  reservados de Windows, sin duplicados case-fold; nunca sobrescribe) —
  round-trip verificado: 241/241 archivos sin diferencias reales.
  `jarvis_lab.py` es un laboratorio CLI independiente (solo Ollama en
  localhost, sin tocar servidor ni permisos): modo profundo en 4 etapas
  plan→borrador→revisión→final con revisor opcional en otro modelo, memoria
  SQLite por proyecto que solo guarda lo aprobado con `recordar`, fuentes
  `--fuente` como datos no verificados e imágenes vía modelo visual local;
  honesto en que revisar no verifica hechos ni ejecuta código. Sin
  habilidades nuevas (184/182 intactos); suite **670 passed**. El `.txt`
  de entrega se regeneró como v23 con ambas piezas. Detalle en
  [`JARVIS-H-10.7.0/docs/V23_LAB_AND_REBUILDER.md`](JARVIS-H-10.7.0/docs/V23_LAB_AND_REBUILDER.md).
- **v24 Método del laboratorio como habilidades**: `deep_task_scaffold` lleva el
  flujo de 4 etapas del `jarvis_lab` al agente como andamiaje puro (plan con
  criterios de aceptación observables, borrador, contraste y versión final,
  con notas relevantes rankeadas, etiquetas evidencia/inferencia/dato
  faltante y límites honestos) y `memory_recall_rank` rankea notas ya
  confirmadas por solape de palabras sin tocar disco — **186/184**. La
  directiva multiparte de `prompt_craft` suma criterios de aceptación y
  etiquetado de evidencia; el reconstructor gana modo `--check` (valida y
  resume sin escribir). Tests: **680 passed** + 7 `.cjs`; fuzz 5.628 llamadas,
  0 crashes. Detalle en
  [`JARVIS-H-10.7.0/docs/V24_LAB_SKILLS.md`](JARVIS-H-10.7.0/docs/V24_LAB_SKILLS.md).
- **v25 Edición Producción (fin del prototipo)**: `python main.py --doctor`
  audita el despliegue antes de arrancar (Python, dependencias, config
  válida, directorios escribibles, quick_check SQLite en solo lectura,
  disco, versión declarada y sonda LLM con `--llm`) y el arranque se niega
  con código 2 si la config es inválida. `JARVIS_ENV=production` prohíbe
  hosts de preview, exige `JARVIS_API_TOKEN` fuera de loopback (middleware
  401 con exención de salud) y cierra la doc OpenAPI salvo apertura
  explícita. Logs rotativos acotados con JSON en producción y
  `X-Request-ID` correlado en cada respuesta; sondas `/healthz` y
  `/readyz`. Despliegue reproducible: Dockerfile sin privilegios +
  HEALTHCHECK, compose solo-loopback, systemd con preflight obligatorio
  y endurecimiento, nginx TLS de ejemplo, CI en GitHub (doctor + pytest
  + frontend .cjs). Detalle en
  [`JARVIS-H-10.7.0/docs/PRODUCTION.md`](JARVIS-H-10.7.0/docs/PRODUCTION.md).
- **v26 Degradación elegante sin modelo**: sin Ollama ya no hay
  `APIConnectionError` al saludar. `core/brain/offline_fallback.py`
  responde en local lo básico (saludos «hola» incluido el caso de la
  captura, hora/fecha, aritmética AST acotada, identidad, capacidades y
  estado) y para el resto guía la reconexión (`ollama pull`,
  `main.py --doctor --llm`) conservando el prefijo histórico que
  planificación/revisión detectan. Tras agotar intentos la salud queda
  `offline` y lo simple responde al instante; la habilidad `calculator`
  acepta `× ÷ −` y coma decimal. Tests: **705 passed** + 7 `.cjs`.
  Detalle en
  [`JARVIS-H-10.7.0/docs/V26_OFFLINE_FALLBACK.md`](JARVIS-H-10.7.0/docs/V26_OFFLINE_FALLBACK.md).
- **v27 Voz Mr. Puzzles (RVC local)**: integración completa del paquete
  aportado (NVIDIA + TTS local) sobre el JARVIS-H real: pipeline
  texto→XTTS/Piper→RVC→WAV (`voice/rvc_config|tts_engine|rvc_engine|
  mr_puzzles_pipeline|player`), conversión con argv fijo sin shell y
  timeout, pitch por emoción, endpoints status/synthesize/audio con
  CSRF y rate-limit, panel «VOZ MR. PUZZLES · RVC» en la interfaz,
  check en el doctor, config `voice.mr_puzzles` + variables
  `MR_PUZZLES_*`/`RVC_*` y `.gitignore` para que el `.pth` nunca se
  versione. Apagada por defecto; sin motor/modelo responde 503 con la
  lista exacta de piezas faltantes. Detalle en
  [`JARVIS-H-10.7.0/docs/V27_MR_PUZZLES_VOICE.md`](JARVIS-H-10.7.0/docs/V27_MR_PUZZLES_VOICE.md).
- **v28 Resiliencia LLM + modo local ampliado**: arreglo en origen del
  «No pude conectar con el motor lingüístico» — cortocircuito de 60 s tras
  agotar los intentos (sin tormenta de reintentos ni spam en el log; lo
  simple se responde al instante en local y un éxito lo limpia al
  momento), cliente httpx `trust_env=False` solo para loopback (un
  `HTTP_PROXY` del entorno ya no rompe Ollama abierto en 127.0.0.1), y
  modo local más capaz: conversiones de unidades, transformaciones de
  texto (al revés, mayúsculas/minúsculas, conteos), fechas (mañana, ayer,
  días para Navidad/fin de año), conocimiento de sí mismo y chistes.
  Limpieza total: pyflakes con 0 hallazgos en todo el árbol. Suite 735
  passed + 7/7 `.cjs`; pruebas nuevas en
  `JARVIS-H-10.7.0/tests/test_134_v28_llm_resilience.py` (17).
- **v29 Labs como herramientas reales**: las tarjetas del launcher
  (Game/App&Web/Creative studios, Office, Audio, Video, Learning,
  Research, PC Control, Voice y Project Command) ya no rellenan el chat
  con prompts: cada una abre su propio laboratorio en el panel
  `#lab-panel` con controles funcionales conectados a endpoints reales
  (plan de estudios, proyectos y plantillas, documentos DOCX/PDF,
  media FFmpeg, aprendizaje supervisado, apps de PC permitidas,
  perfiles/Mr. Puzzles y tareas). Research suma `POST /api/research`
  (web Brave si hay `BRAVE_SEARCH_API_KEY` + conocimiento y memoria
  locales, sin inventar resultados cuando no hay clave). Suite 742
  passed + 7/7 `.cjs`; pruebas en
  `JARVIS-H-10.7.0/tests/test_135_v29_labs.py` y launcher actualizado
  en `test_68_tool_launcher.py`. Detalle en
  [`JARVIS-H-10.7.0/docs/V29_LABS.md`](JARVIS-H-10.7.0/docs/V29_LABS.md).
- **v30 Navegación real + cero prompts + interfaz renovada**: corregido
  el bug que hacía parecer decorativas las pestañas — la regla
  `#chat-view{display:flex}` (id) ganaba a `.view{display:none}` y el
  chat nunca se ocultaba; ahora cada pestaña sustituye de verdad (con
  guarda ante destinos ausentes, subida al inicio y cargadores
  perezosos intactos). El universo de herramientas ya no rellena el
  chat: 82 tarjetas con `data-tool` abren su panel dedicado (18) o el
  nuevo **Ejecutor de herramientas** precargado con la skill
  (`POST /api/skills/run`, catálogo completo, ejemplo `input_hint`);
  el chip de flujo abre `workflow_compose` en el ejecutor y los 6
  atajos del héroe preparan el objetivo en el panel de especialistas.
  `data-prompt` desaparece de toda la página. Renovación CSS:
  pestañas píldora con punto de estado, entrada animada de vistas,
  paneles consistentes, foco dorado, destello al abrir herramienta y
  scrollbars discretas. Suite 752 passed + 7/7 `.cjs`; pruebas en
  `JARVIS-H-10.7.0/tests/test_136_v30_interface.py` (incl. auditoría
  de referencias DOM y ejecución real de habilidad). Detalle en
  [`JARVIS-H-10.7.0/docs/V30_INTERFACE.md`](JARVIS-H-10.7.0/docs/V30_INTERFACE.md).
- **v31 Fix «los labs no responden» (caché de assets)**: diagnóstico
  reproduciendo los clics en un DOM real (jsdom): los 11 labs, el
  ejecutor, las pestañas y el héroe funcionan sin errores JS. La causa
  en el navegador era la caché: el HTML nuevo traía las tarjetas
  `data-lab`, pero el `app.js` cacheado era anterior a v29 y nunca las
  cableaba (las URLs iban sin versión). Arreglo: assets versionados
  `?v=31` (CSS + emotion_voice/face_expressions/app) para que ningún
  navegador reutilice código viejo tras una actualización, y
  `Cache-Control: no-cache` en la página raíz. Suite 756 passed +
  7/7 `.cjs`; pruebas en
  `JARVIS-H-10.7.0/tests/test_137_v31_asset_versioning.py`.
- **v32 Paleta de comandos, persistencia y ZIP completo**: paleta
  Ctrl/Cmd+K que busca entre los 11 labs, las vistas y las 186
  habilidades (↑↓/Enter/Esc) y abre la herramienta elegida; la vista
  y el lab activos se recuerdan tras recargar (`localStorage`); badge
  vivo del motor en la barra lateral desde `/api/connectivity`;
  Ctrl+Enter ejecuta la habilidad en el Ejecutor de skills. Suite
  761 passed + 7/7 `.cjs`; pruebas en
  `JARVIS-H-10.7.0/tests/test_138_v32_features.py`. Entregable ZIP
  completo `JARVIS-H-10.7.0-v32-completo.zip` (332 archivos, 5,93 MB)
  verificado con instalacion limpia en Python (venv + `pip install
  -r requirements.txt` + arranque real).
- **v33 Integración del paquete externo (juego + docs)**: el laboratorio
  de juegos estrena el **2D Engine Lab** jugable (motor Canvas con
  bucle fijo, entidades, cámara y diagnóstico F3) embebido con iframe
  y pantalla completa, servido desde `/static/game/`. Se incorporan a
  `docs/` la personalidad del Showrunner, la voz adaptativa, la guía
  de clonación XTTS y el modelo de seguridad. El icono subido resultó
  idéntico al favicon ya integrado (misma huella md5) y el facepack
  «showrunner» ya existía con cortes de 320×320. No se integraron el
  tokenizer Qwen sin pesos, la validación con cifras no verificables
  (776) ni capturas de interfaces antiguas. Suite 766 passed + 7/7
  `.cjs`; pruebas en
  `JARVIS-H-10.7.0/tests/test_139_v33_integrations.py`. ZIP completo
  `JARVIS-H-10.7.0-v33-completo.zip` (341 archivos, 5,96 MB) con
  instalación limpia en Python verificada.
- **v34 Anti-glitch, sprites HD y más juego**: se suavizan las
  animaciones infinitas (anillos orbitales lentos, destello de panel
  único y corto, escala de la cara al hablar casi imperceptible),
  bloque `prefers-reduced-motion` que apaga el movimiento, precarga
  de sprites para cambiar de expresión sin parpadeos y el iframe del
  juego ya no corre oculto: carga solo al abrir el lab (con botón
  RECARGAR). Sprites del Showrunner e importados de 320×320 a
  **640×640** con realce de nitidez y color (manifiestos
  regenerados). El 2D Engine Lab crece: 3 niveles, dash (Shift/⚡)
  que atraviesa drones sin daño, sonido sintetizado conmutable,
  récord persistente, controles táctiles y pausa al ocultar la
  pestaña. Suite 771 passed + 7/7 `.cjs`; pruebas en
  `JARVIS-H-10.7.0/tests/test_140_v34_antiglitch_game.py`. ZIP
  completo `JARVIS-H-10.7.0-v34-completo.zip` (342 archivos,
  12,09 MB) con instalación limpia en Python verificada.






- **v35 Solo el sprite, voz integrada y anti-glitch profundo**: se
  elimina la cara CSS (cejas, ojos, nariz, boca y mejillas; 71
  reglas) que vivía detrás del sprite: en la pantalla de la TV solo
  queda Mr. Puzzles. La voz se integra en el sprite: un medidor
  WebAudio sigue el volumen real del audio y mueve el sprite al
  hablar (con síntesis del navegador, pulso suave generado), y el
  panel gana los botones PROBAR VOZ / DETENER. Segunda pasada
  anti-glitch: fuera `backdrop-filter` y `transition:all`, anillos
  orbitales y orbe estáticos, destello de panel eliminado, reloj
  con cifras tabulares sin saltos, fundido suave al cambiar de
  expresión, los sondeos duermen con la pestaña oculta y los labs
  abren sin desplazamiento animado. Suite 775 passed + 7/7 `.cjs`
  de la cara; pruebas en
  `JARVIS-H-10.7.0/tests/test_141_v35_sprite_voice.py`. ZIP completo
  `JARVIS-H-10.7.0-v35-completo.zip` (343 archivos, 12,09 MB) con
  instalación limpia en Python verificada.
- **v36 Layout según el boceto v3 + investigación del paquete externo**:
  la navegación deja la columna izquierda y pasa a una barra
  horizontal **HERRAMIENTAS** bajo el encabezado; el panel HISTORIAL
  crece en la columna izquierda; una fila de **SUGERENCIAS** (6 chips)
  se sienta sobre el puerto del prompt reutilizando el manejador
  `data-objective`; el pie suma LAB VOZ / LAB JUEGOS junto a
  AJUSTES. La rejilla de 4 columnas (historial → centro → TV →
  aprender) ya existía del boceto original y se conserva. De los
  paquetes de ChatGPT se integra lo verificable: auditoría v32 en
  `docs/` (con nota), el boceto como referencia, el workflow de
  Windows Desktop adaptado a la raíz del repo, `main.py` con
  arranque tolerante (el doctor corre antes de cargar la config y
  `--version` tiene respaldo en VERSION) y
  `requirements-browser.txt`. Investigación sin cambios por
  idénticos (mismo md5): action_engine, permissions,
  emotion_voice, streaming, jarvis_lab, pyproject, requisitos de
  voz/automation y docs de voz/seguridad/personalidad. No
  integrados: manifiesto v33 ni changelog/readme con cifras no
  verificables (776 pruebas / 190 herramientas frente a las
  reales). Suite 780 passed; pruebas en
  `tests/test_142_v36_wireframe.py` (test_136 ajustado: cuenta
  héroe y sugerencias por separado). ZIP completo
  `JARVIS-H-10.7.0-v36-completo.zip` (347 archivos, 12,13 MB) con
  instalación limpia en Python verificada.
- **v37 Voz Mr. Puzzles endurecida (investigación 3ª tanda)**: se
  adoptan las versiones reforzadas de los 5 módulos de voz tras
  verificarlas contra la suite: RVC valida cabeceras WAV RIFF/WAVE
  de entrada y salida y rechaza rutas simbólicas; XTTS exige
  `model.pth`/`config.json` locales (nada se descarga en frío) y
  rechaza enlaces en pesos/config; Piper (`local_voice`) valida la
  firma WAVE completa; el pipeline confina la salida al directorio
  privado, publica con escritura atómica y pasa las rutas XTTS
  desde `VoiceConfig` (campos nuevos + entorno
  `JARVIS_XTTS_MODEL`/`JARVIS_XTTS_CONFIG`);
  `synthesize_with_piper` acepta `project_root`. Se corrigen dos
  variables muertas en `mr_puzzles_status` (pyflakes) y los dobles
  WAV de `test_133` pasan a cabeceras válidas. El resto de la tanda
  llegó idéntico (mismo md5): tools (app_control, compile_lockfile,
  desktop, file_imports, filesystem, media_processor,
  reconstruir_jarvis, restore_backup, scripts, system_monitor),
  `authorized_profiles`, `background_listener`, `player` y
  `action_engine`; `__init__-2.py` venía vacío. Suite 784 passed;
  pruebas en `tests/test_143_v37_voice_hardening.py`. ZIP completo
  `JARVIS-H-10.7.0-v37-completo.zip` (348 archivos, 12,14 MB) con
  instalación limpia en Python verificada.
- **v38 — interfaz reacomodada desde 0, sin borrar nada.** El DOM no
  cambia (468 ids únicos, mismas tarjetas y vistas); solo cambia el
  orden visual por CSS: en el chat la bienvenida y el protocolo del
  Showrunner suben arriba (antes quedaban debajo del prompt), siguen
  los labs, la consola cognitiva, la guía, la conversación y el prompt
  cierra fijo; a la izquierda el HISTORIAL va primero (alto), luego
  ESTADO y CAPACIDADES; a la derecha, bajo la TV, van SEÑALES y
  REGISTRO. La barra HERRAMIENTAS queda fija bajo la superior y la
  pestaña activa por fin se marca (desde v36 no tenía estilo). Suite
  **789 passed**; pruebas en `tests/test_144_v38_layout.py`. La tanda
  de tests recibida se verificó por md5: 12 archivos idénticos ya
  integrados (los 7 `.cjs` de frontend OK con node y
  test_67/68/70/81/90); 6 copias (test_75/80/91/102/103) traían la
  cifra falsa de 190 skills frente a las 186 reales y no se adoptaron.
  ZIP completo `JARVIS-H-10.7.0-v38-completo.zip` (349 archivos,
  12,14 MB) con instalación limpia verificada.
- **v39 — capacidades del entorno (el «190» ahora es real).** La tanda
  recibida (test_104…122) se verificó por md5/diff: 10 idénticos ya
  integrados; 8 obsoletos/inflados rechazados (sprites 320 en
  test_106/111, layout pre-v38 en test_109, conteo 190 sin
  fundamento en test_116/117/118/119/122). El único archivo nuevo,
  `test_105_runtime_capabilities.py`, probaba un módulo y 4 skills
  que no existían en nuestro árbol: se implementaron de verdad
  (`core/ops/runtime_capabilities.py` + `core/skills/runtime_tools.py`):
  sonda CUDA/torch, navegador Playwright, informe de entorno y
  preflight de voz de solo lectura, sonda del LLM local solo-loopback
  (GET /api/tags, sin prompts ni redirecciones) e integridad del
  proyecto con ast.parse sin ejecutar código. Catálogo: **190 skills
  / 188 seguras** (las cifras 186/184 de 16 archivos de tests y del
  HTML se actualizaron). Suite **800 passed**; pruebas adoptadas en
  `tests/test_145_v39_runtime_capabilities.py`. ZIP completo
  `JARVIS-H-10.7.0-v39-completo.zip` (352 archivos, 12,15 MB) con
  instalación limpia verificada (la API sirve las 190).
- **v40 — observador en segundo plano supervisado.** Pedido: aprender
  con la ventana minimizada, auto-mejorarse y controlar la PC a
  petición. Implementado con las reglas del proyecto: opt-in doble
  (``background_observer.enabled`` en config + botón INICIAR con CSRF
  y confirmación; nunca autoarranca), anota solo el nombre del proceso
  en primer plano y su consumo cada 30 s en
  ``data/background_observer.db`` (local, retención 30 días/5000
  filas, borrado total desde el panel). Sin capturas de pantalla, sin
  teclas, sin títulos de ventana, sin audio y sin red — fijado por
  tests, incluida la revisión del código fuente. Con los datos aprende
  patrones de uso (apps frecuentes, horarios) visibles en SISTEMA.
  La auto-mejora **no** es autónoma: sigue el flujo existente
  (propuesta → tu aprobación → backup → pruebas → aplicar o
  restaurar) y el control del PC sigue limitado a zonas autorizadas
  con confirmación por acción. Panel nuevo en SISTEMA con estado,
  patrones y acceso a AUTOEVOLUCIÓN. Suite **808 passed**; pruebas en
  `tests/test_146_v40_observer.py`; guía en
  `docs/BACKGROUND_OBSERVER_V40.md`. ZIP completo
  `JARVIS-H-10.7.0-v40-completo.zip` (355 archivos, 12,16 MB) con
  instalación limpia verificada.
- **v41 — tu idea + supervisión: mejores opciones, procesamiento y
  herramientas.** Pedido: juntar tu idea original con las opciones
  supervisadas de la v40 y mejorar opciones, procesamiento de la IA
  y todas las herramientas. (1) Procesamiento sin modelo ampliado
  en `core/brain/offline_fallback.py`: porcentajes («15% de 200»,
  «200 más el 10%», «qué porcentaje es 50 de 200»), días entre dos
  fechas también escritas («del 1 de enero al 15 de enero de 2026»),
  edad calculada y hora futura/pasada («dentro de 90 minutos»,
  «hace 2 horas»), aritmética natural («6 x 7», «12 por 3 más 5»);
  textos al día con el catálogo real (190 habilidades, 188 seguras;
  fuera el «186» y el «(v28)»). (2) Opciones del observador en
  caliente desde SISTEMA (`POST /api/observer/options`, CSRF):
  intervalo 10–600 s, retención 0–365 días, máximo de muestras y,
  como opción separada y apagada por defecto, el consumo total del
  sistema (CPU/RAM vía psutil); al detenerlo con muestras, aviso en
  NOTIFICACIONES. (3) Tu idea de «aprender de lo observado» con
  supervisión: botón GUARDAR COMO RECUERDO que guarda un patrón
  (app más usada o consumo del sistema) en MEMORIA con fuente
  «observador» solo si tú lo pulsas — sin botón no hay aprendizaje
  silencioso ni autoedición. (4) Barrido real de las 190
  herramientas con su ejemplo: todas responden (186 directas,
  monitor/tareas con dependencias reales y web_search degradando
  con mensaje claro sin clave Brave). Suite **815 passed**; pruebas
  en `tests/test_147_v41_processing_options.py`; guía en
  `docs/PROCESSING_OPTIONS_V41.md`. ZIP completo
  `JARVIS-H-10.7.0-v41-completo.zip` (357 archivos, 12,17 MB) con
  instalación limpia verificada (la API sirve las 190 y el panel
  v41 responde con CSRF).
- **v42 — autoconciencia honesta, voz expresiva y errores corregidos.**
  Pedido: que sea «medio consciente de sí misma», mejores
  herramientas, más expresiva al hablar, mejor procesamiento y
  arreglar errores. Sin fingir conciencia real (no siente ni sueña;
  el autoinforme lo dice siempre), ahora sí se conoce: la skill
  `self_awareness` y `GET /api/self/status` (tarjeta
  AUTOCONOCIMIENTO en SISTEMA) describen versión, catálogo
  (**191 herramientas, 189 seguras**), uso real de cada herramienta,
  memoria (hechos y su fuente) y límites, medidos al momento. El
  modo local responde «¿eres consciente?»/«¿cómo te sientes?»/
  «¿qué sabes de ti?»/«¿cuáles son tus límites?»/«¿qué recuerdas de
  mí?» con variantes por día y estado según la hora. Voz: emoción
  ORGULLOSA nueva, triggers autorreflexivos y prosodia modulada
  por la puntuación (¡ da energía, ¿ da curiosidad). Errores
  corregidos: fechas sin año («¿qué día es el 25 de diciembre?» →
  este año, dicho expresamente), «gracias por todo» sin respuesta,
  el prompt compuesto del sistema disparando la rama de límites al
  caer el LLM (guarda de longitud: solo preguntas cortas) y un
  comentario JS que se comía el cierre del mapa de expresiones
  (cazado con `node --check` en el acto). Suite **823 passed**;
  pruebas en `tests/test_148_v42_self_awareness.py`; guía en
  `docs/SELF_AWARENESS_V42.md`. ZIP completo
  `JARVIS-H-10.7.0-v42-completo.zip` (360 archivos, 12,18 MB) con
  instalación limpia verificada.
- **v43 — habla como el showrunner y mensaje de la captura arreglado.**
  Pedido: arreglar el «No pude conectar…» de la captura, que hablara
  como Mr. Puzzles y mejorar/arreglar más cosas. El mensaje sin
  modelo conserva su prefijo exacto (el sistema lo usa para
  detectar la caída) pero ahora habla en personaje —«el espectáculo
  no se detiene»— sin repetir «modo local» y con pasos claros. El
  perfil activo `puzzle_showrunner` (arquetipo de anfitrión de
  enigmas, identidad original, sin copiar al personaje) suma
  aperturas de maestro de ceremonias («¡Damas y caballeros…»,
  «redoble de tambores», «y se levanta el telón») para juegos y
  celebraciones, y el prompt por defecto se alinea a esa energía
  teatral con moderación. El modo local gana charla de anfitrión:
  color/comida favoritos, «¿te caigo bien?», «¿tienes sueño?»,
  «estoy aburrido» con opciones de concursante, datos curiosos y
  minihistorias rotativos, «feliz cumpleaños» y «hasta mañana»;
  la voz suma triggers de espectáculo (telón, redoble) a la
  emoción juguetona. Arreglos: «mañana qué día será» y cuentas
  atrás exactas para Navidad y Año Nuevo; el saludo local suma
  guiño de telón. Suite **830 passed**; pruebas en
  `tests/test_149_v43_showrunner.py`; guía en
  `docs/SHOWRUNNER_V43.md`. ZIP completo
  `JARVIS-H-10.7.0-v43-completo.zip` (362 archivos, 12,19 MB) con
  instalación limpia verificada.
- **v44 — endurecimiento tras auditoría externa.** Una revisión
  externa de la v43 apuntó datos personales en el paquete, doctor
  con dependencias duras, workflows/lock ausentes, puerto de
  escritorio desunificado, `VALIDATION.txt` desactualizado y voz
  no «llave en mano». Verificado contra el repo: el ZIP v43 **no**
  llevaba bases de datos (contenido y md5 comprobados; las 13
  SQLite aparecen cuando la app o el doctor se ejecutan y las
  crean en local), pero se blindó igual: el build excluye por
  extensión (`*.db*`, `*.sqlite*`) en cualquier nivel y la
  telemetría de uso, con aserción al empaquetar. El `--doctor`
  separa obligatorias (fastapi/uvicorn/yaml/pydantic = error) de
  opcionales (openai/psutil = aviso con la consecuencia exacta).
  `desktop_app.py` usa el mismo `resolve_bind()` que el servidor
  (`JARVIS_PORT` manda en ambos). El preflight de voz nombra la
  pieza que falta. El ZIP incluye `.github/workflows/` y el nuevo
  `requirements-6.lock` con hashes SHA-256; `VALIDATION.txt` se
  regenera con la cuenta real. Suite **836 passed**; pruebas en
  `tests/test_150_v44_hardening.py`; guía en
  `docs/HARDENING_V44.md`. ZIP completo
  `JARVIS-H-10.7.0-v44-completo.zip` (367 entradas, 12,23 MB) con
  instalación limpia verificada y cero archivos de datos (sin
  `.db`/sqlite/telemetría, aserción del build superada).
- **v45 — infraestructura futurista.** Routing adaptativo de modelos
  (`core/brain/llm_manager.py`): la conversación se enruta tambien por la
  complejidad del mensaje (lo sencillo va al modelo rapido si existe; lo
  complejo, al principal) y cada modelo tiene su propia salud — al fallar
  entra en enfriamiento de 60 s y el routing lo evita mientras haya una
  alternativa sana (`routing_report()` en `/api/status` y en el
  autoinforme). Verificacion independiente (`core/brain/verification.py`):
  la aritmetica afirmada se recalcula con un evaluador AST acotado (sin
  `eval`) y el Python generado se parsea sin ejecutarlo; los avisos quedan
  en `independent_checks`. La memoria ordena con decaimiento por antiguedad
  (0,001/dia, tope 0,3: ordena, nunca borra) y el panel de metricas refresca
  en vivo cada 5 s con la vista SISTEMA visible. Lo que exige hardware real
  (Playwright y ventanas reales, RVC con CUDA, trocear el JS monolitico)
  queda declarado como fase siguiente, sin simular. Suite **849 passed**;
  pruebas en `tests/test_151_v45_futuristic_infrastructure.py`; guia en
  `docs/FUTURE_INFRA_V45.md`. ZIP completo
  `JARVIS-H-10.7.0-v45-completo.zip` (369 entradas, 12,24 MB) con
  instalacion limpia verificada (191 herramientas, catalogo 191/189, cero
  archivos de datos).
- **v46 — mejora integral («mejoralo»).** Primera pasada completa
  activada por la instruccion permanente del usuario (registrada arriba
  en este mismo archivo): auditoria de todo el proyecto — pyflakes 0 en
  el arbol, 89/89 rutas mutantes con CSRF, FileResponse confinados,
  embeddings cableados, node --check limpio en los 5 JS y .cjs 7/7 — y
  mejoras verificadas en cada zona debil: el modo local ya no calla ante
  la division entre cero (la explica) y entiende modulo/mod/resto,
  elevado a / a la potencia, raiz cuadrada y cubica, la mitad/el doble/
  el triple/un tercio/un cuarto y «dentro de / hace N dias» sin secuestrar
  el calculo de dias entre fechas; el verificador parsea tambien los
  bloques JSON sin ejecutarlos y recalcula los porcentajes afirmados; la
  memoria deduplica al guardar (variantes con otra capitalizacion o
  puntuacion refuerzan el hecho con confianza maxima y recencia renovada)
  y aplica el decaimiento por antiguedad tambien en la busqueda hibrida y
  vectorial; el selector de patrones del observador se construye por DOM
  con textContent (sin innerHTML interpolado) y el foco visible cubre las
  tarjetas; se crea el LEEME_INSTALACION.txt que la cabecera del TXT ya
  citaba y no existia, MANIFEST.txt se regenera con los hashes reales del
  arbol (222 entradas) y la cabecera del TXT combinado dice por fin las
  191 herramientas reales. Suite **862 passed**; pruebas en
  `tests/test_152_v46_integral_improvement.py`; guia en
  `docs/MEJORA_INTEGRAL_V46.md`. ZIP completo
  `JARVIS-H-10.7.0-v46-completo.zip` (372 entradas, 12,25 MB) con
  instalacion limpia verificada y reconstruction `--check` del TXT en
  verde.
- **v47 — segunda pasada integral («mejoralo» otra vez).** Nueva
  auditoria completa con hallazgos nuevos: la raiz no aceptaba HEAD
  (405; ahora GET+HEAD), «que hora es en Tokio» ignoraba la ciudad y
  respondia la hora local (ahora zoneinfo con 16 ciudades y respuesta
  honesta si una ciudad no esta en la lista), geometria y descuentos en
  silencio (areas, perimetros, diagonal, volumen y precio final con
  descuento), el verificador no contrastaba afirmaciones temporales
  («hoy es martes», fechas y «son las HH:MM» ahora se recomputan contra
  el reloj real), la busqueda de recuerdos devolvia irrelevantes por
  stopwords sin filtrar (lista unica compartida; `remember_explicit_message`
  deduplica con la misma clave normalizada que `add_fact`), CHANGELOG.md
  seguia en las 461 pruebas del origen (ahora resume v39-v47 y apunta a
  `VALIDATION.txt`) y la interfaz gana skip-link al cuadro de escribir
  (486 ids). Verificado sin tocar por estar ya bien: cabeceras CSP
  completas, pip check limpio, arranque en ~1,2 s y tope de 30 MB en
  subidas. Suite **873 passed**; pruebas en
  `tests/test_153_v47_second_pass.py`; guia en
  `docs/MEJORA_INTEGRAL_V47.md`. ZIP completo
  `JARVIS-H-10.7.0-v47-completo.zip` (374 entradas, 12,26 MB) con
  instalacion limpia verificada (191 herramientas, catalogo 191/189,
  cero archivos de datos, MANIFEST con hashes reales).
- **v48 — correccion de errores («mejoralo y corrige errores»).** Caza de
  errores ejecutando todo el proyecto: barrido de las 191 herramientas
  (187 directas, 3 con monitor/gestor reales, web_search degradada con
  honestidad sin clave: 191/191 dignas), cruce automatico de ids JS↔HTML
  que destapo un bug real — el laboratorio de juegos nunca cargaba porque
  ensureGameFrameLoaded busca el iframe por id="lab-game-frame" y al HTML
  le faltaba (solo la clase; silencio total) — corregido y con red de
  regresion que exige todo id estatico de app.js presente en el DOM
  (487 ids); el verificador ignoraba los fences inline sin salto de linea
  tras la etiqueta (python/json) y ahora los audita; la edad con
  nacimiento futuro se explica («aun no ha llegado»); fuzz hostil del
  modo local sin crashes y bordes de memoria correctos. Suite **878
  passed**; pruebas en `tests/test_154_v48_error_hunt.py`; guia en
  `docs/MEJORA_INTEGRAL_V48.md`. ZIP completo
  `JARVIS-H-10.7.0-v48-completo.zip` (376 entradas, 12,26 MB) con
  instalacion limpia verificada.
- **v49 — pulido estetico sin cambiar el orden («mejora la interfaz mas
  esteticamente, pero no cambies el orden»).** Solo acabado CSS al final
  de style.css: sombras de panel en dos capas, marca y titulares en
  degradado dorado/lila con clip de texto, hover con elevacion y easing
  suave en botones/tarjetas/chips, burbujas de chat con degradado y
  acento lateral (violeta usuario, dorado asistente), avatares con
  anillo, halo de foco violeta mas visible y barras de desplazamiento
  finas/redondeadas en toda la app. DOM identico (487 ids), orden visual
  v38 intacto (fragmentos order:N fijados por test_144), ninguna
  propiedad de layout en el bloque nuevo (vigilado por test_155), sin
  blur de fondo ni transiciones genericas (anti-glitch v35) y todo
  muere con prefers-reduced-motion. Assets ?v=49. Suite **883 passed**;
  pruebas en `tests/test_155_v49_aesthetic_polish.py`; guia en
  `docs/MEJORA_INTEGRAL_V49.md`. ZIP completo
  `JARVIS-H-10.7.0-v49-completo.zip` (378 entradas, 12,26 MB) y TXT
  (320 archivos) con instalacion limpia verificada.
- **v50 — segunda capa estetica, mismo orden (orden repetida).** Nueva
  pasada de acabado solo de pintura tras el bloque v49: halos radiales
  ambientales en la carcasa, seleccion de texto violeta, resplandor
  dorado en la marca (drop-shadow sobre el degradado recortado) y en el
  emblema, linea superior de panel violeta→dorado y cabeceras con
  lavado violeta, aura interior del escenario de llegada, vineta
  profunda con filo luminoso en la pantalla del personaje, borde en
  degradado de doble capa (padding-box/border-box) en las tarjetas del
  lanzador que se intensifica al hover, brillo en iconos, pestana
  activa dorada con subrayado, campos hundidos con sombra interior mas
  el halo de foco, mini botones y boton de peligro con elevacion y
  resplandores propios, primario de tres paradas, marco del juego y de
  la paleta Ctrl+K con sombra profunda y foco visible dorado global.
  DOM intacto (487 ids), orden v38 intacto, capa v49 conservada, sin
  propiedades de layout en ninguno de los dos bloques (test_155 y
  test_156), sin blur ni transiciones genericas, todo bajo el kill
  switch global de prefers-reduced-motion. Assets ?v=50. Suite **888
  passed**; guia en `docs/MEJORA_INTEGRAL_V50.md`; MANIFEST repara la
  doc v49 omitida (230 entradas). ZIP completo
  `JARVIS-H-10.7.0-v50-completo.zip` (380 entradas, 12,27 MB) y TXT
  (322 archivos) con instalacion limpia verificada.
- **v51 — mejora integral y correccion de errores («mejoralo y corrige
  errores, mejora todo el programa»).** Auditoria completa ejecutando
  todo antes de tocar nada: pyflakes 0, node --check x5 y .cjs 7/7,
  doctor honesto (9 ok · 2 avisos · 0 errores), CSRF 89/89 por handler,
  cruce JS↔DOM limpio, barrido de 191 skills (187 directas + 4
  degradaciones honestas conocidas), HTTP correcto en todo (HEAD 200,
  403 sin token, 422 ante JSON roto, nunca 500). Bug real corregido: el
  verificador no cazaba afirmaciones aritmeticas entre parentesis
  («es 7 (3 + 4 = 8)») porque la primera coincidencia se tragaba la
  afirmacion; ahora reescanea y audita tambien el interior. Modo local
  ampliado con familias exactas nuevas (antes silencio): media de una
  lista, suma de rango, MCD/mcm, raiz enesima (cuarta/quinta/numerica),
  fraccion de cantidad, factores encadenados, logaritmos (base 10,
  natural, base N, con dominio explicado), trigonometria en grados,
  esfera (area/volumen), area del cubo, hipotenusa, «dentro de una
  semana» y «hace dos semanas» con palabras, cuenta atras generica a
  cualquier fecha escrita, descuento con el precio primero, alias de
  ciudades (Tokyo, Pekin/Beijing) y negativa honesta a convertir
  monedas sin tasas (jamas inventar tipos de cambio). Pagina de
  descarga al dia (191 herramientas, no 184) y CHANGELOG v39→v51.
  Suite **894 passed**; guia en `docs/MEJORA_INTEGRAL_V51.md`. ZIP
  completo `JARVIS-H-10.7.0-v51-completo.zip` (382 entradas, 12,28 MB)
  y TXT (324 archivos) con instalacion limpia verificada.
- **v52 — reconstruccion total de la interfaz («reconstruye absolutamente
  todo la interfaz y ponle el icono que esta en los archivos y pegale mas
  interacciones para que sea mas como claude code»).** Orden expresa que
  sustituye la congelacion de orden de v49/v50 solo en lo visual: mismo
  DOM (487 ids, nada borrado; la ayuda de atajos va solo por clases). La
  marca visible es ahora el icono de los archivos (assets/jarvis_h_icon.png,
  tambien favicon/escritorio) en vez de la caja CSS con la J. Capa CSS
  final estilo terminal tipo Claude Code: paleta neutra calida casi negra
  con acento terracota (--violet redefinido a #d97757 conservando nombres
  de token), tipografia sans/mono limpia sin webfonts, barra superior fina
  (56px), paneles planos, chat como transcript (burbujas planas, acento
  lateral, cursor de bloque en streaming, entrada con fundido) con el
  prompt anclado bajo la conversacion y hero compacto (nuevo orden fijado
  en test_144; los tests 155/156 cortan su capa antes de v52). Interacciones
  nuevas en JS aditivo: boton Copiar en bloques de codigo y en mensajes
  (con fallback), trazas de herramientas plegables por clic, ayuda de
  atajos (? ATAJOS / Ctrl+/) con el icono por cabecera, y «/» abre la
  paleta sin escribir. Correccion colateral: tres «bombas de calendario»
  preexistentes en pools rotativos del modo local (gracias/conciencia/
  saludo por dia del ano) desactivadas — toda variante cumple su contrato
  cualquier dia/hora (test exhaustivo). Suite **901 passed**; guia en
  `docs/MEJORA_INTEGRAL_V52.md`. ZIP completo
  `JARVIS-H-10.7.0-v52-completo.zip` (384 entradas, 12,29 MB) y TXT
  (326 archivos) con instalacion limpia verificada.
- **v53 — continua mejorando todo (lote 2).** Sondas frescas en todas las
  capas y correcciones solo con evidencia: (errores reales) «cuantos
  segundos hay en 2 horas» era secuestrado por el reloj (ahora convierte:
  7200 segundos); «el 10% de 50 mas el 10% de 50» daba 55 (ahora 10, con
  manejador de porcentajes encadenados); «el resto de dividir 17 entre 5»
  devolvia silencio (manejador previo a los reemplazos; la forma corta
  fijada por test queda intacta); «5!» inalcanzable porque _normalize
  borraba toda «!» (conserva la de tras digito; «5! + 3» ya no calcula un
  8 equivocado, cae con honestidad). Modo local lote 2: factorial y
  producto de rango (sin inventar digitos), suma de pares/impares por
  serie aritmetica, romanos canonicos en ambos sentidos, binario/
  hexadecimal, potencias con nombre, siguiente/anterior, «divide 100
  entre 4», «cuanto queda si gasto», billetes/monedas, redondeo escolar
  (mitad hacia arriba), unidades nuevas (cm/mm, pulgadas, pies, galones,
  segundos), diametro y triangulo equilatero, meses entre meses.
  Verificador lote 2: coma decimal espanola en afirmaciones, resto con
  palabra («17 mod 5 = 3») y porcentaje inverso («50 es el 20% de 200»),
  todo en ambas direcciones sin falsos positivos. Frontend: historial
  del prompt con flechas arriba/abajo estilo shell y Ctrl+L para limpiar
  la conversacion visible (con confirmacion), en la ayuda de atajos.
  CHANGELOG v39→v53 (el titulo seguia en v47 por una edicion paralela
  perdida en v51: corregido). Suite **909 passed**; guia en
  `docs/MEJORA_INTEGRAL_V53.md`. ZIP completo
  `JARVIS-H-10.7.0-v53-completo.zip` (386 entradas, 12,29 MB) y TXT
  (328 archivos) con instalacion limpia verificada.
- **v54 — fusion de las 3 versiones (Drive del usuario).** El usuario subio
  a Google Drive dos prototipos React («refine-jarvis-ai-agent.zip» 751 KB,
  el de la interfaz que le encanto, y «(1).zip» 503 KB, escritorio morado
  con TV). Son frontends de navegador con 52 herramientas locales: NO se
  pegaron tal cual (habrian reemplazado el motor real de 191 skills).
  Fusion = transplante del diseno amado sobre la v53: marquesina roja,
  tipografia Anton/DM Sans/Instrument Serif, dock con LABS QUE FUNCIONAN
  (reusa [data-lab] reales), MEMORIA DE BOLSILLO funcional (recuerda que /
  recuerdame en N / temporizador: localStorage, temporizadores reales con
  sonido y voz es-ES, contadores, etiquetado honesto), panel ESTUDIO con
  mini-TV de las 16 caras WebP del ZIP (frontend/static/faces/studio/,
  reaccionan a la conversacion), 3 acentos (ember/gold/mint via
  --violet), modo calma, chimes WebAudio. Del ZIP morado: la idea TV.
  Offline (confirmado por sondas, antes None): estadistica (media
  armonizada al formato v51, mediana, moda), primos/factorizacion, regla
  de tres directa e inversa, interes compuesto/simple (centimos half-up),
  Base64 ida/vuelta sobre texto CRUDO (normalizar baja mayusculas y
  corrompe), morse, slug, unidades largas (kilometros/kilos/gramo/milla)
  y °C/°F/K. Bug: «al reves el texto hola» volteaba el relleno (fix).
  DOM 487→500 ids (pines 144/155/156/158 actualizados), assets ?v=54.
  OJO: un server main.py quedo vivo de una sesion anterior y rompio 46
  tests HTTP de la suite (lock de BD): matar procesos antes de la suite.
  Suite **920 passed**; guia `docs/MEJORA_INTEGRAL_V54.md`. ZIP v54 (404
  entradas) y TXT (330) con instalacion limpia verificada.
- **v55 — vista previa arreglada + mejoras con calma.** El usuario vio
  «The preview could not restart»: causa raiz doble — (1) ningun proceso
  escuchando en 8000 (sesiones anteriores lo paraban tras verificar, y un
  main.py zombi se mato para liberar la BD antes de la suite v54);
  (2) resolve_bind enlazaba a loopback sin JARVIS_HOST explicito, asi que
  un reinicio sin la variable nacía invisible para el proxy. Fix:
  settings.resolve_bind con JARVIS_ALLOW_PREVIEW_HOSTS=1 y sin host
  explicito -> 0.0.0.0 (explicito siempre manda; sin opt-in, loopback).
  Verificado simulando el navegador: GET / con Host *.e2b.app 200, token
  de la pagina -> /api/status con Origin preview 200, sin token 403.
  Bug colateral v54: la CSP (style-src/font-src 'self') bloqueaba las
  Google Fonts enlazadas y Anton caia a Arial Narrow en silencio; CSP
  ahora admite fonts.googleapis.com/fonts.gstatic.com (object-src 'none'
  intacto, fijado por test_161). Extra: cumpleaños con cuenta atras en
  el bolsillo (birthdayHandle + parseBirthdayNote, localStorage
  jarvisH.pocket.birthday), deep-links por hash (#skills-view/#memoria/
  aliases) con replaceState al pulsar pestanas, aviso en segundo plano
  (estudioOnReplyDone: chime + titulo parpadeante si document.hidden),
  offline lote 2: fechas relativas (dentro de/suma/hace N dias, sin
  secuestrar el reloj), contar vocales, extraer numeros/correos/URLs
  (crudo, honesto si no hay), SHA-256 (crudo) y contrasenas seguras con
  `secrets` (8-64, todas las clases, no se guardan). Verificador:
  mes numerico «hoy es 32 de 12 de 2026», fechas imposibles y
  weekday+fecha combinados. Suite **927 passed** (test_161, 7 tests);
  guia `docs/MEJORA_INTEGRAL_V55.md`. Assets ?v=55. Al entregar: dejar la
  vista previa CORRIENDO con el codigo nuevo (start_process) y no
  repetir el patron de pararla; para la suite si pararla antes.
- **v56 — la interfaz como la captura amada.** El usuario pidio que la
  interfaz fuera mas parecida a la que mostro (captura movil del ZIP):
  la v54 solo anadia paneles sobre la terminal v52. Esta capa final
  re-identifica la superficie con los tokens del prototipo (ink-950
  #09070a, paneles #141017, bordes #261f2a, crema #f5ecdd): pestanas
  pildora CHAT/HABILIDADES/LABS/MEMORIA/TAREAS/SISTEMA en ese orden
  (LABS = skills-view + scroll a su rejilla via data-lab-jump; las
  demas vistas quedan .nav-tab-secondary, ninguna se pierde), subtitulo
  SHOWRUNNER 10.7.0 dorado, marca Anton, fondo con resplandores
  ember/violeta, .panel ink, burbujas 20px con cola (user ember suave
  esquina inf. der., assistant tinta inf. izq.), composer tarjeta 20px
  con «Enviar ↑» rojo Anton, marquesina con mascara+hover-pause,
  botones pildora y campos tinta en toda la app. Sin ids nuevos (DOM
  500); renombrar pestanas no rompe pines (test_136 usa el set de
  data-view; HABILIDADES va antes que LABS para el restore). Suite
  **931 passed** (test_162); guia `docs/MEJORA_INTEGRAL_V56.md`. Assets
  ?v=56. MANIFEST: recalcular TODOS los hashes al regenerar (la v55
  dejo 8 viejos por anadir solo entradas nuevas: ya corregido el habito).
- **v57 — lote exacto tras sondas frescas.** Offline: repartos
  equitativos, perimetro del rectangulo, «pasa 13 a binario», «ff en
  decimal», semanas/dias/meses por ano con convencion declarada,
  precio final con descuento, lados de poligonos y «cuanto falta para
  las 18:00?». Verificador: afirmaciones con palabras recomputadas
  (raiz cuadrada, potencias 2^10/elevado a/al cuadrado, 1/2 de 80,
  doble/mitad/triple). Bolsillo: cancelar temporizador limpia el
  setTimeout real y «vacia el bolsillo». Suite **937 passed**
  (test_163); guia `docs/MEJORA_INTEGRAL_V57.md`. Assets ?v=57.
- **v58 — arreglo del bug «entre» y lote exacto 4.** «100 entre 4 mas
  5» respondia 5 porque entre se traducia a modulo %: ahora divide
  (30) y el resto tiene familia propia («resto de 10 entre 3» = 1).
  Imperativos suma/resta/multiplica, mcd/mcm, primo como «es 17 un
  numero primo», aumentar/reducir en %, porcentaje inverso, valor
  absoluto, perimetros de triangulo, «en N dias que fecha sera»,
  extraer dominios («extrae el dominio de www.google.com») y «cuanto
  queda para las HH:MM». Verificador: por ciento escrito, % mas/
  menos que, raiz cubica, simbolo √, 2²/3³ (sobre texto crudo: NFKD
  los descompone), mod y numeros hablados («dos mas dos es cinco»).
  Suite **943 passed** (test_164); guia `docs/MEJORA_INTEGRAL_V58.md`.
  Assets ?v=58.
- **v59 — el marco de la TV como en tu captura.** El usuario enseño
  su captura y pidio el marco de la TV como el de la imagen: monitor
  CRT plano flotante con bisel oscuro y reborde claro en el hero y
  en el panel del Showrunner, pantalla con barrido de lineas y
  viñeta, insignia EN DIRECTO con punto rojo pulsante dentro de la
  pantalla (calma y reduced-motion lo apagan). Los adornos de
  personaje CSS (sombrero, antenas, pajarita, mandos) salen de
  escena; markup e ids intactos (500), sprites reales y --talk
  igual. Reloj en rojo ember. La tarjeta roja sigue con el catalogo
  real (191), no el 52 del prototipo. Suite **946 passed**
  (test_165); guia `docs/MEJORA_INTEGRAL_V59.md`. Assets ?v=59.
- **v60 — la interfaz del ZIP, entera, sobre nuestro motor.** El
  usuario mando `refine-jarvis-ai-agent.zip` (identico al prototipo
  amado de v54) y pidio reemplazar por completo la interfaz con el
  archivo, mas nuestras cosas nuevas. Trasplante completo del
  sistema visual del prototipo (escenario con rejilla y viñeta,
  nav pill centrada con lampara En directo, marquesina ember,
  bienvenida «El tablero esta listo.» con chips que SI envian,
  tarjetas papel/ember con el 191 real, TV del hero con contador
  n/16, Showrunner con contador n/24, EQ de voz y canal CH 54,
  tipos DM Sans/Instrument Serif) SIN importar su cerebro
  simulado: 191 habilidades reales, bolsillo, labs, memoria/
  tareas, cara de 3 fuentes y las vistas secundarias siguen
  iguales; DOM 500 ids. Suite **954 passed** (test_166); guia
  `docs/MEJORA_INTEGRAL_V60.md`. Assets ?v=60.
- **v61 — el lote pesado: 238 habilidades y cerebro con conocimiento.**
  El usuario pidio extender cada herramienta, potenciar el procesamiento
  (la IA se sentia «muy liviana») y que pesara muchisimo mas. El catalogo
  pasa de 191 a 238 (236 seguras) con 47 skills nuevas en
  `core/skills/v61_tools.py`: matematicas profundas, conocimiento
  verificable sobre la nueva base local `core/knowledge/` (113 paises,
  los 118 elementos, planetas con lunas conocidas, 63 hitos, 115 hechos
  recuperables, 147 entradas de sinonimos), texto avanzado (silabas,
  conjugacion, rimas), finanzas, fechas ISO, razonamiento formal,
  educacion, seguridad y salud. Las existentes se extienden (conversor
  con velocidad/presion/energia/datos/angulo, analizador extended,
  divisores, foco en resumenes, pago extra en prestamos, IMC prime).
  El cerebro offline suma 19 familias (capitales, elementos, lunas,
  sinonimos, conjugacion hablada, «que paso en 1492», IMC hablado,
  recuperacion de hechos, cuadraticas con palabras, sistemas, varianza,
  combinatoria, logaritmos, progresiones, volumenes, angulos,
  conversiones nuevas) y multi-intencion con separadores explicitos.
  El verificador recomputa afirmaciones de conocimiento y de unidades
  nuevas. El estudio suma las 30 caras de Mr. Puzzles de la lamina D-H aportada
  por el usuario (46 sprites con mapeos nuevos) y la personalidad
  gana vena arrogante teatral acotada. DOM 500 ids, assets ?v=61.
  Suite **973 passed** (test_167, test_168, test_169); guia
  `docs/MEJORA_INTEGRAL_V61.md`.
- **v62 — API propia /api/v1 y tareas pesadas en paralelo.**
  El usuario pidio que la IA tenga su api propia (con claves) y sea
  mas eficiente en tareas pesadas y complejas. Nueva superficie
  versionada en `backend/api_v1.py`: salud, capacidades (238/236),
  chat y jobs asincronos 202/polling, con claves dedicadas
  X-API-Key/Bearer (`JARVIS_API_KEYS`, leidas por peticion: rotacion
  sin reinicio; el token maestro tambien vale) verificadas en
  ApiTokenMiddleware solo para /api/v1/*, rate limit por clave
  (huella SHA-256) y tags OpenAPI. El JobWorker pasa a pool
  configurable (`JARVIS_JOB_WORKERS` 1..8, defecto 1) sobre el claim
  transaccional: trabajos pesados en paralelo sin ejecuciones
  duplicadas. La API de sesion web conserva token + CSRF intactos.
  DOM 500 ids, assets ?v=61 (sin cambios de frontend). Suite
  **978 passed** (test_170); guia `docs/MEJORA_INTEGRAL_V62.md`.
  **v63 (pesado)**: catalogo 252/250 con 14 skills nuevas puras
  (`core/skills/v63_tools.py`, `tests/test_171_v63.py`): TOTP
  RFC 6238 (vector oficial verificado), MAC/EUI-64, transferencias,
  grafico ASCII, impuestos IGV/IVA por pais, presupuesto 50/30/20,
  fisica guiada, triangulos rectangulos, complejos, GPA, Cesar,
  citas APA/MLA, zonas cardiacas y coordenadas DMS; descripciones
  ajustadas para no robar la promocion de calculator/web_search.
  Fixes: la calculadora del agente normaliza aritmetica con
  palabras («calcula 10 entre 4» -> 2.5 tambien via /api/v1) y
  «212 grados» a secas ya se lee como Celsius declarado. Cerebro
  offline: impuesto %, DMS<->decimal, zonas por edad y MAC.
  Robustez LLM: cortocircuito con retroceso 60->120->240->300 s y
  `provider_health()`; API v1 con cabeceras X-RateLimit-* +
  Retry-After, `GET /me` (huella, nunca la clave), salud LLM en
  /health, options en /capabilities y log de rechazos solo con
  huella. Conteos 238->252 barridos, assets ?v=62, DOM 500 ids.
  Suite **1001 passed** (test_171); guia
  `docs/MEJORA_INTEGRAL_V63.md`.
  **v64 (robusto)**: mejora integral de todo el codigo. 15 skills
  nuevas (267/265): atipicos IQR, percentiles, gas ideal,
  decibelios, energia sismica, nota<->Hz (solfeo incluido), ciclos
  de sueno, ritmo de carrera Riegel, ROI/CAGR, precio por unidad,
  Eisenhower, intervalos, Beaufort, punto de rocio y curva de
  notas — auditado antes para no duplicar lo existente (haversine,
  ISBN, regex, readability...). Robustez: cortocircuito semiabierto
  (sonda de un intento al expirar el enfriamiento) con
  `half_open_ready`, jitter +-15% en el backoff (pin de test_104
  actualizado al nuevo contrato), enfriamiento maximo por entorno
  (`JARVIS_DOWN_COOLDOWN_MAX`, anunciado en capabilities), jobs
  listables/cancelables por API (`GET`/`DELETE /api/v1/jobs`, con
  404/400 segun estado), cabeceras nosniff/no-store en toda v1 y
  conteos de cola en /health. Calculadora: tolera el articulo que
  deja el agente («la raiz cuadrada de 81» -> 9 por API) y entiende
  cuadrado/cubo/percentil hablados (nueva funcion percentile del
  evaluador seguro, nargs solo para ella). Offline: angulo en
  ambos sentidos, «fahrenheit a grados» y percentil hablado.
  Conteos 252->267 barridos, assets ?v=63, DOM 500 ids. Suite
  **1025 passed** (test_172); guia `docs/MEJORA_INTEGRAL_V64.md`.
  **v65 (aprende)**: tres bucles de aprendizaje nuevos sobre la
  infraestructura existente. Ranking con recencia: los ultimos 20
  resultados pesan en la calidad de cada herramienta y lo no usado
  en >45 dias se enfria (antes recent_outcomes no se usaba).
  Memoria declarativa `learn_from_message`: «me llamo X», «tengo N
  anos», «vivo en...», «trabajo como...», «mi X favorito es...» se
  aprenden con confianza 0.6 y red anti-secretos (la orden
  explicita sigue a 1.0), en web y API — verificado en vivo con
  memory_saved=true. Feedback por API: POST /api/v1/feedback
  (201, con model_weights_changed=false honesto), GET
  /learning/stats y GET|POST /learning/examples. API: GET
  /api/v1/skills con busqueda/filtro/paginacion, POST
  /api/v1/chat/stream SSE (eventos start/cognition/phase/tool/
  chunk/end) y offset en GET /jobs. Procesamiento: cache de 60 s
  para respuestas offline deterministas (fuera hora/fecha). Nueva
  skill usage_insights (268/266; descripcion ajustada tras cazar
  el alias «recientes»->search que secuestraba web_search).
  Assets ?v=64, DOM 500 ids. Suite **1037 passed** (test_173);
  guia `docs/MEJORA_INTEGRAL_V65.md`.
  v66 «pulido»: reparacion completa de la cadena CI (los 5 checks
  en rojo): dependencias de test declaradas (Pillow/openpyxl/docx/
  pptx/reportlab/numpy), tzdata para zoneinfo en Windows, UTF-8
  explicito (reads, subprocess y reconfigure de stdio en los CLI),
  conexiones sqlite cerradas con closing+commit en 5 ficheros de
  tests (WinError 32 al restaurar backups), VERSION empaquetado en
  el exe con fallback, y smoke de escritorio a 120 s con volcado
  de diagnostico. El workflow windows-desktop completo por primera
  vez (pytest+build+smoke+upload) y el PR quedo con los 3 checks
  en verde. Skills nuevas: color_palette, base_convert,
  url_query_build (hint sin la trampa de alias de test_80) y
  markdown_toc. API: GET /api/v1/skills/{id} y POST
  /api/v1/jobs/{id}/retry. Catalogo 272/270, assets ?v=65, DOM
  500 ids. Suite **1044 passed** (test_174); guia
  `docs/MEJORA_INTEGRAL_V66.md`.
  v67 «potencia» (solo IA, a peticion expresa): ranking rehecho con
  pesos por campo + IDF, stemming espanol ligero con plegado de
  acentos y expansiones medidas (contrasena->password,
  temporizador->timer, usada->usage...); bonus de actualidad para
  Investigacion que desempata web_search de knowledge_search;
  URLs literales fuera de la consulta de ranking. Top-1 medido en
  sondas: 7/16 -> 14/16 (skills correctas existentes). Cerebro
  offline: 15 familias exactas nuevas (listas, divisores, primo
  siguiente, palindromos, media ponderada, duraciones, anos,
  residuo explicito, semana en palabra, vocales naturales,
  resumen extractivo de una frase solo con payload explicito);
  bateria de huecos 5/20 -> 20/20. Temperaturas a 2 decimales y
  complejidad con preguntas profundas cortas. Catalogo intacto
  272/270, assets ?v=65, DOM 500 ids. Suite **1054 passed**
  (test_175); guia `docs/MEJORA_INTEGRAL_V67.md`.
  v68 «juicio» (solo IA): memoria con plegado de acentos + stemming
  v67 reutilizado, densidad IDF con suelo anti-ruido 0.18 y recall
  completo de hechos (fuera la ventana de 300 que los volvia
  invisibles); get_facts ordena por relevancia, no solo confianza.
  Verificador: 7 familias nuevas de claims recomputados (factorial,
  temperatura, romanos canonicos, primos, mcd/mcm, intervalos de
  fecha a prueba de bisiestos, geometria acotada) y unidades del
  cerebro offline fusionadas en el checker de unidades: 12/12
  falsos plantados cazados, 11/11 controles limpios. Multi-intencion
  offline tambien con « y » bajo la guarda de que todas las partes
  se respondan solas. Catalogo intacto 272/270, assets ?v=65.
  Suite **1084 passed** (test_176); guia
  `docs/MEJORA_INTEGRAL_V68.md`.
- v69 (aprendizaje): solo IA, desde sonda medida. La memoria aprende 14
  tipos declarativos nuevos (mascota y familiar con nombre, trabajo en
  sitio, estudios, gustos con guarda de negacion, cumpleanos, correo
  declarado, medidas corporales, familiar con edad, estado civil, metas,
  «vivo cerca de») y corta bien en «pero…» («soy de Arequipa pero vivo en
  Lima» ya son dos hechos limpios). El clasificador deja de mandar poemas
  y ecuaciones a la ruta rapida (creative/study) y «explica como funciona»
  ya no cae a planning. El parseo de planes acepta prosa envolvente y
  comas finales sin relajar guardas (duplicados/NaN/truncado siguen fuera).
  Offline suma algebra lineal e inecuaciones verificadas, propina, IVA
  incluido que extrae la base, trabajo inverso, meta y meses con ano, y
  corrige «2 dias y medio» (48 h -> 60 h). Catalogo intacto 272/270,
  assets ?v=65. Suite **1109 passed** (test_177); guia
  `docs/MEJORA_INTEGRAL_V69.md`.
- v70 (enlace): solo IA, desde sonda medida. La memoria entiende sinonimos
  del espanol hablado (carro<->automovil, cobra sueldo<->le pagan, guarda
  plata<->ahorra dinero) al 0.55x en ambos retrievers lexicos, sin que lo
  irrelevante vuelva a colarse. El verificador ya no marca falso el
  verdadero «1/2 + 1/3 = 5/6» (captura la fraccion entera) y suma media/
  mediana, logaritmos y cuadrado/cubo/radical cubica «de» recomputados.
  El planner lee por fin «## Dependencias» a secas, las dependencias
  inline en la linea del paso («va despues del paso 2») y los planes en
  prosa «Primero... Luego...». Offline escucha numeros en palabra
  (veinticinco mas diecisiete, el doble de cuarenta y cinco), da el
  vuelto y el resto tras varios gastos, acepta rangos «de X a Y» y
  convierte compuestos completos («tres dias y una semana» = 240 h).
  «borra la base de datos» ahora es riesgo alto. Catalogo intacto 272/270,
  assets ?v=65. Suite **1133 passed** (test_178); guia
  `docs/MEJORA_INTEGRAL_V70.md`.
