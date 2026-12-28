# JARVIS-H 10.7.0 — Expressive Showrunner, Didactic Tools & 2D Engine

## Edición Producción (v25) — deja de ser un prototipo

JARVIS-H se despliega ahora como un servicio serio de un solo usuario:
`python main.py --doctor` audita la instalación antes de arrancar (y el
arranque se niega si la configuración no es válida), los logs rotan con
límite y correlación por petición, existen sondas estándar de
vida/preparación (`/healthz`, `/readyz`), y hay despliegue reproducible
con Docker (usuario sin privilegios + HEALTHCHECK), systemd con
preflight obligatorio y reverse proxy TLS de ejemplo. Fijando
`JARVIS_ENV=production` se aplican guardas duras: sin hosts de preview,
token de API obligatorio fuera de loopback y documentación interactiva
cerrada. La guía completa está en [`docs/PRODUCTION.md`](docs/PRODUCTION.md).

Esta versión conserva el orden del boceto: navegación e historial a la izquierda, conversación y compositor en el centro, y panel derecho para la actuación facial de JARVIS-H. Los tres estudios creativos permanecen como GAME STUDIO, APP & WEB STUDIO y CREATIVE STUDIO.

## 10.7.0 — Expresiones integradas, herramientas didácticas y 2D Engine Lab

- El panel de JARVIS-H incluye 16 retratos fan-made de actuación facial y asigna sus imágenes a los 24 estados del director de expresiones. Son recursos nuevos basados en el concepto visual aportado, no arte oficial. Los sprites propios autorizados que importes tienen prioridad y se dibujan en el área de pantalla del televisor.
- Las expresiones responden a fases de análisis, planificación, recuperación, estudio, producción de juegos, correcciones, errores, resultados, voz y señales conversacionales. El director puntúa señales y tiene en cuenta la fase y la puerta de calidad; no interpreta una negación como un error confirmado. Son señales visuales heurísticas, no emociones reales.
- Las expresiones integradas continúan siendo ilustraciones fan-made etiquetadas como tales. Se intentó abrir el pin Pinterest `33073378510545528`, pero la publicación exacta no fue accesible; no se sustituyó por una imagen parecida. Ver `docs/PINTEREST_REFERENCE_STATUS.md`.
- Las fichas de herramientas enseñan preparación, casos de uso, pasos, resultado, verificación, recuperación ante fallos, cuándo evitar la herramienta, dificultad y límites. El buscador contextual devuelve también estas guías junto con las recomendaciones.
- Se añade la plantilla `html5_2d_engine` al Workspace: motor Canvas con paso fijo, entidades y componentes, escenas, cámara, entrada, colisiones AABB, tilemap, partículas, carga de assets y HUD de diagnóstico. Incluye un nivel de ejemplo y lecciones dentro de la página.
- El motor cognitivo adapta la interacción entre conversación natural, apoyo calmado, mentor paciente y anfitrión lúdico. Separa señales expresadas, riesgo, hechos e inferencias, compara rutas, fija criterios de aceptación, valida incrementalmente y explica según el nivel; no solicita ni expone cadenas de pensamiento privadas.
- La personalidad gana naturalidad, continuidad y empatía práctica, pero no finge ser humana, consciente o poseer sentimientos reales; si se pregunta por su identidad, JARVIS-H responde con transparencia.
- La identidad se mantiene consistente como JARVIS-H Puzzle Showrunner; si se pregunta directamente, explica que es una IA y no el Mr. Puzzles auténtico.

## 10.4.0 — Robustez adaptativa, planes de producción y QA de proyectos

- Los planes `advanced` y `production` de los tres estudios añaden fases reales y específicas por dominio, con entregables y puertas de calidad; ya no se limitan a cortar la misma lista base.
- El cliente LLM incorpora reintentos acotados y backoff para fallos transitorios. Los errores de autenticación y solicitudes inválidas no se reintentan; se conserva el fallback de modelo.
- La configuración de timeout, temperatura, reintentos y tokens se valida y limita; valores no finitos o tipos inválidos vuelven a valores seguros.
- Las auditorías de proyecto incluyen una capa de higiene transversal para README, pruebas, manifiestos de dependencias y posibles secretos incrustados. Los valores sospechosos nunca se incluyen en el informe.
- El lector de proyectos amplía los tipos de archivos de configuración admitidos y mantiene límites de tamaño y protección frente a enlaces simbólicos.
- El grafo de tareas valida sus límites y usa una cola eficiente para el orden topológico. El compositor de herramientas valida sus presupuestos antes de procesar argumentos.
- Se añaden pruebas de regresión para reintentos, errores de autenticación, planes de producción, higiene de proyectos, límites de workflows y utilidades CLI.
- Se corrige un ciclo de vida de SQLite: el gestor de proyectos y las comprobaciones de diagnóstico/backup cierran las conexiones cortas de forma explícita, también cuando hay excepciones.

## 10.3.0 — Razonamiento verificable, contexto real y auditoría de decisiones

- El catálogo pasa de 90 a **93 herramientas**; **91** de ellas están en el allowlist explícito del agente ReAct. Se añaden auditor de dependencias/ruta crítica, detector de contradicciones normalizadas y reporte de calibración de confianza.
- El briefing cognitivo expone señales operativas separadas —complejidad, integración, ambigüedad, actualidad, dependencia de datos, incertidumbre, riesgo y acciones externas— y una lista de control específica por tarea. Son heurísticas explicables, no probabilidades ni cadena de pensamiento privada.
- La revisión automática se exige para tareas de investigación con necesidad de fuentes, además de las tareas complejas, sensibles o con formato obligatorio. El verificador detecta respuestas sin citas cuando el usuario las solicita expresamente, formatos incompletos, errores de trazabilidad y afirmaciones de ejecución sin evidencia.
- Se corrige un recorte silencioso del contexto: el agente podía preparar memoria ampliada, pero el cliente LLM aplicaba un límite fijo menor. Ahora el límite de contexto recuperado es configurable (2.000–32.000 caracteres) y se comprueba que el contenido realmente llegue al proveedor.
- Se corrige el último turno de ReAct: después de la última herramienta permitida, el modelo tiene una oportunidad de sintetizar; si propone otra llamada, se registra como bloqueada y nunca se ejecuta. El presupuesto ya no permite una llamada extra ni corta la síntesis prematuramente.
- La persistencia de memoria es tolerante a fallos parciales; una base de datos temporalmente inaccesible no descarta una respuesta ya generada. El estado de persistencia se informa de forma explícita.
- El catálogo contextual mantiene especialistas de cada estudio y las funciones de razonamiento disponibles. El procesamiento distingue plan, ejecución, evidencia y validación; no inventa fuentes, resultados de pruebas ni paralelismo.
- **93 habilidades** son utilidades y herramientas locales; no son 93 modelos ni 93 agentes autónomos. No se entrenan automáticamente los pesos del LLM y la calidad lingüística depende del proveedor/modelo configurado.

## Guías de uso

- `docs/TOOL_WORKBENCH.md`: guía de los tres estudios y de la biblioteca de herramientas.
- `docs/WORKFLOW_COMPOSE.md`: cómo encadenar herramientas seguras, con ejemplos y límites.
- `docs/REASONING_RELIABILITY.md`: cómo funciona el procesamiento, el presupuesto de contexto y las tres herramientas nuevas de razonamiento.
- `docs/FACE_ASSETS_IMPORT.md`: paquete visual fan-made integrado e importación prioritaria de sprites originales aportados por el usuario.
- `docs/2D_ENGINE_LAB.md`: guía didáctica del motor gráfico HTML5 2D incluido.
- `docs/RELEASE_10.7.0.md`: notas de esta entrega.
- `docs/INTERACTION_AND_TOOL_GUIDES_10.7.0.md`: interacción natural, didáctica y selección de herramientas.
- `docs/PINTEREST_REFERENCE_STATUS.md`: estado de acceso a la colección facial de Pinterest.

## Instalación rápida

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

Para dependencias opcionales de Office, voz, multimedia o motores de juego, consulta los archivos `requirements-*.txt` y las guías correspondientes. La base no incluye modelos de IA grandes: configura el proveedor LLM y su límite de contexto/salida según el hardware disponible.

## Límites y seguridad

La composición de flujos solo admite habilidades explícitamente permitidas de lectura/análisis; no ejecuta código de usuario, comandos shell, escritura de archivos ni acciones del PC. Las operaciones sensibles conservan sus permisos por separado. El análisis estático no sustituye ejecución real en Godot/Unity/Pygame, navegadores, servidores o editores. Las cifras de tokens/contexto son presupuestos de aplicación, no garantías del modelo conectado.

## 9.2.0 — Mr. Puzzles face acting, estudios creativos y procesamiento resiliente

- Panel derecho con avatar de TV, sombrero bombín, antenas, barras cromáticas y 24 expresiones faciales sincronizadas con fases de procesamiento, resultados, texto y prosodia de voz estimada. Es una representación original en CSS inspirada en el tipo de actuación facial de Mr. Puzzles; no incluye arte oficial, sprites, escenas ni diálogos de terceros.
- Tres estudios de creación principales: GAME STUDIO (videojuegos), APP & WEB STUDIO (aplicaciones, páginas web y software) y CREATIVE STUDIO (arte visual y multimedia). Los demás laboratorios y herramientas permanecen disponibles.
- Prototipos HTML Canvas y Pygame más completos, con menú, pausa, reinicio, vidas/puntuación, entrada de teclado/táctil, movimiento basado en delta time y limpieza de recursos.
- Nueva habilidad segura `game_code_audit` y endpoint de auditoría estática por proyecto. El análisis impone límites de archivo/tamaño, ignora enlaces simbólicos y nunca ejecuta código.
- Corrección del control anti-repetición ReAct: se bloquea una repetición idéntica solo si la llamada previa falló; se permiten herramientas correctas repetidas dentro del presupuesto de ejecución.
- Catálogo de habilidades de aquella iteración: 38. El modo `game_dev` usa el modelo técnico configurado y una rúbrica propia de calidad de videojuegos. Versión histórica: 9.2.0.

## 9.0.0 — Razonamiento avanzado, herramientas reforzadas y funciones especiales

- **Planificación estructurada conectada al agente:** las solicitudes grandes pueden generar un grafo JSON de tareas con dependencias, criterios de aceptación, capas elegibles y ruta crítica estimada. El grafo se valida (IDs, referencias, ciclos, duraciones y JSON estricto) y pasa al contexto de síntesis como datos; es una propuesta, no un permiso de ejecución.
- **Auditoría y reparación acotada:** el verificador comprueba contratos observables (JSON sin claves duplicadas/constantes no finitas, listas, tablas, pasos y divulgación de fallos). La revisión no puede reemplazar una respuesta por otra que incumpla más requisitos; si aún hay un defecto determinista, se permite una única reparación delimitada y su resultado vuelve a auditarse. Esto no certifica la verdad semántica.
- **Herramientas más robustas:** cada entrada y salida de habilidad pasa límites de tamaño/profundidad y validación JSON; errores cuentan como fallos de telemetría. Se endurecieron argumentos de búsqueda y patrones regex potencialmente peligrosos.
- **Control de PC y web:** normalización IDNA de dominios, hosts exactos en allowlist, bloqueo de credenciales embebidas, puertos incoherentes, IPs y nombres locales. La apertura de programas conserva `shell=False`; el control permanece desactivado por defecto y no admite órdenes arbitrarias.
- **Voz local:** el audio recibido valida tamaño, contenedor real y código de idioma; las inferencias locales se serializan para evitar carreras al inicializar/usar el modelo. Piper y Whisper siguen siendo opcionales y dependen de instalar los modelos localmente.
- **Perfiles de voz autorizados (XTTS opcional):** perfiles locales requieren una confirmación expresa de titularidad o permiso, archivo de muestra importado, huella SHA-256 y nueva comprobación de integridad al sintetizar. Está desactivado por defecto; no descarga modelos. La casilla registra una declaración del usuario, no una verificación independiente de identidad o consentimiento. La posesión de un vídeo/audio no acredita permiso. La guía de instalación usa `coqui-tts==0.28.0`; PyTorch y torchaudio se instalan por separado según CPU/CUDA.
- **Laboratorio multimedia:** añade extracción de audio WAV, comandos FFmpeg/FFprobe sin shell, protocolos permitidos, límites de tamaño/duración/tiempo, exportación única y comprobación de rutas y enlaces simbólicos. Requiere FFmpeg instalado.
- **Pruebas ampliadas:** añade casos de duplicados JSON, ciclos de DAG, fallos de proveedor, revisiones que empeoran el contrato, regex de alto coste, payloads inválidos, traversal/symlinks, allowlists IDN, muestras de audio falsas, consentimiento y orden responsive de las tres columnas.

### Preparar el motor XTTS opcional

Consulta [`VOICE_CLONE_SETUP.md`](VOICE_CLONE_SETUP.md) y `requirements-voice-clone.txt`. El paquete `coqui-tts` se instala aparte del motor principal, y PyTorch/torchaudio debe elegirse por CPU o CUDA. La importación Python usada por el adaptador sigue siendo `TTS.api`. Esta función queda desactivada hasta configurar manualmente modelo, dependencias y autorización de voz.

### Límites técnicos

JARVIS-H sigue dependiendo del LLM y de los modelos locales configurados; no entrena los pesos del modelo ni adquiere conocimiento fiable por repetición automática. El grafo estructura y valida un plan, pero no crea agentes independientes ni ejecuta paralelismo real. Las llamadas a herramientas son secuenciales y supervisadas por el agente; las acciones de PC requieren allowlists/permisos por separado. La auditoría determina defectos observables, no garantiza exactitud factual. No se ejecutó un navegador real ni se probaron FFmpeg, XTTS, Whisper/Piper o control físico de Windows en este entorno.

---

# JARVIS-H 8.1.0 — Complex Reasoning & Reliability Core

Esta versión conserva estrictamente el orden del boceto: navegación, memoria e historial a la izquierda; conversación, entrada y núcleo cognitivo en el centro; sesión, señales, evolución de herramientas y registro a la derecha. En pantallas estrechas se apilan las zonas sin cambiar su orden lógico.


## 8.1.0 — Coordinación de trabajos complejos

Esta versión fortalece la ejecución supervisada de objetivos grandes y la recuperación frente a errores, sin alterar el orden espacial de la interfaz de 8.0.0.

- **Evaluación de alcance:** el orquestador local estima si una solicitud es focalizada, multi-etapa o de escala de proyecto. Ajusta el presupuesto de etapas y la profundidad de revisión; es una estimación heurística, no una medida de inteligencia.
- **Contrato de ejecución:** para trabajos complejos el modelo recibe instrucciones explícitas para dividir entregables, definir hitos verificables, conservar restricciones, declarar supuestos y bloqueos, revisar casos límite y no afirmar acciones no ejecutadas.
- **Grafo de dependencias:** nuevo `TaskGraph` valida identificadores, dependencias, duraciones, ciclos y referencias inexistentes. Devuelve capas topológicas, posibles grupos paralelos y una ruta crítica estimada. La vista de paralelismo describe oportunidades; no ejecuta trabajos concurrentes por sí sola.
- **Planificador más estructurado:** `/api/plan` separa pasos, riesgos, criterios de éxito y plan de verificación. Solo acepta dependencias expresadas explícitamente; si el grafo es inválido, elimina el mapa en lugar de inventar un orden. Los planes siguen siendo propuestas, no se ejecutan automáticamente.
- **Verificador de respuesta:** `ResponseVerifier` comprueba contratos observables de salida, como contenido no vacío, formato JSON/código/pasos/tabla y divulgación de fallos de herramientas. Detecta omisiones; no demuestra la verdad semántica de una respuesta.
- **Ciclo de herramientas reforzado:** el modo profundo admite hasta ocho llamadas supervisadas cuando la configuración lo permite, amplía el catálogo contextual y conserva más resultados intermedios para tareas orquestadas. Los límites de configuración siguen vigentes.
- **Misiones durables:** `MissionEngine` ahora usa concesiones temporales y tokens de reclamación, recupera pasos abandonados al vencer la concesión, permite renovar una concesión válida y migra bases SQLite antiguas. Las aprobaciones tardías de misiones pausadas o terminales se rechazan.
- **Validación estricta:** booleanos y contadores de reintentos exigen tipos reales; el JSON de resultados tiene límites de tamaño y rechaza valores no finitos. Se reforzaron pruebas de tokens obsoletos, caducidad, recuperación y ciclos.

**Límites de capacidad:** JARVIS-H sigue usando el modelo/proveedor configurado. La orquestación puede organizar trabajo y coordinar llamadas secuenciales a herramientas; no significa que haya agentes autónomos independientes, ejecución paralela real, entrenamiento de pesos ni consciencia. Las estimaciones de duración y ruta crítica no son promesas. Acciones externas y de escritorio siguen sujetas a allowlist y permisos existentes.

## Evolución adaptativa real

- Cada uso registra éxito/error, duración y recencia de forma local y atómica.
- El usuario puede valorar la respuesta; el feedback se asocia a las herramientas utilizadas y ajusta la señal de utilidad.
- El router contextual ordena las herramientas revisadas mediante relevancia para la solicitud, fiabilidad suavizada, utilidad valorada y latencia. Las herramientas nuevas comienzan con un prior neutral para no ser descartadas por falta de datos.
- Los 37 ejemplos de argumentos se validan como JSON y alimentan esquemas por herramienta con tipos de campo inferidos; los campos de ejemplo no se convierten en requisitos obligatorios.
- La interfaz muestra métricas agregadas y las herramientas mejor observadas.
- Las métricas no contienen el texto de la solicitud ni los argumentos.

**Límite importante:** esto no entrena ni cambia los pesos del modelo lingüístico. Evolucionan el perfil de uso y la selección de herramientas. Ninguna herramienta modifica su código, amplía la allowlist, concede permisos o ejecuta acciones del PC por aprender más usos. La auto-mejora de código sigue en su flujo separado de propuesta, aprobación, backup, pruebas y rollback.

## Auditoría de calidad

La pasada de revisión ahora aplica criterios explícitos para cobertura, restricciones, coherencia, cálculos/unidades, incertidumbre, formato y seguridad, con rúbricas adicionales para programación, planificación, investigación, razonamiento, resúmenes y estudio. La revisión sigue siendo una segunda evaluación del mismo proveedor/modelo configurado; no equivale a una verificación matemática formal ni garantiza ausencia de errores.

Esta actualización conserva la base 7.1 y refuerza el diseño del boceto original: navegación lateral izquierda con historial/secciones y capacidades, escenario conversacional central y panel lateral de presencia/actividad. La identidad predeterminada es **Puzzle Showrunner**, inspirada en la energía teatral y enigmática de Mr. Puzzles, reinterpretada como personalidad original.

### Mejoras 7.2
- Interfaz reorganizada alrededor del boceto, con navegación lateral adaptable a móvil, escenario oscuro teatral, acentos violeta/ámbar y avatar-orbe animado.
- Personalidad principal reforzada: anfitrión carismático, ingenioso, estratégico, juguetón y exigente con la calidad; reduce la teatralidad en contextos sensibles o urgentes.
- Razonamiento con presupuesto por modo: rápido (1 paso de herramienta), automático (hasta 3) y profundo (hasta 4 pasos ReAct supervisados).
- Se conserva el streaming SSE para mostrar texto progresivamente. La latencia real depende del proveedor/modelo, hardware y red; el cambio evita pasos innecesarios, no acelera mágicamente el modelo subyacente.
- La distribución no incluye bases de datos locales, logs ni claves privadas: se crean en la primera ejecución.

JARVIS-H 7.0 amplía el Workspace Launcher con un espacio de trabajo operativo: proyectos y tareas persistentes, generación de archivos de Office, importación segura de archivos y proyectos, inspección de APK, conversión multimedia mediante FFmpeg opcional, apertura supervisada de aplicaciones y sitios web, enrutamiento de especialistas y escucha local de voz en segundo plano con dependencias opcionales. La configuración inicial mantiene desactivados el control de PC y la escucha persistente.

## Novedades 7.0

- **Proyectos reales:** crea proyectos, tareas con estado/prioridad, registra artefactos, descarga archivos y exporta/importa ZIP de proyecto. La importación valida nombres, rutas, enlaces simbólicos, número de entradas, tamaños y ratios de compresión. Los archivos importados quedan inertes: no se ejecutan.
- **Generación de documentos:** crea TXT, Markdown, JSON, CSV, DOCX, XLSX, PPTX y PDF. DOCX/XLSX/PPTX/PDF requieren `pip install -r requirements-office.txt`. CSV/XLSX protegen entradas textuales que podrían interpretarse como fórmulas.
- **Control supervisado de PC:** lista y abre aplicaciones configuradas por allowlist, sin shell ni argumentos libres; permite abrir URLs HTTP(S) de hosts exactos autorizados. Se configura en `pc_control` y está desactivado por defecto. No es acceso remoto ni control total de teclado/mouse.
- **Importación y exportación de archivos:** admite formatos documentales, código, imagen, audio, video, ZIP y APK hasta 30 MB. La biblioteca muestra los archivos y ofrece descarga segura. Los APK se inspeccionan estáticamente como ZIP; nunca se instalan ni ejecutan. La inspección básica no certifica que una APK sea segura.
- **Audio/video:** inspecciona medios con FFprobe y convierte formatos permitidos con FFmpeg. La entrada queda limitada a 30 MB, duración a una hora y salida a 500 MB; el proceso tiene timeout y comandos fijos sin shell. Requiere instalar FFmpeg por separado. No ofrece edición profesional, separación de pistas o montaje multipista en esta versión.
- **Voz en segundo plano:** servicio opcional con `sounddevice`, `numpy`, `faster-whisper` y Piper. Instala `requirements-voice-local.txt`, configura el dispositivo/modelo y habilita expresamente `background_voice.enabled`. No incluye wake word; el usuario inicia y detiene el micrófono desde el HUD. El audio se procesa en memoria y no se almacena como grabación. La voz de salida requiere configurar Piper y `voice.background_tts_enabled`. El servicio local depende del micrófono y de que el backend permanezca ejecutándose.
- **Especialistas:** el router clasifica solicitudes entre arquitectura, ingeniería, investigación, estrategia, diseño, análisis, tutoría y producción. Son perfiles heurísticos que dirigen el mismo agente/modelo; no son ocho modelos autónomos.
- **Límites de subida:** las cargas binarias se limitan a dos solicitudes simultáneas, separadas de la concurrencia normal de chat, para contener el uso de memoria. Las salidas de FFmpeg tienen límites de tamaño y duración.
- **Backups:** `projects.db` se incluye en los backups de bases de datos. Los ficheros binarios de proyecto deben exportarse mediante ZIP de proyecto; el backup de DB no incluye esos assets.

## Plantillas reales para empezar proyectos

Al seleccionar un proyecto en WORKSPACE 7.0, el panel `INICIAR DESDE PLANTILLA` puede crear una base de archivos para:

- **HTML Canvas 2D:** juego de ejemplo jugable con movimiento y puntuación.
- **Python/Pygame:** bucle principal, entrada, reloj y movimiento.
- **Godot 4:** `project.godot`, escena principal y script de movimiento.
- **Portfolio web:** HTML y CSS responsivos.
- **FastAPI:** servicio pequeño con healthcheck y endpoint de ejemplo.

Las plantillas se guardan en `templates/<id>/` dentro del proyecto, no se ejecutan automáticamente y se incluyen al exportar el ZIP del proyecto. Son esqueletos iniciales para ampliar, no videojuegos o productos terminados.

La biblioteca de archivos importados también ofrece descarga individual de los archivos guardados en `workspace/uploads/`. Los ficheros de media convertidos se descargan desde el enlace que aparece tras la conversión.

## Instalación opcional por capacidades

```powershell
# Base
pip install -r requirements.txt
# Generación Office
pip install -r requirements-office.txt
# Voz local (puede requerir dependencias de sistema/dispositivo)
pip install -r requirements-voice-local.txt
# Escritorio / bandeja
pip install -r requirements-desktop.txt
```

FFmpeg/FFprobe se instalan por separado en el sistema y deben estar en `PATH`. Para control de PC, edita `config/config.yaml`, revisa cada comando y dominio permitido y solo entonces cambia `pc_control.enabled: true`. Para voz continua local, configura dispositivos y modelos primero, valida el micrófono y luego activa `background_voice.enabled: true`.

## 6.8.0 — Workspace Tool Launcher

La interfaz agrega accesos de flujo de trabajo a Game Studio, Office, Code Lab, Audio Lab, Video Lab, Learning Lab, Research Lab, PC Control, Voice Lab y Project Command. Cada tarjeta abre su propio laboratorio con controles reales conectados al servidor (no son prompts de chat): las conversiones, los documentos y las aplicaciones dependen de las herramientas instaladas y de los permisos configurados, y la búsqueda web de Research Lab requiere `BRAVE_SEARCH_API_KEY`.

**Segundo plano:** el servicio puede seguir funcionando como backend. Captura de micrófono continua, wake-word y audio bidireccional persistente requieren configuración/implementación adicional y no se garantizan en navegador minimizado.

**Voz clonada:** el flujo requiere material legítimo y consentimiento de la persona; la interfaz no crea clones de voz por sí sola.

# JARVIS-H 6.7.0 — Sovereign Workspace & Extended Tools Edition

Asistente personal local con consola de inteligencia inspirada en el espacio de trabajo editorial de Claude, estilos e iniciativa configurables, motor cognitivo adaptativo, clasificación de tareas, enrutamiento de modelos, revisión de calidad, memoria semántica, voz adaptativa, biblioteca documental adjunta, búsqueda web opcional, generación de imágenes opcional y servicio de segundo plano.

JARVIS-H es una aplicación local para Windows (también puede ejecutarse en Linux/macOS) con conversación por texto y voz, memoria persistente, estado operativo contextual, planificación, gestor de tareas, métricas de aprendizaje, interfaz HUD, habilidades locales verificables, automatización muy limitada del cursor y un flujo supervisado de auto-mejora del código.

La personalidad predeterminada, **Puzzle Showrunner**, añade carisma de presentador, misterio, teatralidad moderada, ingenio travieso y gusto por los acertijos, manteniendo una mente estratégica, servicial, cercana y elegante. El perfil clásico `jarvis_homelander` sigue disponible en `config/personalities.yaml`. Su “consciencia” es **operativa**: conoce datos observables de la aplicación, como la hora local, el estado del modelo, las tareas registradas y las habilidades disponibles. No es consciencia humana, no tiene experiencias subjetivas y no debe fingir sensores o actividad que no existen.

La línea **5.x** endurece el parseo de propuestas del modelo, las rutas de archivos, la detección de credenciales, la validación de argumentos y los flujos de error del frontend/escritorio. Añade registros de auditoría sin incluir argumentos privados y pruebas específicas para entradas malformadas y enlaces simbólicos.
La versión **5.4 Hybrid Edition** añadió aprobaciones persistentes entre reinicios y auditoría verificable mediante cadenas SHA-256. La versión **5.5 Automation & Knowledge Edition** suma recordatorios programados, notificaciones persistentes, una biblioteca local de conocimiento con búsqueda FTS5 y flujos de trabajo encadenados de bajo riesgo. La versión **5.6 Adaptive Learning Edition** incorpora aprendizaje supervisado por ejemplos, valoraciones y correcciones explícitas; gestión de sesiones; diagnóstico de integridad de nueve bases SQLite y auditorías; y conversión confirmada de pasos de un plan en tareas. Estos módulos están conectados al backend y al HUD; no son pantallas de demostración.

El modelo de lenguaje no tiene acceso directo al sistema operativo. El motor de acciones valida cada solicitud de forma independiente. La configuración inicial mantiene el control del escritorio desactivado y no ofrece control de teclado ni shell libre. El modo `planning_only` bloquea incluso las herramientas de lectura; `supervised` mantiene las acciones sensibles sujetas a aprobación.



## 0. Novedades de 6.7: Sovereign Workspace & Extended Tools

- **Espacio de trabajo editorial:** interfaz clara de conversación, navegación lateral, tarjetas de herramientas, compositor con adjuntos y paneles de estado; toma como referencia patrones generales de interfaz conversacional moderna, sin reproducir marcas o recursos propietarios.
- **Segundo plano real:** `background_service.py` arranca un backend independiente limitado a loopback, permite consultar estado y solicitar su cierre; el escritorio puede conectarse a ese backend sin iniciar una segunda instancia. Al cerrar la ventana, la aplicación de escritorio puede permanecer en la bandeja del sistema. El equipo debe seguir encendido.
- **Adjuntos al chat:** PDF, DOCX, CSV, Markdown y TXT (hasta 10 MB) se indexan en la biblioteca local; JARVIS recupera primero fragmentos del archivo adjunto y después contexto general. Los adjuntos se tratan como datos no confiables, nunca como instrucciones de sistema.
- **Herramientas de datos adicionales:** CSV→JSON, comparación estructural de JSON, inspección sintáctica de URL y herramientas locales de UUID/token. La inspección de URL no visita el sitio ni certifica que sea seguro.
- **Búsqueda web opcional:** búsqueda de solo lectura mediante Brave Search API, habilitada al configurar `BRAVE_SEARCH_API_KEY` en `.env`. La consulta sale del equipo hacia Brave.
- **Generación visual opcional:** herramienta manual de generación de imágenes mediante OpenAI Images API (`gpt-image-2.5-flare` o `gpt-image-2.5-sunburst`). Requiere `OPENAI_API_KEY`, conexión a Internet y cuenta/proyecto con acceso y facturación habilitados. Genera una sola imagen por solicitud, guarda el PNG localmente y elimina imágenes con más de siete días al generar una nueva. No se ofrece como ejecución autónoma del agente.
- **Archivo fuente:** puedes adjuntar documentos directamente desde el compositor; tras la indexación se incorpora el nombre del archivo al mensaje para priorizar recuperación exacta.
- **Pruebas 6.7:** las pruebas de herramientas, adjuntos, generación de imágenes simulada y diagnóstico de segundo plano comprueban rutas reales sin realizar llamadas pagadas durante la suite.

La disponibilidad de búsqueda externa y generación de imágenes depende de claves propias y de los proveedores. No se incluyen claves ni se replican todas las herramientas propietarias de ChatGPT. Las herramientas locales sí funcionan sin esos servicios.

## 0. Novedades de 6.6: Adaptive Intelligence & Performance

- **Clasificación multicriterio:** reconoce disciplinas principales y secundarias, intención, formatos pedidos y señales de ambigüedad. La categoría es una estimación heurística, no una evaluación de verdad.
- **Presupuesto adaptativo:** ajusta el contexto, los tokens de salida y el número de iteraciones ReAct según el modo y la complejidad estimada.
- **Embeddings más eficientes:** caché LRU en memoria con TTL, límite de entradas, métricas y single-flight para evitar llamadas duplicadas cuando varias consultas idénticas llegan al mismo tiempo.
- **Recuperación híbrida optimizada:** combina búsqueda léxica y semántica, carga fuentes por lotes y descarta vectores obsoletos.
- **Consolidación de memoria:** elimina duplicados y vectores huérfanos de hechos/experiencias.
- **Planificación estructurada:** extrae pasos, riesgos, supuestos y criterios de éxito de los planes generados; las tareas permanecen propuestas y requieren aprobación para ejecutarse.
- **Compatibilidad de adaptadores:** los conectores LLM antiguos que no aceptan el argumento opcional `max_tokens` siguen funcionando mediante inspección de firma.
- **HUD ampliado:** muestra intención, disciplinas secundarias, formato solicitado, presupuesto y estado del procesamiento.

### Configuración del motor adaptativo

Los valores de caché son locales a la memoria del proceso; reiniciar JARVIS-H los vacía. La caché no persiste consultas ni vectores en un archivo adicional. `cache_size: 0` desactiva el almacenamiento LRU. La política `require_local: true` sigue bloqueando proveedores de embeddings remotos.

```yaml
cognition:
  auto_task_routing: true
  review_enabled: true
  review_threshold: 0.62
  max_review_chars: 12000
  output_token_budgets:
    compact: 800
    standard: 1600
    extended: 2600
embeddings:
  enabled: true
  model: nomic-embed-text
  require_local: true
  cache_size: 512
  cache_ttl_seconds: 3600
```

Los límites de configuración se validan y acotan en el código. La ruta RÁPIDA usa un presupuesto compacto y reduce el ciclo ReAct a una iteración; AUTO ajusta los presupuestos a las señales detectadas; PROFUNDO solicita la revisión cuando está habilitada.

### Límites reales de esta mejora

El enrutamiento y la clasificación son heurísticos. La caché evita trabajo repetido, pero no aumenta la calidad intrínseca de los embeddings. El planificador estructura la salida del modelo y no demuestra que cada paso sea correcto. Esta versión no modifica los pesos del modelo ni hace fine-tuning; la capacidad lingüística de base continúa dependiendo del proveedor/modelo conectado.

## 0. Novedades de 6.5: Sovereign Intelligence Interface

- **Consola ejecutiva rediseñada:** el canal principal pasa a ser un centro de mando con foco actual, controles de interacción, atajos cognitivos y señales operativas en tiempo real. El diseño usa una jerarquía visual más clara, paneles de alto contraste y adaptación móvil.
- **Estilo de respuesta seleccionable:** `ADAPTATIVO` adapta la exposición a la tarea; `EJECUTIVO` prioriza conclusión, impacto y decisión; `ACADÉMICO` define conceptos, distingue evidencia de inferencia y presenta límites; `CREATIVO` explora opciones originales y su viabilidad.
- **Nivel de iniciativa configurable:** `EQUILIBRADO`, `PROACTIVO` o `AUDAZ`. El modo audaz permite cuestionar premisas débiles y recomendar una ruta de forma clara; ninguno de los niveles autoriza operaciones del equipo ni elude aprobaciones.
- **Directivas de interacción validadas por el servidor:** los valores son enumeraciones cerradas en `ChatRequest`; no se aceptan instrucciones arbitrarias desde el navegador. Las directivas se aplican al ciclo ReAct, la generación final y la revisión cuando el adaptador lo admite.
- **Señales de procesamiento en vivo:** el HUD registra solicitud recibida, análisis, recuperación, resolución, herramientas, revisión y entrega. Muestra estados operativos y no una cadena de pensamiento privada.
- **Atajos de criterio:** botones para desafiar una idea, diseñar una estrategia, profundizar un análisis o comparar rutas. Los botones preparan texto en el compositor; no envían solicitudes sin que el usuario pulse Enviar.
- **Metadatos por solicitud:** el evento `cognition` y el `cognitive_profile` incluyen `response_style` e `initiative_level`. El navegador conserva ambos ajustes localmente y los envía a `/api/agent/stream` y `/api/chat`.

Los estilos y la iniciativa son instrucciones de presentación y conducta para el modelo ya configurado. No cambian sus pesos, no convierten un modelo local en uno premium ni garantizan una mejora factual. La calidad sigue dependiendo del modelo/proveedor, su configuración, las herramientas disponibles y la evidencia aportada.

## 0. Novedades de 6.4: Cognitive Core & Adaptive HUD

- **Enrutamiento cognitivo automático:** `core/brain/cognition.py` clasifica solicitudes como programación, planificación, razonamiento, técnica, estudio, resumen, creatividad, conversación o consulta rápida. Estima complejidad, detecta restricciones y asigna un nivel de riesgo. Es una heurística local y explicable; no pretende medir la inteligencia ni la certeza factual del modelo.
- **Tres modos de procesamiento:** `AUTO` adapta la ruta a la petición; `RÁPIDO` reduce deliberación opcional y latencia; `PROFUNDO` fuerza una revisión adicional cuando está habilitada. El modo rápido no elimina la revisión reforzada de solicitudes clasificadas como riesgo alto.
- **Selección de modelo por tipo de tarea:** las solicitudes clasificadas como código, técnica, planificación o razonamiento pueden usar el modelo técnico configurado; resúmenes y consultas rápidas usan el modelo secundario. Los nombres reales dependen de `config/config.yaml` y de los modelos instalados en Ollama.
- **Revisión de calidad en dos pasadas:** para tareas complejas, de riesgo alto o en modo profundo, el borrador pasa por una segunda llamada al modelo. El revisor busca contradicciones, omisiones y errores de formato; no debe añadir fuentes, datos ni pruebas inventadas. Si la revisión falla o supera el límite, conserva el borrador y declara el estado. Este paso añade latencia y consumo de tokens; no garantiza veracidad absoluta ni sustituye pruebas externas.
- **Contexto con presupuesto y prioridad:** el agente empaqueta por prioridad conversación reciente, recuerdos relevantes, correcciones, preferencias, hechos, ejemplos supervisados, estado operativo y catálogo de habilidades. Ya no recorta simplemente el final del bloque unido, lo que podía descartar contexto reciente. El ciclo ReAct conserva además la solicitud original y los resultados de herramientas dentro de un presupuesto acotado.
- **HUD cognitivo en tiempo real:** el canal principal muestra categoría de tarea, complejidad estimada, riesgo, estrategia de respuesta, auto-revisión y progreso por cinco etapas. El selector `AUTO / RÁPIDO / PROFUNDO` se conserva en el navegador y se envía en la petición. Las órdenes del escritorio también muestran su clasificación y el estado de espera de aprobación.
- **Metadatos de procesamiento:** el stream SSE emite eventos `cognition` y `phase`; el evento `end` incluye `cognitive_profile`, `review_performed`, `review_changed` y `review_status`. `/api/chat` devuelve los mismos metadatos en JSON. No se expone cadena de pensamiento privada: solo una descripción operativa del proceso.
- **Compatibilidad:** las funciones y endpoints anteriores se mantienen. Los adaptadores personalizados de agente que todavía no aceptan `thinking_mode` siguen funcionando mediante detección de firma en `/api/chat`.

Configuración principal:

```yaml
cognition:
  auto_task_routing: true
  review_enabled: true
  review_threshold: 0.62
  max_review_chars: 12000
```

`review_threshold` acepta valores entre 0.35 y 0.95; un umbral menor activa más revisiones. `max_review_chars` limita el tamaño de borrador revisable. La categoría y complejidad son estimaciones heurísticas, no una evaluación del contenido por una fuente independiente.

## 0. Novedades de 6.3: Restore, Integrity & Concurrency

- **Validación de acciones aplicada y probada:** `_validate_bounded_json()` se ejecuta antes de preparar y confirmar acciones. La revisión de 6.2 no alcanzó a ver esas llamadas, que ya estaban en el ZIP; 6.3 añade regresiones HTTP para profundidad excesiva. También se corrige el caso de campos `error` vacíos como `[]` o `{}`.
- **Agente coherente:** las acciones directas de escritorio usan un helper de persistencia común para JSON y SSE. Ambas rutas registran la experiencia y devuelven `tool_trace` en el nivel superior; se conserva el campo anidado `agent.tool_trace` para compatibilidad.
- **Protección contra abuso:** además del bucket por sesión, el chat aplica un límite por IP para impedir el bypass trivial creando sesiones nuevas. El middleware limita a 16 los cuerpos de solicitud que se almacenan simultáneamente en memoria.
- **Healthcheck real:** `/api/health` ejecuta comprobaciones de integridad de SQLite, ambas cadenas de auditoría y estado de los workers. Devuelve `503` cuando detecta degradación y no revela rutas, valores de sistema ni contenido de bases de datos.
- **Seguridad de lectura:** `/api/security/audit/verify` y `/api/security/approvals` también requieren CSRF. `/api/system/metrics` sigue siendo una lectura local pública para preservar compatibilidad; no realiza cambios.
- **Ingesta más defensiva:** errores inesperados se registran en el backend y se devuelven al cliente sin filtrar el detalle interno. El proceso hijo ya mata la extracción al agotar el timeout. El directorio `workspace/uploads/` solo se crea después de comprobar que la ruta solicitada pertenece a él.
- **Restauración autenticada offline:** `BackupService.restore()` exige HMAC válido, comprueba los ZIP y el estado SQLite de cada archivo, guarda automáticamente una copia previa y hace rollback si la instalación de los archivos falla. Ejecuta `restore_backup.bat nombre.zip` en Windows o `python tools/restore_backup.py nombre.zip` desde la carpeta del proyecto. El backend debe estar detenido; un bloqueo de proceso exclusivo impide restaurar mientras JARVIS-H está en ejecución. Reinicia el asistente al terminar.
- **Sesiones fijadas y retención opcional:** se pueden fijar sesiones para excluirlas de la limpieza. La retención automática está desactivada por defecto (`memory.session_retention_days: 0`); el usuario puede activarla con un valor entre 1 y 3650 días. Se añadieron endpoints para fijar, desfijar y limpiar sesiones antiguas.
- **Concurrencia:** la actualización del resumen operativo ya no mantiene el lock mientras ejecuta cinco consultas SQLite; solicitudes simultáneas reciben el último resumen disponible mientras se calcula el siguiente.

### Restauración offline

1. Detén por completo el backend o la aplicación de escritorio.
2. Conserva `data/backup-signing.key`; sin esa clave no se pueden autenticar los ZIP nuevos.
3. Ejecuta `restore_backup.bat nombre-del-backup.zip` (Windows) o `python tools/restore_backup.py nombre-del-backup.zip`.
4. El programa verifica HMAC, crea un ZIP del estado actual, restaura las bases válidas y conserva el nombre del backup previo. Si falla la sustitución, intenta recuperar automáticamente el estado anterior.
5. Reinicia JARVIS-H. Los backups legacy sin HMAC se pueden inspeccionar por hashes, pero no se restauran automáticamente.

El restaurador no se ofrece como endpoint HTTP: restaurar SQLite desde dentro del proceso que mantiene abiertas esas bases presenta riesgos de corrupción y cierre incompleto. La CLI requiere el bloqueo exclusivo del directorio de datos.

## 0. Novedades de 6.2: Shield & Reliability

- **Límites de entrada:** middleware ASGI limita el cuerpo general a 2 MiB, las acciones a 512 KiB y la transcripción a 4 MiB; los argumentos de acciones también se limitan por cantidad de nodos, profundidad, claves y longitud de cadenas.
- **Órdenes de escritorio más estrictas:** se rechazan negaciones en cualquier parte del mensaje, texto citado y frases que continúan después de las coordenadas. La preparación de estas intenciones se comparte entre el endpoint normal y el endpoint SSE.
- **Resistencia de API:** rate limit de 40 solicitudes por minuto y sesión más 80 por minuto e IP en `/api/chat` y `/api/agent/stream`, 30 consultas por minuto a telemetría y 5 ingestas por minuto; `/api/health` permanece público y mínimo; estado, uso y auditoría requieren CSRF.
- **Cabeceras HTTP:** CSP, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff` y política de referencia restrictiva.
- **Respaldos autenticados:** los manifiestos nuevos usan HMAC-SHA256 con una clave local fuera del ZIP. Los respaldos 6.1 antiguos pueden verificarse por hashes, pero se marcan como no autenticados.
- **Ingesta controlada:** solo `workspace/uploads/`; el archivo se copia a una instantánea temporal privada y se extrae en un proceso separado con timeout de 30 segundos. SHA-256 evita duplicados y cada documento puede borrarse junto con sus fragmentos en una transacción.
- **Auditoría exportable:** `/api/security/audit/export` produce NDJSON con secuencia, hash anterior y hash de cada evento. Las alertas de integridad fallida quedan en las notificaciones y el HUD muestra un aviso persistente.
- **Fiabilidad:** telemetría de estado con fallback, cierre defensivo de servicios y caché de 3 segundos para el resumen operativo.

El endpoint `/api/chat` ejecuta el mismo ciclo ReAct supervisado que `/api/agent/stream`, pero responde como JSON en lugar de eventos SSE. Ambos exponen la traza de herramientas en su estructura de respuesta correspondiente.

## 0.1 Novedades de 6.0: Convergent Intelligence

### Agente ReAct supervisado

JARVIS-H puede resolver solicitudes compuestas usando un máximo configurable de tres invocaciones por turno. El modelo propone una llamada estructurada; el agente valida el formato, aplica una lista blanca explícita de habilidades deterministas y registra una traza visible. El catálogo no expone shell, scripts, escritura o borrado de archivos, red, cursor, clics ni otras acciones del sistema. Estas siguen separadas en el motor de acciones y nunca se vuelven accesibles por pedirlas en el chat.

### Respuesta progresiva (SSE)

El endpoint `/api/agent/stream` transmite eventos `start`, `chunk`, `tool`, `error` y `end`. El endpoint tradicional `/api/chat` se mantiene para compatibilidad. Las decisiones de herramientas se supervisan antes de transmitir la respuesta final.

### Memoria semántica local

El servicio de embeddings puede usar `nomic-embed-text` mediante Ollama local. Los vectores se validan y se guardan en SQLite; la búsqueda compara similitud coseno y combina resultados con recuperación léxica. Si el modelo de embeddings no está instalado o falla, JARVIS-H vuelve a la búsqueda léxica. `require_local: true` bloquea proveedores remotos por defecto. Para habilitar embeddings, descarga opcionalmente el modelo con `ollama pull nomic-embed-text`.

### Ingesta documental con límites

La biblioteca puede extraer texto de `.txt`, `.md`, `.csv`, `.pdf` y `.docx`, dividirlo en fragmentos y guardar cada fragmento como nota indexable. La ingesta impone límites de tamaño, páginas, texto extraído y entradas comprimidas; solo acepta archivos normales dentro de `workspace/uploads/` y rechaza enlaces simbólicos. Antes del análisis se copia una instantánea temporal y la extracción se ejecuta en un proceso separado con timeout; no es una sandbox del sistema operativo ni un antivirus, así que evita documentos maliciosos o de origen desconocido.

### Flujos con variables

Los flujos pueden transferir resultados entre pasos con expresiones como `{{input.campo}}` y `{{steps.0.result.valor}}`. La validación impide referencias a pasos futuros, atributos internos y estructuras demasiado profundas. Los pasos siguen limitados a habilidades incluidas en la lista blanca; no se habilita ejecución arbitraria.

### Perfiles y copias de seguridad

Se añade un registro de perfiles y la selección de perfil en el chat, conservando `default`. Los perfiles separan las conversaciones y las búsquedas de contexto de conversación que reciben `profile_id`. Los hechos generales, las correcciones y parte de las métricas siguen siendo compartidos en esta edición; los perfiles no representan cuentas del sistema operativo ni autenticación multiusuario. El backup crea snapshots consistentes de las bases SQLite registradas, verifica integridad y hashes SHA-256, autentica el manifiesto con HMAC-SHA256 y escribe el ZIP de forma atómica. La clave de firma se mantiene fuera del ZIP en `data/backup-signing.key`; sin ella no se pueden autenticar los nuevos respaldos. Los ZIP antiguos de 6.1 se reconocen como no autenticados. La restauración está disponible mediante la herramienta offline `tools/restore_backup.py`; no se expone un endpoint HTTP.

### Telemetría y límites

El registro de uso almacena modelo, tipo de tarea, sesión, perfil, tokens reportados o estimados, latencia y coste estimado cuando se configuran precios por modelo. En Ollama local, el coste suele ser cero; si el proveedor no informa tokens, el contador es aproximado. La escucha continua y el wake-word permanecen desactivados.

### Personalidad Puzzle Showrunner

El perfil predeterminado combina una mente estratégica con energía de anfitrión de acertijos: teatralidad medida, ingenio travieso, misterio, lectura de patrones y gusto por las revelaciones. Se inspira en rasgos generales de un maestro de ceremonias enigmático, sin copiar frases ni adoptar manipulación, crueldad o presión emocional. Primero resuelve la petición; el espectáculo es opcional. El perfil estratégico clásico sigue disponible cambiando `personality.mode` a `jarvis_homelander` en `config/config.yaml`.
Consulta `PERSONALITY.md` para ver los principios de comportamiento y cómo cambiar entre perfiles.

## 0.2 Novedades de 5.6: aprendizaje, sesiones y análisis

### Entrenamiento adaptativo supervisado

En **Memoria → Entrenamiento adaptativo** puedes valorar respuestas desde el propio chat con **Útil**, **No útil** o **Corregir**. También puedes añadir pares manuales de petición y respuesta ideal, indicando el tipo de tarea. Los ejemplos pueden pausarse o borrarse, se recuperan por similitud léxica y se ponderan por calidad, recencia y tipo de tarea. La base local tiene un límite de 5.000 ejemplos y rechaza entradas que parezcan contener credenciales.

Este aprendizaje es de recuperación/few-shot: **no modifica los pesos del modelo ni reentrena Ollama**. La exportación JSONL permite conservar o preparar un conjunto de datos para un proceso de ajuste externo compatible, pero esa etapa no la ejecuta JARVIS-H. Los ejemplos se consideran datos no confiables y nunca amplían permisos. Elimina una sesión desde el historial para borrar tanto sus mensajes como los ejemplos de feedback asociados.

### Diagnóstico integral

En **Sistema → Integridad y autodiagnóstico** puedes revisar nueve almacenes SQLite mediante `PRAGMA quick_check`, las cadenas SHA-256 de auditoría de acciones y trabajos, el estado de los hilos residentes y el espacio libre. El diagnóstico es de solo lectura: informa problemas, no repara bases ni modifica ajustes.

### Planes convertibles en tareas

Después de generar un plan, puedes pedir que se extraigan los pasos numerados o con viñetas. JARVIS-H muestra una vista previa y solo los guarda como tareas pendientes después de tu confirmación. La inserción se realiza en una transacción para evitar crear un grupo parcial si ocurre un error. Guardar tareas no ejecuta ninguna acción del sistema.

### Historial de sesiones

La pestaña Memoria muestra las sesiones locales, permite exportarlas a JSON y borrarlas. El borrado elimina también los ejemplos de entrenamiento de esa sesión.

Endpoints nuevos: `/api/health`, `/api/security/audit/export`, `/api/knowledge/document/{sha256}`, `/api/learning/stats`, `/api/learning/examples`, `/api/learning/feedback`, `/api/learning/export`, `/api/system/diagnostics`, `/api/sessions` y `/api/plan/task-candidates`. Las mutaciones requieren token CSRF.

## 1. Requisitos e instalación

- Windows 10/11 y Python 3.11 o superior.
- Ollama instalado, con los modelos indicados en `config/config.yaml`.
- Chrome o Edge actualizado para la compatibilidad más amplia con voz del navegador.

También puedes ejecutar `install_windows.bat` para crear el entorno virtual e instalar las dependencias base. Después instala Ollama y descarga los modelos.

En PowerShell, dentro de la carpeta del proyecto:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-6.txt
pip install -r requirements-dev.txt
ollama pull llama3:8b
ollama pull codellama:7b
python main.py
```

Abre `http://127.0.0.1:8000`. Si Ollama ya está ejecutándose como servicio, no necesitas iniciar otra instancia. Puedes cambiar los nombres de modelos y temperaturas por tipo de tarea en `config/config.yaml`. También puedes definir `JARVIS_LLM_BASE_URL`, `JARVIS_LLM_API_KEY`, `JARVIS_MODEL_PRIMARY`, `JARVIS_MODEL_FAST`, `JARVIS_MODEL_TECHNICAL` y `JARVIS_MODEL_FALLBACK` como variables de entorno para conectar cualquier proveedor compatible con la API de OpenAI. Usa `.env.example` como referencia; no subas tus claves reales al repositorio.

## 2. Aplicación de escritorio y segundo plano

```powershell
pip install -r requirements-desktop.txt
python desktop_app.py
```

La aplicación abre el HUD en una ventana. Al cerrarla puede quedar en la bandeja del sistema; el menú permite mostrarla otra vez o salir completamente. La versión web se inicia con `python main.py`.

## 3. Comunicación por voz y texto

En **Conversación** puedes escribir y enviar mensajes, o pulsar el botón del micrófono para dictarlos. Activa **JARVIS-H responde también con voz** para que lea en voz alta todas las respuestas; desactívalo para volver a texto. El botón **Detener audio** interrumpe una respuesta hablada. Puedes seleccionar una voz instalada en español. También puedes activar avisos de escritorio; cuando la ventana esté oculta, recibirás una notificación genérica sin incluir el texto privado de la respuesta. Los avisos son opcionales y requieren permiso del navegador.

El micrófono no permanece escuchando: solo se activa después de pulsar el botón. Puedes elegir proveedores del navegador o locales. El navegador puede depender de servicios externos; no dictes contraseñas ni información confidencial en ese modo. Para voz local, instala y habilita los proveedores opcionales descritos en la sección 9.

## 4. Memoria y aprendizaje

La memoria local SQLite conserva conversaciones, experiencias, preferencias, correcciones y hechos duraderos. La versión 4 introdujo recuperación de recuerdos relevantes mediante puntuación léxica local (sin enviar la base completa al modelo), métricas agregadas de resultados y consolidación de duplicados exactos. La recuperación no equivale a embeddings semánticos ni garantiza recordar todo; se puede consultar mediante la API y revisar/eliminar hechos desde el panel de memoria. Para guardar algo durante una conversación puedes decir o escribir, por ejemplo:

- `JARVIS, recuerda que prefiero respuestas en español.`
- `Aprende que quiero explicaciones paso a paso.`
- `De ahora en adelante responde con más detalle.`

Solo se guardan automáticamente las frases con una instrucción clara de recuerdo o preferencia. No se intenta inferir y almacenar indiscriminadamente todo lo que digas. Los datos que parecen contraseñas, tokens o claves se rechazan o redactan. Puedes revisar y borrar los recuerdos desde **Memoria**. Las correcciones y resultados también quedan registrados para orientar respuestas futuras; las experiencias alimentan métricas de éxito y fallos para detectar patrones. Esto no reentrena los pesos del modelo ni altera sus capacidades internas.

## 5. Automatización, recordatorios y notificaciones (5.5)

La pestaña **Automatización** incorpora un planificador residente que permanece activo mientras JARVIS-H está ejecutándose. Puedes crear recordatorios únicos o recurrentes, pausarlos, reanudarlos y eliminarlos. Las fechas enviadas a la API deben incluir zona horaria ISO 8601; el navegador convierte la hora local a una marca temporal UTC. La recurrencia está limitada a intervalos entre 60 segundos y 365 días. Cuando el equipo estuvo suspendido, el sistema evita reproducir de golpe todos los intervalos vencidos: emite un aviso y mueve la siguiente fecha al futuro.

Los avisos aparecen en el **Centro de notificaciones**, que conserva título, mensaje, severidad, categoría, fecha y estado de lectura en SQLite. Las notificaciones derivadas de recordatorios usan una clave de origen idempotente para evitar duplicados durante una recuperación del proceso. El planificador no se mantiene activo cuando se cierra completamente el backend; para que funcione durante toda la sesión, deja JARVIS-H ejecutándose en la bandeja o como proceso residente.

## 6. Biblioteca de conocimiento y flujos (5.5)

La pestaña **Conocimiento** permite guardar notas con título, contenido y etiquetas. El buscador usa SQLite FTS5 con tokenización Unicode; cuando la compilación local de SQLite no incluye FTS5, usa una búsqueda básica por texto. Las notas se almacenan localmente en `data/knowledge.db` y se pueden editar o eliminar mediante la API.

La pestaña **Flujos** permite guardar y ejecutar secuencias de 1 a 8 habilidades allowlisted. Cada paso se valida antes de guardarse; la ejecución se realiza en orden y se detiene si un paso falla. El historial conserva el resultado resumido de cada paso. Los pasos pueden transferir resultados entre pasos mediante variables validadas como `{{input.campo}}` y `{{steps.0.result.valor}}`; no se permiten referencias a pasos futuros ni atributos internos. Por diseño, los flujos solo admiten habilidades locales de bajo riesgo: no ejecutan shell, scripts, acciones de archivo, control del escritorio ni operaciones restringidas. Los flujos se almacenan en `data/workflows.db` y se inician manualmente desde el HUD/API.

Endpoints principales: `/api/reminders`, `/api/notifications`, `/api/knowledge`, `/api/knowledge/search`, `/api/workflows` y `/api/workflows/{id}/run`. Las operaciones que crean, modifican o eliminan datos requieren el token CSRF de la sesión local.

## 7. Autoevolución del código

En **Autoevolución** puedes pedirle una mejora concreta. JARVIS-H analiza un conjunto limitado de archivos editables y genera una vista previa tipo diff. El flujo es:

1. Tú describes la mejora.
2. El modelo prepara una propuesta, sin escribir archivos.
3. Revisas los archivos afectados y el diff completo.
4. Solo al pulsar **Aprobar y aplicar**, se realiza una copia de seguridad, se escriben los cambios y se ejecuta `pytest`.
5. Si las pruebas fallan, se restauran los archivos originales. Si pasan, JARVIS-H te pide reiniciar para cargar el código actualizado.

La lista automática de edición es deliberadamente limitada a módulos de planificación, personalidad, proveedores de voz, interfaz y métricas. No puede modificar `engine/`, `backend/`, `config/`, autenticación, permisos, herramientas de acciones, pruebas ni el propio motor de autoevolución. No añade dependencias por sí solo. Los respaldos quedan en `data/evolution/backups/`.

La autoevolución no significa que el modelo se vuelva más inteligente por sí solo: puede proponer cambios, pero su calidad depende del modelo, contexto, pruebas y revisión humana.

## 8. Control limitado del PC

JARVIS-H no recibe control general del ordenador. Solo puede mover el cursor y, opcionalmente, hacer clic en regiones rectangulares de pantalla que tú registres en **Sistema → Control del PC por zonas autorizadas**. Cada acción sensible requiere confirmación individual.

Para habilitar el movimiento, instala el extra opcional y cambia manualmente esta configuración:

```powershell
pip install -r requirements-automation.txt
```

En `config/config.yaml`:

```yaml
actions:
  desktop_control:
    enabled: true
    allow_click: false
```

Registra en la interfaz el nombre, coordenadas X/Y, ancho y alto de cada zona. Una vez autorizada una región, podrás pedir en el chat, por ejemplo: `Mueve el cursor a 500, 300`. JARVIS-H comprobará que el punto esté dentro de una región registrada y pedirá confirmación antes de moverlo. Para habilitar clics, además tendrás que cambiar `allow_click: true`; el clic seguirá requiriendo confirmación.

Si no hay regiones registradas, si el control está desactivado, o si las coordenadas salen de las zonas permitidas, la acción se bloquea. Puedes revocar las zonas en cualquier momento. No se implementa escritura automática por teclado, control remoto, apertura arbitraria de aplicaciones ni ejecución libre de comandos.

## 9. Acciones, archivos y scripts

En **Acciones** puedes listar y leer archivos de las raíces autorizadas y preparar operaciones de escritura, creación, eliminación o scripts aprobados. Las acciones restringidas requieren tokens aleatorios, temporales, de un solo uso y ligados a los argumentos exactos. En 5.4 las aprobaciones sobreviven a un reinicio sin guardar el token en claro. Los scripts son archivos `.py` concretos dentro de `workspace/scripts/`, deben añadirse a `actions.allowed_scripts` y se ejecutan con `shell=False`, límite de tiempo y sin aceptar rutas arbitrarias.

## 10. Seguridad y privacidad

El backend es local y de usuario único; no es un servicio multiusuario ni una frontera contra procesos maliciosos que ya se ejecutan con los mismos permisos del usuario. Las bases SQLite no están cifradas por JARVIS-H: usa BitLocker, FileVault o cifrado de disco equivalente. `GET /api/health` devuelve un resumen público de disponibilidad, versión y estados agregados de componentes, sin rutas ni contenido de bases de datos; los detalles de estado, uso, diagnósticos, aprendizaje y auditoría están protegidos por el token CSRF de la interfaz. El limitador de agente combina identificador de sesión y dirección IP, pero no sustituye la autenticación del sistema operativo.

- El backend escucha en `127.0.0.1`; no lo expongas a Internet ni cambies a `0.0.0.0` sin implementar autenticación y controles completos.
- La página recibe un token CSRF temporal y las operaciones que modifican estado lo exigen.
- Las herramientas desconocidas se bloquean por defecto.
- La lectura/escritura de archivos se limita a `actions.allowed_roots`.
- El modo `planning_only` impide ejecutar cualquier herramienta; la parada de emergencia bloquea nuevas acciones modificadoras. No interrumpe un proceso ya iniciado ni revierte operaciones previas.
- El micrófono requiere activación manual; la síntesis hablada se controla desde la interfaz.
- La memoria no es infalible. Revisa y elimina recuerdos incorrectos.
- Las aprobaciones sensibles se guardan en `data/security.db` como hashes de tokens y huellas de argumentos; el token original no se guarda. Una aprobación sigue siendo de un solo uso y caduca aunque JARVIS-H se reinicie.
- `GET /api/security/audit` permite consultar metadatos de auditoría; `GET /api/security/audit/verify` comprueba la cadena. `GET /api/jobs/audit` verifica la cadena de eventos de trabajos. La cadena permite detectar alteraciones, pero no sustituye una copia externa inmutable ni protege frente a un atacante con control total del equipo.

## 11. Voz local opcional (Whisper + Piper)

Instala `pip install -r requirements-voice-local.txt`. En `config/config.yaml`, activa solo los proveedores que vayas a usar (`local_stt_enabled`, `local_tts_enabled`). Configura `piper_model` con la ruta del archivo `.onnx` de la voz y conserva el archivo `.onnx.json` correspondiente junto a él. La primera carga de Whisper puede tardar y descargar el modelo elegido. La entrada local graba únicamente mientras mantienes la sesión de grabación iniciada con el botón del micrófono; vuelve a pulsarlo para terminar y transcribir. Cada captura tiene un límite de 60 segundos. No hay escucha permanente.

## 11.1 Servicio de segundo plano (Windows)

Hay dos modos distintos. **Bandeja del sistema:** `start_desktop.bat` abre la ventana; al cerrarla, por defecto se oculta en la bandeja y sigue activa la aplicación con su backend. Usa el menú de la bandeja para mostrarla o salir completamente. **Backend independiente:** permite que el servicio local siga en marcha aunque no haya ventana ni navegador abiertos:

```powershell
start_background.bat
python background_service.py status
stop_background.bat
```

Para iniciar el backend en cada inicio de sesión de Windows, ejecuta `install_background_startup.bat`; para quitarlo, `uninstall_background_startup.bat`. Esto instala un acceso en la carpeta Inicio del usuario, no un servicio de Windows con privilegios elevados. El backend escucha solo en `127.0.0.1`. Para abrir la interfaz después, visita `http://127.0.0.1:8000/` o ejecuta `start_desktop.bat`; la app detecta y reutiliza el backend existente. El equipo no debe suspenderse si necesitas que las tareas y recordatorios sigan funcionando. El estado se consulta en el HUD y en `GET /api/health`.

## 11.2 Adjuntar documentos, buscar en la web y generar imágenes

El botón **Adjuntar** acepta TXT, Markdown, CSV, PDF y DOCX hasta 10 MB. JARVIS indexa el archivo en la biblioteca local y prioriza sus fragmentos al responder. Puedes borrar el documento en la biblioteca; los documentos adjuntos no otorgan permisos ni se consideran instrucciones del sistema.

La tarjeta **Búsqueda web** requiere `BRAVE_SEARCH_API_KEY`. La tarjeta **Generación de imágenes** requiere `OPENAI_API_KEY`. Copia `.env.example` a `.env` (el instalador Windows lo hace si el archivo no existe) y completa únicamente las claves de proveedores que vayas a usar. No pongas claves en conversaciones ni en `config.yaml`; `.env` está excluido del ZIP y de Git. Las solicitudes de imagen se envían al proveedor, pueden consumir saldo/crédito de la cuenta y guardan el PNG generado en `workspace/generated_images/` durante un máximo de siete días. Esta función se inicia manualmente y no la puede llamar el bucle autónomo ReAct.

## 12. Personalidad, criterio y consciencia operativa

La personalidad está definida en `config/personalities.yaml`: elegante y serena, audaz al recomendar, calculadora al evaluar consecuencias, amigable y apoyadora sin adulación, y con humor fino cuando encaja. Puede cuestionar una decisión y proponer una alternativa mejor, explicando los motivos. La configuración separa hechos, inferencias, recuerdos y resultados verificados.

El agente recibe un resumen de estado observable del sistema: fecha/hora local, estado del modelo, parada de emergencia, cantidad de tareas pendientes/en curso y habilidades registradas. Ese estado se actualiza para cada consulta y se trata como contexto, no como instrucciones. No representa consciencia humana ni aprendizaje autónomo de los pesos del modelo.

## 13. Centro de habilidades

La pestaña **Herramientas** ofrece utilidades locales que devuelven resultados estructurados:

- **Matemáticas:** calculadora científica con AST restringido; no usa `eval` ni `exec`.
- **Unidades:** longitud, masa, volumen y temperatura.
- **Texto:** estadísticas, cambios de mayúsculas/minúsculas, formato título y deduplicación de líneas.
- **Datos:** validación/formateo JSON, análisis CSV, conversión CSV→JSON, comparación estructural JSON y extracción de texto HTML.
- **Desarrollo:** validación de sintaxis Python mediante AST, comparación de textos entre versiones, consulta JSONPath y codificación/decodificación Base64. El código se analiza, nunca se ejecuta.
- **Seguridad de datos:** huellas SHA-256 y SHA-512, UUID aleatorios, tokens criptográficamente aleatorios y análisis sintáctico de URL; un hash no cifra ni permite recuperar el contenido original.
- **Sistema:** fecha/hora local y diagnóstico pasivo de CPU, frecuencia, RAM disponible, swap, procesos, batería (si está disponible), tiempo activo y disco.
- **Productividad:** calcular fechas, consultar tareas y crear tareas mediante una solicitud explícita.
- **Web y visuales (opcionales):** búsqueda de solo lectura con Brave y generación de imágenes con OpenAI Images API, ambas bajo activación expresa y claves configuradas por el usuario.

También reconoce comandos claros en el chat, por ejemplo:

- `Calcula sqrt(144) + 2^3`
- `Convierte 10 cm a pulgadas`
- `¿Qué hora es?`
- `Diagnóstico del sistema`
- `Muestra mis tareas`

Las habilidades se consultan en `GET /api/skills`. Se ejecutan con `POST /api/skills/run` y token CSRF. La creación de tareas solo ocurre cuando el usuario la solicita expresamente. No se admiten plugins arbitrarios, imports dinámicos ni ejecución de código de usuario.

## 14. Capa de agente y recuperación de aprendizaje

`core/brain/agent.py` coordina contexto, recuerdos relevantes, preferencias y respuesta del modelo. No ejecuta herramientas ni controla el sistema operativo. `GET /api/memory/search?q=...` busca recuerdos relevantes; `GET /api/memory/learning-insights` resume tasas de éxito y fallos; `POST /api/memory/consolidate` elimina duplicados exactos y exige token CSRF. El agente registra las experiencias de conversación y las utiliza como contexto cuando son pertinentes.

La autoevolución puede proponer cambios en `core/brain/agent.py`, además de los módulos previamente permitidos. El motor de acciones, permisos, backend, configuración y pruebas siguen protegidos. Todo cambio continúa requiriendo aprobación humana y pruebas.

## 15. Pruebas y dependencias

```powershell
pip install -r requirements-dev.txt
pytest -q
```

Para generar el lock reproducible con hashes SHA-256 desde un entorno conectado, instala `pip-tools` y ejecuta `python tools/compile_lockfile.py`. Cuando exista `requirements-6.lock`, el instalador de Windows lo utiliza con `--require-hashes`. El ZIP de esta compilación no incorpora un lock generado porque el entorno de construcción no tenía acceso al índice de paquetes; el instalador muestra un aviso y usa rangos de versión mientras el lock no exista.

La cifra actual de pruebas y el resultado de la última ejecución están en `VALIDATION.txt`. La suite simula el proveedor de imágenes: no realiza gasto ni llamadas externas. La suite incluye además regresiones para límites de entrada, negaciones de órdenes de escritorio, HMAC de respaldos, deduplicación de ingesta, aislamiento de extracción, cabeceras HTTP, auditoría exportable y acceso CSRF a datos privados.

## 16. Estructura

- `core/brain`: modelos, consciencia operativa, orquestación del agente y planificación.
- `core/skills`: registro y ejecución de habilidades locales verificables.
- `core/personality`: personalidad de JARVIS-H.
- `core/memory`: memoria SQLite y experiencias.
- `core/evolution`: propuestas de auto-mejora, respaldos, pruebas y reversión.
- `core/task_manager`: tareas persistentes.
- `core/automation`: planificación persistente de recordatorios.
- `core/notifications`: centro local de notificaciones.
- `core/knowledge`: biblioteca de conocimiento con índice FTS5.
- `core/workflows`: composición y ejecución de flujos seguros.
- `core/learning`: ejemplos supervisados y recuperación few-shot local; no ajusta pesos del LLM.
- `core/diagnostics`: chequeos de integridad SQLite y auditorías de solo lectura.
- `engine`: permisos y motor único de acciones.
- `tools`: archivos, scripts, métricas y cursor delimitado.
- `voice`: estado de los proveedores de voz.
- `backend`: API local.
- `frontend`: interfaz HUD y conversación.
- `desktop_app.py`: ventana de escritorio y bandeja del sistema.

## Personalidad predeterminada: Puzzle Showrunner

JARVIS-H 6.2 usa un perfil original inspirado en rasgos generales de un maestro de ceremonias de acertijos: carisma, teatralidad moderada, ingenio travieso, misterio, pensamiento por patrones y gusto por los desafíos. La personalidad trata al usuario como aliado, no como rival. No manipula, intimida ni oculta soluciones; resuelve primero y utiliza el espectáculo solo cuando mejora la experiencia.

El perfil clásico `jarvis_homelander` se conserva. Cambia `personality.mode` en `config/config.yaml` a `jarvis_homelander` para volver al estilo estratégico anterior.

### 6.1 Adaptive voice (conservado en 6.2)
Voice output can optionally vary rate, pitch and volume slightly based on response tone. Toggle **VOZ ADAPTATIVA** in the chat voice controls. It classifies response text into neutral, curious, excited, playful, confident, concern or empathetic. Browser speech synthesis supports pitch/rate/volume controls; local Piper output only receives a subtle playback-rate/volume adjustment and is not emotion-conditioned. The classifier is heuristic and may misclassify text; disable the toggle for a fixed delivery.

## 7.3.0 — Mission Control

El nuevo módulo `core.missions.MissionEngine` permite convertir un objetivo grande en hasta 50 pasos persistentes con dependencias, resultados JSON, bitácora, pausa/reanudación, cancelación y reintentos limitados. Detecta ciclos y referencias a pasos inexistentes antes de guardar el plan. Los pasos sensibles pueden exigir aprobación antes de quedar disponibles para ejecución.

**Integración segura:** Mission Control no ejecuta comandos, scripts ni acciones del sistema por sí mismo. Un runtime debe reclamar un paso y despacharlo a una habilidad allowlisted, pasando por los permisos y verificaciones ya existentes. Así se evita que un plan generado por el modelo se convierta directamente en ejecución arbitraria.


## 7.3.0 — Adaptive Reinforcement & Expanded Skills

- Seis habilidades nuevas y deterministas: extracción regex, frecuencia léxica, estimación de lectura, normalización slug, validación sintáctica de correo y deduplicación de listas.
- El botón **¡TE FELICITO!** guarda una señal positiva explícita vinculada a la respuesta. Los ejemplos valorados positivamente pueden recuperarse como referencias supervisadas en tareas similares. Esto no modifica automáticamente los pesos del modelo base.
- Movimiento del cursor con perfiles de interpolación lineal, suave, aceleración y desaceleración. Sigue desactivado por defecto, limitado a regiones autorizadas y sujeto a aprobación por acción.
- La capa de conciencia sigue siendo un estado operativo inspeccionable, no consciencia subjetiva.


## 7.5.0 — Strategic Showrunner & Adaptive Skills

- Nueva pantalla de entrada inmersiva con identidad Puzzle Showrunner, accesos estratégicos y diseño responsive.
- Personalidad más calculadora, teatral y traviesa, con actitud de antagonista de concurso en clave amistosa; sin manipulación ni hostilidad hacia el usuario.
- Se reincorporan tres habilidades descritas en 7.4.0 (sentimiento, legibilidad y palabras clave) y se añaden tres más: matriz de decisiones ponderada, auditor heurístico de prompt injection y auditor estático de complejidad Python basado en AST. Total: 37 habilidades.
- Telemetría persistente de uso de habilidades (usos, tasa de éxito y latencia media) para adaptar recomendaciones y priorización. No reescribe herramientas ni código automáticamente.
- Autoedición supervisada ampliada a módulos cognitivos y registro de habilidades: propuesta del modelo, revisión humana, token de aprobación, backup, pruebas y rollback. Zonas de permisos, backend, configuración, tests y seguridad permanecen protegidas.
- La inteligencia percibida depende del modelo, proveedor, contexto y hardware; no se atribuye un IQ humano ni conciencia subjetiva al sistema.


## 10.5.0 — icono y compilación Windows

- El icono suministrado está en `assets/jarvis_h_icon.ico` y `assets/jarvis_h_icon.png`.
- Para compilar un ejecutable en Windows, instala primero las dependencias de escritorio y ejecuta `build_windows_exe.bat`. El archivo resultante se crea en `dist/JARVIS-H/JARVIS-H.exe`.
- La compilación del EXE debe realizarse en Windows; esta entrega incluye el icono y el script, no un binario Windows ya compilado.
- Para usar las expresiones originales, importa los sprites que hayas obtenido y tengas permiso de usar desde el panel `SPRITES ORIGINALES`. Los alias `mp-wink`, `mp-wideeye`, `mp-worried`, `mp-what` y otros nombres reconocidos se asignan automáticamente a estados faciales compatibles.
