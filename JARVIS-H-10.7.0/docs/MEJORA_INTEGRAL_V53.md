# JARVIS-H v53 — Continúa la mejora integral (lote 2)

Nueva pasada buscando huecos con sondas frescas en todas las capas. Solo
se corrigió/amplió lo confirmado con evidencia; lo que ya estaba bien
(HTTP 403/422 correctos, CSRF, skills) se verificó y no se tocó.

## Errores reales corregidos al sondear

- **«¿Cuántos segundos hay en 2 horas?» respondía la hora del reloj**:
  el manejador de hora futura secuestraba la pregunta de conversión.
  Ahora las preguntas «cuántos segundos/minutos/horas hay en…» son
  conversiones (7200 segundos) y el reloj solo responde a «¿qué hora
  será dentro de…?».
- **Porcentajes encadenados mal calculados**: «el 10% de 50 más el 10%
  de 50» respondía 55 (un patrón «50 más el 10%» ignoraba la primera
  cláusula). Ahora hay manejador propio (10) para suma/resta de dos
  «% de» encadenados.
- **«El resto de dividir 17 entre 5» devolvía silencio**: los
  reemplazos de operadores deformaban la frase antes de evaluarla.
  Manejador específico previo a los reemplazos (respuesta 2, con cero
  honesto); la forma corta «resto de 10 entre 3» conserva su formato
  fijado por test.
- **«5!» era inalcanzable**: `_normalize` borraba toda «!» como
  puntuación. Ahora conserva la «!» tras dígito (factorial); una
  expresión mixta como «5! + 3» ya no se calcula como 5+3 a secas:
  cae con honestidad en vez de dar un número equivocado.

## Modo local: lote 2 de familias exactas

- **Factorial** («factorial de 5», «5!») con límite sensato (≤1000) y
  **producto de un rango** («producto del 1 al 5» = 120; rangos enormes
  se declaran tal cual, sin inventar dígitos).
- **Suma de pares/impares** de un rango por serie aritmética.
- **Números romanos** en ambos sentidos (solo forma canónica: «iiii»
  no se acepta como número; rango 1–3999 declarado).
- **Bases**: decimal→binario y →hexadecimal; binario→decimal validado.
- **Potencias con nombre** («2 al cuadrado», «3 al cubo») y **vecinos**
  («número siguiente/anterior a 41»).
- **Imperativo «divide 100 entre 4»** = 25 (el infinitivo «dividir…»
  sigue siendo resto en contexto «resto de», como fijó v46).
- **«¿Cuánto queda de 100 si gasto 35?»** y conteo con
  **billetes/monedas** («3 billetes de 20 y 2 monedas de 5» = 70).
- **Redondeo escolar** («redondea 2,567 a 2 decimales» = 2.57, mitad
  hacia arriba vía `Decimal`, no el bancario de Python).
- **Unidades nuevas**: centímetros/milímetros, pulgadas, pies,
  galones (EE. UU.) y segundos — con «cuántos segundos hay en…».
- **Geometría**: diámetro del círculo y área del triángulo equilátero.
- **«¿Cuántos meses hay entre enero y junio?»** = 5.

## Verificador: lote 2

- **Coma decimal española** en afirmaciones («2,5 + 2,5 = 6» ya se
  caza; antes la coma rompía la expresión y escapaba).
- **Resto con palabra** («17 mod 5 = 3» ya se caza y se compara con la
  misma semántica de módulo del modo local).
- **Porcentaje inverso** («50 es el 20% de 200» ya se caza; antes solo
  se auditaba la forma «X% de Y es Z»). Todo en ambas direcciones con
  casos correctos limpios y sin falsos positivos en texto normal.

## Frontend: más terminal

- **Historial del prompt con ↑/↓** (estilo shell): repite lo enviado,
  sin duplicados consecutivos; al final vuelve a vacío.
- **Ctrl+L limpia la conversación visible** (con confirmación; la
  memoria y el registro no se tocan), documentado en la ayuda de
  atajos junto al historial.

## Verificación

- Suite completa: **909 passed** (901 de v52 + 8 de
  `tests/test_159_v53_more.py`). Assets `?v=53`.
- Instalación limpia desde el ZIP v53: 191 skills (189 agent-safe), sin
  bases de datos, MANIFEST completo verificable.
- `CHANGELOG.md` al día: título v39→v53 con viñeta v53.
