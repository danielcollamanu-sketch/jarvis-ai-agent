# Observador en segundo plano — aprendizaje supervisado (v40)

JARVIS puede seguir aprendiendo mientras minimizas la ventana, sin
dejar de ser un programa **tuyo**, bajo tu control. Este documento fija
qué hace exactamente y qué nunca hará.

## Cómo se enciende (opt-in doble)

1. En `config/config.yaml`:

   ```yaml
   background_observer:
     enabled: true        # apagado por defecto
     interval_seconds: 30
     retention_days: 30
     max_rows: 5000
   ```

2. Reinicia el servicio y, en **SISTEMA → OBSERVADOR EN SEGUNDO
   PLANO**, pulsa **INICIAR OBSERVACIÓN** (pide confirmación y token
   CSRF, como el resto del panel).

Nunca arranca solo al abrir el programa. Si cierras el servicio en
bandeja, tampoco observa: no hay nada vigilando en silencio.

## Qué anota (y dónde)

Cada `interval_seconds`, un hilo anota en
`data/background_observer.db` (SQLite de este equipo):

- el **nombre del proceso en primer plano** (la app activa; en
  Windows se obtiene la ventana activa con `ctypes`, sin librerías
  extra; en otros sistemas, el proceso propio más activo),
- su consumo aproximado de CPU y RAM en ese instante.

Con esos datos se agregan **patrones** (apps más usadas, muestras por
hora) que se muestran en el panel para que decidas qué guardar como
recuerdo en la memoria.

## Qué nunca hace

- Sin capturas de pantalla ni OCR.
- Sin registro de teclas.
- Sin micrófono (eso es el listener de voz, separado y también opt-in).
- Sin títulos de ventana, documentos ni URLs.
- Sin enviar nada a la red: todo queda en local.
- Sin autoarranque al abrir el programa.
- **Sin autoeditar su código**: las propuestas de mejora se preparan
  en AUTOEVOLUCIÓN y solo se aplican con tu aprobación, tras copia de
  seguridad y pruebas (flujo existente, sin cambios).

El panel expone estas garantías (`status` de la API) y los tests
`tests/test_146_v40_observer.py` las fijan, incluida una revisión del
código fuente del módulo.

## Control del PC (sin cambios, sigue supervisado)

El observador no controla nada. El control del PC continúa como
hasta ahora: solo aplicaciones de la lista permitida, solo zonas que
tú autorizas en SISTEMA, y cada acción sensible con confirmación
explícita y caducidad. El teclado global no está habilitado.

## Borrado y retención

- Cada inserción purga lo más viejo de `retention_days` y el exceso
  sobre `max_rows`.
- **BORRAR TODOS LOS DATOS** (panel, con confirmación) elimina todas
  las muestras al instante.
- DETENER para el hilo de inmediato; el estado es visible en el panel
  y en `GET /api/observer/status`.

## Endpoints

| Método | Ruta | Qué hace |
| --- | --- | --- |
| GET | `/api/observer/status` | Estado e invariantes de privacidad |
| POST | `/api/observer/start` | Iniciar (CSRF; exige config ON) |
| POST | `/api/observer/stop` | Detener (CSRF) |
| GET | `/api/observer/insights` | Patrones agregados |
| POST | `/api/observer/purge` | Borrar todas las muestras (CSRF) |
