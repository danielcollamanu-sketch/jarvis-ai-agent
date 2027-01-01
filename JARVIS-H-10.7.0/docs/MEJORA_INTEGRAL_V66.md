# Mejora integral v66 — «pulido»: CI/Windows reparado y conversiones finas

Esta tanda nace de dos peticiones del usuario: «arreglalo» (los checks de
GitHub salían en rojo) y «mejoralo todo, que la mejora sea notable». La
primera parte es una reparación profunda de la cadena de CI en Windows;
la segunda, cuatro habilidades nuevas y dos endpoints de API.

## Parte 1 — La cadena de CI, reparada (6 causas raíz)

Los logs de GitHub Actions no son accesibles desde el sandbox de
desarrollo, así que cada fallo se aisló reproduciendo los workflows en
entornos vírgenes (venvs limpios desde `git archive`, sin las dependencias
instaladas «a mano») y biseccionando con pasos por grupo/fichero/test. Las
causas eran todas invisibles en el venv local:

1. **Dependencias fantasma** — Pillow (tests 105/106/111/140), openpyxl,
   python-docx, python-pptx, reportlab y numpy (test_70) no estaban en
   ningún `requirements*.txt`: pytest abortaba en la colección en CI.
   Declarados en `requirements-6.txt` y `requirements-dev.txt`.
2. **`tzdata`** — En Windows, `zoneinfo` no trae datos del sistema y la
   skill `timezone_convert` moría con «Zona horaria desconocida».
   Añadido a `requirements.txt` (base; lo heredan `-6`, `-dev` y
   `-desktop`).
3. **Encoding en consola Windows (cp1252)** — `read_text()`/
   `subprocess` sin `encoding="utf-8"` producían mojibake, y los CLI
   (`main.py --doctor/--version`, `tools/reconstruir_jarvis.py`) podían
   reventar con `UnicodeEncodeError`. Ahora fijan UTF-8 con
   `sys.stdout.reconfigure(...)` al arrancar y los tests decodifican
   explícitamente. Verificado forzando locale ASCII en local (1044 pasa
   igual).
4. **SQLite en Windows** — `with sqlite3.connect(...)` commitea pero **no
   cierra** la conexión; el restaurador de backups mueve `memory.db` con
   `os.replace` y en Windows eso falla con `WinError 32` si un handle
   sigue abierto. Patrón correcto aplicado en `test_reliability_63` y
   barrido a otros 4 ficheros de tests (10 sitios):
   `with closing(...) as db, db:` (commitea **y** cierra).
5. **`VERSION` dentro del `.exe`** — `backend/main.py` y
   `backend/api_v1.py` leían `PROJECT_ROOT/VERSION` en top-level y el
   bundle de PyInstaller no incluía la raíz del proyecto: el backend
   moría al importar dentro del ejecutable y `/healthz` nunca respondía.
   Se empaqueta con `--add-data "VERSION;."` y el código degrada a
   `"unknown"` ante `OSError` en vez de impedir el arranque.
6. **Smoke frágil** — El paso de arranque empaquetado daba 45 s; el
   primer import del bundle (más el escaneo del antivirus del runner)
   puede superarlos. Ahora: 120 s, salida del exe redirigida a fichero y
   volcado del traceback como anotaciones si no responde.

Resultado: el workflow `windows-desktop` completó **por primera vez** el
ciclo entero (pytest → build PyInstaller/PySide6 → smoke con `/healthz`
respondiendo `ok` → artefacto subido), y el PR muestra los 3 checks en
verde (pytest 3.11, pytest 3.12, windows-desktop).

## Parte 2 — Cuatro habilidades nuevas (`core/skills/v66_tools.py`)

Catálogo: **272 habilidades (270 seguras)**.

- **`color_palette`** — Paleta armónica desde un color base
  (`#rrggbb`, `#rgb`, `rgb()`, `hsl()`): complementario, análogos,
  tríada, tonos (hacia negro) y matices (hacia blanco), cada uno en
  HEX/RGB/HSL. Complementa a `color_tools` (que convierte/mezcla).
- **`base_convert`** — Cambio de base 2–36 con precisión arbitraria
  (enteros de cualquier longitud, signo y validación de dígitos).
  Los codecs binario/hex existentes solo cubren sus bases concretas.
- **`url_query_build`** — Construye una URL añadiendo parámetros de
  consulta codificados RFC 3986 (espacios como `%20`, claves repetidas
  vía pares, `None` omitidos, `true/false` para booleanos), conservando
  el fragmento `#...` si lo hay.
- **`markdown_toc`** — Tabla de contenidos enlazada desde los
  encabezados Markdown, con anclas estilo GitHub (minúsculas, sin
  puntuación, deduplicadas con `-1`, `-2`…), saltando los bloques de
  código cercado y limpiando el formato en línea del texto visible.

> Nota de ranking: el hint de `url_query_build` usaba `example.com/search`
> y el token `search` (al que el tokenizer mapea consultas de
> investigación en español) secuestraba la promoción de `web_search`
> (test_80). Corregido cambiando el ejemplo a `/items`.

## Parte 3 — API v1: detalle de skill y retry de trabajos

- `GET /api/v1/skills/{skill_id}` — Ficha completa de una habilidad
  (nombre, categoría, descripción, `input_hint` y si es segura para el
  agente). 404 honesto si no existe.
- `POST /api/v1/jobs/{job_id}/retry` (202) — Reencola un trabajo
  `failed`, `cancelled` o `interrupted` como trabajo **nuevo** con los
  mismos argumentos, devolviendo `retry_of`. Si el trabajo sigue activo
  o ya tuvo éxito responde `409`; si no existe, `404`.

## Verificación

- Suite completa: **1044 passed** (`tests/test_174_v66.py`, 7 tests
  nuevos: las 4 skills con casos borde, detalle y retry por API).
- Barrido de conteos 268/266 → **272/270** en código, interfaz, tests y
  documentación vigente (la constante π verificada intacta tras el
  barrido). Assets cache-bust a `?v=65`. DOM: 500 ids, sin cambios.
- Entornos vírgenes simulando `ci.yml` y `windows-desktop.yml`:
  dependencia por dependencia hasta dejar ambos workflows en verde en
  GitHub (pytest 3.11 ✔ · pytest 3.12 ✔ · windows-desktop ✔).
- Invariantes intactos: pin profundo 1.5.0, sesión web token+CSRF,
  honestidad de estados (sin LLM real ni GPU se declara, no se simula).
