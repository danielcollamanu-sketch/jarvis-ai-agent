# v48 — Corrección de errores («mejoralo y corrige errores»)

Tercera pasada integral, esta vez como **caza de errores**: ejecutar,
sondar y romper cada subsistema en este entorno, arreglar lo que falle de
verdad y dejar red de regresión para que no vuelva.

## Método (todo ejecutado, nada revisado «a ojo»)

- **Barrido de las 191 skills ejecutándolas** con sus `input_hint` y
  timeout por skill (script de auditoría, no forma parte del paquete).
- **Cruce automático de ids JS↔HTML**: cada literal `$('…')` /
  `getElementById('…')` de los 5 JS contra los `id` del DOM.
- **Fuzz del modo local**: exponentes imposibles, anidamiento profundo,
  fechas imposibles (31 de febrero, año 99999), dígitos arábigos,
  divisiones entre cero con palabras, edades futuras.
- **Sondas del verificador**: fences inline sin salto de línea tras la
  etiqueta, porcentajes decimales.
- **Bordes de memoria**: fact solo-espacios, confianza negativa, borrado
  inexistente, límites 0/999, correcciones con consulta vacía.
- **Doctor completo** con `--llm --bind` sin Ollama: aviso honesto, sin
  crash. `pip check` limpio; `.cjs` frontend 7/7.

## Errores reales encontrados y corregidos

### 1. El 2D Engine Lab nunca cargaba (bug visible para el usuario)
`ensureGameFrameLoaded()` busca el iframe por
`getElementById('lab-game-frame')`, pero el HTML solo llevaba
`class="lab-game-frame"` — **sin id**. Resultado: `null` → retorno
silencioso → la pestaña del juego quedaba vacía para siempre (y el botón
RECARGAR no hacía nada). El test v34 `test_game_iframe_lazy` fijaba el
orden de atributos del tag pero nunca el `id` que el JS necesita — por
eso pasó inadvertido durante versiones.
**Fix:** `id="lab-game-frame"` en el iframe (DOM: 487 ids; conteo en
`test_144` actualizado) + **red de regresión nueva**: test que exige que
todo id estático usado por `app.js` exista en el HTML.

### 2. El verificador ignoraba los fences inline
Los regex de ```` ```python ```` y ```` ```json ```` exigían un salto de
línea tras la etiqueta (`\s*\n`): un bloque inline como
```python x = = 1``` o ```json{"a": 1,}``` no se auditaba nunca.
**Fix:** `\s*` en ambos patrones (las formas clásicas con `\n` siguen
cubiertas; test con las cuatro combinaciones).

### 3. Edad con nacimiento en el futuro = silencio
«¿Cuántos años tengo si nací el 2099-01-01?» devolvía `None` (caía al
mensaje genérico de motor). **Fix:** «Esa fecha (…) aún no ha llegado:
nadie nace en el futuro.» (solo cuando la referencia es hoy; el caso
histórico sin sentido sigue en silencio, como debe).

## Sospechas investigadas y descartadas (no eran errores)

- **4 «fallos» del barrido de skills**: `system_diagnostics`,
  `task_list`, `task_create` necesitan el monitor/gestor reales (el
  barrido desnudo no los cablea) — repetido con `SystemMonitor` +
  `TaskManager` reales: **los tres OK**. `web_search` sin
  `BRAVE_SEARCH_API_KEY` degrada con mensaje claro por diseño.
  Resultado honesto del barrido: **191/191 con respuesta digna**.
- **Fuzz del offline: cero crashes** en 18 entradas hostiles (los casos
  imposibles devuelven `None` o explicación acotada).
- **Bordes de memoria correctos**: hecho vacío → `ValueError` claro;
  confianza negativa → clamp a 0; borrado inexistente → `False`;
  límites de `get_facts` acotados siempre.
- **Cruce JS↔DOM**: fuera del iframe del juego, los 372 ids usados por
  `app.js` existen en el HTML y los usos sin guardia (`?.`) no apuntan a
  ids ausentes.

## Pruebas

`tests/test_154_v48_error_hunt.py` (5 tests): subconjunto JS↔DOM completo,
id del iframe del juego, fences inline (python/json, rotos y válidos, con
y sin salto de línea), edad futura explicada + edad normal intacta, y
batería fuzz sin excepciones. Actualizada una aserción de
`tests/test_140_v34_antiglitch_game.py` al nuevo orden de atributos (ahora
fija también el `id`: es la causa raíz del bug). Suite completa:
`VALIDATION.txt` (878 passed). Assets en `?v=48`.

## Límites honestos (sin cambios)

CUDA/RVC operativo, Playwright/escritorio real y modelos `.pth` propios
siguen exigiendo el PC del usuario. Nada simulado.
