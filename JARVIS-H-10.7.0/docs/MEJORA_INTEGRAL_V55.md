# JARVIS-H v55 — La vista previa no se cae (y más mejoras, con calma)

El usuario reportó «The preview could not restart» al abrir la vista
previa. Diagnóstico completo, arreglo de raíz y una tanda extra de
mejoras aprovechando el viaje.

## Por qué la vista previa no reiniciaba

1. **Sin proceso escuchando**: en sesiones anteriores el servidor de
   vista previa se detenía tras las verificaciones (y un proceso
   zombi de `main.py` hubo que matarlo para liberar las bases de datos
   antes de la suite). Sin nada en el puerto, el proxy no puede
   conectar y la plataforma declara que no puede reiniciar.
2. **Bind por defecto en loopback**: `resolve_bind` enlazaba a
   127.0.0.1 si faltaban `JARVIS_HOST` y la configuración. Si el
   reinicio de la vista previa lanzaba `main.py` sin la variable, el
   servidor nacía solo visible desde dentro de la sandbox y el proxy
   exterior no llegaba nunca.

**Arreglo**: con `JARVIS_ALLOW_PREVIEW_HOSTS=1` y sin host explícito,
el enlace por defecto pasa a `0.0.0.0` (un host explícito —variable o
YAML— siempre manda; sin la opción de vista previa se conserva el
loopback histórico). Verificado de punta a punta simulando el
navegador real: `GET /` con host `*.e2b.app` → 200, token CSRF de la
página → `GET /api/status` con Origin de vista previa → 200, sin
token → 403 correcto.

## Bug colateral corregido: las fuentes de la v54 no cargaban

La v54 enlazó Google Fonts (Anton, DM Sans, Instrument Serif), pero la
CSP del servidor solo permitía `style-src 'self'` y `font-src 'self'`:
el navegador bloqueaba la hoja y los archivos de fuente en silencio y
los titulares caían a Arial Narrow. La CSP ahora admite
`fonts.googleapis.com` en style-src y `fonts.gstatic.com` en font-src
(siguen `object-src 'none'` y el resto del endurecimiento intactos,
con test que lo fija).

## Mejoras extra de la tanda

- **Cumpleaños en el bolsillo**: «recuerda que mi cumpleaños es el 12
  de agosto» guarda la fecha y responde con la cuenta atrás («Faltan
  224 día(s) para tu cumpleaños (…sábado 12 de agosto de 2027)»);
  «¿cuántos días faltan para mi cumpleaños?» la recuerda después.
- **Deep-links por hash**: `#skills-view`, `#memoria`, `#tareas`,
  `#sistema`… abren la vista al cargar, y pulsar una pestaña deja la
  URL lista para compartir.
- **Aviso en segundo plano**: si la respuesta termina con la pestaña
  oculta, suena la campana del estudio y el título parpadea
  («● JARVIS-H — respuesta lista») hasta que vuelves.
- **Fechas relativas exactas**: «¿qué fecha será dentro de 10 días?»,
  «suma 5 días a hoy», «¿qué fecha era hace 3 días?» — sin secuestrar
  el reloj de «¿qué hora será dentro de 3 horas?».
- **Extracciones de texto**: contar vocales y extraer números,
  correos y URLs de un párrafo (sobre el texto crudo), con negativa
  honesta cuando no hay nada que extraer.
- **SHA-256** de cualquier texto (sobre el crudo, mayúsculas intactas)
  y **contraseñas seguras** al momento (8–64 caracteres, con todas las
  clases garantizadas; no se guardan en ningún sitio, y se dice).
- **Verificador**: caza el mes numérico («Hoy es 32 de 12 de 2026» ya
  se marca), las fechas imposibles («30 de febrero») y la combinación
  día-de-semana + fecha («hoy es martes 30 de diciembre de 2026»
  marca ambos errores), con la fecha real de hoy en limpio.

## Verificación

- Suite completa: **927 passed** (920 de v54 + 7 de
  `tests/test_161_v55_preview_plus.py`). Assets `?v=55`.
- Vista previa verificada con código nuevo (raíz 200 con host de
  previsualización, CSP con fuentes, API 200 con token y Origin).
- Instalación limpia desde el ZIP v55: 191 skills (189 agent-safe),
  MANIFEST completo sin hashes incorrectos.
- `CHANGELOG.md` al día: título v39→v55.
