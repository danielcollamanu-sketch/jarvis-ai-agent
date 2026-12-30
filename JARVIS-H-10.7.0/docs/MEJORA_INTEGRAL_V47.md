# v47 — Segunda pasada integral («mejoralo» otra vez)

La instrucción permanente «mejoralo» (registrada en `IA.md`) se aplicó de
nuevo: auditoría completa buscando lo que la v46 no tocó, con sondas reales
antes de cambiar nada.

## Hallazgos de la auditoría (con evidencia)

- **La raíz no aceptaba `HEAD`** — `curl -I /` devolvía **405** (visible en
  los logs de la preview). Correctitud HTTP básica rota para cualquier
  health-checker estándar.
- **«¿Qué hora es en Tokio?» ignoraba la ciudad** y respondía la hora
  local sin decirlo. En el sandbox, Londres y Lima daban la misma hora.
- **Geometría y descuentos en silencio** (`None`): área de un círculo,
  perímetro de un cuadrado, «20 % de descuento de 150»…
- **El verificador no contrastaba afirmaciones temporales**: «Hoy es
  martes» (siendo otro día), «Hoy es 1 de enero de 1999» o «Son las 03:00»
  pasaban sin ningún aviso.
- **`get_facts` devolvía irrelevantes**: preguntar «qué sabes sobre el
  cielo» ponía primero un hecho de recetas — coincidía con la stopword
  «sobre» y tenía más confianza. La búsqueda híbrida sí filtraba
  stopwords; `get_facts` no, y la lista vivía inline en un solo sitio.
- **`remember_explicit_message` deduplicaba solo texto exacto** (sin la
  clave normalizada que `add_fact` recibió en la v46).
- **`CHANGELOG.md` seguía en la línea base** («461 pruebas») sin rastro de
  las v39–v46: la única historia viva era `IA.md`.

## Verificado y NO tocado (ya estaba bien)

- Cabeceras de seguridad completas: CSP estricta (`default-src 'self'`,
  `object-src 'none'`, `frame-ancestors 'self'`), `nosniff`,
  `referrer-policy`, `X-Frame-Options` — bajo el middleware de la v21.
- `pip check` limpio; arranque del backend ≈ 1,2 s (importar
  `backend.main`); subida de archivos con tope de 30 MB y confinamiento en
  el servicio (`tools/file_imports.py`); sin `console.log` residuales.

## Mejoras aplicadas (cada una con test)

### Backend (`backend/main.py`)
- La raíz se registra con `methods=["GET", "HEAD"]` vía `api_route`:
  `HEAD /` responde 200 con cabeceras y sin cuerpo.

### Modo local (`core/brain/offline_fallback.py`)
- **Hora en ciudades** (`_try_city_time`, zoneinfo): 16 zonas (Londres,
  Madrid, Tokio, Nueva York, Lima, Bogotá, Santiago, Buenos Aires,
  Ciudad de México, Sídney, UTC…). La frase más larga gana («ciudad de
  mexico» antes que «mexico»); si la ciudad no está en la lista, lo dice
  en vez de fingir la hora local; si falta la base tz en el equipo, lo
  declara. «Hora en 5 horas» (futuro relativo) sigue funcionando.
- **Geometría** (`_try_geometry`): área/circunferencia de círculo,
  área/perímetro/diagonal de cuadrado, área/perímetro de rectángulo,
  área de triángulo y volumen de cubo (base × altura, «de radio/lado N»).
- **Descuentos**: «20 % de descuento de 150», «descuento del 20 % en 150»
  y «precio con 15 % de descuento» responden con el importe **y** el
  precio final.

### Verificación independiente (`core/brain/verification.py`)
- **`_temporal_claims_mismatch`**: recomputa contra el reloj real las
  afirmaciones «hoy es <día de semana>», «hoy es <d> de <mes> de <año>»
  y «son las <HH:MM>» (tolerancia de 2 minutos por latencia). Avisos:
  `weekday_claim_mismatch`, `date_claim_mismatch`,
  `time_claim_mismatch`, registrados en `independent_checks` como
  `temporal_recompute`. Solo se activan con la redacción presente-tensa
  («hoy es…», «son las…»), no con menciones históricas.

### Memoria (`core/memory/memory_engine.py`)
- **Lista única de stopwords** a nivel de módulo (`_STOPWORDS`, con
  «sabes» y «dime» añadidas) usada por `get_facts` y por
  `search_relevant_memories`: misma regla en toda la búsqueda local.
- **Clave de deduplicación compartida** (`_fact_key`): `remember_explicit_message`
  deduplica variantes normalizadas como `add_fact` (antes solo texto
  exacto en minúsculas).

### Interfaz y documentación
- **Skip-link** «Saltar al cuadro de escribir» (`#user-input`), oculto
  hasta recibir foco: el DOM pasa a **486 ids** (conteo actualizado en
  `tests/test_144_v38_layout.py`).
- **`CHANGELOG.md`** abre con las actualizaciones posteriores a la 10.7.0
  (v39→v47 resumidas) y apunta a `VALIDATION.txt` como validación vigente.

## Pruebas
`tests/test_153_v47_second_pass.py` (11 tests: ciudades con hora esperada
computada vía zoneinfo en el propio test, geometría exacta, descuentos,
temporal recomputado con día/hora dinámicos, stopwords, dedup de
remember, ruta HEAD en la tabla real de rutas, skip-link y CHANGELOG).
Suite completa: ver `VALIDATION.txt` (873 passed). Assets en `?v=47`.

## Límites honestos (sin cambios)
CUDA/RVC operativo, Playwright/escritorio real y modelos `.pth` propios
siguen siendo fase siguiente con el PC del usuario. Nada simulado.
