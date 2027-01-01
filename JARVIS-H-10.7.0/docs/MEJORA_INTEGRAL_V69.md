# JARVIS-H 10.7.0 — Mejora integral v69: potencia de IA (aprendizaje, enrutado, planes)

Solo cerebro/procesamiento: sin frontend, sin skills nuevas y sin bump de
assets. Catálogo intacto (272 herramientas, 270 seguras), DOM 500 ids,
assets `?v=65`. Suite: **1109 passed** (`tests/test_177_v69.py`, 25 tests).

Todo nació de una sonda medida antes de tocar código (batería de 20 frases
declarativas, 23 de clasificación, 9 variantes de JSON de plan, 12 preguntas
offline de segundo nivel): solo se corrigió lo que la sonda demostró roto.

## 1. Aprendizaje declarativo de memoria (v65 → segunda oleada)

`MemoryEngine.learn_from_message` aprendía 6 tipos de dato. La sonda mostró
14 frases declarativas frecuentes que se perdían. Se añaden patrones
acotados con las mismas guardas de v65 (primera persona, valor corto,
confianza 0.6, red anti-secretos de `add_fact`):

- Mascota y familiar: «mi perro se llama Rocky» → «La mascota del usuario
  (perro) se llama Rocky»; «mi hermana se llama Marta» → «La hermana del
  usuario se llama Marta» (artículo por la palabra familiar).
- Trabajo en sitio: «trabajo en una municipalidad de Lima».
- Estudios: «estudio medicina en la universidad», «soy estudiante de
  derecho».
- Gustos y aversiones: «me gusta mucho el fútbol» (con guarda de negación:
  «no me gusta…» ya no se registra como gusto), «odio las arañas» →
  «El usuario detesta las arañas».
- Cumpleaños: «mi cumpleaños es el 12 de agosto».
- Contacto: «mi correo es ana@example.com» (solo si el usuario lo declara;
  los secretos tipo `api_key=` siguen rechazados, pin de v65 intacto).
- Cuerpo: «mido 1.80» / «peso 70 kilos» con rangos plausibles y unidades
  (m/cm, kg/g normalizados).
- Familia: «tengo una hija de 8 años»; estado civil declarado («estoy
  casado»); metas («quiero aprender japonés»).
- Ciudad: «vivo cerca de Miraflores» junto al «vivo en» existente.

Regresión corregida de paso: «soy de Arequipa pero vivo en Lima» guardaba
«es de Arequipa pero vivo en Lima» (la frase entera). `_clean` ahora corta
en «pero…» y también ante «y estudio/quiero», así que cada cláusula aprende
su hecho limpio. Los episodios («hoy fui al mercado…») siguen sin guardarse:
esto es memoria declarativa, no un diario.

Resultado de sonda: 19/20 frases declarativas aprendidas (la restante,
nombre de familiar, se añadió en la misma tanda → 20/20).

## 2. Clasificador cognitivo: tres señales que faltaban

`CognitiveEngine._classify` mandaba a `quick` (ruta mínima) peticiones que
merecen modelo completo. Tres boosts aditivos, solo con disparadores
inequívocos:

- Creativo: `poema/poesía/poem/poetry/joke/chiste/verso/rima` →
  «escribe un poema sobre la luna» y «write a poem about the moon» ahora
  clasifican `creative` (antes `quick`): el patrón creative exigía
  «escribe una historia» literal.
- Estudio/álgebra: `ecuación/inecuación/despeja/logaritmo/…` suman a study
  (y un poco a reasoning): «resuelve la ecuación 2x + 3 = 11» → `study`.
- Explicación: `explica/describe/enseña` + `cómo funciona/por qué/qué es`
  suman 1.5 a study: «Explica cómo funciona la fotosíntesis paso a paso»
  dejó de ganar `planning` por la coletilla «paso a paso» (el plan de viaje
  sigue siendo `planning`; no hay pins en conflicto, verificado por grep y
  por la suite).

Sin cambios: «¿cuál es la capital de Japón?» sigue `quick`, el código sigue
`coding`, los saludos siguen `quick` con confianza 0.96.

## 3. Parseo de planes: tolerante sin relajar guardas

`LLMManager._parse_plan_json` solo aceptaba el JSON desnudo o con fence
ocupando todo el texto. Un modelo que responde «¡Claro! Aquí tienes el
plan: {...} Espero que sirva» perdía el plan entero y gastaba la única
reparación permitida. Ahora se prueban candidatos en orden de confianza:

1. el bloque ```json``` (esté donde esté), 2. el texto completo,
3. del primer `{` al último `}` (prosa envolvente).

Y como último recurso, las comas finales (`…,}` / `…,]`) se reparan antes
de revalidar. Las guardas duras NO se tocan: claves duplicadas, constantes
inválidas (`NaN`/`Infinity`), límite de 30 000 caracteres y validación
`TaskGraph.build` (dependencias, ciclos, máximo 16) siguen rechazando igual.
El JSON truncado y las comillas simples siguen siendo `None` (eso lo cubre
el prompt de reparación acotada de `plan_task_graph`, no un parser laxo).

Sonda: pelado ✓, fence ✓, prosa ✓, prosa+fence ✓, comas finales ✓;
duplicados ✗, NaN ✗, truncado ✗, comillas simples ✗ (como debe ser).

## 4. Offline de segundo nivel: 6 familias nuevas y un error corregido

Medido en silencio antes; ahora responden con cálculo verificado:

- **Álgebra lineal**: «despeja x: 2x + 3 = 11» → x = 4; inecuaciones con
  volteo de signo al dividir por negativo («3x − 5 > 10» → x > 5). Parser
  de lados que exige términos lineales completos («2x3» no se interpreta
  como 2x + 3) y verifica la solución por sustitución antes de responder.
- **Propina**: «la cuenta es 250 y dejo el 15% de propina» → 37.5 y total
  287.5.
- **IVA incluido**: «precio con IVA 18% incluido de 200» extrae impuesto
  (30.51) y base (169.49) en vez de sumar un 18% encima.
- **Trabajo inverso**: «4 trabajadores tardan 6 días, ¿8?» → 3 días.
- **Meta**: «¿cuánto falta para los 100 si tengo 67?» → 33 (y dice si ya
  superas la meta).
- **Meses con año**: «entre enero de 2020 y marzo de 2022» → 26 meses (la
  familia v53 solo conocía nombres de mes sin año); y «¿qué edad tendré en
  2035 si nací en 1998?» por fin entra en `_try_age_at_date` (tendré/
  cumpliré no estaban en las formas v61).

Error silencioso corregido: «¿cuántas horas son 2 días y medio?» respondía
48 horas (ignoraba el medio). `_try_units` normaliza «N días/semanas/horas
y medio» a N.5 antes de convertir → 60 horas.

Velocidad del verificador medida y sin cambios (no era el problema):
`audit()` sobre un borrador de 5 040 caracteres con claims densos tarda
~45 ms.

## Verificación

- Sonda v69 antes/después en las cuatro áreas (esta guía resume los números).
- `tests/test_177_v69.py`: 25 tests (aprendizaje 7, clasificación 4, planes
  9 parametrizados, offline 5).
- Suite completa: **1109 passed**. Pins históricos intactos: aprendizaje
  exacto de v65 (saludo vacío, `api_key` fuera), clasificación de
  regresión, respuestas offline previas.
- Sin cambios de catálogo (272/270), DOM (500 ids) ni assets (`?v=65`).
