# v30 — Navegación real, cero prompts y renovación de interfaz

## El bug de las «pestañas de decoración»

Las pestañas (Conversación, Workspace, Acciones, Herramientas, …)
cambiaban la clase activa, pero la vista de chat **nunca se ocultaba**:
la regla `#chat-view{display:flex}` (especificidad de id) ganaba a
`.view{display:none}`, así que al pulsar otra pestaña su vista se
apilaba debajo del chat en lugar de sustituirlo. Por eso parecían
decoración.

Arreglo en `style.css`: la regla pasa a
`#chat-view.active-view{display:flex;…}`. Además, el cambio de
pestaña ahora está protegido (si faltara una vista, no rompe), sube
la página al inicio y conserva los cargadores perezosos por vista
(`loadWorkspace`, `loadSkills`, `loadTasks`, memoria, automatización).

## Universo de herramientas sin prompts

Las 82 tarjetas del universo ya no rellenan el chat (`data-prompt`
desaparece de toda la página, incluido su handler). Cada tarjeta
lleva `data-tool="<skill_id>"` (extraído del antiguo texto del
prompt, que nombraba la habilidad) y al pulsarla:

- **18 herramientas con panel propio** (calculadora, conversor,
  analizador de texto, JSON, CSV, fechas, diffs, hash, base64, URL,
  UUID, tokens, búsqueda web, diagnóstico…): se abre su panel, se
  enfoca su primer control y el panel destella en dorado.
- **El resto**: se abre el nuevo **Ejecutor de herramientas**
  (`#skill-runner-panel`) con la herramienta precargada: selector con
  el catálogo completo (186 skills), descripción y ejemplo de
  argumentos del catálogo (`input_hint`) editables en JSON, botón
  EJECUTAR (vía el helper `runSkill` → `POST /api/skills/run`) y
  salida legible. El botón «PREPARAR UN FLUJO» abre el ejecutor con
  `workflow_compose` precargado.

Los 6 atajos del héroe (estrategia, auditoría, desafíos…) ya no
pegan texto en el chat: cambian a la vista Workspace, rellenan el
objetivo del panel **Equipo de especialistas** y lo enfocan para
pulsar DISEÑAR EQUIPO (ruta real `/api/agents/route`).

## Renovación visual

- Pestañas laterales como píldoras con punto de estado: la activa
  brilla en dorado con barra lateral; hover con desplazamiento.
- Entrada animada de cada vista (`viewIn`) al cambiar de pestaña.
- Paneles con superficie y sombra consistentes (radio 14px); foco
  dorado visible en inputs/selects/textarea.
- Tarjetas del universo con affordance «ABRIR ›» al pasar el cursor.
- Barras de desplazamiento finas y discretas.

## Verificación

- `tests/test_136_v30_interface.py`: bug CSS fijado, toda pestaña
  apunta a una vista real, cero `data-prompt`, mapa de paneles,
  ejecutor cableado, renovación presente, auditoría de referencias
  DOM (todo `$(...)` del JS existe en el HTML) y ejecución real de
  una habilidad segura por `POST /api/skills/run`.
- Suite completa y `.cjs` de frontend en verde; pins de
  `test_68`, `test_135` y perfiles actualizados a la nueva realidad
  (`data-lab`/`data-tool`, sin prompts).

Los IDs funcionales existentes se conservan; los cambios son de
comportamiento (aperturas reales) y de CSS, sin tocar endpoints.
