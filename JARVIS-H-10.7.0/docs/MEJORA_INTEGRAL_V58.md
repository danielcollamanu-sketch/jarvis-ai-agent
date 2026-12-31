# JARVIS-H 10.7.0 — Mejora integral v58: el arreglo de «entre» y el lote exacto 4

Fecha de trabajo: 2026-12-31 (según el reloj del entorno).
Base: v57 publicada (`cb406d8`, tag `v57-liviano`).
Suite: **943 passed, 1 warning** (6 pruebas nuevas en `tests/test_164_v58_exact.py`).

## El bug estrella (confirmado por sonda, vivo desde v46)

«100 entre 4 más 5» respondía `100%4+5 = 5`. Causa: el reemplazo de
operadores con palabras de v46 traducía « entre » a `%` (módulo), así
que «100 entre 4» a secas también daba 0 en vez de 25. En español,
«100 entre 4» es dividir.

Arreglo quirúrgico en `_try_arithmetic`:

- «entre» ahora se traduce a `/` (división), con su precedencia
  correcta vía el evaluador AST existente: «100 entre 4 más 5» → 30.
- La familia de resto ya no depende de ese truco: «el resto de 10
  entre 3» (sin «dividir») tiene manejador propio antes de los
  reemplazos, con la misma redacción que la forma con infinitivo de
  v53. Un pin de `test_152` se actualizó al nuevo formato de resto
  (la cifra, 1, no cambia).
- El imperativo «divide 100 entre 4» sigue respondiendo
  «100 ÷ 4 = 25.» (su manejador acepta `/` y, por compatibilidad, `%`).
- «10 mod 3» y «10 modulo 3» siguen dando «10%3 = 1.».

## Motor offline (huecos de la sonda, todos reproducidos antes)

- Imperativos aritméticos: «suma 12 y 18» → 30, «resta 50 menos 20»
  → 30, «multiplica 6 por 7» → 42.
- `mcd` y `mcm`: «saca el mcd de 12 y 18» → 6; «mcm de 4 y 6» → 12.
  («mcd de 0 y 0» se declara no definido, no se inventa.)
- Primalidad en más frases: «¿es 17 un número primo?» → «El 17 es
  primo.» (antes solo «es primo el 17» / «17 es primo», que siguen).
- Aumentar/reducir en porcentaje: «aumenta 200 en un 15 por ciento»
  → 230; «reduce 50 en un 10%» → 45.
- Porcentaje inverso: «¿50 de 200 es qué porcentaje?» → 25%
  (la forma «qué porcentaje es 50 de 200» ya existía).
- Valor absoluto: «valor absoluto de menos 5» / «de -5» → 5.
- Perímetros de triángulo: equilátero (3×lado) y de tres lados
  dados («lados 3, 4 y 5» → 12). Sin trigonometría falsa.
- Fechas con «en»: «¿en 5 días qué fecha será?» y «¿qué fecha será
  en 3 días?» (días y semanas, en ambos órdenes).
- Extraer dominios: «extrae el dominio de www.google.com» →
  google.com (sin esquema, sin ruta, sin `www.`; TLD alfabético
  exigido para no confundir decimales con dominios). También se
  acepta el artículo «el/la» («extrae el dominio…»), que antes
  hacía fallar la extracción en singular.
- Cuenta atrás con «queda»: «¿cuánto queda para las 18:00?» →
  misma respuesta que con «falta».

## Verificador (afirmaciones falsas que pasaban limpias)

- «Por ciento» escrito: «El 15 por ciento de 200 es 31» → marcado
  (antes la forma exigía el símbolo `%`).
- «El 15% más que 200 es 240» / «10% menos que 50 es 44» → marcados.
- Raíz cúbica: «la raíz cúbica de 27 es 4» → marcado (en v57 solo
  se recomputaba la cuadrada).
- Símbolo raíz: «√16 = 5» → marcado.
- Superíndices: «2² = 5», «3³ es 28» → marcados. Detalle fino: estos
  se buscan sobre el texto crudo, porque quitar acentos (NFKD)
  descompone «²» en «2» y el patrón no vería nada.
- «10 mod 3 es 2» → marcado; «es 1» sigue limpio.
- Números hablados (0–100, con compuestos tipo «treinta y cinco»):
  «Dos mas dos es cinco» y «Tres por cuatro es once» → marcados;
  «Dos mas dos es cuatro» limpio. Cableado en `audit()` como
  `arithmetic_claim_mismatch`, sin duplicar emisiones.

## Assets y pines

`?v=57` → `?v=58` ×4; pines en `test_137/149/160/161/162/163`.

## Lo que sigue igual (sin simular)

Catálogo 191/189, deep pin 1.5.0, DOM de 500 ids y las prohibiciones
de `test_141` intactos. Sin GPU/CUDA, sin LLM real y sin `.pth` de
RVC en este entorno: el hardware real sigue siendo fase siguiente
honesta. «Perfecto» aquí significa: cada pasada cierra huecos
reproducidos por sonda y la suite completa queda en verde.
