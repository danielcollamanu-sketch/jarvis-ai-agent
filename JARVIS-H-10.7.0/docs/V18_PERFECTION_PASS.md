# v18: pasada de perfeccionamiento (auditoría profunda y correcciones)

Catálogo: **175 skills** (173 seguras). Suite: **615 passed** + 6/6 `.cjs`.
LOC: **39.610**. Mutación sobre las 175 skills: **0 crashes**.
Pyflakes: limpio salvo sondas deliberadas con `noqa` (voz local).

## Seguridad de regex (ReDoS) — hallazgo real

Una sonda con `(a+)+$` sobre 28 caracteres colgaba `regex_tester` >20 s. La
guardia existía solo en `regex_extract` (registry); faltaba en `regex_tester`,
en el `pattern` de `json_schema_validate` (JSON Schema controlado por el
usuario) y en la muestra de `regex_explain`. Ahora hay UNA sola fuente de
verdad en `expansion_tools`:

- `pattern_is_risky()`: cuantificadores anidados/ambiguos, alternancia
  cuantificada y backreferences (las mismas reglas que ya probaba `test_90`).
- `assert_pattern_safe()`: rechazo con mensaje claro.
- `run_bounded(fn, 2-3 s)`: ejecución en hilo daemon acotada en el tiempo
  como red de seguridad (el motor `re` no tiene timeout nativo).
- `regex_explain` explica cualquier patrón, pero **nunca ejecuta** uno
  riesgoso contra la muestra (`sample_skipped`).

## Correcciones

- **`loan_schedule`**: tasa `10**30` + `balance_after_month` lanzaba
  `OverflowError` (detectado por fuzz). Ahora: tope de tasa 1000 %, pago
  finito exigido y `OverflowError` → `ValueError` con mensaje útil.
- **Frontera del agente explícita**: `secure_token` y `task_create` estaban
  registradas pero fuera de SAFE sin documentar. Nuevo
  `AGENT_EXCLUDED_SKILLS` en `core/brain/tools.py` con motivos; test pineado
  `registry − SAFE == AGENT_EXCLUDED_SKILLS`.
- **Auditoría CSRF**: script sobre `backend/main.py` → **0 rutas mutantes**
  sin `require_csrf`.
- **Pyflakes**: ~25 imports/locales muertos fuera en 16 archivos (incl.
  `structured_plan`/`completed` en agent/llm_manager). Quedan solo sondas
  de disponibilidad marcadas `noqa` a propósito.
- **`list_stats`**: modo O(n²) → `Counter` (misma salida).
- **Test estabilizado**: `test_security_hardening_62` contaba experiencias en
  una ventana de 100 filas sobre DB persistente (flake por expulsión al
  crecer la DB); ahora usa texto de tarea único por ejecución (3/3 estable).

## Herramientas nuevas (+3 → 175/173)

| Skill | Qué hace |
|---|---|
| `regex_replace` | Sustitución con backreferences `\1`, flags i/m/s/x, `count`; comparte la guardia ReDoS y cota de expansión |
| `timestamp_parse` | Epoch s/ms o fecha en texto (ISO, RFC 2822, d/m/Y) → ISO UTC, unix, día de semana ES, offset, relativo («hace 3 días») |
| `json_yaml_convert` | JSON↔YAML con `safe_load`; fechas normalizadas; enmascara claves secretas salvo `mask_secrets=false` (regla de la casa) |

## Procesamiento y profundidad

- **Señal de corrección** en `prompt_craft`: «corrige eso / en realidad no es
  así / mejor hazlo…» suma esfuerzo, añade la directiva «corrige solo lo
  afectado y confirma qué cambió» y expone campo `correction`.
- **`verification_pass`**: marcas de certeza absoluta («sin duda»,
  «seguramente», «obviamente»…) con campo `overconfidence_*` y bandera
  consultiva cuando ≥2 (el reverso de los atenuantes que ya contaba).
- **Conectividad**: campo `llm_configured` (solo presencia, jamás el secreto;
  la clave de Brave NO cuenta como LLM) y el distintivo lo refleja en su
  tooltip («· LLM configurado / sin LLM configurado»).
- **Cara autónoma**: `visibilitychange` — pestaña oculta pausa el barrido de
  voz; al volver se retoma con el mismo texto y ritmo. Test `.cjs` extendido.

## Verificación

- `tests/test_123_v18_perfection.py` (24 tests): tabla de riesgo de patrones,
  rechazos rápidos (<2 s) en las 4 superficies regex, loan, frontera
  explícita, las 3 herramientas nuevas, corrección, sobreconfianza,
  `llm_configured`, regresión de `list_stats`.
- Suite completa 615 + 6 `.cjs`; fuzz de mutación 0 crashes en 175 skills.
- Previsualización: `.venv/bin/python main.py` → `/api/skills` = 175,
  `/api/connectivity` con `llm_configured`, grupo «NUEVAS · V18» en el
  universo de herramientas. ZIP completo regenerado en la raíz del repo.
