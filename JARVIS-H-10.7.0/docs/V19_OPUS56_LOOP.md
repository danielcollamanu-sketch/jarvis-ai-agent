# v19: bucle pide→mira→corrige (inspirado en las pruebas de Opus 5.6)

Fuentes (vídeos del usuario, dic-2026): benchmarks AutomationBench 63 %
vs 27 %, puzle ratón/teclado 5/5 vs 0/5, ordenador-en-el-navegador 3/5,
detector de errores ocultos 94 %, y la clase de las 8 creaciones con una
frase («pide, mira, corrige» ×3). Se replican sus **pruebas y habilidades**
a escala determinista y local; nada de ejecución de código del usuario.

Catálogo: **178 skills** (176 seguras). Suite: **627 passed** + 6/6 `.cjs`.
LOC: **40.550**. Fuzz de mutación: **0 crashes**.

## Pruebas duplicadas (benchmark estilo Opus 5.6)

`tests/test_124_opus56_benchmark.py`: batería de 16 tareas con valores
exactos y marcador de puntuación (falla si no es perfecta): operaciones
de empresa (facturas con duplicadas y prioridad, pivot, inferencia de
esquema, préstamo exacto), bucle de código (error cazado con sugerencia /
código limpio pasa), documento largo (secciones + outline), seguridad
(regex, PII, secretos enmascarados), directivas (offline, corrección) y
auto-revisión puntuada. La suite de unidades vive en `test_125`.

## Habilidades nuevas (+3)

| Skill | Espejo del vídeo |
|---|---|
| `code_verify_loop` | «escribe, prueba, encuentra el error y corrige»: Python vía `compile`+AST (sintaxis con sugerencia de arreglo, nombres posiblemente indefinidos e imports sin uso como heurísticas etiquetadas) y JavaScript por balance de delimitadores saltando strings/comentarios. Cuenta asserts de `tests_code` conociendo los nombres del código principal. **Nunca ejecuta** nada |
| `invoice_organizer` | El pulpo de facturas (#2): texto libre o lista → concepto/fecha/vencimiento/importe (formato ES), duplicadas marcadas, totales (bruto, único, vencido), orden de pago (vencidas primero) y tabla Markdown |
| `quiz_builder` | El videojuego-quiz (#5): preguntas validadas, rondas de 5, dificultad ×1/×2/×3 automática por terciles o explícita, vidas, aprobado al 60 %, reglas en Markdown |

## Procesamiento más parecido (harness)

- **`deep_reasoning` 1.5.0**: campos `self_review` («mira tu borrador como
  quien mira una pantalla… pide, mira, corrige») y `completeness`
  (anti-brevity: el 5.6 «a veces contesta demasiado corto»).
- **`verification_pass`**: `review_score` 0-100 con penalizaciones por
  bandera y `self_review_actions` imperativas derivadas — la auto-revisión
  deja de ser solo texto y pasa a ser puntuable.
- **`prompt_craft`**: la señal de corrección acepta verbos de ajuste
  iterativo (modifica, ajústalo, amplíalo, ponlo, quítalo, hazlo más…) y la
  directiva subraya iterar sobre el propio resultado.

## Interfaz perfeccionada

- **Botón DETENER** durante el streaming: aborta la petición con
  `AbortController`, conserva el texto parcial con la marca
  «[Generación detenida por el usuario]», detiene la cara a mitad de frase
  y no deja rastro de error. Visible solo mientras se genera.
- Grupo «MEJORAS · V19» en el universo de herramientas (3 tarjetas).

## Verificación

- `test_124` (batería 16/16) + `test_125` (11 tests): bucle de código
  (sintaxis, heurísticas, conteo de asserts, JS), facturas (duplicadas,
  prioridad, dict, campos faltantes), quiz (rondas, curva de puntos,
  validaciones), brief 1.5.0 y `review_score`.
- Suite completa 627 + 6 `.cjs`; fuzz 0 crashes en 178 skills; pyflakes
  limpio en los archivos v19. Previsualización: `/api/skills` = 178.
- ZIP completo regenerado en la raíz del repo.
