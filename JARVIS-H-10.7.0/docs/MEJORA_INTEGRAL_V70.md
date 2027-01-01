# JARVIS-H 10.7.0 — Mejora integral v70: potencia de IA (sinonimia, verificador completo, planes enlazados)

Solo cerebro/procesamiento: sin frontend, sin skills nuevas y sin bump de
assets. Catálogo intacto (272 herramientas, 270 seguras), DOM 500 ids,
assets `?v=65`. Suite: **1133 passed** (`tests/test_178_v70.py`, 24 tests).

Como en v69, todo salió de una sonda medida antes de tocar código
(sinónimos a los retrievers, claims falsos plantados al verificador,
planes en texto libre, offline hablado y dinero). Solo se corrigió lo
demostrado roto o ausente.

## 1. Memoria que entiende sinónimos del español hablado

Los dos retrievers léxicos (v68: `get_facts` y `search_relevant_memories`,
y por tanto `semantic_search` cuando no hay servicio de embeddings)
casaban por stem, así que «carro» no encontraba «automóvil», «cobra su
sueldo» no encontraba «le pagan cada quince días» y «guarda plata» no
encontraba «ahorra dinero» — la consulta devolvía vacío pese a que el
hecho estaba guardado.

Ahora hay grupos cerrados de sinónimos frecuentes (vehículos, computación,
dinero/cobro, ahorro, trabajo, casa, viaje, celular, internet, gustos) y
un sinónimo casa al **0.55× del factor exacto**: el prefiltro de recall
incluye sus stems (ningún hecho con sinónimo queda invisible) y la
densidad IDF existente decide, así que una coincidencia literal siempre
gana a una sinónima y el suelo anti-ruido sigue descartando lo irrelevante.
Sonda: las 5 consultas sinónimas recuperan el hecho correcto; «automóvil
rojo» sigue coronando el hecho literal y una consulta sin relación sigue
devolviendo vacío.

## 2. Verificador: fuera el falso positivo de fracciones; tres familias nuevas

**Bug real**: «1/2 + 1/3 = 5/6» (verdadero) se marcaba
`arithmetic_claim_mismatch` porque el checker capturaba solo el numerador
(5) del lado derecho. Ahora el lado derecho acepta fracciones completas
(«5/6», «4/6») y «= 4/6» sí se marca falso. Un verificador que grita lobo
con fracciones verdaderas erosiona toda la revisión de respuestas.

**Familias nuevas** (recomputar o callar, tolerancias del 1–2 % para
redondeos honestos):

- Estadística: «La media de 2, 4 y 6 es 5» / «La mediana de 1, 3 y 9 es
  5» → `statistics_claim_mismatch` (con mediana de n par promediando el
  par central).
- Logaritmos: «el logaritmo en base 2 de 8 es 4» y «log2(8) = 4» →
  `logarithm_claim_mismatch`.
- Potencias explícitas: «El cuadrado de 13 es 179», «El cubo de 3 es 26»,
  «La raíz cúbica de 27 es 4» → `power_claim_mismatch`. (El cuadrado «5 al
  cuadrado es 65» ya lo cazaba el checker aritmético; la raíz cuadrada
  «de» ya la cubría el de palabras de v57.)

Sonda: 6/6 falsos plantados cazados con su issue correcto y 5/5 controles
verdaderos limpios (12/12 entre ambas baterías, sin falsos positivos).

## 3. Planes que enlazan: encabezado pelado, deps inline y prosa

Tres huecos medidos en `Planner`, todos silenciosos:

- La sección `## Dependencias` (a secas) **no activaba** el lector de
  dependencias: exigía el literal «mapa de dependencias». Un plan típico
  perdía todas sus aristas. Ahora cualquier encabezado con «dependencias»
  activa, y «Paso 3 va después del paso 2» casa (antes «después de» dejaba
  un «l» huérfano y la regex moría).
- Dependencias **inline** en la línea del paso («2. Crear la API (depende
  del paso 1)») se ignoraban: el lector solo miraba la sección separada.
  Ahora cada línea aceptada se relee buscando la dependencia declarada y
  el paso portador la recibe (alineación por la misma extracción).
- Planes **en prosa** («Primero… Luego… Después… y finalmente…») daban
  cero pasos. Nuevo fallback: frases que empiezan por marcador secuencial,
  partidas también por «y finalmente/luego/después» dentro de una frase.

Sonda: markdown con sección → step-2→step-1 y step-3→step-2; inline → la
arista correcta sin tocar las demás; prosa → 4 pasos; checklist y lista
sin headings, intactos.

## 4. Offline que escucha números hablados y dinero

- **Parser de números en palabra (0–9999)**: unidades, dieciséis, «cuarenta
  y cinco», «doscientos», «dos mil…». Alimenta una familia nueva:
  «veinticinco más diecisiete» → 42; «dos multiplicado por quince» → 30;
  «el doble de cuarenta y cinco» → 90; «el cuadrado de doce» → 144;
  «quince por ciento de doscientos» → 30; «cinco al cuadrado menos tres»
  → 22. Solo dispara si hay palabra-número: los dígitos siguen yendo a la
  calculadora v51+ con sus formatos intactos (sin pins rotos).
- **Dinero**: «pago con 500 y cuesta 342, ¿cuánto vuelto?» → 158 (y dice
  si no alcanza); «tengo 120 y gasto 35 y luego 28, ¿cuánto me queda?» →
  57, contando el segundo gasto aunque no repita la palabra «gasto».
- **Rangos**: «suma los enteros del 5 al 15» → 110 y «suma de 1 a 10» →
  55 (el handler v51 solo aceptaba «de los números del…al»).
- **Unidades compuestas**: «¿cuántas horas son 2 días y 3 horas?» → 51 y,
  con palabras, «tres días y una semana» → **240 horas**. Antes se
  convertía solo el primer término y el resto desaparecía en silencio
  (misma clase de error que «días y medio» en v69).

## 5. Riesgo: «borra la base de datos» por fin es alto

`HIGH_RISK` tenía «borrar la base de datos» pero la orden natural «borra
la base de datos completa ahora» no casaba («borra» ≠ «borrar») y caía a
riesgo medio con tarea `data`. Se añaden las formas `borra\w* … base de
datos/bd`, `elimina\w* todo…` y `borrar todo/toda`: ahora `risk=alto`.

Medido y sin cambios por diseño: `analyze()` sobre 136 000 caracteres
tarda ~250 ms, y las tareas compuestas ya exponen categorías secundarias.

## Verificación

- Sondas v70 antes/después en las cinco áreas (arriba van los números).
- `tests/test_178_v70.py`: 24 tests (memoria 3, verificador 10
  parametrizados, planes 3, offline 7, riesgo 1).
- Suite completa: **1133 passed**; pins históricos intactos (v68 10/10
  top-1 de memoria, formato de respuestas offline con dígitos, grafos de
  planes de versiones previas).
- Sin cambios de catálogo (272/270), DOM (500 ids) ni assets (`?v=65`).
