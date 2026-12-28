# v45 — Infraestructura futurista (lo verificable sin hardware especial)

Cuatro mejoras de infraestructura, todas medibles en local y sin simular nada
que este entorno no pueda demostrar:

## 1. Routing adaptativo de modelos (`core/brain/llm_manager.py`)

- `select_model(task_type, message="")` sigue siendo retrocompatible: sin
  mensaje, la conversación va al modelo principal como siempre.
- Con mensaje, la conversación sencilla (complejidad < 0.35 según
  `estimate_complexity`: longitud, código, verbos de análisis, preguntas
  extra, listas) va al modelo secundario/rápido **si existe y difiere** del
  principal; lo complejo se queda en el principal.
- Las tareas rápidas (`quick`/`classification`/`summary`) prefieren el
  secundario y las técnicas (`technical`/`coding`/`reasoning`/`planning`)
  el técnico, como antes.
- **Salud por modelo**: al agotar reintentos, `_mark_model_down` pone ese
  modelo en enfriamiento (60 s, el mismo cooldown del cortocircuito global,
  que sigue intacto) y suma al contador de fallos; al responder,
  `_mark_model_ok` lo rehabilita. El routing prefiere siempre el primer
  modelo **sano** de la lista de preferencias y nunca se queda sin modelo.
- `routing_report()` expone roles y salud por modelo (sin secretos) en
  `GET /api/status`, en `extra["routing"]` de la skill de autoconciencia y
  en el autoinforme de `core/ops/self_awareness.py`.

## 2. Verificación independiente reforzada (`core/brain/verification.py`)

El verificador ya no solo audita contratos y traza: **recalcula por su
cuenta** lo que la respuesta afirma.

- Aritmética: `_safe_arith` interpreta la expresión afirmada con un AST
  acotado (+, −, ×, ÷, %, paréntesis, números) — nunca `eval` — y compara el
  resultado con el que declara la respuesta. Si no coincide:
  `arithmetic_claim_mismatch`.
- Código generado: los fences ```python se **parsean** con `ast.parse`
  (sin ejecutarlos); si el Python no compila: `generated_python_syntax_error`.
- Ambos checks quedan registrados en el campo `independent_checks` del
  resultado de `audit()`, junto a `ok`, `score` e `issues` de siempre.

## 3. Memoria con decaimiento por antigüedad (`core/memory/memory_engine.py`)

`get_facts` ordena por **confianza efectiva**: `confidence − min(0.3, días ×
0.001)`. Un hecho muy confiado pero antiquísimo deja paso a uno reciente algo
menos confiado; el decaimiento **ordena, nunca borra** (tope 0.3: la
confianza original siempre pesa).

## 4. Telemetría en vivo (`frontend/static/app.js`)

El panel de métricas (vista SISTEMA) refresca cada 5 s con `loadMetrics()`
mientras la pestaña está visible y la vista activa — sin tocar la red cuando
el usuario está en otra vista o pestaña.

## Lo que sigue siendo fase siguiente (requiere el PC del usuario)

Declarado y **sin simular**, como en versiones anteriores:

- Playwright / teclado / lectura de ventanas reales: necesita el escritorio
  real del usuario para probarse de verdad.
- RVC con CUDA operativo: necesita GPU y modelos `.pth`/`.index` locales.
- Trocear el `app.js` monolítico (~2.700 líneas) en módulos: refactorización
  grande que hoy no aporta comportamiento nuevo; se hará con la red de tests
  de frontend como garantía.

## Pruebas

`tests/test_151_v45_futuristic_infrastructure.py` (13 tests): routing por
complejidad y retrocompatibilidad, salud por modelo sin `__init__`, reporte
sin secretos, recomputación aritmética, parseo sin ejecución, decaimiento de
memoria (400 días) y orden fresco intacto, routing en el autoinforme, y
polling de telemetría en el frontend. Suite completa: ver `VALIDATION.txt`.
