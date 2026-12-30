# v41 — Tu idea + supervisión: opciones, procesamiento y herramientas

Pedido: «agarra mi idea + la tuya y mejora más las opciones, el
procesamiento de la IA y todas las herramientas». Se mantiene lo
decidido en la v40 (nada silencioso, nada sin tu OK) y se mejoran las
tres cosas pedidas:

## 1. Procesamiento sin modelo (más capaz offline)

El fallback local (`core/brain/offline_fallback.py`) ahora resuelve
también, sin Ollama y sin red:

- **Porcentajes**: «¿cuánto es el 15% de 200?» → 30; «200 más el 10%»
  → 220; «qué porcentaje es 50 de 200» → 25%.
- **Días entre fechas**: ISO («2026-01-01»), con barra y escritas
  («entre el 1 de enero y el 15 de enero de 2026», año compartido).
- **Edad**: «¿cuántos años tengo si nací el 5 de marzo de 1990?»
  (y edad en una fecha pasada si la indicas).
- **Hora futura/pasada**: «¿qué hora será dentro de 90 minutos?»,
  «¿qué hora era hace 2 horas?».
- **Aritmética natural**: «6 x 7», «6 por 7», «12 por 3 más 5»,
  «100 menos 15» (sin romper «quiero más texto…», que no calcula).
- Cifras al día: el catálogo real es **190 habilidades (188 seguras)**
  desde la v39; se borran los textos obsoletos de «186» y «(v28)».

## 2. Opciones del observador (en caliente)

En SISTEMA → OBSERVADOR EN SEGUNDO PLANO hay ahora un bloque
**OPCIONES DEL OBSERVADOR** (botón APLICAR OPCIONES, con token CSRF,
endpoint `POST /api/observer/options`):

- Intervalo de muestreo (10–600 s), retención (0–365 días) y máximo
  de muestras (100–100000), **acotados en el servidor** y aplicados
  al momento (el hilo despierta con el nuevo intervalo; la retención
  se purga ya). Al reiniciar manda `config/config.yaml`.
- **Consumo total del sistema** (CPU/RAM del equipo, vía psutil)
  como casilla aparte: apagado por defecto (`system_metrics: false`
  en el config). Si lo enciendes, las muestras lo anotan y los
  patrones muestran la media. Sigue sin pantallas, teclas, títulos,
  audio ni red.
- Al **detener** el observador con muestras recogidas, JARVIS deja
  un aviso en **NOTIFICACIONES** («recopiló N muestras…») para que
  revises los patrones antes de guardarlos.

## 3. «Aprender» tus patrones, con tu aprobación (tu idea + la mía)

Tu idea original: que lo observado le sirva para aprender y mejorar.
Mi versión supervisada: botón **GUARDAR COMO RECUERDO** junto a tus
patrones (app más usada o consumo del sistema). Solo si pulsas ese
botón se guarda un hecho en MEMORIA con fuente «observador» (lo ves
y lo borras ahí cuando quieras). Sin botón, JARVIS solo mira y
propone; no aprende de ti en silencio ni se autoedita: las mejoras
siguen el flujo de AUTOEVOLUCIÓN con aprobación, copia y pruebas.

## 4. Barrido de herramientas (verificación, no promesas)

Las **190 herramientas** se ejecutaron con su ejemplo en esta
versión: 186 responden directamente, el monitor del sistema y el
gestor de tareas responden con sus dependencias reales, y
`web_search` degrada con un mensaje claro si no hay clave Brave
configurada (nunca inventa resultados). Sin herramientas lentas
(>3 s) en el barrido.

Guardarraíles intactos: el observador sigue exigiendo
`background_observer.enabled: true` **y** botón explícito con
confirmación; nunca autoarranca al abrir el programa.
