# Mejora integral v67 — «potencia»: cerebro que elige mejor y responde más

Alcance fijado por el usuario: **solo potencia y procesamiento de la IA**.
Sin interfaz nueva, sin skills nuevas (catálogo intacto: 272/270), sin
tocar assets (`?v=65`). Todo el cambio está en el ranking de
habilidades, el cerebro offline, el estimador de complejidad y la
precisión numérica de temperaturas.

Método: batería de sondas antes/después (23 consultas de ranking en
español, 20 preguntas offline, 10 mensajes de complejidad). Cada
corrección nace de un fallo medido, no de una intuición.

## 1. Ranking de habilidades v67 (`core/skills/registry.py`)

Antes: solape de tokens sin ponderar (`|∩|/|consulta|`). Los tokens
genéricos («texto», «datos»→data) empataban con los raros y decidía el
prior de calidad → `calculator` (323 usos) salía primera incluso para
«crea una contraseña segura». Medido: **7/16 top-1** en las consultas
de la batería que sí tienen skill correcta en el catálogo.

Ahora, tres capas deterministas (sin red, sin modelo):

- **Stemming español ligero** (`_stem_token`, aplicado a ambos lados):
  plurales y vocal final en palabras largas (`usadas→usad`,
  `texto→text` — casa con el inglés de los ids) + plegado de acentos
  (`dirección ≡ direccion`).
- **Expansiones de intención** medidas en las sondas: `contraseña→
  password`, `temporizador/cronómetro→timer`, `usada/uso→usage`,
  `resumen/resume→summarize`, `horaria→hora`, `proyecto→project`,
  `hexadecimal/octal/binario→base`, `dominio→direccion`.
- **Relevancia ponderada por campo + IDF**: peso por campo (id completo
  3.0, partes del id 1.8, nombre 2.0, categoría 1.25, descripción 1.0,
  hint 0.6) multiplicado por IDF `ln((N+1)/(df+1))+1` sobre el catálogo.
  Los tokens ubicuos dejan de secuestrar; los raros mandan. La
  relevancia cruda ya no se recorta a 1.0 (borraba la diferencia entre
  «casa todo» y «casa casi todo») y el score la comprime con
  `raw/(1+raw/2)` para no saturar a 1.0 en familias (`*_calculator`).
  Bonus de dominio nuevo: intención de actualidad/web → categoría
  Investigación (desempata `web_search` de `knowledge_search`, que
  empataban a 0.8124 exactos). Las URLs literales de la consulta ya no
  puntúan (son datos, no intención).

Resultado medido: **14/16 top-1** (las dos restantes: «resume el texto»
elige `text_sections` con `summarize_text` segunda a 0.02, y «calcula
el promedio» prefiere el especialista `gpa_calculator` — ambos
defendibles). Los pins históricos se mantienen: `web_search` en
consultas de investigación (test_80), `calculator` en matemáticas
(test_119/173), auditoría de videojuegos (test_102) y el invariante
estructural anti-secuestro de `calculator` (test_119) — la expansión
`calculadora→calculator` se retiró expresamente porque lo rompía.

## 2. Cerebro offline (`core/brain/offline_fallback.py`)

Quince huecos exactos cerrados (antes: silencio → sin modelo, solo
salía el aviso de instalación). Cobertura en la batería: **5/20 → 20/20**.

- **Listas**: ordenar números/palabras (ascendente, descendente,
  alfabético), mayor/menor de una lista explícita, eliminar duplicados
  conservando el orden. Sin lista explícita: silencio honesto.
- **Divisores**: conteo y lista (con truncación declarada si son >25;
  el 0 con su respuesta matemáticamente honesta: infinitos).
- **Primo siguiente/anterior** a N (búsqueda acotada, división de prueba).
- **Palabra**: conteo de letras (palabra o frase) y palíndromos
  («reconocer» sí, con el reverso mostrado si no).
- **Media ponderada** con desglose término a término y guarda de
  suma de pesos cero.
- **Duración entre dos horas** («entre las 9:15 y las 17:45» → 8 h 30
  min; si cruza medianoche se declara).
- **Años entre años** («entre 1990 y 2026» → 36), **problema de compra**
  («3 cuadernos a 4 soles cada uno» → 12 soles, con patrón estricto).
- **Residuo explícito** («divide 100 entre 8 y dime el residuo» → cociente
  y resto; entre cero se explica). Los formatos pinneados anteriores
  («el resto de 10 entre 3» = 1) no cambian.
- **Unidades con número en palabra** y `semana` como unidad
  («¿cuántos segundos hay en una semana?» → 604800).
- **Vocales** con el fraseo natural («¿cuántas vocales tiene la
  frase…?»), además del «cuenta las vocales de…» existente.
- **Resumen extractivo de una frase** sobre el texto crudo (con
  acentos): elige la frase real más representativa por frecuencia; no
  genera texto. Solo con dos puntos explícitos —«Resume el capítulo 4
  de un libro que no te doy» sigue en silencio honesto (pin test_132:
  sin payload no hay resumen).
- **Temperaturas a 2 decimales** half-up («72 °F = 22.22 °C», antes
  `22.222222`); los pins enteros (100 °C = 212 °F) no cambian.

## 3. Complejidad para enrutado (`core/brain/llm_manager.py`)

Marcadores nuevos de pregunta profunda corta («explica cómo…», «por
qué», «diferencia entre», «cómo funciona», «pros y contras»…) y sinergia
con ≥3 aciertos. «Explica cómo funciona la computación cuántica»
0.05 → 0.29; «¿Por qué el cielo es azul?» 0.03 → 0.15; «hola» sigue en
~0 y el pin de complejidad >0.35 de test_151 se mantiene.

## Verificación

- Suite completa: **1054 passed** (`test_175_v67`, 10 tests: pins de
  ranking, las 9 sondas corregidas, stemming, familias offline exactas,
  regresiones pinneadas, resumen y complejidad).
- Velocidad sin cambios: ranking 6.6 ms/consulta (índice IDF cacheado),
  offline 0.2 ms.
- Invariantes intactos: catálogo 272/270, DOM 500 ids, assets `?v=65`,
  pin profundo 1.5.0, sesión web token+CSRF. Sin LLM real los números
  son del motor local — se declara, no se simula.
