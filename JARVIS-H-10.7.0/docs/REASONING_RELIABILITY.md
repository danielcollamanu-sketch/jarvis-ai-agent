# Motor de razonamiento y fiabilidad — 10.5.0

Este módulo no añade consciencia ni entrena los pesos del modelo. Mejora la coordinación entre el clasificador, la memoria recuperada, las herramientas deterministas, el proveedor LLM y la auditoría final.

## Cómo procesa una solicitud

1. **Clasificación:** estima categoría, intención, complejidad, riesgo, actualidad, necesidad de datos, incertidumbre y acciones externas.
2. **Presupuesto:** elige modo rápido, automático o profundo, con límites de contexto, herramientas y recuperación.
3. **Recuperación:** reúne historial, preferencias, hechos y correcciones; los almacenes opcionales fallidos no cancelan el resto del contexto.
4. **Planificación:** identifica especialidades, etapas, entregables y controles de aceptación para tareas multi-etapa.
5. **Ejecución ReAct:** usa únicamente herramientas explícitamente autorizadas. El límite de llamadas se aplica en el bucle real; una propuesta adicional se registra como bloqueada y no se ejecuta.
6. **Verificación:** comprueba formatos, requisitos de respuesta, fallos de herramientas, citas solicitadas y afirmaciones de ejecución.
7. **Persistencia:** guarda mensajes y experiencia por separado. Si la memoria falla, la respuesta no se pierde y el estado queda como `degraded`.

Los factores del perfil cognitivo son señales heurísticas explicables, no puntuaciones de verdad ni probabilidades calibradas. No se expone una cadena de pensamiento privada: el modelo recibe una lista de control operativa y el usuario recibe conclusiones, método resumido, supuestos y límites.

## Tres herramientas nuevas de razonamiento

### `dependency_graph_audit`

Usa `nodes` con `id`, `label` opcional y `duration_minutes`, además de `edges` con `from` y `to`. Devuelve detección de ciclos, orden topológico estable, capas elegibles para concurrencia y ruta crítica estimada.

Ejemplo mínimo:

```json
{
  "nodes": [
    {"id": "design", "duration_minutes": 30},
    {"id": "code", "duration_minutes": 60},
    {"id": "test", "duration_minutes": 20}
  ],
  "edges": [
    {"from": "design", "to": "code"},
    {"from": "code", "to": "test"}
  ]
}
```

La duración es una estimación declarada. Las capas paralelizables no significan que el agente esté ejecutando tareas simultáneamente.

### `requirements_conflict_audit`

Normaliza requisitos por `subject` y admite operadores `equals`, `not_equals`, `minimum`, `maximum`, `requires` y `forbids`. Detecta valores exactos incompatibles, valores que contradicen límites y algunas condiciones explícitas requeridas/prohibidas.

Ejemplo:

```json
{
  "requirements": [
    {"id": "R1", "subject": "timeout", "operator": "minimum", "value": 20},
    {"id": "R2", "subject": "timeout", "operator": "maximum", "value": 10}
  ]
}
```

No interpreta requisitos en lenguaje natural por sí sola. Primero hay que convertirlos a atributos comparables; el modelo debe señalar cualquier conversión semántica incierta.

### `confidence_calibration_report`

Recibe observaciones con `probability` de 0 a 1 y `outcome` booleano o 0/1. Calcula Brier score, log-loss, accuracy a umbral 0.5 y expected calibration error por intervalos.

Ejemplo:

```json
{
  "observations": [
    {"id": "F1", "probability": 0.8, "outcome": true},
    {"id": "F2", "probability": 0.3, "outcome": false}
  ],
  "bins": 5
}
```

Usa predicciones y resultados conocidos, no impresiones subjetivas. Las muestras pequeñas son inestables. El informe no entrena ni modifica el modelo.

## Configuración de contexto

En `config/config.yaml`, el bloque `llm` contiene:

- `max_memory_context_chars`: límite de caracteres del contexto recuperado; se limita internamente a 2.000–32.000.
- `max_system_addendum_chars`: límite del bloque de instrucciones operativas; se limita a 2.000–16.000.

La recuperación del agente y el envío al proveedor son dos etapas distintas. El límite del cliente LLM se aplica realmente en `chat` y `chat_stream`, y añade una marca explícita si debe recortar contenido. Ajusta estos valores a la ventana de contexto efectiva del modelo conectado: más caracteres no garantizan mejor razonamiento si provocan saturación o truncamiento del proveedor.

## Interpretación de verificación

- `passed` significa que no se detectaron incumplimientos deterministas de formato o trazabilidad en las reglas habilitadas.
- `passed` no certifica veracidad, legalidad, seguridad completa, ejecución real ni calidad subjetiva.
- Una cita presente no prueba que su contenido respalde la afirmación; la autenticidad, actualidad y pertinencia de las fuentes deben revisarse.
- Las auditorías estáticas no sustituyen pruebas reales en navegadores, motores de juego, hardware, servidores o herramientas creativas.


## Robustez del proveedor y calidad de proyectos (10.5.0)

El cliente LLM aplica hasta dos reintentos configurables para fallos transitorios, con backoff exponencial limitado a dos segundos. Los estados de autenticación y otras respuestas 4xx permanentes no se reintentan. El modelo alternativo se intenta después de agotar los reintentos del modelo elegido. Los detalles internos de las excepciones se registran localmente por tipo y no se envían íntegros al navegador.

Los planes de los tres estudios distinguen cuatro alcances: prototipo, estándar, avanzado y producción. Los niveles superiores agregan fases propias del dominio y cada fase incluye entregable y puerta de calidad. La auditoría transversal de proyectos busca higiene documental, pruebas, manifiestos y posibles secretos incrustados; no ejecuta código ni medios y no sustituye un escáner de secretos especializado.


El almacenamiento de proyectos usa conexiones SQLite de corta duración con commit/rollback y cierre garantizado. Las comprobaciones de integridad de diagnósticos y backups usan conexiones de solo lectura que también se cierran explícitamente. Esto evita depender del recolector de basura para liberar descriptores y locks.

## 10.6.0 — Razonamiento operativo y enseñanza

El briefing añade una secuencia de verificación operativa: identificar objetivo/restricciones, separar hechos de inferencias, comparar alternativas, reconocer dependencias/riesgos, validar criterios de aceptación y corregir defectos observables. El directorio de herramientas comunica ahora el mejor caso de uso, pasos, resultados y límites. Esto mejora la organización del trabajo y la didáctica, pero no cambia los pesos del modelo ni hace infalibles las conclusiones.


## 10.7.0 — Estilo conversacional y enseñanza contextual

El perfil cognitivo añade `interaction_mode`, `explanation_depth` e `interaction_signals`. Los modos son `natural_conversational`, `supportive_calm`, `calm_professional`, `patient_mentor` y `theatrical_playful`. La selección se basa en señales explícitas (por ejemplo, el usuario dice que está frustrado o pide aprender desde cero), además de la categoría y el riesgo estimado. Es una política de presentación, no una medición clínica ni una detección de emociones infalible.

El prompt pide continuidad pertinente, calidez, humor moderado, empatía práctica, ejemplos graduales y ritmo natural. También establece que el sistema no debe atribuirse conciencia o sentimientos humanos. Se mantiene la prohibición de exponer cadenas privadas de pensamiento; se presentan conclusiones, criterios verificables, supuestos y un resumen útil del método.

El director de avatar puntúa varias señales en lugar de detenerse en la primera coincidencia. Puede considerar texto del usuario, texto de respuesta, fase y estado de calidad. Una señal de malestar explícita favorece una respuesta visual empática; una revisión fallida favorece preocupación. Las reglas son heurísticas visuales y no sustituyen un modelo emocional validado.

## Herramientas guiadas 10.7.0

Cada herramienta expone `best_for`, `before_you_start`, `steps`, `returns`, `verify`, `if_it_fails`, `avoid_when`, `difficulty` y `limits`. Las recomendaciones de `tool_discover` incluyen la guía completa. Esto mejora selección, preparación y recuperación; no eleva automáticamente la fiabilidad semántica del resultado.
