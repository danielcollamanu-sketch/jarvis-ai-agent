# v21: previsualización visible + interfaz según el boceto

La previsualización de Arena no cargaba (captura del usuario: «el puerto
8000 está vinculado a localhost»). Había **dos bloqueos**, no uno:

1. **Bind**: el servidor escuchaba en `127.0.0.1`; el proxy de Arena exige
   `0.0.0.0`. `main.py` ya aceptaba `JARVIS_HOST`, pero nadie lo pasaba.
2. **Iframe**: `SecurityHeadersMiddleware` emitía `X-Frame-Options: DENY` y
   CSP `frame-ancestors 'none'`, y `TrustedHostMiddleware` solo aceptaba
   loopback. Aunque el puerto abriera, el navegador habría bloqueado el
   iframe y el Host `…e2b.app` recibiría 400.

## Diseño (seguro por defecto, preview solo con opt-in explícito)

- `_build_trusted_hosts(environ)` (pura y testeable): loopback por defecto;
  `JARVIS_ALLOWED_HOSTS` añade hosts explícitos; **`*.e2b.app` solo con
  `JARVIS_ALLOW_PREVIEW_HOSTS=1`**.
- `SecurityHeadersMiddleware`: con ese mismo opt-in emite
  `SAMEORIGIN` + `frame-ancestors 'self'`; sin él, **DENY/'none' intactos**
  (los pins de `test_security_hardening_62` siguen verdes sin el flag).
- Arranque de preview: `JARVIS_HOST=0.0.0.0 JARVIS_ALLOW_PREVIEW_HOSTS=1`.
  En la máquina del usuario nada cambia: sigue en loopback.

## Interfaz según el boceto (historial · herramientas · sugerencias · respuesta · TV · prompt · ajustes · aprender)

El layout ya seguía el dibujo (verificado por `test_109`); v21 lo remata:

- **Icono de la IA**: favicon `jarvis_h_icon.png` (ya estaba) + cara TV del
  Showrunner (254 px) en el rail derecho, ahora con la leyenda del boceto
  bajo la expresión: «Expresión según su emoción y personalidad: cambia
  sola al hablar, escribir y esperar» (`.face-caption`).
- **Barra superior**: «HERRAMIENTAS» (tool-launcher, primer bloque del chat)
  y botón **SEGUNDO PLANO** en la esquina superior derecha, como en el
  dibujo; el buscador de herramientas anuncia su atajo **Ctrl+K** (v20) en
  el tooltip.
- Historial (izquierda), sugerencias (chips), respuesta (centro), puerto
  del prompt con voz y DETENER (abajo), ajustes y «LO QUE LA IA QUIERE
  APRENDER» (extremo derecho) se mantienen con sus IDs funcionales.

## Verificación

- `tests/test_127_preview_and_face.py` (8 tests): hosts por defecto/extras/
  preview, middleware 400-vs-200 por Host, framing DENY por defecto vs
  SAMEORIGIN con opt-in, caption/icono/orden del boceto y contrato de
  `main.py` (loopback por defecto).
- Suite completa **646 passed** + 6/6 `.cjs`; LOC 41.464.
- En vivo: servidor en `0.0.0.0:8000` con el flag activo responde 200 al
  Host de preview y sirve la interfaz completa con su icono y su cara.
- ZIP completo regenerado en la raíz del repo.
