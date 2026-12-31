# JARVIS-H 10.7.0 — Mejora integral v59: el marco CRT de la captura

Fecha de trabajo: 2026-12-31 (según el reloj del entorno).
Base: v58 publicada (`8fe26bb`, tag `v58-liviano`).
Suite: **946 passed, 1 warning** (3 pruebas nuevas en `tests/test_165_v59_tv_frame.py`).

## El encargo

El usuario enseñó su captura de la interfaz y pidió dos cosas:
que se pareciera todavía más a ella y que **el marco de la TV se
reemplazara por el de la imagen**: monitor CRT plano flotando,
bisel oscuro, pantalla con estática y la insignia «EN DIRECTO» con
su punto rojo dentro de la pantalla.

## Qué había y qué hay

- **TV del hero (`.studio-tv`)**: era un rectángulo con borde de
  5px. Ahora es un bisel CRT de verdad: degradado oscuro en capas,
  reborde claro superior, radio de 22px y sombra profunda. La imagen
  de la cara (WebP del estudio) va insetada con radio de 12px.
- **Barrido de pantalla**: una capa de líneas horizontales finas
  (`repeating-linear-gradient`) más viñeta radial sobre ambas
  pantallas, por encima de los sprites y sin taparlos.
- **Insignia EN DIRECTO** en las dos TVs (hero y panel del
  Showrunner): pastilla oscura con punto rojo pulsante y texto en
  monoespaciado espaciado, arriba a la izquierda *dentro* de la
  pantalla, como en la captura. El punto rojo superior derecho que
  ya tenía el hero se conserva.
- **Panel del Showrunner (`.face-tv-shell`)**: el personaje CSS
  (sombrero de copa, antenas, pajarita, cuello de traje y mandos
  laterales) sale de escena. El marco pasa a ser el mismo monitor
  CRT plano 4:3 de la captura. Detalle fino: el *markup* de esos
  adornos se conserva (los tests de la cara lo exigen y el JS de
  expresiones no los necesita, pero fuera no molesta), simplemente
  ya no se pintan.
- **Retrato completo (fuente bundled)**: cuando manda el retrato
  entero de Mr. Puzzles, el avatar vuelve a cuadrado
  (`aspect-ratio:1`) para que el busto conserve su encuadre; la TV
  CSS ya se ocultaba en ese modo desde v35.
- **Reloj rojo ember** (`#ff7159`), como el de la captura, con sus
  cifras tabulares intactas.

## Lo que no se tocó (a propósito)

- Los sprites siguen siendo los reales: importados (la cara de
  estática con sonrisa de la captura es literalmente
  `facepacks/imported/neutral.png`), originales del usuario y
  bundled. `--talk`, `startTalkMeter` y la animación al hablar
  siguen funcionando.
- 500 ids en el DOM: las insignias son spans solo con clase.
- Sin `backdrop-filter` ni `transition:all` (contrato anti-glitch),
  y el pulso de la insignia se apaga con el modo calma
  (`html[data-calm="1"]`) y con `prefers-reduced-motion`.
- La tarjeta roja sigue mostrando el catálogo real (191), no el
  «52» del prototipo de la captura: los números de esta app son
  los verificados por la suite.
- Catálogo 191/189, deep pin 1.5.0 y el resto de contratos intactos.

## Assets y pines

`?v=58` → `?v=59` ×4; pines en
`test_137/149/160/161/162/163/164`.

## Honestidad de entorno

Sin navegador real en este entorno, la verificación visual es por
contrato (tests de clases/tokens y DOM) y por la propia captura
del usuario, no por renderizado propio. Sin GPU/CUDA, sin LLM real
y sin `.pth` de RVC: el hardware real sigue siendo fase siguiente.
