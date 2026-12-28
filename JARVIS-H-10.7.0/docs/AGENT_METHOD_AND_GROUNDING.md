# Método carpeta-agente + esfuerzo/respaldo (de los videos, sin tocar la base)

Capa **aditiva** inspirada en dos videos aportados por el usuario:

1. *Crea tu primer AGENTE de IA en 15 minutos (sin programar)* — Xavier Mitjana
   (<https://www.youtube.com/watch?v=ZnlLfKR-vDQ>): el agente vive en una
   carpeta con `contexto/`, `habilidades/`, `memoria/` y `proyectos/`,
   gobernado por un manual `AGENTS.md`. Sus dos líneas clave: *si falta
   información, pregunta en vez de inventar* y *toma nota de lo útil para
   recordar*. Primero se hace la tarea a mano corrigiendo con criterios
   («aplica esto siempre»); los criterios se anotan en memoria y luego se
   **consolidan en una habilidad** (receta ordenada) para acertar a la primera
   la siguiente vez. La misma carpeta es reutilizable en cualquier herramienta.
2. *Guía Completa de CLAUDE: de Cero a Experto (2026)* — Andrés Garza
   (<https://www.youtube.com/watch?v=82iw_9whCa0>): hablarle bien a la IA
   (contexto en el prompt), elegir el «modelo» según la tarea (rápido
   Haiku / equilibrado Sonnet / profundo Opus), subir archivos, construir
   herramientas y entregables listos, investigar con **fuentes verificables**,
   proyectos con instrucciones fijas e **instrucciones permanentes + memoria**
   controladas por el usuario, y desconfiar de las **alucinaciones**.

## Qué se añadió (y qué NO se tocó)

Módulos nuevos, cero cambios de comportamiento en la base:

| Archivo | Qué hace |
|---|---|
| `core/brain/agent_method.py` | Workspaces `data/agent_workspaces/<slug>/` con las 4 carpetas del método, manual `AGENTS.md` editable, memoria de criterios, habilidades `SKILL.md` ordenadas y contexto por proyecto. |
| `core/brain/prompt_craft.py` | Nivel de esfuerzo por tarea (rápido/equilibrado/profundo, tipo Haiku/Sonnet/Opus) + brief con directivas por dominio/entregable y las **reglas de oro** (preguntar en vez de inventar). |
| `core/brain/grounding.py` | Auditoría determinista de respaldo: cifras/fechas sin fuentes y certeza absoluta sin evidencia se marcan «RESPALDO DÉBIL»; respuestas cualificadas («no pude verificarlo») quedan OK. |

Hooks mínimos y seguros en `agent.py` / `backend/main.py`:

- `respond_stream`: calcula `prompt_craft` junto al perfil best-of (mismo
  patrón, sin llamadas extra al modelo), lo expone en el evento `cognition`
  y añade su brief al `interaction_brief`. La elección explícita de modo en
  la UI (rápido/profundo) siempre manda sobre la puntuación automática.
- `_memory_context`: suma tres piezas si existen — manual (92), criterios
  aprendidos (90) y contexto del proyecto nombrado en el mensaje (94) —
  con el empaquetador anti-duplicados existente. Son instrucciones
  permanentes, no bloques de memoria personal (no incrementan
  `memory_blocks`, igual que la telemetría de awareness). Lectura
  read-only y a prueba de fallos: sin archivos, no aportan nada.
- Evento `end`: nuevo campo aditivo `grounding_audit` (también dentro de
  `cognitive_profile`). Es **consultivo**: nunca bloquea, reescribe ni
  dispara reparaciones; la auditoría de contrato existente
  (`verification.py`) sigue mandando en eso. La UI muestra el veredicto en
  el registro/señales de decisión.
- Arranque: se crea el workspace global `_global` una sola vez (plantilla
  editable; nunca se sobrescriben ediciones del usuario).
- API nueva (CSRF en mutaciones, como el resto): `GET /api/agent-workspaces`,
  `POST /api/agent-workspaces/ensure`, `GET|PUT /api/agent-workspaces/{slug}/manual`,
  `POST /api/agent-workspaces/{slug}/learn` (extrae criterios de una
  corrección y opcionalmente consolida una habilidad),
  `POST /api/agent-workspaces/{slug}/skills`.
- UI: panel «MANUAL DEL AGENTE (AGENTS.md)» en el rail derecho de
  aprendizaje, con guardar/crear manual y «APRENDER CRITERIO».

## Límites honestos

- Sin modelo de lenguaje configurado no hay «aprendizaje» automático nuevo:
  la extracción de criterios y la consolidación de habilidades son
  **deterministas por reglas** (marcadores como «siempre», «nunca», «hay
  que», imperativos «no incluyas…»). Con un LLM conectado, el agente puede
  refinar los borradores `SKILL.md`; el almacenamiento es el mismo.
- El nivel de esfuerzo es una **guía de trabajo** para el modelo ya
  seleccionado (directivas de profundidad/verificación); no cambia de
  proveedor ni de modelo por sí solo.
- La auditoría de respaldo **cuenta** fuentes/cifras/certezas; no verifica
  la verdad de las afirmaciones (`fact_checking: False` a propósito).
- Los archivos viven en `data/agent_workspaces/` (fuera del ZIP de
  distribución, como los demás datos locales). `JARVIS_AGENT_WORKSPACES_DIR`
  permite moverlos en pruebas.

## Tests

`tests/test_110_agent_method_processing.py` (14 tests): niveles de esfuerzo
y reglas de oro, auditoría de respaldo, crear workspace sin sobrescribir el
manual, minería de criterios sin duplicados, consolidación/revisión de
habilidades, descubrimiento de contexto por proyecto, integración en el
stream (`prompt_craft` + `grounding_audit` + contexto), round-trip de la
API con CSRF y cableado del panel. Suite total: **492 passed** + los
frontend `.cjs` en verde.
