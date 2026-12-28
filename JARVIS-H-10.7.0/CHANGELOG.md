# Changelog — JARVIS-H 10.7.0

## Actualizaciones posteriores a la 10.7.0 (v39 → v47)

El historial completo y verificado está en `IA.md` y en `docs/`. Resumen:

- **v39–v41**: capacidades reales del entorno (sonda CUDA/Playwright/preflight
  de voz), observador supervisado opt-in y procesamiento local ampliado.
  Catálogo: 191 herramientas (189 seguras).
- **v42–v44**: autoconciencia honesta (skill + endpoint + tarjeta), voz de
  anfitrión showrunner y endurecimiento tras auditoría externa (paquete sin
  datos, doctor por niveles, lock con hashes, `VALIDATION.txt` real).
- **v45**: routing adaptativo por tarea/complejidad/salud por modelo,
  verificación independiente (aritmética y Python generado), memoria con
  decaimiento y telemetría en vivo.
- **v46**: mejora integral activada por «mejoralo» — auditoría completa
  (pyflakes 0, CSRF 89/89) y mejoras en offline, verificador, memoria,
  interfaz y empaque (`LEEME_INSTALACION.txt`, `MANIFEST.txt` real).
- **v47**: hora en ciudades con zoneinfo, geometría y descuentos offline,
  chequeo de afirmaciones temporales (día, fecha y hora) en el verificador,
  búsqueda sin ruido de stopwords y skip-link de accesibilidad.

Validación vigente: `VALIDATION.txt` (suite completa en verde).

## 10.7.0 — Conversación adaptativa, actuación emocional y herramientas guiadas

- El director de expresiones ahora puntúa múltiples señales, filtra negaciones simples y permite decisiones según fase de trabajo y control de calidad.
- Se añade reacción conversacional: reconoce de forma conservadora frustración claramente expresada, humor y elogios, sin diagnosticar el estado emocional del usuario.
- La selección de voz admite más señales prosódicas (calma, alivio, frustración, afecto y cansancio).
- El perfil cognitivo añade un estilo de interacción y profundidad didáctica; el contrato orienta hacia conversación natural, apoyo calmado, mentor paciente o anfitrión lúdico.
- La identidad muestra calidez y continuidad sin fingir conciencia, experiencia o sentimientos humanos.
- Cada herramienta incluye preparación, pasos, comprobación, recuperación, dificultad y casos en los que no conviene usarla. `tool_discover` devuelve estas guías en las recomendaciones.
- Las guías Game Studio exigen indicar motor/plataforma, priorizar bloqueantes y validar en el motor real. No confunden auditorías estáticas con ejecución.
- Se documenta la referencia Pinterest `33073378510545528`: el pin exacto no pudo abrirse en el entorno; la colección relacionada encontrada en búsqueda no se usó como reemplazo. Las imágenes fan-made existentes permanecen identificadas correctamente.
- Validación: **461 pruebas Python aprobadas**; pruebas frontend de expresiones, importación de sprites, voz y Canvas simulada; sintaxis JS y compilación Python verificadas.
- No se entrenaron pesos del LLM. La ejecución en Chromium real, proveedor LLM remoto y compilación de EXE de Windows quedan fuera de esta validación.

## 10.5.0 — Puzzle Showrunner Interface & Cognitive Guidance

- Continúa la línea de versiones anteriores; consulta el archivo de proyecto para los cambios previos.
