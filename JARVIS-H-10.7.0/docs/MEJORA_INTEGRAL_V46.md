# v46 — Mejora integral («mejoralo»)

El usuario dejó una instrucción permanente (registrada en `IA.md`): cuando
diga **«mejoralo»**, se perfecciona y mejora **absolutamente todo**. Esta
versión es la primera pasada integral: auditoría completa del proyecto y
mejoras verificadas en cada zona débil, sin tocar lo que ya estaba bien.

## Auditoría ejecutada (con evidencia, no opiniones)

- `pyflakes` sobre todo el árbol (core, backend, voice, tools, engine,
  entradas): **0 hallazgos**.
- Sin `eval`/`exec` reales, sin `shell=True`, sin `except:` desnudos y sin
  TODO/FIXME de deuda (solo patrones de detección en las propias
  herramientas de análisis).
- **CSRF: 89/89 rutas mutantes** (`POST`/`PUT`/`PATCH`/`DELETE`) llevan
  `Depends(require_csrf)`, verificado ruta a ruta por script.
- `FileResponse` confinados: chequeo de symlink, `resolve(strict=True)` +
  `relative_to`, regex de nombre y raíz permitida en artefactos,
  exportaciones, uploads y voz.
- Embeddings realmente cableados (`attach_embeddings` en el Runtime) con
  degradación léxica honesta si el modelo no está.
- `node --check` limpio en los 5 JS; tests frontend `.cjs` **7/7**.
- `--doctor`: 8 ok / 1 aviso / 0 errores (entorno de desarrollo).

## Mejoras aplicadas (cada una con test)

### Modo local (`core/brain/offline_fallback.py`)
Antes eran silencio (`None` → caía al mensaje de motor no disponible):
- **División entre cero**: «100 dividido entre 0», «10 mod 0», «entre
  cero» ahora explican por qué no existe el resultado.
- **Operadores con palabras**: «10 modulo 3», «10 mod 3», «resto de 10
  entre 3», «2 elevado a 10», «3 a la potencia 3», «dividido entre/por».
- **Fracciones verbales**: «la mitad de 84», «el doble/triple de»,
  «un tercio de», «un cuarto de».
- **Raíces con palabras**: «raíz cuadrada de 144» → 12; cúbica; negativa
  explicada como no real.
- **Fechas relativas**: «dentro de 3 días qué día es», «hace 2 días qué
  día fue» y variantes — sin secuestrar «días entre fechas» (probado).

### Verificación independiente (`core/brain/verification.py`)
- Los fences ```json se parsean con las reglas estrictas existentes
  (claves duplicadas, constantes) → `generated_json_invalid`.
- Los porcentajes afirmados se recomputan («20 % de 150 es 28» →
  `percentage_claim_mismatch`).
- Ambos checks quedan en `independent_checks`.

### Memoria (`core/memory/memory_engine.py`)
- `add_fact` **deduplica al guardar**: misma idea con otra capitalización
  o puntuación final refuerza el hecho existente (confianza máxima,
  recencia renovada) en vez de acumular filas. (La limpieza de duplicados
  preexistentes sigue en `consolidate_memories`, con su cobertura de test
  adaptada a sembrar el duplicado legacy por SQL.)
- El **decaimiento por antigüedad** (0,001/día, tope 0,3) se aplica
  también en `search_relevant_memories` y en la similitud vectorial de
  hechos — antes solo ordenaba `get_facts`.

### Interfaz (`frontend/`)
- El selector de patrones del observador ya no interpola `innerHTML` con
  nombres de proceso: las `<option>` se crean por DOM con `textContent`.
- `:focus-visible` cubre ahora también `[tabindex]`, `role=button`, las
  tarjetas `data-view/tool/lab/objective` y `summary` (antes solo
  botones/enlaces/inputs).

### Empaque y documentación
- Creado **`LEEME_INSTALACION.txt`**: la cabecera del TXT combinado ya lo
  citaba («detalle completo en el LEEME…») y no existía en el paquete.
- **`MANIFEST.txt` regenerado**: hashes SHA-256 recalculados sobre el
  árbol real (conservando su conjunto de entradas; añadidos el LEEME y
  esta guía). Nada de hashes de la versión anterior.
- La cabecera del TXT combinado dice por fin **191 herramientas** (decía
  190, cifra de la v39).

## Lo verificado y NO tocado (a propósito)
El renderizado del chat ya era seguro por construcción (`textContent` +
formateador por nodos), el mapa CSRF está completo, el confinamiento de
archivos es correcto y el árbol está limpio de lint. Cambiarlos habría
sido riesgo sin ganancia.

## Límites honestos (sin cambios respecto a v45)
Lo que exige el hardware real del usuario (CUDA/RVC operativo,
Playwright y ventanas reales, modelos `.pth` locales) sigue como fase
siguiente documentada. No se simula ni se afirma.

## Pruebas
`tests/test_152_v46_integral_improvement.py` (13 tests) + dos adaptaciones
justificadas (`tests/test_memory.py`, `tests/test_adaptive_performance_66.py`):
sus duplicados ahora se siembran por SQL como datos legacy, porque
`add_fact` ya deduplica al guardar — la cobertura de `consolidate_memories`
se mantiene intacta. Suite completa: ver `VALIDATION.txt` (862 passed).
Assets del frontend en `?v=46`.
