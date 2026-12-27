# v26 — Degradación elegante sin modelo (adiós, `APIConnectionError`)

## El problema reportado

En la vista previa (y en cualquier entorno sin Ollama), decir «hola»
devolvía: *«No pude conectar con el motor lingüístico… Detalle técnico:
APIConnectionError.»* La interfaz funcionaba, pero la IA moría ante el
primer saludo. En la vista previa de Arena no hay binario de Ollama ni
modelo descargado, así que el arreglo correcto no es «subir un modelo»,
sino que **sin proveedor JARVIS-H degrade con gracia**: responda lo
básico en local y guíe al usuario para activar la conversación completa.

## El arreglo (`core/brain/offline_fallback.py`, puro y acotado)

`LLMManager.chat()` y `chat_stream()` usan el respondedor local cuando
el proveedor falla (o no está la dependencia):

- **Saludos** («hola», «¡Hola, JARVIS! ¿Cómo estás?»): saludo según la
  hora, se presenta y declara con honestidad el modo local. Solo si el
  mensaje es un saludo breve completo (un encargo largo que empieza con
  «hola…» no se confunde con saludo).
- **Hora y fecha** locales calculadas en el momento.
- **Aritmética** acotada con AST (operadores y `sqrt/abs/round/min/max/
  pow`, constantes π/e): «¿cuánto es 6 × 7?» → `6×7 = 42.`
  Sin `eval`/`exec`; división por cero o sintaxis inválida → sin respuesta
  local (cae a la guía). Además, la habilidad `calculator` ahora acepta
  notación natural en español (`×`, `÷`, `−`, coma decimal).
- **Identidad** transparente (es una IA local, no una persona) y
  **capacidades** (qué requiere el modelo y qué sigue funcionando sin él).
- **Estado** («¿estás ahí?», «Ollama parece caído»): confirma que está en
  modo local y da los pasos de reconexión.
- **Resto de peticiones**: guía accionable — abrir Ollama / `ollama serve`,
  `ollama pull <modelo>`, diagnosticar con `python main.py --doctor --llm`
  — **sin mostrar el nombre técnico de la excepción**. Se conserva el
  prefijo histórico «No pude conectar con el motor lingüístico» porque la
  planificación, la reparación, la revisión y el backend lo usan para
  detectar el proveedor caído internamente.

Tras agotar los intentos, la salud del proveedor queda en `offline` y las
siguientes peticiones simples se responden al instante (sin timeouts).

## Verificación

- `tests/test_132_offline_fallback.py` (10 tests): saludos (incluido el
  caso exacto de la captura), aritmética segura y notación española en la
  habilidad calculadora, hora/identidad/capacidades/estado, guía sin
  jerga, integración con cliente muerto (chat y stream, ruta rápida sin
  tocar la red) y flujo HTTP real «hola» → saludo en modo local.
- Suite completa: **705 passed** + 7/7 `.cjs` · pyflakes limpio.
- En vivo (preview sin Ollama): «hola» → saludo en modo local;
  «¿cuánto es 6 × 7?» → **42**; «¿qué hora es?» → hora local; un encargo
  complejo → guía de reconexión sin `APIConnectionError`.

## Límite honesto

Sin Ollama (u otro proveedor configurado) no hay conversación abierta:
el modo local cubre lo básico y las herramientas del panel. En tu PC,
con Ollama abierto y `llama3:8b` descargado, JARVIS-H conversa de todo
como siempre; `python main.py --doctor --llm` verifica el enlace en
10 segundos.
