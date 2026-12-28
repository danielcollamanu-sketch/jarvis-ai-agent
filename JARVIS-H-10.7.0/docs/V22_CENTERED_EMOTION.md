# v22 — Barra centrada, herramientas sin apretar y emoción según tu pedido y tu tono

Pedido del usuario (captura de pantalla): «haz que la barra de escribir esté
al centro, y las demás herramientas no estén tan estrechas y que al hablar
exprese emociones según lo que le pido y como lo dice, y mejora las
herramientas».

## 1. Barra de escritura al centro

- `.composer-wrap` (el puerto del prompt) ahora mide `min(880px, 100%)` con
  márgenes automáticos: queda centrado en la columna principal.
- `#chat-view .chat-window` usa el mismo ancho de 880 px centrado, así la
  conversación y la barra de escritura forman una sola columna limpia, como
  en el boceto (respuesta de la IA al centro).
- El orden del boceto no cambia: la regla `#chat-view .composer-wrap{order:4}`
  sigue intacta y `test_109` la sigue fijando.

## 2. Herramientas ya no estrechas

- Rejilla base: `205px 1fr 320px 270px` → **`252px 1fr 336px 288px`**
  (historial, herramientas de la derecha y «lo que la IA quiere aprender»
  ganan ~80 px en conjunto).
- Rejilla ≤1180 px (el tamaño de la captura del usuario):
  `205px 1fr 198px` → **`244px 1fr 232px`**. Los selectores de voz que se
  salían del panel («Google español · es-ES») ahora caben.
- `.form-panel select` gana `min-width:0` para no desbordar nunca su panel.
- Pins actualizados en `test_109`, `test_80` y `test_90`; `test_128` fija
  que ya no queda ningún `205px` en el CSS.

## 3. Emoción según lo que le pides y cómo lo dices

Antes la cara reaccionaba casi solo al **texto de la respuesta**; el pedido
del usuario apenas contaba (tres reglas fijas) y su tono —mayúsculas,
exclamaciones, emoji, urgencia— no se medía. v22 añade la capa de *entrega*:

- **`deliveryCues(text)`** (nuevo, puro): mide cómo está dicho — proporción
  de mayúsculas (“gritar”), conteo de `¡!` y `¿?`, emoji por familia
  (alegre/reírse/amor/triste/enojo/sorpresa), palabras de urgencia y puntos
  suspensivos.
- **`requestEmotion(text)`** (nuevo): combina el léxico del pedido
  (`detect` con fuente `user`) con la entrega y devuelve
  `{emotion, intensity 0-100, cues, label}`. Ejemplos: todo en mayúsculas +
  enfado + 😡 → `clenched`; «me siento mal 😢» → `concerned`;
  «¡estoy feliz! 😊» → `happy`; «ahora mismo, es urgente» → `concerned`
  con clave URGENCIA.
- **`onRequest(userText)`**: al pulsar Enviar, la cara ya abre con la emoción
  de tu mensaje (no con un genérico «pensando»).
- **`speakingText(texto, pedido)` y `expressSweep(texto, {requestText})`**
  siembran esa emoción como **primer frame** de la respuesta hablada; luego
  el barrido frase a frase sigue el contenido de la respuesta, como antes.
- **`fromConversation`** honra un tono negativo fuerte del usuario al cierre
  (respuesta empática aunque la respuesta sea positiva) y usa la emoción del
  pedido cuando la respuesta es neutra.
- **`JHVoice.detect(texto, pedido)`** (voz): la prosodia también escucha tu
  tono. Prioridad: respuesta de preocupación > pedido triste (prosodia
  empática) > emoción de la respuesta > emoción del pedido (entusiasta/
  juguetona). La preocupación de la respuesta siempre manda.

Todo sigue siendo heurística determinista y offline (sin modelo): patrones
explícitos y medibles, no «lectura de mente».

## 4. Herramientas mejoradas (+3, total 184 / 182 seguras)

Espejo servidor de la lógica anterior, en `core/skills/v22_tools.py`:

- **`emotion_analyze`** — emoción dominante (estilo cara del Showrunner),
  intensidad, polaridad, entrega completa (cuentas y emoji), claves,
  expresión/tono/prosodia sugeridos. Misma guardia de negación que el JS
  («no hay ningún error» ya no dispara preocupación).
- **`tone_rewrite`** — reescribe en 7 tonos (formal, amable, urgente,
  empático, seguro, juguetón, conciso) con reglas deterministas y la lista
  exacta de cambios; des-grita mayúsculas, limpia `!!!`, quita muletillas
  de duda («quizás/creo que») en tono seguro, rellenos en conciso, etc.
- **`speech_script`** — guion hablable frase a frase: emoción e intensidad
  por frase, duración estimada (palabras/min validadas 60–300, a prueba de
  `inf`/`nan`), pausa según el signo final y totales de lectura. Es el
  gemelo servidor del barrido `expressSweep`.

**Incidente de ranking resuelto en v22**: la pista de ejemplo de
`speech_script` contenía «¡Qué buena **noticia**!» y el normalizador de
intenciones expande `noticia → search`, empatando con `web_search` y
ganándole el desempate alfabético en «investiga las novedades actuales de
Japón». Las pistas ahora evitan tokens de expansión (`noticia`, `revisar`);
verificado: `web_search` y `calculator` recuperan sus consultas, y las
herramientas v22 ganan las suyas («analiza la emoción…», «reescribe…»).

## 5. Verificación

- `tests/test_128_v22_centered_emotion.py` (15 tests): rejillas anchas y
  barra centrada en CSS, cableado JS (`onRequest`, siembra, `lastUserMessage`
  en streaming/voz), comportamiento de las 3 herramientas y conteos 184/182.
- `tests/frontend/test_face_request_emotion.cjs` (nuevo): `deliveryCues`,
  `requestEmotion`, `onRequest`, `fromConversation`, prosodia por tono del
  usuario y siembra del barrido/streaming — todo sin botones.
- Suite completa: **661 passed** + **7/7 `.cjs`** · fuzz agresivo sobre las
  184 habilidades (5.562 llamadas con `inf`/`nan`/enteros enormes/`None`/
  listas): **0 crashes** fuera de `ValueError` · pyflakes limpio en lo tocado.
- LOC: 41.071 (conteo `.py/.js/.html/.css/.cjs/.md` sin `.venv`/`workspace`).
