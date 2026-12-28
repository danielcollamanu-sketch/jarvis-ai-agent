# v20: capacidad de tareas complejas (flujos condicionales, 3 herramientas nuevas, procesamiento multiparte)

Catálogo: **181 skills** (179 seguras). Suite: **638 passed** + 6/6 `.cjs`.
LOC: **41.225**. Fuzz de mutación + fuzz agresivo: **0 crashes**.

## Tareas complejas: flujos que deciden (`workflow_compose` mejorado)

El motor ya encadenaba pasos con dependencias y `$ref`; ahora además:

- **Pasos condicionales `when`**: `{"$ref": "paso.result.campo", "equals": X}`
  (o veracidad del valor). Si la condición no se cumple, el paso queda
  `skipped_condition` y **el flujo completa con éxito**; ruta inexistente =
  no ejecutar. Las dependencias de un paso saltado se saltan a su vez
  (`skipped_dependency_skipped`), sin tumbar ramas independientes.
- **Pasos `optional: true`**: si fallan, se registran pero **las ramas
  independientes continúan** (antes cualquier fallo detenía todo el flujo).
  Los fallos duros (no opcionales) conservan el comportamiento anterior:
  detener y marcar el resto `skipped_workflow_stopped` (compatibilidad con
  la suite existente verificada).
- Nuevo campo `condition_skipped_count`; descripción de la skill actualizada.

## Herramientas nuevas (+3 → 181/179)

| Skill | Complejidad |
|---|---|
| `csv_reconcile` | Dif por columna clave entre dos CSV: añadidas/quitadas/cambiadas (columnas a comparar elegibles), claves esperadas, duplicadas por lado, capada a muestras |
| `schedule_conflicts` | Solapes por persona/recurso con minutos exactos de intersección; seguidos (fin = inicio) no cuentan como conflicto; eventos inválidos listados |
| `table_join` | JOIN estilo SQL inner/left/right/full con sufijo ante colisiones, claves numéricas normalizadas a texto, duplicadas a la derecha contadas |

## Herramienta perfeccionada: `text_redact` + DNI y JWT

- **`dni`**: DNI/NIE español con **checksum real** (letra = número mod 23;
  NIE X/Y/Z como 0/1/2). Solo se enmascara si la letra cuadra: un número
  con letra errónea queda intacto (evita falsos positivos de teléfono).
- **`jwt`**: tokens `eyJ…` enmascarados por patrón. Ambos tipos se unen a
  `types`/conteos existentes sin cambiar el contrato de salida.

## Procesamiento

- **Señal multiparte** en `prompt_craft`: marcadores de secuencia
  (primero…segundo…además…) ×2 o lista numerada ×3 → +0,07 de esfuerzo
  («tarea multiparte: descomponer en pasos»), directiva de ejecución por
  pasos verificados y campo `multipart`. Un solo «primero» no dispara.
- **`verification_pass`**: detecta borradores largos (>1500 caracteres) sin
  estructura (ni párrafos, ni títulos, ni listas) con bandera, acción de
  auto-revisión («divide en secciones…») y penalización en `review_score`.

## Correcciones (fuzz agresivo)

- Grupo de juguetes evitado: `uuid_generator` y `_secure_token` lanzaban
  `OverflowError` con `count/bytes = inf` (solo se capturaban
  `TypeError/ValueError`). Mismo arreglo en `_integer` (expansion),
  `_int_value` (v14), `text_sections` y `http_status_info` (coder) y
  `task_list` (registry): ya son 8 puntos con `OverflowError` capturado.
  Regresión pineada en `test_126`.

## Interfaz

- **Ctrl/Cmd+K** enfoca y selecciona el buscador de herramientas.
- Grupo «COMPLEJAS · V20» en el universo de herramientas (3 tarjetas).

## Verificación

- `tests/test_126_v20_complex_tasks.py` (11 tests): semántica when/optional/
  dura del motor, reconcile (cambios exactos, columnas, duplicadas),
  conflictos (30 min, back-to-back, inválidos), join (modos, sufijo, full),
  multiparte, estructura, DNI/JWT y regresiones de overflow.
- Suite completa 638 + 6 `.cjs`; fuzz 0 crashes en 181 skills (mutación
  simple y agresiva con pool); pyflakes limpio en archivos tocados.
- Previsualización: `/api/skills` = 181. ZIP completo regenerado.
