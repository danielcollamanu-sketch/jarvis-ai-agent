# v15 «Perfección»: 9 herramientas pulidas + guardarraíles + cerebro corregido

Catálogo resultante: **166 skills** (164 seguras para el agente). Suite:
**558 passed** + 6/6 `.cjs`. LOC (py/js/html/css): **37.375**.

## Nuevas herramientas (`core/skills/v15_tools.py`)

| Skill | Qué hace |
|---|---|
| `git_log_parse` | Parsea `git log` clásico y `--oneline` (hash, autor, fecha, asunto, decoraciones) |
| `yaml_pretty` | Reformatea YAML con ordenación opcional; reutiliza el enmascarado de secretos de v14 |
| `word_diff` | Diff por palabras: `[-eliminado-]` / `{+insertado+}` con ratio de similitud |
| `sparkline` | Gráfica compacta Unicode desde números, con mín/máx/media |
| `iban_tools` | Valida IBAN: formato, tabla de longitudes por país (37 países) y mod-97; agrupa de 4 en 4 |
| `phone_normalize` | Normaliza a E.164 (acepta `+`, `00` o código por defecto) y valida la forma |
| `binary_codec` | Texto UTF-8 ↔ grupos binarios de 8 bits, con validación estricta |
| `text_wrap` | Ajusta líneas a un ancho conservando párrafos en blanco |
| `moon_phase` | Fase lunar aproximada (época 2000-01-06): edad, iluminación y nombre; marcado `approximate` |

Las descripciones v15 se auditaron contra el tokenizador: ninguna contiene
sinónimos que canonicalicen al token de la calculadora.

## Guardarraíles de regresión (test_119)

- **Tripwire anti-secuestro del ranking**: ningún skill con id alfabéticamente
  anterior a `calculator` puede contener el token canónico de cálculo en su
  texto de ranking (era el bug de `business_days` en v14: «suma»→`calculator`).
- **Consulta matemática en español** (`calcula el área y suma estos números`)
  sigue poniendo `calculator` primera en un registro limpio.
- Hints de las 9 skills nuevas ejecutan (el test de catálogo ya los exige).

## Cerebro: alias de dominios en deep_reasoning (v1.2.0)

`prompt_craft` emite dominios cortos (`code`, `business`) pero los checklists
estaban indexados como `coding`/`planning`: en silencio, **nunca se aplicaban**
para esas tareas. `_domain_checklist` ahora resuelve alias
(`code→coding`, `business→planning`). Además, tres ítems nuevos enlazan los
checklists con las herramientas recientes: secretos enmascarados en coding
(`config_parse`), zonas/días laborables en data (`timezone_convert`,
`business_days`) y detección visual de outliers en math (`sparkline`).

## Interfaz

- Nueva sección **«PERFECCIÓN · V15»** con 9 tarjetas en el Universo de
  herramientas; contadores de la página a 166.

## Verificación y entrega

- **558 passed** + 6/6 `.cjs`; nuevo `tests/test_119_v15_tools.py` (13 tests:
  ambos formatos de git log, IBAN real ES91…, E.164 ES/PE, luna nueva/llena de
  referencia, alias de dominios…).
- Previsualización: `.venv/bin/python main.py` → `http://127.0.0.1:8000`
  (`/api/skills` = 166).
- ZIP completo regenerado en la raíz del repo: `JARVIS-H-10.7.0-completo.zip`
  (sin `.venv`/`.git`/cachés, sin secretos).
