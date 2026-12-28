# v44 — Endurecimiento tras auditoría externa

Una revisión externa de la v43 señaló varios puntos. Se verificaron
todos contra el repo antes de tocar código; esto es lo que había de
cierto y lo que se corrigió:

## Datos personales en el paquete — verificado y blindado

La afirmación «el ZIP incluye 13 bases SQLite» **no era cierta para
el ZIP distribuido**: se comprobó el contenido real (sin entradas
`data/`, md5 idéntico entre raíz y `descargas/`) y el árbol del tag
solo lleva `.gitignore`/`.gitkeep` en `data/`. Las 13 bases aparecen
cuando la app o el `--doctor` se ejecutan (las crea/verifica en
local): quien revisó probablemente inspeccionó el árbol tras
ejecutarla. Aun así, la v44 añade doble candado para que ni por
accidente salgan datos:

- El build excluye **por extensión** (`*.db`, `*.db-wal`, `*.db-shm`,
  `*.sqlite*`) en cualquier carpeta, además de `data/` en la raíz y
  la telemetría `skill_evolution.json`, y **falla si alguna se cuela**.
- `.gitignore` ya cubría `data/*.db`; queda fijado por test.
- Si tu copia de la v43 tiene bases en `data/`, son las que la app
  creó al ejecutarse en tu PC: puedes borrar esa carpeta y se
  recrea limpio (o usa directamente el ZIP v44).

## Diagnóstico de dependencias por niveles

`--doctor` trataba `openai` y `psutil` como obligatorias (error
duro). Ahora: **obligatorias** (`fastapi`, `uvicorn`, `yaml`,
`pydantic`) → error; **opcionales** → aviso con la consecuencia
exacta («sin openai no hay chat con el modelo; el modo local y las
herramientas sí funcionan», «sin psutil se degrada el diagnóstico»).

## Paquete completo y reproducible

- `.github/workflows/ci.yml` y `windows-desktop.yml` ahora van en
  el ZIP junto a la carpeta del proyecto (el árbol refleja el repo
  y los tests de cableado los encuentran tras descomprimir).
- **`requirements-6.lock` generado** con hashes SHA-256
  (`tools/compile_lockfile.py`, verificado por el propio generador;
  el instalador de Windows lo usa si existe).
- `VALIDATION.txt` regenerado con la cuenta real: **836 passed**
  (antes declaraba 461 heredados).

## Escritorio y voz, precisos

- `desktop_app.py` usa el mismo **`resolve_bind()`** que el servidor
  web: `JARVIS_PORT` manda en ambos lados (antes el escritorio leía
  el puerto solo de `config.yaml`).
- El preflight de voz nombra la pieza que falta («falta el modelo
  .pth; este motor queda desactivado») en vez de un genérico. La
  voz Mr. Puzzles sigue necesitando tus pesos `.pth`/`.index` (y
  FFmpeg para el pipeline): no se incluye ningún modelo en el ZIP
  ni se simula que exista.

Suite: **836 passed** (6 nuevos en `tests/test_150_v44_hardening.py`).
