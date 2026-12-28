# v16: procesamiento potenciado (guías de vídeo), cara autónoma perfecta y herramientas sin crashes

Métodos aplicados desde las tres guías facilitadas:
- **Paco Vida — «Para qué sirve cada IA» (el stack)**: ninguna IA todoterreno;
  rutas por especialidad (Gemini devora documentos, Perplexity investiga en
  vivo con citas y preguntas de seguimiento, Claude escribe con personalidad).
- **Luis René — «Así funciona realmente la IA»**: predice la siguiente palabra
  (probabilidades) → ninguna cifra/fechas de memoria sin verificar.
- **Sinaptik — «¿Cómo aprende una IA?»**: ensayo-error con medición de error;
  datos sucios → respuestas sucias (calidad de datos primero).

## Procesamiento (`prompt_craft`, `best_of`, `deep_reasoning` v1.3.0)

- **Información en vivo** (`_LIVE_INFO`): si la petición huele a datos actuales
  («hoy», «ahora mismo», «noticias de hoy», «precio actual»…), la directiva
  ordena buscar primero, citar con fecha y declarar la ausencia de datos
  actuales en vez de responder de memoria. El perfil expone `live_info`.
- **Documentos largos sin atragantarse**: la directiva de contexto extenso
  ahora nombra el circuito completo (`text_sections` → `summarize_text` por
  parte → síntesis cruzada con citas por sección). Nuevo perfil
  **`documentos`** (estilo Gemini) en `best_of`: patrones + regla de
  grounding +2/+4, prioridad tras `investigacion`, dominio `research`.
- **Investigación estilo Perplexity**: el perfil `investigacion` gana el paso
  «cerrar con 2-3 preguntas sugeridas de profundización» y el control
  `follow_up_questions`; el dominio `research` añade la directiva equivalente.
- **Verificación de cifras** (`verification_pass`): cuenta cifras/fechas del
  borrador; sin fuentes listadas y en respuestas sustanciosas (>280 caracteres)
  marca bandera consultiva «verifícalas con una herramienta o márcalas como
  estimación» y expone `numeric_claims`. Con fuentes, silencio.
- **deep_reasoning 1.3.0**: ítem de calidad de datos primero
  (`data_quality_audit`) y de cifras con fuente/herramienta en `math`.

## Cara autónoma perfecta (sin tocar ningún botón)

- **Escribiendo**: el streaming ya alimenta `speakingText()` cada ~700 ms; el
  léxico `detect()` ganó señales v16 (buenas noticias, lamentablemente,
  déjame pensar, cuéntame más, sin duda… en ES/EN).
- **Hablando (nuevo `expressSweep`)**: mientras suena la voz —tanto el audio
  del servidor como la síntesis del navegador— JHFace recorre el texto frase a
  frase a ritmo de lectura (~400 ms/palabra, 1,2–8 s por frase) y la expresión
  sigue al contenido de lo que se está diciendo. `setSpeaking(false)` (fin o
  error del audio) detiene el barrido automáticamente.
- Verificado con `test_face_autonomy.cjs` extendido (barrido completo hasta
  `laughing`, parada limpia, léxico nuevo).

## Herramientas: auditoría de mutación y potencia

Auditoría ejecutada sobre las 166 skills: cada hint con cada campo mutado a
`None/123/True/{}/[]/""` llamando al ejecutor directo.

- **Crash 1 (corregido)**: `readability_score` con `language` no-string
  explotaba con `TypeError: unhashable type` al comprobar pertenencia a un set.
- **Crash 2 (corregido)**: `bmi_calculator` hacía `float(height_m)` en crudo;
  dict/list/bool escapaban como `TypeError`. Ahora error amable y validado.
  Tras los arreglos: **0 crashes** en toda la superficie.
- **Potencias**: `time_now` acepta `timezone` IANA y devuelve `unix_seconds`;
  `uuid_generator` gana modo determinista **v5** (namespace + nombre);
  `json_path_query` acepta índices negativos (`items[-1]`) y comodín
  `items[*].name` con lista plana de resultados (sin tocar el comportamiento
  previo); `sentiment_analysis` duplica el lexicón ES/EN y voltea la
  polaridad ante negación cercana («no es buena» → negativo, con
  `negated_terms`).

## Verificación

- **572 passed** + 6/6 `.cjs` verdes; LOC **37.820**.
- Nuevo `tests/test_120_v16_processing.py` (15 tests) + cara autónoma extendida.
- Sin skills nuevas: el catálogo sigue en **166** (164 seguras); los pins no
  cambian. Previsualización: `.venv/bin/python main.py` →
  `http://127.0.0.1:8000`; ZIP completo regenerado en la raíz del repo.
