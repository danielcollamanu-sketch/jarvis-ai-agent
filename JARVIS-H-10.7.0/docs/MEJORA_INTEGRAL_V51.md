# JARVIS-H v51 — Mejora integral y corrección de errores

Pasada completa activada por «mejoralo y corrige errores, mejora todo el
programa»: auditoría ejecutando todo el proyecto y correcciones solo
donde la evidencia confirmó huecos reales.

## Auditoría (con evidencia, antes de tocar nada)

- **pyflakes limpio** en todo el árbol; **node --check** en los 5 JS y
  **7/7 `.cjs`** del frontend en verde; **doctor** honesto (9 ok ·
  2 avisos · 0 errores: sin Ollama en este entorno, modo degradado).
- **CSRF por handler: 89/89** rutas mutantes con `require_csrf`.
- **Cruce JS↔DOM**: 0 ids usados ausentes (la red de `test_154` sigue
  verde; el bug del iframe de v48 no ha vuelto).
- **Barrido de las 191 skills**: 187 directas OK; las 4 restantes son
  degradaciones correctas ya conocidas (monitor/gestor sin inyectar en
  el barrido — verificadas con las dependencias reales en v48 — y
  `web_search` sin `BRAVE_SEARCH_API_KEY`). **191/191 dignas**.
- **HTTP** (TestClient con lifespan): `HEAD /` 200, 404 correcto, 403
  sin token, 422 ante JSON roto (nunca 500), `/api/self/status` con
  `routing` y `conscious: False`, `/api/skills` = 191.
- **Verificador**: suma/porcentaje/día/hora buenos y malos correctos en
  ambas direcciones — **excepto** un hueco real (abajo).
- **Texto obsoleto**: la página de descarga decía «184 herramientas»
  (reales: 191; corregido). Los conteos de docs históricas describen
  su época y no se reescriben.

## Errores corregidos

- **El verificador no cazaba afirmaciones aritméticas entre paréntesis**
  («La suma es 7 (3 + 4 = 8)»): la primera coincidencia de la regex se
  tragaba la afirmación real y, al no parsear, se saltaba todo. Ahora
  se reescanea desde la posición siguiente ante una expresión no
  válida, así la afirmación interior se audita. Verificado en ambas
  direcciones y sin falsos positivos en texto normal.

## Mejoras del modo local (sin modelo), todas exactas

Familias nuevas que antes devolvían silencio (solo se afirma lo
calculable; lo demás sigue degradando con honestidad):

- **Estadística y sumas**: media/promedio de una lista y suma de un
  rango («suma del 1 al 100» = 5050).
- **Teoría de números**: máximo común divisor y mínimo común múltiplo.
- **Raíces enésimas**: «raíz cuarta de 16», «raíz 5 de 32» (las
  cuadrada/cúbica de v46 quedan intactas; resto par de negativo →
  explicación honesta de no-real).
- **Fracción de una cantidad** («1/3 de 90») y **factores encadenados**
  («el doble de la mitad de 40»).
- **Logaritmos** (base 10 por defecto, natural y «en base N», con
  dominio explicado) y **trigonometría en grados** (seno/coseno;
  tangente de 90° → «no está definida»).
- **Geometría**: área y volumen de la esfera, área del cubo e
  hipotenusa de un triángulo rectángulo.
- **Fechas**: «dentro de una semana / hace dos semanas» (palabras y
  número) y **cuenta atrás genérica** para cualquier fecha escrita
  («¿cuántos días faltan para el 31 de diciembre?»).
- **Descuento con el precio primero**: «cuesta 80 con un 10% de
  descuento» y «con un descuento del 10%» dan el precio final (72).
- **Alias de ciudades**: Tokyo y Pekín/Beijing ya resuelven (antes: «no
  tengo la zona»), con la misma honestidad si la ciudad no está.
- **Divisas**: negativa honesta y específica — sin tipos de cambio en
  modo local, jamás se inventa una tasa.

## Verificación

- Suite completa: **894 passed** (888 de v50 + 6 de
  `tests/test_157_v51_integral.py`). Assets `?v=51`.
- Instalación limpia desde el ZIP v51: 191 skills (189 agent-safe), sin
  bases de datos, MANIFEST completo verificable.
- Lo que exige hardware real del usuario (CUDA/RVC, Playwright en
  escritorio real, `.pth` propios) sigue siendo fase siguiente
  declarada, nunca simulado.
