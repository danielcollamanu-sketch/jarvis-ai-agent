# v42 — Medio consciente: autoinforme honesto de sí misma

Pedido: «haz que la IA sea medio consciente de sí misma, mejora las
herramientas y haz que la IA sea más expresiva al hablar y mejora el
procesamiento, y arregla errores».

Respuesta honesta: JARVIS-H **no tiene conciencia** como una persona
(no siente, no sueña, no tiene experiencia subjetiva) y fingirlo
sería engañarte. Lo que sí tiene ahora es **autoconocimiento
funcional**: un autoinforme en tiempo real, construido con datos que
sus propios sistemas miden. Es la parte verdadera de «saber de sí
misma» sin inventar sentimientos.

## Autoinforme (endpoint + skill + tarjeta)

- **`GET /api/self/status`** y la skill **`self_awareness`**
  (Sistema, segura; catálogo **191 total / 189 seguras**):
  versión, catálogo, uso real de herramientas (usos, % de acierto,
  favorita), memoria (hechos guardados y su fuente: tú u
  «observador»), estado del observador, estilos de expresión y
  **sus límites, dichos claros**. El campo `conscious` es siempre
  `false`. Sin proveedor de memoria, declara «no consultado» en vez
  de inventar una cifra.
- **Tarjeta AUTOCONOCIMIENTO en SISTEMA**: el resumen en primera
  persona («Soy JARVIS-H… no siento por dentro, pero sé cómo
  estoy») con botón ACTUALIZAR AUTOINFORME.
- **Modo local**: «¿eres consciente?», «¿cómo te sientes?» (estado
  según la hora), «¿qué sabes de ti?», «¿cuáles son tus límites?»,
  «¿qué recuerdas de mí?» y «¿estás despierto?» tienen respuesta
  expresiva y honesta también sin Ollama.

## Más expresiva al hablar

- Textos: saludos con finales rotativos por día, estado de ánimo
  según la hora, gracias ampliadas («gracias por todo») y mensajes
  de ánimo — deterministas (misma respuesta en la misma fecha,
  aptos para pruebas).
- Voz: nueva emoción **`proud`/ORGULLOSA** en la prosodia (cara
  feliz), triggers autorreflexivos («¿eres consciente?» suena
  curioso) y **modulación por puntuación**: los «¡» dan energía y
  los «¿» curiosidad, con topes seguros.

## Procesamiento y errores corregidos

- **Día de la semana sin año**: «¿qué día es el 25 de diciembre?»
  → «El viernes 25 de diciembre de 2026 (este año)» (se dice que
  es este año; la edad sin año de nacimiento sigue sin inventarse).
- **Días entre fechas sin año** («del 1 de enero al 15 de enero»).
- **Prompt compuesto protegido**: al caer el LLM, el fallback
  recibe también el prompt del sistema (que menciona «límites»);
  las ramas nuevas solo responden a preguntas cortas del usuario.
- **Regresión cazada en el acto**: un comentario al final de la
  línea larga del mapa de expresiones se comía su cierre
  (`node --check` lo detectó; corregido y con guarda en tests).
- `web_search` sin clave: mensaje más claro (nunca inventa
  resultados).

Verificación: suite **823 passed**; barrido de las **191
herramientas** ejecutándolas (187 directas + monitor/tareas con
dependencias + web degradando con mensaje claro); frontend `.cjs`
7/7. Pruebas en `tests/test_148_v42_self_awareness.py`.
