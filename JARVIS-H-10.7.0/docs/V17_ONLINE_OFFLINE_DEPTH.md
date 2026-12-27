# v17: herramientas complejas, modo ONLINE/OFFLINE, razonamiento más profundo

Catálogo: **172 skills** (170 seguras). Suite: **591 passed** + 6/6 `.cjs`.
LOC: **38.808**. Auditoría de mutación sobre las 172 skills: **0 crashes**.

## Modo ONLINE / OFFLINE (`core/brain/connectivity.py`)

- Verdad espejo del ejecutor: `web_search` solo funciona con
  `BRAVE_SEARCH_API_KEY` en el entorno; ese es exactamente el criterio.
- Override explícito `JARVIS_MODE`/`JARVIS_CONNECTIVITY_MODE=offline|online`.
  Sin sockets: inspección pura de configuración, sin devolver jamás la clave.
- **Endpoint** `GET /api/connectivity` → `{mode, online, web_search_available,
  forced, provider, reason}`.
- **Procesamiento**: el agente pasa la conectividad a `craft_prompt_profile`;
  en OFFLINE manda la directiva «sin búsqueda web» (sustituye a la de «busca
  primero» en vivo) y el perfil expone `connectivity_mode`.
- **Interfaz**: distintivo `● ONLINE` / `○ OFFLINE` junto al estado de voz, con
  sondeo cada 30 s y tooltip con el motivo.

## Herramientas complejas y diversas (v17, +6)

| Skill | Complejidad |
|---|---|
| `json_schema_generate` | Infiere JSON Schema 2020-12 desde muestras: tipos unificados, `properties`, `required` por intersección, `enum` (≤5 distintos), `minimum/maximum`, `anyOf` |
| `table_pivot` | Agrupación por campo con count/sum/avg/min/max, filas no numéricas toleradas, salida Markdown |
| `text_redact` | Redacción PII en cascada: IBAN y tarjetas **validados por checksum** (mod-97/Luhn) antes que email/URL/IP/teléfono; conteo por tipo y filtro por tipos |
| `log_analyze` | Clúster de firmas normalizadas (fechas/hex/números/citas enmascarados), histograma por nivel, rango temporal |
| `markdown_report_builder` | Documento completo: título, índice con anclas, secciones con cuerpo/viñetas/tablas validadas |
| `regex_explain` | Escáner del patrón token a token en español (escapes, clases, cuantificadores, anclas) + prueba con muestra |

Potencia sobre existentes: `calculator` suma `log2/sinh/cosh/tanh/abs`;
`hash_text` acepta `sha3_256`. Las descripciones v17 pasan la auditoría
anti-secuestro del token `calculator`.

## Razonamiento más profundo (harness)

- **Esfuerzo**: nueva señal «varias preguntas» (≥3 `?` → +0,06) para descomponer.
- **`deep_reasoning` 1.4.0**: campos `assumption_policy` («Supuesto: … y qué lo
  invalidaría») y `cross_check` (doble vía por cifra clave) en el contrato
  profundo; `verification_pass` extrae **supuestos explícitos** por frase
  («supongo que…», «asumiendo…») con bandera consultiva y campo `assumptions`.
- **Cara autónoma**: la prueba de streaming se extendió a chunks progresivos
  (pensando → feliz sin pulsar nada); el barrido de voz de v16 sigue activo.

## Verificación

- `tests/test_121_connectivity_and_depth.py` (12 tests): tabla de verdad de
  conectividad, endpoint real, precedencia OFFLINE > en vivo, batería de
  profundidad (perfiles complejos → tier deep), supuestos, calc/hash.
- `tests/test_122_v17_complex_tools.py` (7 tests) + hints de las 6 skills
  ejecutados por el test de catálogo.
- Re-auditoría de mutación post-v17: **0 crashes** en 172 skills.
- Previsualización: `.venv/bin/python main.py` → `http://127.0.0.1:8000`
  (`/api/skills` = 172; `/api/connectivity` según haya o no clave Brave).
  ZIP completo regenerado en la raíz del repo.
