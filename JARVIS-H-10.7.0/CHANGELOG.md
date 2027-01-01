# Changelog — JARVIS-H 10.7.0

## Actualizaciones posteriores a la 10.7.0 (v39 → v70)

El historial completo y verificado está en `IA.md` y en `docs/`. Resumen:

- **v39–v41**: capacidades reales del entorno (sonda CUDA/Playwright/preflight
  de voz), observador supervisado opt-in y procesamiento local ampliado.
  Catálogo: 191 herramientas (189 seguras).
- **v42–v44**: autoconciencia honesta (skill + endpoint + tarjeta), voz de
  anfitrión showrunner y endurecimiento tras auditoría externa (paquete sin
  datos, doctor por niveles, lock con hashes, `VALIDATION.txt` real).
- **v45**: routing adaptativo por tarea/complejidad/salud por modelo,
  verificación independiente (aritmética y Python generado), memoria con
  decaimiento y telemetría en vivo.
- **v46**: mejora integral activada por «mejoralo» — auditoría completa
  (pyflakes 0, CSRF 89/89) y mejoras en offline, verificador, memoria,
  interfaz y empaque (`LEEME_INSTALACION.txt`, `MANIFEST.txt` real).
- **v47**: hora en ciudades con zoneinfo, geometría y descuentos offline,
  chequeo de afirmaciones temporales (día, fecha y hora) en el verificador,
  búsqueda sin ruido de stopwords y skip-link de accesibilidad.
- **v48**: caza de errores ejecutando todo el proyecto — barrido de las 191
  herramientas (191/191 dignas), cruce JS↔DOM que destapó el iframe del
  laboratorio de juegos sin cargar (le faltaba el `id` que el JS busca;
  corregido, 487 ids), fences inline auditados por el verificador y edad
  con nacimiento futuro explicada.
- **v49–v50**: pulido estético en dos capas CSS sin cambiar el orden —
  mismo DOM y mismo orden visual v38, solo pintura (sombras, degradados,
  resplandores, bordes, scrollbars); vigilado por tests 155/156.
- **v51**: mejora integral activada por «mejoralo» — auditoría completa
  (pyflakes 0, CSRF 89/89 por handler, doctor honesto, JS y `.cjs` 7/7)
  y modo local ampliado con familias exactas nuevas (media, suma de
  rango, MCD/mcm, raíz enésima, fracción de cantidad, factores
  encadenados, logaritmos, trigonometría en grados, esfera/área del
  cubo/hipotenusa, semanas con palabras, cuenta atrás genérica,
  descuento con precio primero, alias de ciudades y negativa honesta a
  convertir monedas sin tasas), más la corrección del verificador ante
  afirmaciones aritméticas entre paréntesis. Textos al día: 191
  herramientas también en la página de descarga.
- **v52**: reconstrucción total de la interfaz estilo terminal (tipo
  Claude Code) por orden expresa — paleta neutra cálida con acento
  terracota, tipografía mono/sans limpia, transcript de chat
  protagonista con el prompt anclado debajo, la marca con el icono de
  los archivos (`jarvis_h_icon.png`) y nuevas interacciones (copiar
  código/mensajes, trazas plegables, ayuda de atajos Ctrl+/, «/» abre
  la paleta). Mismo DOM (487 ids), nada borrado. De paso se desactivan
  tres «bombas de calendario» preexistentes en los pools rotativos del
  modo local (gracias/conciencia/saludo según el día del año).
- **v53**: segunda tanda de mejora integral («continua mejorando
  todo») — errores reales corregidos al sondear (la pregunta de
  segundos secuestrada por el reloj, porcentajes encadenados mal
  calculados, «resto de dividir…» en silencio y «5!» inalcanzable por
  la normalización) y lotes nuevos exactos en modo local (factorial,
  producto/pares/impares de rango, romano, binario/hex, potencias,
  vecinos, divide/queda/billetes, redondeo escolar, unidades nuevas,
  diámetro/equilátero, meses entre meses), verificador con coma
  decimal española, resto con palabra y porcentaje inverso, e
  historial ↑/↓ del prompt con Ctrl+L en el frontend.
- **v54**: fusión de las dos versiones refinadas entregadas por el
  usuario desde Google Drive («refine-jarvis-ai-agent.zip» y su
  variante) con el motor v53 — la interfaz del estudio (marquesina
  roja, tipografía Anton/DM Sans/Instrument Serif, dock con labs que
  funcionan, memoria de bolsillo con temporizadores reales que suenan
  y hablan, panel ESTUDIO con mini-TV de 16 caras WebP, tres acentos,
  modo calma y sonidos cortos) trasplantada sobre las 191 habilidades
  reales del servidor en vez de sus 52 herramientas de navegador, más
  las familias exactas de su calculadora (estadística, primos,
  regla de tres, interés compuesto/simple, Base64/morse/slug,
  unidades largas y temperaturas) y el arreglo del volteo de texto.
- **v55**: arreglo de raíz de la vista previa («could not restart»):
  con `JARVIS_ALLOW_PREVIEW_HOSTS=1` y sin host explícito el servidor
  enlaza a 0.0.0.0 en vez de loopback, para que el reinicio del proxy
  conecte aunque falte `JARVIS_HOST`; la CSP además deja cargar las
  fuentes de Google de la v54, que antes se bloqueaban en silencio.
  Más mejoras: cumpleaños con cuenta atrás en la memoria de bolsillo,
  deep-links por hash a cada vista, aviso sonoro y de título si la
  respuesta llega con la pestaña oculta, fechas relativas exactas,
  extracción de vocales/números/correos/URLs, SHA-256, contraseñas
  seguras al momento y verificador con mes numérico y fechas
  imposibles.
- **v56**: la interfaz, como la captura del estudio que enseñó el
  usuario — pestañas píldora CHAT · HABILIDADES · LABS · MEMORIA ·
  TAREAS · SISTEMA (LABS abre Habilidades y salta a su rejilla; las
  demás vistas quedan como secundarias), cabecera «SHOWRUNNER 10.7.0»,
  fondo ink-950 con resplandores, paneles ink-850, burbujas de 20px
  con cola de estudio, composer redondeado con «Enviar ↑» rojo y
  marquesina con desvanecido lateral. Capa CSS final: el DOM no cambia
  (500 ids) y el motor sigue siendo el real de 191 habilidades.
- **v57**: lote exacto tras sondas frescas — offline: repartos
  equitativos, perímetro del rectángulo, «pasa 13 a binario», «ff en
  decimal», semanas/días/meses por año con convención declarada,
  precio final con descuento, lados de polígonos y «¿cuánto falta
  para las 18:00?»; verificador de afirmaciones con palabras (raíz
  cuadrada, potencias, «1/2 de…», doble/mitad/triple) recomputadas;
  bolsillo con cancelar que limpia el temporizador real y vaciado
  completo. Suite: **937 passed** (`test_163`).
- **v58**: arreglo del bug «entre» (respondía módulo: «100 entre 4
  más 5» daba 5; ahora divide: 30) con familia propia de resto;
  imperativos suma/resta/multiplica, mcd/mcm, primo en más frases,
  aumentar/reducir en %, porcentaje inverso, valor absoluto,
  perímetros de triángulo, «en N días» para fechas, dominios
  extraíbles y «cuánto queda para las…». Verificador: «por ciento»
  escrito, «% más/menos que», raíz cúbica, «√», «²/³», «mod» y
  números hablados. Suite: **943 passed** (`test_164`).
- **v59**: el marco de la TV reemplazado por el de la captura del
  usuario — CRT plano con bisel oscuro y reborde claro en el hero y
  en el panel del Showrunner, barrido de líneas y viñeta sobre la
  pantalla, insignia «EN DIRECTO» con punto pulsante dentro de la
  pantalla (se apaga en modo calma y con movimiento reducido);
  adornos de personaje CSS fuera de escena (markup e ids intactos,
  500); reloj en rojo ember. Suite: **946 passed** (`test_165`).
- **v60**: reemplazo completo de la interfaz por el prototipo
  mandado en su ZIP (`refine-jarvis-ai-agent`), trasplantado sobre
  el motor real: escenario con rejilla de puntos y viñeta global,
  cabecera con nav píldora centrada y lámpara «En directo»,
  marquesina ember del prototipo, bienvenida «El tablero está
  *listo*.» con chips que envían de verdad y tarjetas papel/ember
  (191 real), TV del hero mudada al centro con contador n/16,
  contador n/24 y EQ de voz en el Showrunner, mandos con rejilla y
  canal CH 54, tipos DM Sans/Instrument Serif/JetBrains Mono.
  Se conserva todo lo nuestro (191 habilidades, bolsillo, labs,
  memoria/tareas, 3 fuentes de cara, vistas secundarias, 500 ids).
  Suite: **954 passed** (`test_166`).
- **v61 (pesado)**: el catálogo crece de 191 a **238 habilidades**
  (236 seguras) con 47 nuevas — matemáticas profundas, conocimiento
  verificable (113 países, 118 elementos, planetas, historia, 115
  hechos recuperables), texto avanzado (sílabas, conjugación,
  sinónimos, rimas), finanzas, fechas ISO, razonamiento formal,
  educación, seguridad y salud — y las existentes se extienden
  (conversor con velocidad/presión/energía/datos/ángulo, analizador
  extended, divisores, foco en resúmenes, pago extra en préstamos,
  IMC prime). El cerebro offline gana 19 familias (capitales,
  elementos, lunas, sinónimos, conjugación, historia, IMC hablado,
  recuperación de hechos, cuadráticas con palabras, sistemas,
  varianza, combinatoria, logaritmos, progresiones, volúmenes,
  ángulos), conversiones nuevas en lenguaje natural y
  multi-intención («;», «y también», «y además»). El verificador
  recomputa afirmaciones de conocimiento y de las unidades nuevas.
  El estudio suma además las 30 caras de Mr. Puzzles (lámina D-H
  recortada de la imagen aportada por el usuario) —46 sprites en
  total, con mapeos de texto nuevos— y la personalidad
  puzzle_showrunner gana una vena arrogante teatral acotada. El
  cerebro desambigua «1010 en decimal» (ambas lecturas) y convierte
  «255 en decimal» a binario.
  Suite: **973 passed** (`test_167`, `test_168`, `test_169`).
- **v62 (eficiente)**: la IA estrena **API pública propia** `/api/v1`
  con claves dedicadas (`X-API-Key`/`Bearer`, `JARVIS_API_KEYS` leídas
  por petición —rotación sin reinicio; el token maestro también vale—):
  `GET /health`, `GET /capabilities` (238/236 y categorías),
  `POST /chat` y jobs asíncronos (`POST /jobs` 202 + `GET /jobs/{id}`),
  con rate limit por clave (huella SHA-256) y tags OpenAPI. Y las
  **tareas pesadas** ganan un pool de workers configurable
  (`JARVIS_JOB_WORKERS`, 1..8, defecto 1) sobre el claim transaccional
  de la cola: varios jobs en paralelo sin duplicar ejecuciones. La API
  de sesión web conserva token + CSRF intactos.
  Suite: **978 passed** (`test_170`).

- **v63 (pesado)**: el catálogo crece a **252 herramientas (250
  seguras)** con 14 skills puras nuevas (`core/skills/v63_tools.py`):
  TOTP RFC 6238, análisis MAC, tiempos de transferencia, gráfico
  ASCII, impuestos IGV/IVA con presets por país, presupuesto
  50/30/20, física guiada (velocidad→presión), triángulos
  rectángulos, complejos, GPA, cifrado César, citas APA/MLA, zonas
  de frecuencia cardíaca y coordenadas DMS — sin secuestrar la
  promoción histórica de `calculator`/`web_search`. Errores
  corregidos: la aritmética con palabras («calcula 10 entre 4»)
  ya funciona en la ruta agente (antes: error de skill) y
  «¿cuántos fahrenheit son 212 grados?» ya no devuelve vacío.
  Robustez LLM: el cortocircuito retrocede 60→120→240→300 s por
  racha y expone `provider_health()`. API v1: cabeceras
  `X-RateLimit-*` + `Retry-After`, `GET /me` con huella de clave,
  salud LLM en `/health`, `options` en `/capabilities` y registro
  de rechazos 401 solo con huella. Assets `?v=62`.
  Suite: **1001 passed** (`test_171`).

- **v64 (robusto)**: mejora integral del código. 15 skills nuevas
  (catálogo **267/265**, `core/skills/v64_tools.py`): atípicos IQR,
  percentiles, gas ideal, decibelios, energía sísmica, nota↔Hz,
  ciclos de sueño, ritmo de carrera (Riegel), ROI/CAGR, precio por
  unidad, Eisenhower, intervalos, Beaufort, punto de rocío y curva
  de notas. Robustez: cortocircuito semiabierto (sonda de un
  intento al expirar), jitter en el backoff, enfriamiento máx.
  configurable (`JARVIS_DOWN_COOLDOWN_MAX`), jobs listables y
  cancelables por API (`GET`/`DELETE /api/v1/jobs`), cabeceras
  `nosniff`/`no-store` en v1 y cola en `/health`. La calculadora
  entiende «la raíz cuadrada de 81» y «el percentil 90 de…» también
  por la ruta agente; offline: ángulo «cuantos», «fahrenheit a
  grados» y percentil hablado. Assets `?v=63`.
  Suite: **1025 passed** (`test_172`).

- **v65 (aprende)**: la IA mejora su aprendizaje en tres bucles.
  Ranking con **recencia**: la tasa de los últimos 20 resultados
  pesa en la elección de herramientas y lo no usado en >45 días se
  enfría hacia el prior (antes `recent_outcomes` se guardaba sin
  usarse). **Memoria declarativa**: «me llamo X», «tengo N años»,
  «vivo en…», «trabajo como…» o «mi X favorito es…» se aprenden con
  confianza 0.6 y red anti-secretos (la orden explícita sigue a
  1.0), cableados en web y API. **Feedback por API v1**:
  `POST /api/v1/feedback`, `GET /learning/stats`,
  `GET|POST /learning/examples` (contrato honesto:
  `model_weights_changed: false`). API: `GET /api/v1/skills` con
  búsqueda/filtro/paginación, `POST /api/v1/chat/stream` (SSE,
  mismos eventos que la web) y `offset` en el listado de jobs.
  Procesamiento: caché de 60 s para respuestas offline
  deterministas (fuera las de hora/fecha). Nueva skill
  `usage_insights` (catálogo **268/266**; descripción ajustada tras
  cazar el alias «recientes»→`search`). Assets `?v=64`.
  Suite: **1037 passed** (`test_173`).

Validación vigente: `VALIDATION.txt` (suite completa en verde).

- **v66 (pulido)**: reparación completa de la cadena de CI en Windows (dependencias declaradas en los requirements de test, `tzdata`, encoding UTF-8 explícito, conexiones sqlite cerradas con `closing`, `VERSION` empaquetado en el exe con fallback, smoke robusto a 120 s): el workflow de escritorio completa por primera vez pytest + build + smoke y el PR queda con los 3 checks en verde. Cuatro skills nuevas (`color_palette`, `base_convert`, `url_query_build`, `markdown_toc`) y API: detalle de habilidad por id y `POST /jobs/{id}/retry`. Catálogo: 272 herramientas (270 seguras). Suite: **1044 passed** (`test_174`).

- **v67 (potencia)**: solo IA — ranking ponderado por campo + IDF con stemming español (top-1 medido 7/16 → 14/16 en sondas con skill correcta; bonus de actualidad para Investigación), cerebro offline con 15 familias exactas nuevas (listas, divisores, primo siguiente, palíndromos, media ponderada, duraciones, años, residuo explícito, semana en palabra, vocales, resumen extractivo de una frase), temperaturas a 2 decimales y complejidad con preguntas profundas. Catálogo sin cambios (272/270). Suite: **1054 passed** (`test_175`).

- **v68 (juicio)**: solo IA — memoria con plegado de acentos, stemming compartido, densidad IDF con suelo anti-ruido y recall completo de hechos («llamado» ya no secuestra a «se llama»; lo antiguo ya no es invisible), verificador con 7 familias nuevas de claims recomputados (factorial, temperatura, romanos, primos, MCD/MCM, intervalos de fecha, geometría; unidades offline fusionadas) y multi-intención offline con « y » bajo guarda estricta. Catálogo sin cambios (272/270). Suite: **1084 passed** (`test_176`).

- **v69 (aprendizaje)**: solo IA, nacido de sonda medida — memoria que aprende 14 tipos declarativos nuevos (mascota/familiar con nombre, trabajo en sitio, estudios, gustos con guarda de negación, cumpleaños, correo declarado, medidas corporales, familiar con edad, estado civil, metas, «vivo cerca de»), con corte correcto en «pero…»/«y estudio…» («soy de Arequipa pero vivo en Lima» ya no guarda la frase entera); clasificador cognitivo con boosts inequívocos (poemas/chistes a creative en ES/EN, ecuaciones a study, «explica cómo funciona» a study en vez de planning); parseo de planes tolerante a prosa envolvente y comas finales sin relajar guardas (duplicados/NaN/truncado siguen fuera); offline con álgebra lineal e inecuaciones verificadas, propina, IVA incluido (extrae la base), trabajo inverso, meta y meses con año, más la corrección de «2 días y medio» (48 h → 60 h). Catálogo sin cambios (272/270). Suite: **1109 passed** (`test_177`).

- **v70 (enlace)**: solo IA, también desde sonda — memoria con sinónimos del español hablado (carro↔automóvil, cobra sueldo↔le pagan, guarda plata↔ahorra dinero) al 0.55× en ambos retrievers léxicos («¿qué carro tiene?» ya encuentra el hecho); verificador sin el falso positivo «1/2 + 1/3 = 5/6» (el lado derecho fraccionario se captura entero) y con media/mediana, logaritmos y cuadrado/cubo/raíz cúbica «de» recomputados; planner que por fin lee «## Dependencias» a secas, dependencias inline en la línea del paso («va después del paso 2») y planes en prosa «Primero… Luego…»; offline que escucha números en palabra (parser 0–9999: «veinticinco más diecisiete», «el doble de cuarenta y cinco»), vuelto y resto tras varios gastos, rangos «de X a Y»/enteros y unidades compuestas («tres días y una semana» = 240 h, antes ignoraba la semana); «borra la base de datos» ahora es riesgo alto. Catálogo sin cambios (272/270). Suite: **1133 passed** (`test_178`).

## 10.7.0 — Conversación adaptativa, actuación emocional y herramientas guiadas

- El director de expresiones ahora puntúa múltiples señales, filtra negaciones simples y permite decisiones según fase de trabajo y control de calidad.
- Se añade reacción conversacional: reconoce de forma conservadora frustración claramente expresada, humor y elogios, sin diagnosticar el estado emocional del usuario.
- La selección de voz admite más señales prosódicas (calma, alivio, frustración, afecto y cansancio).
- El perfil cognitivo añade un estilo de interacción y profundidad didáctica; el contrato orienta hacia conversación natural, apoyo calmado, mentor paciente o anfitrión lúdico.
- La identidad muestra calidez y continuidad sin fingir conciencia, experiencia o sentimientos humanos.
- Cada herramienta incluye preparación, pasos, comprobación, recuperación, dificultad y casos en los que no conviene usarla. `tool_discover` devuelve estas guías en las recomendaciones.
- Las guías Game Studio exigen indicar motor/plataforma, priorizar bloqueantes y validar en el motor real. No confunden auditorías estáticas con ejecución.
- Se documenta la referencia Pinterest `33073378510545528`: el pin exacto no pudo abrirse en el entorno; la colección relacionada encontrada en búsqueda no se usó como reemplazo. Las imágenes fan-made existentes permanecen identificadas correctamente.
- Validación: **461 pruebas Python aprobadas**; pruebas frontend de expresiones, importación de sprites, voz y Canvas simulada; sintaxis JS y compilación Python verificadas.
- No se entrenaron pesos del LLM. La ejecución en Chromium real, proveedor LLM remoto y compilación de EXE de Windows quedan fuera de esta validación.

## 10.5.0 — Puzzle Showrunner Interface & Cognitive Guidance

- Continúa la línea de versiones anteriores; consulta el archivo de proyecto para los cambios previos.
