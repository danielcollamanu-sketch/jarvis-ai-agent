# JARVIS-H 10.7.0 — Mejora integral v60: el prototipo entero, sobre el motor real

Fecha de trabajo: 2026-12-31 (según el reloj del entorno).
Base: v59 publicada (`76fc92f`, tag `v59-liviano`).
Suite: **954 passed, 1 warning** (8 pruebas nuevas en `tests/test_166_v60_prototype_transplant.py`).

## El encargo

El usuario adjuntó `refine-jarvis-ai-agent.zip` y pidió **reemplazar
por completo la interfaz por la del archivo, agregando nuestras
cosas nuevas y mejorando más**. El ZIP resultó ser byte a byte el
mismo prototipo amado de v54 (`diff -rq` limpio contra la extracción
de Drive): escenario con rejilla de puntos y viñeta, cabecera con nav
píldora centrada y marquesina ember, bienvenida con cinta «Temporada
54», hero «El tablero está listo.», TV CRT con mandos/rejilla/
contador/EQ de voz y tarjetas papel inclinada / ember / dorada.

## Qué se trasplantó y qué se conservó

El prototipo es React+Vite+Tailwind con un cerebro **simulado**
(`brain.ts`/`skills.ts` con 52 herramientas falsas). No se importó su
cerebro: se trasplantó su **sistema visual y su estructura** sobre
nuestro stack (Jinja + `style.css` + `app.js`), con datos reales:

- **Escenario**: fondo radial ink con rejilla de puntos
  (`body::before`) y viñeta global fija (`.vignette-frame`, solo
  clase: 0 ids nuevos).
- **Cabecera**: la nav entra en la fila superior como píldora
  centrada — CHAT · HABILIDADES · LABS · MEMORIA · TAREAS · SISTEMA,
  activa en crema — con las vistas secundarias (WORKSPACE 10.5,
  ACCIONES, AUTOMATIZACIÓN, CONOCIMIENTO, FLUJOS, AUTOEVOLUCIÓN)
  como píldoras atenuadas. A la derecha, lámpara ember «En directo»
  (con `onair-lamp`, apagada en modo calma/reduced-motion) junto al
  `#system-label` de siempre.
- **Marquesina**: ember sólida, texto tinta, 46s, con las frases del
  prototipo conservando los textos fijados por test_160 («16
  SPRITES · 24 EMOCIONES», «191 HERRAMIENTAS REALES», «EL TELÓN
  SUBE»).
- **Fila de escena**: `CENTRO DE MANDO / 001` + h1 pasa a
  «ESCENA EN CURSO / Telón a punto de subir»; la `session-toolbar`
  real (perfiles, modo pensar, sesión nueva) se conserva intacta
  debajo.
- **Hero nuevo**: la TV del estudio se muda del rail al centro del
  hero (`.studio-tv.hero-tv`, 220px) con contador `n/16` enganchado
  al único setter `estudioSetFace`; el panel ESTUDIO del rail
  conserva acentos y toggles. Debajo, la bienvenida del prototipo:
  cinta «Temporada 54 · Programa en directo», h1 Anton con
  «*listo*.» en Instrument Serif ember, intro, y **chips que envían
  de verdad** (rellenan el composer y llaman a `sendMessage`).
- **Tarjetas**: papel inclinada (tira de sprites reales, tags
  NEUTRAL → TRIUNFAL) y ember con el contador **191 real** (no el
  52 del prototipo) y botón a Habilidades.
- **TVs CRT exactas del prototipo**: bisel con degradado, radio
  26px, barrido de luz (`tv-sweep` 7.5s), estática + viñeta de
  pantalla, insignia EN DIRECTO (mejora v59 conservada), contador
  `n/24` en el Showrunner (pintado por `set()` en
  `face_expressions.js`), **EQ de voz** que aparece con
  `[data-speaking="true"]` (CSS puro sobre el estado que ya alterna
  `setSpeaking`: 0 JS nuevo de estado), mandos con rejilla y canal
  «CH 54».
- **Tipografías**: las vars pasan a DM Sans e Instrument Serif
  (ya cargadas desde v54) + JetBrains Mono en etiquetas; Anton en
  Anton en marca, h1, contador de la tarjeta y nombre de expresión.
- **Retirado**: el escenario orbital v38 (`.arrival-stage`:
  `display:none`, markup e ids intactos, orden de tests conservado).

## Contratos intactos

DOM: **500 ids** (0 nuevos). Sin `backdrop-filter` ni
`transition:all` (bans de test_141). `--talk`, `startTalkMeter`,
las 3 fuentes de cara, el decorado de personaje en markup (oculto
por CSS), el bolsillo, los labs, memoria/tareas y todas las vistas
secundarias funcionan igual. Assets `?v=60` ×4.

## Honesto

El rail derecho sigue siendo el nuestro (R1–R4 + gestor de assets
de 24 estados), rediseñado con la piel nueva, no el `ControlRoom`
pobre del prototipo. Los chips de bienvenida envían mensajes reales
al motor (si el motor no sabe, responde el offline de siempre).
Sin navegador real en este entorno: la validación es suite 954 +
servido por HTTP en la preview.
