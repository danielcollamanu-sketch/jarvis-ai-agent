# JARVIS-H 10.7.0 — Mejora integral v64: robustez total (código, API y cerebro)

Fecha de trabajo: 2026-12-31 (según el reloj del entorno).
Base: v63 publicada (`ea2cc96`, tag `v63-liviano`).
Suite: **1025 passed, 1 warning** (24 pruebas nuevas en `tests/test_172_v64.py`).

## El encargo

«Sigue mejorándolo todo: incluye mejorar y extender todo el código
haciéndolo más robusto y más complejo y diverso». La auditoría previa
descartó ids duplicados (ya existían `haversine_distance`,
`isbn_tools`, la familia `regex_*`, `readability_score`,
`keyword_extraction`, `iban_tools`, `luhn_check`…) y confirmó que
`PersistentJobQueue.cancel()` ya existía en la capa de datos: faltaba
exponerlo y endurecer el resto.

## 15 herramientas nuevas (252 → 267; seguras 250 → 265)

`core/skills/v64_tools.py`, las 15 dentro de `SAFE_AGENT_SKILLS`
(siguen excluidas solo `secure_token` y `task_create`):

- **Datos**: `outlier_detect` (IQR de Tukey moderado/extremo + z),
  `percentile_rank` (rango percentil con empates a medias o valor a
  percentil).
- **Ciencia/Física**: `ideal_gas_law` (P·V=n·R·T en kPa/L/°C,
  despeja cualquier variable), `decibel_convert` (ganancia ↔
  relación en potencia/tensión y suma de fuentes),
  `earthquake_energy` (magnitud → julios y equivalente TNT).
- **Música**: `note_frequency` (nota C#4/Bb3 o solfeo La4 → Hz/MIDI;
  frecuencia → nota más cercana con cents de desviación).
- **Salud/Deporte**: `sleep_cycles` (horas de acostarse/despertar
  por ciclos completos), `race_pace` (distancia/tiempo/ritmo + Riegel).
- **Finanzas**: `roi_calculator` (ROI, múltiplo y CAGR),
  `unit_price_compare` (precio por kg/litro/unidad por familia).
- **Productividad**: `eisenhower_matrix` (hacer/programar/delegar/
  eliminar), `interval_timer` (cronología trabajo/descanso).
- **Meteorología**: `beaufort_wind` (m/s o km/h → fuerza 0-12),
  `dew_point` (Magnus + sensación).
- **Educación**: `grade_curve` (sumar puntos, media objetivo o raíz
  cuadrada, con antes/después y aprobados).

Verificado que ninguna secuestra la promoción histórica
(`calculator`/`web_search`, pines de `test_80`/`test_119`).

## Código más robusto (no solo más skills)

- **Cortocircuito semiabierto**: al expirar el enfriamiento tras
  una caída, la siguiente llamada es una sonda de un intento por
  modelo (sin reintentos); si falla, la racha sube y el enfriamiento
  crece; si acierta, se resetea. `provider_health()` añade
  `half_open_ready`. Aplicado en `chat()` (la sonda queda definida
  también en `chat_stream`).
- **Backoff con jitter**: los reintentos ya no duermen intervalos
  exactos (±15 % aleatorio) para no sincronizar tormentas. El pin
  de `test_104` se actualizó a la nueva garantía (un sleep ≈ base).
- **Enfriamiento configurable**: `JARVIS_DOWN_COOLDOWN_MAX` (defecto
  300 s, límites 60..3600; valores inválidos caen al defecto), y
  anunciado en `/capabilities` → `options`.
- **Jobs completos en la API**: `GET /api/v1/jobs?status=&limit=`
  lista y `DELETE /api/v1/jobs/{id}` cancela (en cola → `cancelled`;
  en ejecución → marca `cancel_requested` sin fingir matar el hilo;
  terminado → 409-equivalente 400; desconocido → 404), sobre el
  `cancel()` que ya existía en la cola.
- **Cabeceras de seguridad**: toda respuesta v1 lleva
  `X-Content-Type-Options: nosniff` y `Cache-Control: no-store`.
- **Salud con cola**: `/health` incluye `queued`/`running` del pool.

## Calculadora y cerebro offline, otra vuelta

La ruta agente quitaba el verbo y dejaba el artículo («la raiz
cuadrada de 81» fallaba en vivo): el normalizador ahora tolera el
artículo inicial y entiende «raíz cuadrada/cúbica de N», «cuadrado/
cubo de N» y «percentil P de <datos>» (nueva función `percentile`
del evaluador seguro, con nargs acotado a 2..101 solo para ella; el
resto sigue a 1-2 argumentos). Verificado en vivo:
«calcula la raiz cuadrada de 81» → 9 y «cuanto es el percentil 90
de 1..10» → 9.1 por `/api/v1/chat`. Offline: «cuantos grados/
radianes son…» en ambos sentidos, «212 fahrenheit a grados» →
100 °C declarado, y la misma frase de percentil (antes `None`).

## Conteos y assets

Barrido 252 → 267 / 250 → 265 (cerebro offline, descripción,
interfaz y pines) y assets a `?v=63`; DOM sigue en 500 ids y la
sesión web conserva token + CSRF. Nota operativa: con la preview
viva, su proceso mantiene abierta la BD de jobs y los tests de API
fallan por contención — parar la preview antes de la suite (patrón
ya conocido, revalidado aquí).

## Límites honestos

La sonda semiabierta y el jitter se verificaron por unidad y por la
suite (incl. `test_134` de resiliencia); sin LLM real no hay
validación contra un proveedor caído de verdad. La cancelación de
un trabajo en ejecución no mata el cálculo en curso (Python no lo
hace de forma segura): queda marcado y registrado, y el resultado
se conserva tal cual terminó.
