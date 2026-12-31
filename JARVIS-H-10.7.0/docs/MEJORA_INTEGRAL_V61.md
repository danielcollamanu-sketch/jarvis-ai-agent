# JARVIS-H 10.7.0 — Mejora integral v61: el lote pesado

Fecha de trabajo: 2026-12-31 (según el reloj del entorno).
Base: v60 publicada (`2790594`, tag `v60-liviano`).
Suite: **973 passed, 1 warning** (19 pruebas nuevas en `tests/test_167_v61_heavy_catalog.py` y `tests/test_168_v61_brain.py`).

## El encargo

El usuario pidió tres cosas a la vez: **extender las capacidades de
cada herramienta**, **potenciar el procesamiento de la IA** (la
notaba «muy liviana», quizá le faltara algo) y **que pesara
muchísimo más**, añadiendo muchas cosas y mejorando las demás. Esta
versión es el lote pesado: tag `v61-pesado`.

## Catálogo: 191 → 238 habilidades (189 → 236 seguras)

47 skills nuevas en `core/skills/v61_tools.py`, todas puras,
deterministas y sin I/O (registradas en el conjunto seguro tras
revisión, conservando la invariante de las 2 excluidas):

- **Matemáticas (9)**: cuadráticas con raíces complejas y vértice,
  sistemas 2×2, laboratorio estadístico (varianzas, cuartiles),
  probabilidad (combinatoria y binomial), geometría completa (8
  figuras con Herón), ecuaciones y progresiones, logaritmos/raíces,
  fracciones y matrices 2×2.
- **Conocimiento (5)** sobre la nueva base local `core/knowledge/`:
  113 países con capital/continente/idioma, **los 118 elementos**,
  los 8 planetas con lunas conocidas, 63 hitos históricos y un
  buscador por relevancia léxica sobre 115 hechos.
- **Texto (4)**: sílabas del español (diptongos/hiatos), conjugación
  presente/futuro/pretérito con tablas de irregulares frecuentes,
  tesoro de sinónimos/antónimos (147 entradas) y rimas asonantes y
  consonantes sobre un vocabulario integrado de ~1.800 palabras.
- **Datos (3)**: resumen estructural JSON, histograma textual y
  predictor de sucesiones (aritmética, geométrica, cuadrática, primos).
- **Fechas (3)**: semana ISO, calendario del mes y cuenta atrás de
  cumpleaños (con el 29 de febrero tratado con honestidad).
- **Red (2)**: puertos/servicios habituales y parseo heurístico de
  User-Agent. **Utilidades (5)**: EAN/UPC, coste de combustible,
  relación de aspecto, sensación térmica (viento frío e índice de
  calor) y cuenta con propina.
- **Productividad (2)**: plan Pomodoro con horario y rachas de
  hábitos. **Análisis (2)**: correlación de Pearson y regresión/
  tendencia. **Razonamiento (3)**: tablas de verdad proposicionales,
  teorema de Bayes y detector de falacias por patrones cerrados.
- **Educación (3)**: tarjetas de estudio, plan de estudio hasta el
  examen y ejercicios de cálculo mental reproducibles por semilla.
- **Seguridad (2)**: generador de contraseñas (con modo
  pronunciable) y estimador de entropía con penalizaciones declaradas.
- **Finanzas (3)**: crecimiento compuesto con aportaciones, meta de
  ahorro con fecha, y descuentos encadenados paso a paso.
- **Salud (1)**: TMB/Gasto diario (Mifflin-St Jeor).

## Herramientas existentes, extendidas

- `unit_converter`: 5 grupos nuevos — velocidad (km/h, mph, nudos),
  presión (bar, atm, psi, Pa/kPa), energía (J, cal, kcal, kWh),
  datos (bit→TB) y ángulo (grados↔radianes).
- `text_analyzer`: modo `extended` (palabras únicas, sílabas,
  palabras más largas). `integer_tools`: operación `divisors`.
- `summarize_text`: parámetro `focus` que pondera las frases con tus
  términos. `loan_schedule`: `extra_monthly_payment` con meses e
  intereses ahorrados (simulación real). `bmi_calculator`: IMC prime.
- `calculator`: alias `ln`.

## Cerebro offline potenciado (`offline_fallback.py`)

Lo que le faltaba a la IA «liviana» era conocimiento y composición,
y eso es lo que se ha añadido (19 familias nuevas, todas con datos
verificables de la base local, sin inventar):

- **Conocimiento**: capitales, continente e idioma de países; símbolo
  y número atómico de elementos; lunas y orden planetario; sinónimos
  y antónimos; conjugación en lenguaje natural; «¿qué pasó en 1492?»;
  sílabas de una palabra; semana ISO de una fecha; edad en un año
  dado; IMC hablado («peso 70 kg y mido 175 cm»); y recuperación de
  hechos («háblame de la Luna», «cuéntame algo sobre el pulpo»).
- **Matemáticas**: cuadráticas también con palabras («x al cuadrado
  menos 5x más 6 igual a 0»), sistemas 2×2, varianza/desviación,
  combinaciones/permutaciones, logaritmos, término n-ésimo de
  progresiones, volúmenes y ángulos.
- **Conversiones nuevas** en lenguaje natural: km/h↔m/s, bar↔psi,
  kWh↔kJ, MB↔KB…
- **Multi-intención**: con separadores explícitos («;», «y también»,
  «y además») responde a las dos preguntas juntas; si no todas las
  partes responden, no parte nada (un sistema de ecuaciones con «;»
  sigue entero). Al final del dispatcher hay además una segunda
  pasada de reparto si ninguna familia respondió al texto completo.

## Verificación independiente ampliada

El verificador ahora también recomputa **afirmaciones de
conocimiento** («La capital de Francia es Londres» o «el símbolo del
oro es Ag» se marcan) y **conversiones de las unidades nuevas**
(«100 km/h son 50 m/s»). Los casos correctos, incluida la capital
con puntos («Washington D. C.») y las frases compuestas correctas,
quedan limpios.

## Honestidad y contratos

- DOM: 500 ids (la interfaz no cambia salvo los conteos visibles
  191→238 y `?v=61`). Sin `backdrop-filter` ni `transition:all`.
- Las 2 skills excluidas del agente siguen fuera (`secure_token`,
  `task_create`); las 47 nuevas son puras y están en el conjunto seguro.
- El orden de routing histórico se conserva: la suite caza a las
  skills nuevas que «secuestran» consultas de `calculator` o
  `web_search` (guarda de test_119/test_80), y el lote se ajustó a
  ella (id renombrado para el desempate alfabético, descripción de
  históricos sin la palabra que disparaba la expansión a `search`).
- Nada se simula: sin red, sin GPU y sin modelo en este entorno; lo
  nuevo es cálculo y datos locales verificables, con sus límites
  declarados (heurísticas de sílabas/rimas/falacias etiquetadas).

## Las caras de Mr. Puzzles en el estudio

El usuario aportó la lámina «Mr. Puzzles Custom Face Packs (D-H)» y
pidió reemplazar los gestos inventados por ésta, en adición.
Decisión registrada: las 30 caras recortadas de la lámina (señales de
control visual sobre 736×414; cada celda a su WebP 512×512) entraron
como `mp_*.webp` junto a las 16 originales de tinta: **46 sprites** en
total (marquesina «46 SPRITES», contador inicial «41/46», `normal` es
el sprite 41). `estudioFaceFromText` suma mapeos seguros para las
caras nuevas (mp_hm al pensar, mp_hmm al cansancio, mp_derpy al
aburrimiento, mp_embarrassed a los nervios, mp_gasp al miedo;
mp_glassescool con orgullo, mp_goku al ganar, mp_hypnotize1 ante lo
increíble), sin tocar los mapeos anteriores. `test_169` fija la
correspondencia 1:1 entre `STUDIO_SPRITES` y los ficheros. La
personalidad `puzzle_showrunner` (y el `DEFAULT_PROMPT` de reserva)
suma una vena arrogante teatral —«obviamente», «como era de esperar»—
acotada por las mismas guardas de siempre: nunca a costa del usuario.
El cerebro también desambigua «1010 en decimal» respondiendo ambas
lecturas, y «255 en decimal» ya convierte a binario.

## Verificación

Suite **973 passed** (19 nuevas). MANIFEST **308 entradas** con
limpieza verificada; ZIP `JARVIS-H-10.7.0-v61-pesado.zip` y TXT
gemelo en raíz, `descargas/` y `docs/`.
