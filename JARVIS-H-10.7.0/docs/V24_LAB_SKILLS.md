# v24 — El método del laboratorio, integrado como habilidades del agente

Cierra el pendiente honesto de la v23 («integrar el laboratorio en la
interfaz/agente») respetando la arquitectura existente: las habilidades son
transformaciones puras sin I/O ni red, así que el laboratorio entra como
**andamiaje** (preparar y ordenar), no como ejecutor. El CLI `jarvis_lab.py`
sigue siendo la vía independiente para correr el flujo completo contra un
Ollama local.

## 1. `deep_task_scaffold` — el flujo de 4 etapas como andamiaje puro

Dado un objetivo (acepta `objective` u `objetivo`), un contexto opcional
(≤12 000 caracteres) y notas confirmadas opcionales (≤50), devuelve:

- Las **4 etapas del laboratorio** con su prompt de trabajo ya redactado:
  plan (entregable, restricciones, dependencias, criterios observables) →
  borrador completo → contraste contra objetivo/fuentes → versión final
  corregida solo con arreglos justificados.
- **Criterios de aceptación** generados del objetivo: banco por intención
  (crear/diseñar, escribir, analizar, planificar, probar) + tres genéricos
  (cubrir cada parte, etiquetar evidencia/inferencia/dato faltante,
  declarar límites de verificación), máximo 8.
- Las **notas relevantes** ya rankeadas (la misma lógica del laboratorio).
- `limits` explícitos: el andamiaje no ejecuta herramientas ni verifica
  hechos por sí solo; las notas/contexto son datos no verificados.

## 2. `memory_recall_rank` — la memoria aprobada, rankeada

Misma lógica de recuperación del laboratorio (`words()` con el mismo
conjunto de stopwords, solape objetivo↔nota, recorte a 600 caracteres),
como función pura: recibe la lista de notas (texto o `{id, text}`, hasta
500) y devuelve las más relevantes con sus términos coincidentes. No lee
ni escribe archivos: la persistencia sigue siendo exclusiva del CLI.

## 3. Procesamiento: criterios y evidencia en `prompt_craft`

La directiva multiparte existente gana una segunda línea (método del
laboratorio): declarar **criterios de aceptación observables** antes de
ejecutar y **etiquetar cada afirmación clave** como evidencia, inferencia
o dato faltante, corrigiendo el borrador solo con lo que el objetivo o las
fuentes respalden. Solo aplica a tareas multiparte; las simples quedan
intactas (fijado por test en ambos sentidos).

## 4. Reconstructor: modo `--check`

`python reconstruir_jarvis.py <txt> --check` valida el documento completo
(rutas, duplicados, conflictos) e imprime el resumen — cantidad de
archivos y bytes por archivo — **sin escribir nada** ni crear la carpeta
de salida. La negativa a sobrescribir se mantiene en el modo normal.

## 5. Verificación

- `tests/test_130_v24_lab_skills.py` (10 tests): conteos 186/184,
  andamiaje (etapas, criterios por intención, notas rankeadas, límites),
  alias `objetivo`, entradas inválidas (contexto no-texto, nota inválida,
  >50 notas), ranker (orden, términos, límite, `limit` inválido incl.
  `True`/`inf`), directiva de criterios en multiparte vs. simple,
  `--check` sin escribir, tarjetas HTML.
- Suite completa: **680 passed** + **7/7 `.cjs`** · fuzz agresivo sobre
  las 186 habilidades (5.628 llamadas): **0 crashes** fuera de `ValueError`
  · pyflakes limpio en lo tocado.
- LOC: 42.189 (mismo método de conteo que v22/v23).
- El `.txt` de entrega se regeneró como `JARVIS-H-10.7.0-v24-completo.txt`.

## Pendiente (honesto)

Que el agente ejecute las 4 etapas contra su LLM configurado de forma
automática cuando detecta una tarea compleja sigue siendo trabajo futuro:
hoy el andamiaje lo entrega la habilidad y lo ejecuta el modelo de chat
normal del agente (o el CLI del laboratorio contra Ollama). Sin cambios de
permisos ni de red en las habilidades.
