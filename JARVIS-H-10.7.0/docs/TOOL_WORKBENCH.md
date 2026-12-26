# Manual rápido de herramientas y estudios creativos

## Flujo recomendado

1. Abre **Conversación** y elige uno de los tres estudios destacados o baja a **Asistente de creación / Taller guiado**.
2. Describe el resultado final. Selecciona plataforma, motor y alcance, o déjalos vacíos para que JARVIS proponga alternativas.
3. Pulsa **Diseñar plan de producción**. Esto genera un plan; aún no crea archivos ni ejecuta código.
4. Revisa etapas, herramientas, entregables y advertencias. Pulsa **Continuar en chat** para transferir el plan al agente.
5. Para crear archivos, abre **Workspace**, crea o selecciona un proyecto y elige una plantilla inicial. Audita el proyecto antes de declarar el trabajo terminado.

## Los tres estudios principales

### GAME STUDIO

Concepto y GDD, prototipos HTML Canvas/Pygame/Godot/Phaser, controles, mapa de niveles, diálogos, dificultad, oleadas, progresión de XP/recompensas, logros y prerequisitos, localización de diálogos, guardado de partida, calidad de código, casos de prueba, recursos y preflight de exportación. La plantilla `html5_2d_engine` añade un motor HTML5 Canvas didáctico: game loop de paso fijo, entidades/componentes, escenas y sistemas, input, cámara, colisiones AABB, tilemap, assets, partículas y diagnóstico F3. Incluye un nivel jugable y una lección integrada. Las auditorías estáticas leen el código sin ejecutarlo; no sustituyen pruebas dentro del motor ni pruebas con jugadores.

### APP & WEB STUDIO / CODE LAB

Arquitectura y stack, dashboards, aplicaciones web, APIs, matriz de autenticación/CSRF/rate limit por ruta, configuración ENV, comparación de esquemas JSON, calidad de datos, accesibilidad, formularios, SQL, dependencias, cabeceras HTTP, localización, revisión estática y matrices de pruebas. Los análisis de seguridad son heurísticos: una auditoría del formulario no sustituye autorización, CSRF, pruebas dinámicas ni revisión de despliegue.

### CREATIVE STUDIO

Brief, guion, storyboard, lista de planos, auditoría de timeline y solapamientos, mezcla y sonoridad LUFS/true-peak a partir de mediciones, comparación de perfil de entrega, cues de audio, subtítulos, catálogo de recursos, documentación de licencias y exportación. Los constructores generan planes/estructuras; la grabación, edición y render real dependen de los programas y motores instalados.

## Biblioteca de herramientas

En **Herramientas**, busca por nombre, categoría o tarea. Cada ficha indica qué problema resuelve, cuándo conviene usarla, los pasos de uso, qué resultado produce y cuáles son sus límites. También permite desplegar el contrato de entrada y un ejemplo JSON legible. **Preparar en chat** lleva la explicación y el ejemplo al compositor para que el agente te pida solo los datos que falten. **Probar ejemplo** ejecuta el ejemplo local incluido en su ficha. Las operaciones que necesitan monitor, gestor de tareas o claves externas mostrarán un mensaje si esas dependencias no están configuradas. El catálogo incluye 93 habilidades; las herramientas mutantes o sensibles siguen fuera del allowlist ReAct.

## Flujos compuestos de herramientas

La nueva habilidad **Compositor de flujos** (`workflow_compose`) permite encadenar hasta ocho herramientas de análisis sin volver a copiar manualmente cada resultado. Cada paso tiene un ID, una habilidad permitida, argumentos y dependencias. Un campo de argumentos puede referirse a una salida anterior con `{"$ref":"id_del_paso.result.campo"}`.

- El compositor valida IDs, referencias, ciclos, dependencias, tamaños y formatos JSON antes de ejecutar.
- Solo acepta habilidades de la allowlist que sean de lectura/análisis; no admite escritura, tareas mutables, web search, shell ni control del PC.
- Si un paso falla, no se ejecutan los siguientes pasos y los pendientes se marcan como omitidos; el flujo nunca se devuelve como completado.
- Las capas muestran qué pasos podrían ser independientes, pero la ejecución actual es secuencial. No se promete paralelismo.
- Usa **Descubrir herramientas** (`tool_discover`) cuando no sepas qué especialista elegir. Muestra descripciones, ejemplos y señales de utilidad/fiabilidad.

Consulta `docs/WORKFLOW_COMPOSE.md` para un ejemplo completo.

## Nuevas herramientas transversales

- **Economía de juego:** detecta ciclos de conversión de monedas cuyo producto de tasas declarado podría generar recursos sin pérdida.
- **Fixtures de QA:** genera un ejemplo JSON válido y casos negativos de campos obligatorios, tipos y enumeraciones.
- **Registro de riesgos:** ordena riesgos por probabilidad × impacto y señala mitigaciones, responsables y disparadores ausentes.
- **OpenAPI:** ahora informa listas de parámetros mal formadas en vez de terminar en un error genérico.
- **Auditor de dependencias:** detecta ciclos, produce un orden topológico, capas elegibles para concurrencia y una ruta crítica estimada.
- **Detector de conflictos de requisitos:** compara condiciones normalizadas, valores exactos y límites mínimos/máximos; no interpreta automáticamente lenguaje natural.
- **Reporte de calibración:** calcula Brier, log-loss y error de calibración esperado a partir de predicciones y resultados históricos proporcionados; no entrena ni calibra por sí solo el modelo.

## Qué significa que las herramientas evolucionen

JARVIS registra uso, éxito/error, latencia y valoraciones. Esas señales ayudan a ordenar herramientas más útiles. No reescriben sus funciones, no amplían permisos ni entrenan automáticamente los pesos del modelo. Los cambios de código siguen requiriendo propuesta, aprobación, copia de seguridad y pruebas.
