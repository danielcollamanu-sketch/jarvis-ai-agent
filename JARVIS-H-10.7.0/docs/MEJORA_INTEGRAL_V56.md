# JARVIS-H v56 — La interfaz, como la que enseñaste

El usuario pidió que la interfaz fuera **más parecida a la captura del
estudio** que trajo en su ZIP, no solo que llevara sus paneles. La v54
había trasplantado marquesina, dock y ESTUDIO sobre la terminal v52;
esta capa final re-identifica toda la superficie con los tokens exactos
del prototipo (fondo ink-950 `#09070a`, paneles ink-850 `#141017`,
bordes `#261f2a`, crema `#f5ecdd`, ember `#ff4438`).

## Pestañas del estudio

La barra superior ahora lee, en el mismo orden que la captura:
**CHAT · HABILIDADES · LABS · MEMORIA · TAREAS · SISTEMA**, en píldoras
redondeadas con la activa en degradado ember («Enviar» comparte el
rojo). LABS es una pestaña real: abre Habilidades y salta a su rejilla
de laboratorios. Las vistas que el prototipo no tenía (Espacio,
Acciones, Automatización, Conocimiento, Flujos, Autoevolución) quedan
como píldoras secundarias atenuadas: nada se pierde, todo sigue a un
clic. La cabecera cambia su subtítulo a «SHOWRUNNER 10.7.0» dorado con
la marca en Anton, como en la captura.

## Superficie completa del estudio

- **Fondo** ink-950 con dos resplandores suaves (ember arriba a la
  derecha, violeta abajo a la izquierda).
- **Paneles** ink-850 con borde `#261f2a` y radio 16px en toda la app
  (rieles, vistas y dock comparten la misma piel).
- **Burbujas** de 20px con la cola del estudio: la del usuario en rojo
  ember suave con la esquina inferior derecha recortada; la del
  asistente en tinta con la esquina inferior izquierda recortada.
  Etiquetas mono en mayúsculas espaciadas, como en el prototipo.
- **Composer** como una tarjeta redondeada (radio 20px, degradado
  tinta) con el botón «Enviar ↑» en píldora roja degradada y tipografía
  Anton; el pie «MODO LOCAL HONESTO · ENTER ENVÍA · SHIFT+ENTER SALTO»
  se mantiene de la v54.
- **Marquesina** con la máscara de desvanecido lateral del CSS original
  y pausa al pasar el ratón (en modo calma sigue detenida).
- Botones en píldora y campos en tinta `#1a151d` con borde `#3a2f3f` en
  toda la superficie.

## Verificación

- Suite completa: **931 passed** (927 de v55 + 4 de
  `tests/test_162_v56_look.py`). Sin ids nuevos (DOM 500 intacto);
  assets `?v=56`.
- Vista previa verificada con el código nuevo (raíz 200 también con
  host de previsualización) y dejada corriendo.
- Instalación limpia desde el ZIP v56: 191 skills (189 agent-safe),
  MANIFEST 258 con todos los hashes recalculados y correctos.
- `CHANGELOG.md` al día: título v39→v56.
