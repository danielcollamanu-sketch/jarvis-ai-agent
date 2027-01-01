# JARVIS-H v52 — Reconstrucción total de la interfaz (estilo terminal)

Orden expresa del usuario: «reconstruye absolutamente todo la interfaz y
ponle el icono que está en los archivos y pégale más interacciones para
que sea más como Claude Code». Esta orden sustituye la congelación de
orden de v49/v50 **solo en lo visual**: el DOM no cambia (487 ids, las
mismas 12 tarjetas objetivo, los mismos railes, nada borrado) y lo que
se reconstruye es la capa de presentación completa.

## El icono de los archivos, por fin visible

La marca era una caja CSS con una «J»; el icono real del proyecto
(`assets/jarvis_h_icon.png`, la TV robot de Mr. Puzzles, ya usado como
favicon y en el escritorio) ahora es también la marca visible de la
barra superior (`<img class="brand-icon">`), y preside la ayuda de
atajos. El favicon no cambia.

## Reconstrucción visual (capa CSS final que manda en cascada)

- **Paleta terminal cálida**: fondo casi negro neutro (`#0c0c0e`),
  superficies grises planas, bordes sutiles y acento **terracota**
  (`--violet` redefine a `#d97757`, el naranja de Claude Code) con el
  dorado como secundario. Todos los tokens conservan su nombre: cada
  regla existente se recolorea sin editarla.
- **Tipografía limpia**: `--serif` pasa a sans (Inter/system) y `--mono`
  prioriza JetBrains Mono/IBM Plex Mono con fallback a Consolas. Nada
  de webfonts: funciona sin red.
- **Transcript protagonista**: el chat se vuelve una conversación
  estilo terminal (burbujas planas, acento lateral terracota para
  JARVIS, burbuja cálida para el usuario, cursor de bloque ▋ mientras
  se genera, entradas con fundido suave) y el **prompt queda anclado
  justo debajo** de la conversación. La cabecera hero se compacta a una
  franja fina; protocolo, cognición, labs y guía quedan debajo.
- **Barra superior fina** (56px) plana con la marca-icono, nombre en
  mono con tracking y pestaña activa con subrayado terracota.
- **Paneles planos** sin sombras pesadas: superficie + borde de 1px,
  cabeceras mono atenuadas; rejilla de la shell ajustada
  (256px · 1fr · 320px · 272px).
- Código en mensajes como bloques terminal (fondo oscuro, borde,
  mono 12.5px) y trazas de herramientas como líneas mono plegables.

## Interacciones nuevas (JS aditivo, sin ids nuevos)

- **Botón «Copiar»** en cada bloque de código (aparece al pasar el
  ratón) y **«Copiar texto»** en cada mensaje, con confirmación
  «¡Copiado!» y fallback sin Clipboard API.
- **Trazas de herramientas plegables**: clic para contraer/expandir
  (con ▾/▸ y atenuado al contraer).
- **Ayuda de atajos** (`? ATAJOS` en la barra o **Ctrl+/**): modal con
  el icono y la lista de atajos; se cierra con Esc o clic fuera.
- **«/» abre la paleta** de comandos cuando no estás escribiendo
  (Ctrl+K sigue funcionando igual).
- Todo ≤300 líneas nuevas de JS; sin tocar los módulos de cara/voz/
  juego que fijan los `.cjs` (7/7 en verde).

## Corrección colateral: bombas de calendario en el modo local

La suite v52 destapó un fallo **preexistente** (no de la reconstrucción):
las respuestas rotativas se eligen por día del año (`tm_yday % pool`) y
varias variantes no cumplían el contrato que fijan los tests — p. ej.
«gracias por todo» solo contenía «gracias» 1 de cada 3 días, el saludo
matutino decía «¡Buenos días!» sin «¡Buenas» y 2 de 3 colas carecían de
«modo local». Ahora **toda variante** de los pools de gracias,
conciencia y saludo cumple su contrato cualquier día y hora (con test
exhaustivo hora×semilla). La suite ya no depende del calendario.

## Qué NO se tocó

- DOM e ids (487), inventario de paneles/vistas/labs, sprite y voz,
  juego 2D, skills, memoria, verificador (salvo los textos de pools) y
  backend. Sin blur de fondo ni animaciones genéricas (anti-glitch
  v35); todo muere con `prefers-reduced-motion`. Los tests de corte de
  v49/v50 ahora delimitan su capa antes de la v52 (su contenido no
  cambia). Assets a `?v=52`.

## Verificación

- Suite completa: **901 passed** (894 de v51 + 7 de
  `tests/test_158_v52_rebuild.py`; `test_144` actualizado al nuevo
  orden visual del chat por orden expresa).
- Instalación limpia desde el ZIP v52: 191 skills (189 agent-safe), sin
  bases de datos, MANIFEST completo verificable.
