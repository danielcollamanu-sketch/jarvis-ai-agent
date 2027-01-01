# JARVIS-H 10.7.0 — Mejora integral v63: lote pesado (herramientas, seguridad, robustez)

Fecha de trabajo: 2026-12-31 (según el reloj del entorno).
Base: v62 publicada (`18b6b38`, tag `v62-liviano`).
Suite: **1001 passed, 1 warning** (23 pruebas nuevas en `tests/test_171_v63.py`).

## El encargo

El usuario observó que todo era «muy liviano» y pidió hacerlo más
pesado: «mas herramientas, mejores protocolos de seguridad y un
sistema de ia mas robusto y mas opciones y corrige errores». Se
interpretó «pesado» como más capacidad (herramientas, opciones y
robustez), no como tamaño de fichero. La auditoría previa verificó
qué ids ya existían para no duplicar nada y qué piezas ya eran
roboustas para extenderlas en vez de reinventarlas.

## 14 herramientas nuevas (catálogo 238 → 252; seguras 236 → 250)

Nuevo módulo `core/skills/v63_tools.py`, registrado como las demás
tandas y con sus 14 ids dentro de `SAFE_AGENT_SKILLS`. Siguen
excluidas solo `secure_token` y `task_create`.

- **Seguridad**: `totp_generator` (RFC 6238, SHA-1/256/512, 6-8
  dígitos, periodo y marca temporal configurables; verificado con el
  vector oficial T=59 → 94287082).
- **Red**: `mac_address` (normaliza cualquier formato, unicast/
  multicast, local/broadcast, EUI-64 y pista de fabricante por OUI),
  `transfer_time` («500 MB» a «100 Mbps» → 40 s, con eficiencia).
- **Datos**: `ascii_chart` (barras de texto escaladas al máximo).
- **Finanzas**: `tax_tools` (añadir/quitar IGV/IVA con tasa o preset:
  `peru_igv`, `espana_iva`, `mexico_iva`, `colombia_iva`, `chile_iva`,
  `argentina_iva`), `budget_503020` (clasifica gastos en
  necesidades/deseos/ahorro y los compara con la regla 50/30/20).
- **Física**: `physics_tools` (velocidad, aceleración, fuerza, peso,
  momento, trabajo, energía cinética/potencial, densidad, potencia
  eléctrica/mecánica y presión, despejando el dato que falte).
- **Matemáticas**: `trig_solver` (triángulos rectángulos completos
  desde dos datos), `complex_numbers` (productos, cocientes, módulo,
  argumento y conjugado desde `3+4i`).
- **Educación/Investigación**: `gpa_calculator` (GPA ponderado 4.0
  desde letras A+…F), `citation_format` (APA/MLA con DOI o URL).
- **Texto**: `caesar_codec` (codifica, decodifica y «rompe» por
  fuerza bruta los 25 desplazamientos).
- **Salud**: `heart_rate_zones` (5 zonas Fox/Tanaka + método Karvonen
  si se da el pulso en reposo; estimación, no consejo médico).
- **Utilidades**: `coordinate_convert` (grados decimales ↔
  grados-minutos-segundos con hemisferio).

Las descripciones se ajustaron para no secuestrar la promoción
histórica: «calcula el área y suma estos números» sigue promoviendo
`calculator` y «investiga las novedades actuales de Japón» sigue
promoviendo `web_search` (pineado por `test_80`/`test_119`, verdes).

## Correcciones de errores

- **Aritmética con palabras en el ejecutor**: la ruta agente de
  `calculator` pasaba la expresión cruda al evaluador seguro, así
  que «calcula 6 por 7» fallaba (hueco ya documentado en v62). Ahora
  `_SafeCalculator` normaliza primero el español hablado («por»,
  «más/mas», «menos», «entre», «dividido entre», «elevado a», «al
  cuadrado/cubo», con el verbo inicial opcional): «calcula 10 entre
  4» → 2.5 a través de la API y del agente, no solo del cerebro
  offline. La sintaxis simbólica no cambia.
- **Temperatura sin origen**: «¿cuántos fahrenheit son 212 grados?»
  devolvía `None`; ahora se lee, declarándolo, como Celsius
  (212 °C = 413.6 °F).
- **Contadores visibles**: barrido completo 238 → 252 y 236 → 250 en
  cerebro offline, descripción de la app, interfaz (marquesina,
  contador de bienvenida, buscador) y pines de tests; assets de
  frontend a `?v=62`. El `2.236068` de un test de desviación típica
  (√5) se dejó intacto, como los docstrings históricos.

## Cerebro offline: 5 familias nuevas

`_try_v63_families` (con llamada temprana para que el impuesto no
caiga en el porcentaje genérico): impuesto porcentual con neto y
bruto («impuesto del 18% de 100» → 18 / 118 / 82), decimales → DMS y
DMS → decimales (acepta la normalización `″` → `′′` del propio
cerebro), zonas de frecuencia cardíaca por edad (Tanaka) y
clasificación de una MAC escrita en la pregunta.

## IA más robusta (sin duplicar lo que ya había)

El gestor LLM ya tenía salud por modelo y cortocircuito de
proveedor (60 s fijos). La v63 lo extiende: el enfriamiento ahora
retrocede **60 → 120 → 240 → 300 s** por racha de caídas completas
y se resetea con cualquier éxito (en `chat` y en `chat_stream`).
Nuevo `provider_health()` sin tocar la red: estado, si el circuito
está abierto, segundos restantes y racha de caídas.

## Seguridad y opciones en la API v1

- **Rate limit visible**: chat y jobs devuelven `X-RateLimit-Limit`,
  `-Remaining` y `-Reset`; el 429 lleva `Retry-After` (antes era un
  error seco). `SessionRateLimiter.status()` consulta sin consumir.
- **`GET /api/v1/me`**: dice el tipo de credencial (`api_key`,
  `master_token`, `open_local`) y la huella SHA-256[:12] de la
  clave — nunca la clave misma.
- **`GET /api/v1/health`** incluye el bloque `llm` de salud del
  proveedor; **`GET /api/v1/capabilities`** incluye `options`
  (workers actuales 1..8 y su variable, límite 60/min, si hay claves
  configuradas).
- **Auditoría de rechazos**: un 401 en `/api/v1/*` deja constancia
  en el log solo con la huella (o «sin-clave»), jamás la clave.
- La sesión web conserva token + CSRF intactos (89/89), y la clave
  dedicada sigue leyéndose por petición (rotación sin reinicio).

## Límites honestos

Sin LLM real en el entorno, la salud arranca en `unknown` hasta la
primera llamada; el retroceso se verificó por unidad, no contra un
proveedor caído de verdad. TOTP/GPA/zonas cardíacas/citas son
plantillas estándar verificadas con vectores conocidos, no consejo.
