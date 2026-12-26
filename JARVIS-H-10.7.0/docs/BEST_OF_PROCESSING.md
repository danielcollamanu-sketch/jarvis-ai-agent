# Best-of por tarea + mejora de procesamiento (10.7.x)

Inspirado en el Short **«La mejor IA para cada cosa (y no es ChatGPT)»**
(José Siles): no hay una única IA ganadora; cada tarea tiene una especialista.
JARVIS-H aplica eso a su propio pipeline sin llamar a servicios externos:
un router determinista (`core/brain/best_of.py`) elige el perfil según el
mensaje y la clasificación cognitiva, y el agente inyecta su contrato de
procesamiento (fortalezas, pasos, fundamento y controles) en el prompt y en
los metadatos `cognitive_profile.best_of`. No añade llamadas al modelo.

## Mapa del ranking → cualidades aplicadas en JARVIS-H

| Tarea | Ganadora del vídeo | Cualidades adoptadas | Perfil JARVIS-H |
|---|---|---|---|
| ✍️ Escribir | Claude | prosa y tono sostenidos; reescritura por pasadas (estructura → claridad → tono); obediencia de formato/longitud | `escritura` |
| 🔎 Investigar | Perplexity | fuentes y fechas primero; síntesis multi-fuente; citar solo lo recuperado; incertidumbre declarada | `investigacion` |
| 💻 Apps y webs | Replit | ciclo construir → ejecutar → probar → iterar; proyecto aislado; evidencia de ejecución real | `apps_web` |
| 🎓 Estudiar | NotebookLM | responder desde **tus** documentos primero; esquema-guía; práctica y autoevaluación | `estudio` |
| 👨‍💻 Programar | Claude Code | leer el repo antes de editar; cambios mínimos; tests ejecutados y diff claro | `codigo` |
| 💰 Negocios | Claude | oferta/cliente/problema; supuestos explícitos; validación barata; sin promesas de ingresos | `negocios` |
| (5 de 6, sin ganar) | ChatGPT | todoterreno equilibrado como fallback adaptativo | `general` |

El desempate es deliberado y determinista: investigación manda (fundamentar
es lo crítico), luego apps web (su lazo incluye código), código, estudio
(con bonus si mencionas *tus* documentos), escritura y negocios.

## Mejoras de procesamiento aplicadas

1. **Caché LRU de `CognitiveEngine.analyze()`** (`core/brain/cognition.py`):
   el mismo mensaje se analizaba 2–3 veces por turno (pipeline, sizing del
   catálogo en memoria y endpoint SSE). El perfil es determinista para una
   config fija, así que se cachea por `(mensaje, tipo, modo)` con tope 512.
2. **Empaquetado de contexto sin duplicados** (`core/brain/processing.py`):
   las fuentes recuperadas (reciente, memoria relevante, biblioteca, hechos)
   se solapan; ahora los bloques exactos repetidos se emiten una vez y las
   líneas largas ya enviadas por una fuente prioritaria no se repiten.
   Mismo contrato de presupuesto y prioridades que antes.
3. **Router best-of sin coste de modelo**: la especialización viaja en el
   brief operativo; la verificación determinista existente (`ResponseVerifier`)
   y los controles por perfil quedan visibles en `cognitive_profile.best_of`.

## Medición (benchmarks locales, 2026-12-26)

- `analyze()` ×300 mismo mensaje: sin caché ≈ 98,8 ms → con caché ≈ 0,2 ms
  (**~509×** en hits; en el pipeline real elimina 1–2 análisis completos por turno).
- Contexto sintético con solape típico (reciente + relevante + hechos):
  5.816 → 2.746 caracteres (**−52,8 %** de tokens a procesar, sin perder
  contenido único).

## Honestidad de límites

- Los perfiles son *inspiración* de diseño: JARVIS-H no invoca a Claude,
  Perplexity, Replit ni NotebookLM; aplica sus fortalezas con sus propios
  modelos/herramientas.
- `investigacion` exige fuentes reales: cita solo URLs presentes en el
  contexto recuperado (búsqueda o biblioteca) y declara los huecos.
- La calidad final sigue dependiendo del modelo conectado (Ollama/OpenAI-compatible);
  ver `IA.md`.
