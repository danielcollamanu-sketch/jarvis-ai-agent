# Entrega completa + herramientas v13 (estilo Opus 5.5)

Esta iteración entrega dos cosas: (1) la **previsualización en vivo** y el
**paquete completo de archivos de la IA** (ZIP), y (2) una tanda v13 de
herramientas de programador al estilo de los modelos frontera (Claude Opus 5.5
como referencia de comportamiento), duplicadas y perfeccionadas en JARVIS-H.

## Previsualización

El servidor local de JARVIS-H 10.7.0 se levanta con:

```bash
cd JARVIS-H-10.7.0
.venv/bin/python main.py        # http://127.0.0.1:8000
```

y se verifica con `/api/health`, `/api/skills` y la página principal.

## Paquete completo (`JARVIS-H-10.7.0-completo.zip`)

ZIP con **todos los archivos del proyecto** (código, frontend, assets,
configuración, tests y documentación), excluyendo únicamente lo regenerable:
el entorno virtual `.venv`, el historial `.git` y las cachés `__pycache__`.
Sin secretos: no hay `.env` y `config/config.yaml` no contiene claves.

## Novedades v13

- **8 herramientas coder nuevas** (`core/skills/coder_tools.py`), todas
  deterministas y seguras: `git_diff_parse` (resumen de unified diffs),
  `jwt_decode` (decodifica header/payload, **enmascara la firma y advierte que
  no verifica** — nunca finge validación), `sql_query_builder` (identificadores
  y operadores validados, parámetros `%s`, listas `IN`, ORDER/LIMIT),
  `env_file_audit` (audita `.env` **enmascarando valores**: duplicados,
  vacíos, secretos cortos, líneas malformadas), `function_extract` (extrae una
  función Python por AST o JS por llaves), `http_status_info`, `uuid_parse`
  (incluye timestamp de UUIDv1) y `markdown_to_text`.
- **Catálogo: 145 skills** en el registro; **143** en `SAFE_AGENT_SKILLS`.
- **Autocrítica cableada**: `verification_pass` de `deep_reasoning.py` ahora se
  ejecuta en `agent.py` solo en el nivel profundo, alimentado por el conteo de
  citas del grounding; queda en el evento `end` (`verification`) y en el
  perfil cognitivo. Es consultiva: apoya, no bloquea.
- **Bug real corregido**: `apply_deep_reasoning` buscaba `effort_tier` pero el
  perfil de prompt expone `tier`; ahora acepta ambas claves. Sin esto, el
  brief profundo y la autocrítica nunca se activaban en el flujo real.
- **Ranking del catálogo**: con 145 herramientas, una consulta genérica podía
  dejar fuera del top-18 a utilidades cotidianas (la calculadora quedó en el
  puesto 27 por empate alfabético). Se añadió un bonus de ranking (+0,18) para
  un núcleo cotidiano (`calculator`, `unit_converter`, `text_analyzer`,
  `json_formatter`, `time_now`, `date_calculator`, `hash_text`, `text_diff`)
  que mantiene el grupo preferente de especialistas por delante.

## Verificación

- Suite: **532 passed** (`pytest tests/ -q`).
- Frontend: **6/6 `.cjs` verdes**.
- `tests/test_117_v13_coder_tools.py`: nuevas herramientas, enmascaramientos,
  rechazos de inyección SQL y cableado de la autocrítica (solo nivel profundo).
