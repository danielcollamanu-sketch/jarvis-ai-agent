# v14 «al tope»: 12 herramientas nuevas + rendimiento + entrega total

Tanda de mejora integral: catálogo de **157 skills** (155 seguras para el
agente), ranker más rápido, interfaz ampliada y paquete ZIP completo
actualizado (`JARVIS-H-10.7.0-completo.zip`, generado al final de la tanda).

## Nuevas herramientas (`core/skills/v14_tools.py`, deterministas)

| Skill | Qué hace |
|---|---|
| `levenshtein_distance` | Distancia de edición y ratio de similitud entre dos textos |
| `summarize_text` | Resumen extractivo por frecuencia de palabras (ES/EN), con keywords y ratio de compresión |
| `case_convert` | snake/kebab/camel/Pascal/Title/UPPER/lower/swap con plegado de acentos para identificadores |
| `config_parse` | Parsea INI/TOML/YAML y **enmascara** valores de claves secretas (password, token, api_key…) |
| `timezone_convert` | Conversión entre zonas IANA con `zoneinfo` (UTC, offset y DST) |
| `cron_describe` | Explica una expresión cron en español y valida rangos (acepta JAN/MON, rangos, pasos, listas) |
| `xml_pretty` | Formatea XML y reporta etiqueta principal, elementos, atributos y profundidad |
| `log_filter` | Filtra logs por nivel mínimo y palabra clave; conteo por nivel |
| `integer_tools` | Primalidad determinista (Miller-Rabin <2⁶⁴), factorización, primos vecinos, gcd/lcm, factorial, Fibonacci |
| `business_days` | Añade/cuenta días laborables (admite festivos) |
| `markdown_table` | Tabla Markdown GitHub desde JSON, con alineación |
| `json_to_csv` | Lista JSON de objetos → CSV (columnas en orden de aparición) |

Revisión previa de duplicados: ya existían `base64_codec`, `json_path_query`,
`slugify`, `readability_score`, `keyword_extraction`, `data_statistics`,
`csv_analyzer`/`csv_to_json`, `uuid_generator`, `secure_token`,
`html_text_extract` y `text_similarity`; la tanda v14 cubre solo huecos reales.

## Mejoras de rendimiento y ranking

- **Caché de tokens en `rank_skills`**: los términos de cada skill se tokenizan
  una sola vez por proceso (clave = hash del texto completo de la skill, sin
  cambios de comportamiento; verificado con test de estabilidad).
- **Lección del tokenizador**: mapea sinónimos matemáticos («suma», «calcula»,
  «operaciones», «raíz») al token canónico `calculator`. Dos descripciones v14
  («Suma días laborables…», «reporta raíz…») capturaban consultas de cálculo y
  desplazaban a la calculadora por el desempate alfabético. Se reformularon y
  se auditaron las 12: ninguna descripción v14 contiene ya el token `calculator`.

## Interfaz

- Nueva sección **«DATOS Y DEV · V14»** en el Universo de herramientas con 12
  tarjetas directas a las nuevas skills.
- Contadores actualizados a 157 en la página (habilidades, destinos, skills).

## Verificación

- Suite: **545 passed** (`pytest tests/ -q`).
- Frontend: **6/6 `.cjs` verdes**.
- Nuevo `tests/test_118_v14_tools.py` (13 tests): valores conocidos
  (Levenshtein kitten/sitting=3, Carmichael 561 compuesto, Lima→Madrid +6 h en
  invierno, días laborables 24→28 dic 2026, enmascarado en 3 formatos…).

## Previsualización y paquete

```bash
cd JARVIS-H-10.7.0
.venv/bin/python main.py        # http://127.0.0.1:8000
```

ZIP completo del proyecto (456+ archivos, sin `.venv`/`.git`/cachés, sin
secretos) junto a este repositorio: `JARVIS-H-10.7.0-completo.zip`.
