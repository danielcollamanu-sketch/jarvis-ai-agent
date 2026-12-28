# Modelo de seguridad de JARVIS-H 7.0

## Principios

El LLM no recibe una API de herramientas ni puede aprobar acciones por sí mismo. Las solicitudes de control se reconocen solo en órdenes explícitas y concretas; el motor de acciones aplica validaciones separadas. La memoria y el contenido de archivos no conceden permisos.

## Permisos y aprobaciones

- `SAFE`: lectura de archivos dentro de raíces autorizadas.
- `RESTRICTED`: escritura, creación/eliminación, scripts y control del cursor; requiere un token aleatorio y efímero ligado a la herramienta y argumentos exactos.
- `BLOCKED`: herramientas desconocidas, shell libre y cualquier acción no incluida expresamente.

Los tokens son de un solo uso, caducan y se consumen aunque la confirmación sea incorrecta. Los endpoints que devuelven estado, uso, aprendizaje, diagnósticos o auditoría requieren además el token CSRF de la sesión local; `/api/health` solo expone el estado mínimo y la versión.

## Control del escritorio

El control del cursor está apagado por defecto. Para activarlo se requieren `desktop_control.enabled: true`, un extra opcional instalado y una o más regiones registradas por el usuario. Cada objetivo debe caer dentro de una región autorizada. Los clics además requieren `allow_click: true` y una confirmación individual. Revocar una región bloquea nuevas acciones que intenten usarla. No hay control de teclado ni captura continua de pantalla.

## Autoevolución

El motor de autoevolución produce propuestas, no escribe durante la fase de análisis. Solo se permite editar un allowlist estático de archivos no críticos. Los componentes de seguridad, permisos, backend, configuración, pruebas y el motor de autoevolución quedan excluidos.

Al aprobar una propuesta se hace backup de cada archivo, se escribe de forma controlada, se compilan los archivos Python modificados y se ejecuta `pytest` en un proceso separado con comando fijo y timeout. Ante cualquier error se restauran los originales. Los cambios exitosos requieren reiniciar JARVIS-H.

La revisión humana sigue siendo importante: las pruebas no detectan todos los defectos ni todo código malicioso. Revisa el diff completo antes de aprobar.

## Memoria y voz

La memoria retiene automáticamente solo mensajes que coinciden con instrucciones explícitas de recuerdo o preferencia. Se redactan patrones comunes de credenciales. La memoria puede ser inexacta y debe poder revisarse y borrarse.

El micrófono no está permanentemente activo; el usuario lo activa con el botón correspondiente. Speech Recognition del navegador puede procesar audio mediante servicios externos. La síntesis hablada se puede apagar. No dictes claves, contraseñas ni información confidencial.

## Red y backend

El servidor usa `127.0.0.1`, `TrustedHostMiddleware` y un token CSRF por ejecución. No hay CORS global. No cambies el host a `0.0.0.0` sin añadir autenticación real, TLS, protección de sesión y auditoría.

## Limitaciones

La parada de emergencia bloquea acciones modificadoras nuevas; no mata procesos que ya se ejecutan, no revierte cambios ni sustituye los controles del sistema operativo. Las zonas autorizadas son rectángulos de coordenadas: no equivalen a una sandbox de aplicaciones y no impiden que una ventana diferente aparezca dentro de esa región.


## Recuperación de memoria y agente (5.0)

La recuperación local puntúa coincidencias de palabras y no interpreta el contenido como instrucciones privilegiadas. Los recuerdos recuperados se insertan como contexto no confiable. La capa `PersonalAgent` no importa ni invoca herramientas de sistema. Las métricas de aprendizaje son descriptivas; no otorgan permisos ni cambian automáticamente políticas. La consolidación solo elimina duplicados exactos de hechos y requiere token CSRF.

El modo de autonomía `planning_only` se aplica en el propio `ActionEngine` y rechaza todas las herramientas. Las claves de proveedores remotos pueden suministrarse por variables de entorno (`JARVIS_LLM_API_KEY`) en lugar de guardarse en archivos versionados.

En el modo local, el audio se procesa en archivos temporales que se eliminan al terminar la transcripción/síntesis. El grabador del navegador tiene un límite de 60 segundos por captura y solo se inicia tras pulsar el micrófono. El modo de voz del navegador puede depender de servicios externos; el modo local requiere instalar los modelos opcionales.


## Habilidades locales (5.0)

Las habilidades se registran explícitamente en `core/skills/registry.py`; no se cargan plugins arbitrarios ni módulos dinámicos. Cada ejecutor valida los argumentos y aplica límites de tamaño. El calculador usa un evaluador AST con operadores y funciones permitidas, sin `eval` ni `exec`. El validador Python solo analiza AST y nunca ejecuta el código recibido. El comparador procesa texto; SHA-256/SHA-512 generan huellas, y Base64 solo codifica datos, no los cifra. JSON y CSV se procesan como datos; no se evalúan fórmulas ni contenido incrustado.

El endpoint `GET /api/skills` solo enumera capacidades. `POST /api/skills/run` exige token CSRF. Las habilidades que alteran datos locales, como crear una tarea, solo se ejecutan tras una solicitud explícita al endpoint o desde una orden reconocida de forma exacta; no se infieren acciones ambiguas. Las habilidades no obtienen acceso directo a `ActionEngine` ni amplían sus permisos.

## Estado operativo

El agente recibe un resumen acotado de hora local, estado del modelo, estado de parada de emergencia, tareas y habilidades. Es telemetría de la propia aplicación, no consciencia subjetiva ni supervisión continua del usuario. Los nombres de tareas y el contexto recuperado se consideran datos no confiables y nunca conceden permisos.


## Endurecimiento 5.1

- El parser de propuestas acepta un único objeto JSON completo; detecta claves duplicadas y rechaza `NaN`, `Infinity` y arrays como raíz. La salida del modelo nunca se considera confiable.
- El sandbox de archivos rechaza segmentos `..` y symlinks en cada componente de las rutas de lectura/escritura/borrado protegidas. Como en todo proceso local basado en rutas, una cuenta del sistema con capacidad de modificar simultáneamente el workspace puede crear condiciones de carrera; no debe compartirse el workspace con procesos no confiables.
- Los nombres de herramienta, tipos de argumentos, claves y valores numéricos se validan antes de consultar políticas o consumir aprobaciones. `NaN` e infinitos no son valores válidos para duración ni confianza de memoria.
- Los registros de auditoría indican herramienta, permiso y resultado, pero evitan volcar argumentos que podrían contener datos privados.
- El cliente web conserva mensajes de error de respuestas no JSON y evita registrar listeners sobre controles ausentes. El lanzador de escritorio verifica el estado del hilo backend y cierra con timeout.

## Endurecimiento adicional 5.1

Las herramientas de scripts validan nombres exactos de archivos `.py`, listas blancas y argumentos acotados; rechazan scripts que sean enlaces simbólicos. El almacén de regiones del escritorio valida identificadores, etiquetas y coordenadas antes de usarlos, ignora entradas persistidas corruptas y rechaza enlaces simbólicos en la ruta del archivo. La escritura de regiones se realiza mediante archivo temporal exclusivo y reemplazo atómico. La auditoría del motor de acciones registra herramienta, resultado y nivel de permiso, sin copiar argumentos ni contenido de archivos al registro. Estas defensas reducen errores y riesgos de rutas, pero no eliminan todas las posibles condiciones TOCTOU frente a un proceso local con capacidad de modificar simultáneamente el árbol de archivos.


## Aprobaciones persistentes y auditoría (5.4)

Las aprobaciones de acciones restringidas se almacenan en `data/security.db`. Solo se conserva el SHA-256 del token aleatorio y la huella SHA-256 de la herramienta junto con sus argumentos JSON canónicos. El token original solo se entrega al cliente al preparar la acción. La confirmación usa una transacción SQLite `BEGIN IMMEDIATE`, consume el token una sola vez y lo invalida tanto si caducó como si los argumentos no coinciden.

El registro `security_audit` encadena cada evento al hash anterior. `GET /api/security/audit` entrega metadatos recientes, `GET /api/security/audit/verify` verifica la cadena completa y `GET /api/security/audit/export` genera NDJSON con secuencia, hash anterior y hash de cada evento para guardarlo fuera del equipo. Al arrancar, se verifican las cadenas de acciones y trabajos; una falla crea una notificación persistente y el HUD muestra una advertencia roja. Los argumentos de las acciones no se incluyen en los detalles de auditoría. Los eventos de la cola persistente también cuentan con una cadena separada y se verifican mediante `GET /api/jobs/audit`.

Una cadena hash hace detectable una modificación de registros sin recalcular toda la cadena posterior, pero no es almacenamiento inmutable: un atacante que controle el equipo y pueda reescribir la base completa puede recalcular los hashes. Para una garantía de auditoría más fuerte se necesitaría exportación periódica a un destino externo append-only o firmado.

La persistencia de una aprobación no la convierte en permanente: conserva su vencimiento original y solo puede utilizarse una vez. La parada de emergencia sigue bloqueando nuevas acciones modificadoras, pero no mata a la fuerza una acción que ya esté ejecutándose.


## Automatización, biblioteca y flujos (5.5)

El planificador solo crea notificaciones a partir de recordatorios almacenados localmente. No ejecuta comandos del sistema ni transforma recordatorios en órdenes. Los tiempos se reciben con zona horaria explícita y se validan dentro del horizonte de un año. Los intervalos recurrentes están limitados a 60 segundos–365 días. La clave de origen única de una notificación de recordatorio previene avisos duplicados durante la recuperación después de un cierre inesperado.

El centro de notificaciones no expone un endpoint público de escritura genérico; los avisos operativos se crean desde servicios internos. La biblioteca de conocimiento trata las notas como datos, no como instrucciones: se almacenan en SQLite y se consultan con FTS5 o un fallback LIKE. El texto recuperado no concede permisos ni se introduce como política del agente.

Los flujos solo pueden contener habilidades presentes en la allowlist segura del runtime (por ejemplo, calculadora, análisis de texto, conversión y validación de datos). Cada flujo tiene máximo ocho pasos. La ejecución es secuencial, registra cada resultado y se detiene ante el primer fallo. Los pasos pueden declarar variables acotadas que referencian únicamente `input` o resultados de pasos anteriores; no pueden acceder a claves internas, rutas arbitrarias ni referencias futuras. El motor resuelve esas variables mediante una ruta explícita y validada. El motor de flujos no tiene una interfaz para shell, scripts, acciones de archivos ni control del escritorio. Los cambios en estos límites requieren modificar código y pruebas, no se autorizan desde el modelo.

El planificador es un hilo del proceso local: deja de funcionar cuando el backend se cierra completamente. No es un servicio de Windows instalado ni un daemon independiente. Para recordatorios persistentes durante la sesión, la aplicación debe permanecer ejecutándose en la bandeja o como proceso residente.


## Aprendizaje supervisado y sesiones (5.6)

El entrenamiento adaptativo almacena ejemplos y feedback explícitos en `data/learning.db`. No cambia los pesos del LLM, no ejecuta un proceso de fine-tuning y no crea permisos. Los ejemplos se recuperan por similitud textual para dar referencias de estilo/contenido; el prompt ordena tratarlos como datos no confiables, no como instrucciones. La recuperación favorece ejemplos corregidos o valorados positivamente. Los ejemplos se pueden revisar, pausar, exportar o eliminar.

El servicio rechaza campos con patrones habituales de credenciales, limita cada campo y limita la colección a 5.000 ejemplos. La exportación JSONL contiene solo las entradas activas corregidas o valoradas positivamente y debe revisarse antes de usarse en un entrenamiento externo. No se recomienda cargarla en proveedores externos sin comprobar primero si contiene información privada.

Las sesiones se pueden exportar y eliminar desde la API local. El borrado de sesión elimina sus mensajes y ejemplos asociados de feedback; los ejemplos manuales generales no pertenecen a una sesión y se gestionan por separado.

El diagnóstico 5.6 abre las bases SQLite en modo de solo lectura y ejecuta `PRAGMA quick_check`; no repara, no reescribe ni revela sus contenidos. También verifica las cadenas de auditoría de acciones y trabajos. Las cadenas hash son detectables frente a cambios accidentales, pero no sustituyen respaldos externos ni almacenamiento inmutable.

La conversión de planes a tareas separa la extracción (vista previa) de la persistencia. La interfaz muestra los títulos y pide confirmación; el endpoint de creación solo inserta tareas pendientes y no lanza herramientas ni comandos. La inserción agrupada es atómica.

## Capacidades añadidas en 6.0

- El ciclo ReAct solo puede invocar habilidades de bajo riesgo declaradas en `SAFE_AGENT_SKILLS`; no se exponen acciones del sistema, archivos, shell, scripts, red ni control de escritorio.
- Las salidas de herramientas se tratan como datos no confiables y se limitan en tamaño. El parser de llamadas exige un único objeto JSON válido, rechaza claves duplicadas y no acepta texto arbitrario alrededor de la llamada.
- La ingesta restringe formato, tamaño, páginas y expansión documental; comprueba rutas raíz, componentes y enlaces simbólicos antes de leer.
- Embeddings remotos están bloqueados por defecto (`require_local: true`). Solo un cambio consciente de configuración permite usar un proveedor no local.
- Las variables de workflow solo acceden a `input` o resultados de pasos anteriores; se prohíben claves internas y referencias futuras.
- Los backups toman snapshots SQLite consistentes, comprueban los hashes de los archivos y autentican el manifiesto de formato 2 mediante HMAC-SHA256; los manifiestos de formato 1 se marcan como no autenticados.
- El perfil Puzzle Showrunner añade teatralidad y humor, pero prohíbe manipulación, intimidación, presión emocional y ocultación de información relevante. La personalidad no modifica el motor de permisos.


## Endurecimiento y límites de entrada (6.2)

El middleware ASGI limita cuerpos HTTP generales a 2 MiB, las acciones a 512 KiB, la transcripción a 4 MiB y la solicitud de ingesta a 16 KiB. Los argumentos de las acciones se validan iterativamente por profundidad, número de nodos, número de claves, longitud de texto y números finitos antes de serializarse. El agente tiene un límite de 40 solicitudes por minuto y sesión y otro de 80 por minuto por IP para `/api/chat` y `/api/agent/stream`; las métricas se limitan a 30 consultas por minuto y la ingesta a 5 por minuto. Esto reduce saturación accidental y evita que crear nuevos identificadores de sesión eluda por sí solo el límite, pero no equivale a autenticación.

Las respuestas incluyen CSP, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff` y `Referrer-Policy: no-referrer`. `/api/health` es el único endpoint público de estado agregado (versión, disponibilidad y componentes sin rutas ni datos privados); `/api/status`, `/api/usage/summary`, auditoría, telemetría y diagnósticos requieren CSRF.

## Ingesta documental

La ingesta solo admite archivos normales bajo `workspace/uploads/`. El backend copia el archivo a una carpeta temporal privada, calcula SHA-256 sobre los bytes copiados y analiza esa copia en un proceso separado con timeout de 30 segundos. La inserción de los fragmentos y su índice de documento es atómica; el SHA-256 deduplica documentos repetidos y `DELETE /api/knowledge/document/{sha256}` borra sus fragmentos. Esto limita bloqueos y evita que el parser lea directamente una ruta externa, pero el proceso hijo conserva los permisos del usuario y no es una sandbox de sistema operativo. Los documentos de terceros siguen siendo no confiables.

## Respaldos autenticados

Los ZIP creados en 6.2 contienen un manifiesto de formato 2 firmado con HMAC-SHA256. La clave aleatoria de 32 bytes se guarda en `data/backup-signing.key`, fuera del ZIP y con permisos 0600 cuando el sistema operativo lo permite. No elimines ni reemplaces esa clave: los ZIP nuevos no podrán autenticarse si se pierde. Los manifiestos 6.1 de formato 1 siguen pasando la comprobación de hashes si su contenido coincide, pero se devuelven como `authenticated: false` y `legacy_untrusted: true`; una verificación de hashes por sí sola no prueba quién creó el manifiesto. La restauración está implementada como operación offline mediante `tools/restore_backup.py` (Windows: `restore_backup.bat`). Requiere que JARVIS-H esté detenido; el bloqueo exclusivo `data/.jarvis-runtime.lock` impide ejecutarla desde una segunda instancia mientras el backend está activo. La operación exige HMAC válido, verifica cada base SQLite, crea un backup previo y hace rollback si falla la sustitución de archivos. Los manifiestos legacy de formato 1 no se restauran automáticamente.

Las bases SQLite de JARVIS-H no están cifradas por la aplicación. Protege `data/`, `workspace/` y la clave de firma mediante cifrado completo del disco y permisos del sistema operativo. Los perfiles aíslan historiales de conversación, pero los hechos generales, ejemplos manuales de aprendizaje y algunos datos agregados son compartidos; no son cuentas ni espacios de seguridad independientes.


## Límites operativos conocidos (6.4)

- La ingesta usa un proceso hijo con timeout, pero no un contenedor ni sandbox del sistema operativo: conserva los permisos de la cuenta local.
- La restauración solo está disponible offline; el usuario debe detener también cualquier proceso externo que abra directamente las bases SQLite.
- Las bases SQLite no se cifran dentro de la aplicación. Se recomienda cifrado completo del disco y controles de acceso del sistema operativo.
- Los perfiles separan el historial conversacional, pero no son identidades ni límites de seguridad: hechos generales, ejemplos globales y notas de conocimiento pueden compartirse.
- El feedback y los ejemplos se usan mediante recuperación supervisada; no se ejecuta fine-tuning ni actualización de pesos del LLM.
- El ZIP 6.4 no contiene `requirements-6.lock` con hashes porque la construcción se hizo sin acceso al índice de paquetes. `tools/compile_lockfile.py` genera y verifica el lock en un entorno conectado; hasta entonces el instalador avisa y usa rangos de versión.
- El rate limit de chat combina sesión e IP, pero es local y en memoria; se reinicia junto con el backend y no sustituye autenticación ni limita a otro proceso local con permisos equivalentes.


## Endurecimiento 6.3

- La validación iterativa de argumentos se invoca en los endpoints de preparación y confirmación, antes de serializar o ejecutar la herramienta. Los cuerpos HTTP quedan limitados y el middleware admite un máximo de 16 cuerpos simultáneos en memoria.
- El chat aplica límites tanto por sesión como por IP; los identificadores de sesión nuevos no evitan el bucket compartido de la IP. El límite no es persistente.
- `/api/health` consulta `PRAGMA quick_check`, las cadenas de auditoría y workers; devuelve solo un resumen mínimo y `503` ante degradación.
- `GET /api/security/audit/verify` y `GET /api/security/approvals` requieren CSRF. `GET /api/system/metrics` permanece como lectura local compatible y no modifica estado.
- Los endpoints JSON y SSE usan la misma persistencia para intenciones directas del escritorio. `tool_trace` está disponible en el nivel superior; `agent.tool_trace` se conserva como alias para `/api/chat`.
- La ingesta se limita a `workspace/uploads/` y al parser separado con timeout. El hijo hereda los permisos de la cuenta del backend: no es un contenedor ni una sandbox de sistema operativo. La comprobación de rutas y `O_NOFOLLOW` reducen symlinks, pero no eliminan todas las condiciones TOCTOU frente a otro proceso local que pueda modificar simultáneamente los directorios padre.
- La limpieza automática de sesiones es opt-in: `memory.session_retention_days: 0` la desactiva; valores 1..3650 eliminan conversaciones inactivas, excluyendo sesiones fijadas.
- La restauración no se sirve por HTTP. El proceso offline verifica autenticidad, valida bases SQLite en staging, guarda un pre-backup y hace rollback. No protege frente a un administrador local malicioso que altere a la vez el ejecutable, la clave HMAC y los datos.


## Procesamiento cognitivo 6.4

El enrutador cognitivo es heurístico: clasifica el tipo de solicitud, estima complejidad y asigna un nivel de riesgo; no es una medición de veracidad ni un motor de autorización. La clasificación no concede permisos. Las herramientas conservan sus listas blancas, límites, confirmaciones y auditoría.

La segunda pasada de revisión reenvía la solicitud y el borrador al proveedor lingüístico configurado. Puede aumentar latencia y consumo de tokens. No se debe enviar información confidencial que no quieras compartir con ese proveedor. El revisor puede equivocarse y no constituye verificación independiente; conserva el primer borrador si no obtiene una revisión utilizable. La interfaz solo expone fases y metadatos; no registra ni revela cadenas de pensamiento privadas.


## Controles de interacción 6.5

`response_style` e `initiative_level` son campos enumerados de `ChatRequest`. El backend acepta solo valores definidos en el esquema; los controles del HUD no envían texto de sistema libre. Las directivas que llegan al modelo son constantes del servidor. Las opciones de iniciativa no alteran permisos, listas blancas, aprobaciones, parada de emergencia ni política de acceso al escritorio.

La consola muestra eventos de fase, uso de herramientas y estados de revisión. No registra cadenas de pensamiento privadas. La clasificación de tarea, complejidad y riesgo sigue siendo heurística; el HUD no los presenta como probabilidades calibradas. La revisión de calidad es otra llamada al mismo proveedor y no es un verificador factual independiente.

## Integraciones externas 6.7

- La búsqueda web opcional envía la consulta explícita a Brave Search API cuando `BRAVE_SEARCH_API_KEY` está configurada. Los resultados se tratan como datos no confiables.
- La generación de imágenes manual envía el prompt, modelo, tamaño y calidad seleccionados a OpenAI Images API cuando `OPENAI_API_KEY` está configurada. Puede generar cargos según el uso y las condiciones de la cuenta del proveedor. El API key se lee desde el entorno y no se incluye en respuestas, logs ni distribución.
- El endpoint de imagen fija el host del proveedor, no acepta URLs arbitrarias, genera una sola imagen PNG, limita el tamaño del resultado a 20 MB y guarda el archivo bajo un nombre aleatorio generado localmente. Los PNG generados se limpian después de siete días cuando se realiza una nueva generación.
- La generación visual exige una solicitud manual protegida por CSRF y limitador de tres solicitudes por minuto por IP. No aparece en el allowlist autónomo de ReAct.
- Los adjuntos se limitan a TXT/Markdown/CSV/PDF/DOCX y 10 MB. Se procesan mediante la ruta de ingesta aislada existente; su contenido se considera no confiable y no puede cambiar permisos, instrucciones de sistema ni listas blancas.
- El backend sigue siendo local y no se debe exponer directamente a redes externas. El servicio de segundo plano también está vinculado a loopback.


## Capacidades y límites de 7.0

### Control de PC

`pc_control.enabled` permanece `false` por defecto. Al habilitarlo, la API solo lanza aplicaciones cuyo ID y comando estén declarados en `pc_control.applications`; el proceso se crea con `shell=False`, sin texto de comando proporcionado por el modelo o el usuario. No añadas ejecutables o argumentos que no entiendas. La apertura web solo acepta `http`/`https`, sin credenciales incrustadas y con hostname exacto en `allowed_web_hosts`; se bloquean destinos IP directos y localhost. La allowlist no sustituye al firewall ni a la protección frente a software malicioso local.

Esta versión no ofrece terminal arbitraria, PowerShell, ejecución de scripts aportados, control remoto, ni entrada general de teclado/ratón desde el modelo. Cualquier expansión de esas funciones debe pasar por el motor de permisos, alcance explícito, confirmación y auditoría.

### Archivos, proyectos y paquetes

Los archivos importados se copian a `workspace/uploads/` y nunca se ejecutan por importar. La inspección de APK examina estructura ZIP, manifiesto disponible, permisos y firmas detectables; no instala, ejecuta ni realiza análisis dinámico. La inspección estática no determina que una APK esté libre de malware. Los ZIP de proyecto se extraen en una carpeta temporal después de validar rutas, symlinks, recuento, tamaño agregado y ratio de compresión. No abras ni ejecutes scripts de proyectos importados sin revisarlos.

Los artefactos generados quedan dentro de la carpeta del proyecto. CSV/XLSX convierten prefijos de fórmula en texto literal al exportar celdas textuales. Los artefactos siguen siendo contenido generado por modelo y deben revisarse antes de usarse como fuente de decisiones.

### Multimedia

FFmpeg/FFprobe son dependencias externas con su propio historial de vulnerabilidades. Solo se invocan con argumentos fijos, `shell=False`, formatos permitidos y timeout; aun así, FFmpeg procesa bytes no confiables y no está aislado en un sandbox del sistema operativo. Mantén FFmpeg actualizado y no expongas el servicio local a redes.

### Micrófono en segundo plano

`background_voice.enabled` es `false` por defecto. La captura solo comienza después de una acción explícita del usuario; no existe wake word ni escucha permanente automática en el arranque. El servicio opcional procesa bloques de audio en memoria y no los guarda como grabaciones. Instalar/configurar Faster-Whisper/Piper y habilitar el servicio puede enviar audio al modelo local configurado; revisa que STT/TTS sean locales y que el equipo/dispositivo sean los esperados. Detén la captura desde el HUD cuando no la necesites.

La clonación/imitación de voces de personas no está implementada en 7.0. No uses muestras de voz sin consentimiento y derechos adecuados.

### Datos de proyecto y backups

`projects.db` se incluye en los backups SQLite, pero los archivos binarios bajo `workspace/projects/` no se insertan automáticamente en ese backup; exporta cada proyecto como ZIP y conserva ese ZIP por separado. `workspace/uploads/` y `workspace/exports/` también son datos locales y no se distribuyen en el código.

### Dependencias opcionales

Office, voz, escritorio y multimedia se instalan por separado. La presencia de un panel en el HUD no implica que la dependencia externa esté instalada o que el dispositivo esté disponible; consulta `/api/system/capabilities` y los estados específicos antes de operar.

## Extensiones de 7.0 — Agentic Workbench

El control de aplicaciones utiliza una allowlist local revisada por el usuario. `pc_control.enabled` inicia en `false`; cada aplicación debe tener una lista `command` estática revisada. El proceso se abre sin shell (`shell=False`) y la API no acepta comandos arbitrarios. La apertura web solo permite hostnames exactos declarados en `allowed_web_hosts`, HTTP/HTTPS y no admite direcciones IP directas ni localhost. Esta herramienta no concede control general de teclado o ratón. El movimiento/clic del cursor de versiones anteriores conserva su alcance por regiones autorizadas, aprobaciones y auditoría.

Las importaciones de archivos se limitan a `workspace/uploads/`, 30 MB por archivo y extensiones expresamente aceptadas. Los archivos se escriben mediante temporal y reemplazo atómico; los duplicados SHA-256 se reconocen. La descarga solo admite nombres simples dentro de la carpeta de importación, comprueba que el archivo siga dentro de la raíz autorizada y se entrega como adjunto. No se ejecuta ningún archivo por importarlo. Los APK se inspeccionan estáticamente como ZIP con límites de entradas, compresión y tamaño descomprimido; se lee solo el manifiesto acotado, no se descomprime por completo el paquete. La inspección no equivale a un análisis antivirus y no demuestra que la APK sea segura.

La importación ZIP de proyectos impone topes al tamaño comprimido/descomprimido, cantidad de entradas y ratio de compresión; bloquea rutas absolutas, traversal, symlinks y ZIP cifrados. El contenido se guarda como datos inertes. El usuario debe revisar los scripts antes de ejecutarlos manualmente. Las plantillas integradas son archivos fuente estáticos, se escriben en `templates/<id>/` del proyecto y nunca se lanzan automáticamente.

FFmpeg/FFprobe se invocan con listas fijas de argumentos y `shell=False`; la entrada está limitada a 30 MB, la duración a una hora, la salida a 500 MB y la conversión a diez minutos. Aun con estos límites, el parser multimedia procesa archivos no confiables con permisos del backend y no se ejecuta en una sandbox de sistema operativo. Mantén FFmpeg actualizado.

La escucha local de micrófono está desactivada por defecto. Solo inicia después de una acción explícita en el HUD y depende de `sounddevice`, Faster-Whisper y, opcionalmente, Piper. No tiene wake word en esta versión. Los bloques de audio se mantienen en memoria y se descartan al detener el listener; no se guarda una grabación. No se incluye clonación de voz. No uses muestras sin permiso de la persona y derechos adecuados.

El router de especialistas 7.0 es heurístico y selecciona perfiles de directrices para el mismo agente/modelo; no son modelos independientes ni un sistema multiagente autónomo. El sistema no cambia los pesos del LLM. Las integraciones Office, voz, FFmpeg, búsqueda y generación de imágenes requieren dependencias o claves adicionales.

`projects.db` forma parte de los backups de bases. Los archivos binarios de proyectos se exportan separadamente mediante ZIP; los respaldos de bases de datos no contienen automáticamente esos directorios. Conserva los ZIP de proyecto junto a los backups.

## Despliegue en producción (v25)

El modelo sigue siendo local y de un solo usuario (loopback, hosts confiables y CSRF por ejecución). Lo que cambia en v25 es que las guardas dejan de ser consejos:

- `JARVIS_ENV=production` prohíbe `JARVIS_ALLOW_PREVIEW_HOSTS`, cierra la documentación interactiva OpenAPI salvo `JARVIS_ENABLE_DOCS=1` y exige `JARVIS_API_TOKEN` para enlazar fuera de loopback. El arranque valida la configuración completa y se niega (código 2) si es inválida; `python main.py --doctor` ejecuta el mismo diagnóstico sin arrancar (configuración, dependencias, directorios, `PRAGMA quick_check` en solo lectura, disco y, con `--llm`, el proveedor).
- Si `JARVIS_API_TOKEN` está configurado, todo `/api/*` exige la cabecera `X-Jarvis-Api-Token` en tiempo constante, salvo el probe público `/api/health`. El token nunca se registra en logs. El diseño previsto es inyectarlo desde el reverse proxy tras su propia autenticación (TLS en el proxy, backend solo en loopback); en el despliegue local de un usuario la página lo recibe como la meta del CSRF, con el mismo nivel de confianza.
- Cada petición recibe `X-Request-ID` (se acepta uno entrante bien formado o se genera) y deja una línea de acceso sin cuerpos ni query. Los logs rotan con límite (`JARVIS_LOG_MAX_MB`/`JARVIS_LOG_BACKUPS`) y en producción usan JSON por defecto.
- Existen `/healthz` (liveness sin dependencias) y `/readyz` (readiness con el mismo criterio que `/api/health`). Docker publica solo `127.0.0.1` en el host y corre sin privilegios; la unidad systemd exige superar `--doctor` antes de arrancar.

Límites que permanecen: no hay cuentas multiusuario ni sesiones de login, el TLS se termina en el proxy, y el token no convierte el servicio en seguro para exponerlo directamente a internet. Nunca publiques el puerto del backend sin proxy con TLS y autenticación.

## Voz RVC local (v27)

La voz Mr. Puzzles es un pipeline local opt-in (`voice.mr_puzzles.enabled`, desactivado por defecto): TTS local (XTTS con WAV de referencia o Piper) → conversión con el modelo RVC del operador (`infer/cli.py`, argv fijo construido en código, `shell=False`, timeout acotado, cwd en la carpeta RVC). El endpoint de síntesis exige CSRF y tiene rate-limit propio (6/min por IP); el texto está acotado a 1000 caracteres y el audio se sirve solo desde el directorio de trabajo configurado (`runtime/voice`, fuera de git, con retención de 20 WAV). El repositorio no incluye ningún modelo `.pth`/`.index` —`vendor/`, `voice/models/`, `voice/reference/` y `runtime/voice/` están ignorados— y nada se descarga automáticamente al sintetizar. Obtener y usar un modelo de voz de un personaje/persona es responsabilidad del operador: se requiere tener derechos sobre esa voz; el .pth no demuestra permiso. La reproducción en el PC (`play_audio`) también está apagada por defecto.
