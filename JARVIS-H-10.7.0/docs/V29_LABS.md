# v29 — Laboratorios como herramientas reales (no prompts)

Hasta v28, las tarjetas del launcher («QUICK STUDIO / HERRAMIENTAS»)
solo rellenaban la caja de chat con un texto guía (`data-prompt`).
Desde v29 cada tarjeta abre **su propio laboratorio** en el panel
`#lab-panel`, con controles que llaman a endpoints reales del
servidor. Al cerrarlo vuelves al launcher; el chat no se contamina.

## Qué hace cada laboratorio

| Lab | Controles | Endpoints |
|---|---|---|
| **GAME / APP & WEB / CREATIVE** | Formulario de estudio (plataforma, motor, alcance, objetivo) → plan de producción; nombre + plantilla → crea el proyecto; botón al taller guiado completo. | `POST /api/studios/plan`, `GET /api/project-templates`, `POST /api/projects`, `POST /api/projects/{id}/templates` |
| **OFFICE** | Proyecto, formato (TXT/MD/JSON/DOCX/PDF), título y contenido → genera el documento y lo descarga. | `GET /api/projects`, `POST /api/projects/{id}/artifacts` |
| **AUDIO / VIDEO** | Nombre de archivo del espacio de trabajo: analizar, convertir (WAV/MP3/OGG/MP4/WEBM) y extraer audio; estado de FFmpeg/ffprobe. | `GET /api/media/status`, `POST /api/media/inspect|convert|extract-audio`, `GET /api/media/exports/{filename}` |
| **LEARNING** | Estadísticas, lista de ejemplos supervisados, añadir ejemplo, valorar una respuesta (1–5) y exportar el dataset `.jsonl`. | `/api/learning/stats|examples|feedback|export` |
| **RESEARCH** | Consulta + nº de resultados → web (si está configurada), base de conocimiento y memoria locales, con enlaces. | `POST /api/research` (nuevo en v29) |
| **PC CONTROL** | Lista de aplicaciones permitidas (abrir, con confirmación) y apertura de URL en el navegador. | `GET /api/system/apps`, `POST /api/system/apps/{id}/launch`, `POST /api/system/open-url` |
| **VOICE** | Estado y nº de perfiles autorizados + estado de Mr. Puzzles (RVC); botones a los paneles completos. | `GET /api/voice/profiles`, `GET /api/voice/mr-puzzles/status` |
| **PROJECT COMMAND** | Lista de proyectos; al seleccionar, sus tareas; crear tareas con prioridad. | `GET /api/projects`, `GET /api/projects/{id}`, `POST /api/projects/{id}/tasks` |

## Investigación web honesta

`POST /api/research` reutiliza el ejecutor de la habilidad
`web_search` (Brave Search). Requiere `BRAVE_SEARCH_API_KEY` en el
entorno del servidor:

- Con clave: devuelve resultados reales (`web.available=true`) con
  título, URL, resumen y fecha, más el aviso de contrastar fuentes.
- Sin clave o si el proveedor falla: `web.available=false` con el
  motivo legible, **sin inventar resultados**. La base de
  conocimiento y la memoria locales se consultan siempre.

Consulta acotada (2–300 caracteres, 1–8 resultados web) y protegida
con el token CSRF (`X-Jarvis-Token`), como el resto de la API.

## Límites que se mantienen

- AUDIO/VIDEO necesitan FFmpeg instalado; el lab muestra el estado
  en vez de simular conversiones.
- OFFICE genera TXT/MD/JSON/DOCX/PDF desde contenido de texto (las
  hojas de cálculo complejas y las presentaciones se crean desde el
  panel de proyectos con filas/diapositivas).
- PC CONTROL solo abre aplicaciones de la lista permitida y siempre
  pide confirmación; si está deshabilitado en configuración, los
  botones quedan inactivos.
- VOICE LAB no duplica la síntesis: enlaza a VOICE PROFILE LAB y a
  VOZ MR. PUZZLES · RVC, donde están los controles completos.

El universo de herramientas de la parte inferior conserva sus
accesos directos `data-prompt` (rellenan el chat con la orden de la
habilidad); solo el launcher principal cambió a laboratorios.
