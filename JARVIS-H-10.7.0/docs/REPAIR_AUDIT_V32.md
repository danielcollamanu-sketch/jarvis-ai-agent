> **Nota de integración (v36):** informe externo sobre la v32. Algunas cifras (776 pruebas) corresponden a aquella revisión; la suite verificada del proyecto se indica en `IA.md`. Se conserva como registro histórico.

# Revisión técnica de JARVIS-H 10.7.0 — v32 reparada

Fecha de revisión: 27 de diciembre de 2026.

## Alcance

Se inspeccionaron los módulos Python y JavaScript, configuración YAML, pruebas existentes, entrypoint de producción, diagnóstico, y el pipeline de voz XTTS/Piper/RVC. Se mantuvieron las funciones y las interfaces existentes; los cambios se centraron en validación, aislamiento de archivos, fallbacks y diagnóstico.

## Cambios aplicados

1. **Arranque y diagnóstico**
   - El SDK `openai` se informa como dependencia opcional para el proveedor compatible. Su ausencia no bloquea el modo offline.
   - `--doctor` soporta configuración ausente o YAML inválido y no depende de cargarla previamente en `main.py`.
   - `--version` conserva una ruta de recuperación usando `VERSION`.
   - Puertos, backups y tamaños de logs exigen enteros reales; valores fraccionarios no se truncarán silenciosamente.

2. **Voz Mr. Puzzles**
   - XTTS consume rutas locales configurables `JARVIS_XTTS_MODEL` y `JARVIS_XTTS_CONFIG`; no usa el nombre del registro que puede descargar pesos.
   - Piper solo se considera listo si existen el ejecutable y el modelo ONNX.
   - Si XTTS no está completo, se intenta el respaldo Piper. La resolución de modelos relativos respeta la raíz del proyecto.
   - XTTS valida sus archivos locales y el WAV de referencia, rechaza modelos enlazados simbólicamente y convierte fallos de inferencia en errores recuperables para intentar Piper. RVC valida WAV RIFF/WAVE, entradas regulares y salidas no simbólicas.
   - Los resultados se guardan dentro de `runtime/voice` (o el directorio privado configurado), mediante escritura atómica. Se rechazan rutas fuera del directorio, incluidos escapes mediante `..` o padres simbólicos.
   - La GPU CUDA se utiliza cuando PyTorch confirma disponibilidad; en otro caso XTTS selecciona CPU. La conversión real con pesos RVC depende de la instalación del usuario.

3. **Empaquetado y automatización**
   - Se añadió `.github/workflows/ci.yml` para Python 3.11, 3.12 y 3.13, tests, smoke tests frontend y preflight.
   - `.gitignore` y `.dockerignore` excluyen pesos privados, audios de referencia y salidas temporales.

## Límites de esta validación

La suite Python terminó con 776 pruebas aprobadas y 1 omitida. Las pruebas XTTS/Piper/RVC usan dobles de prueba para verificar contratos, rutas, argv, límites y manejo de errores. No se realizó inferencia con una GPU física, ni se verificó un `.pth`, `.index`, un modelo XTTS local o un modelo Piper del usuario, porque esos modelos y el motor externo RVC no vienen incluidos en el ZIP. Tampoco se construyó un ejecutable Windows ni se lanzó un navegador Chromium real.

El éxito de pruebas automatizadas no garantiza que un modelo RVC externo sea compatible con la CLI instalada. Para esa última comprobación, JARVIS debe ejecutar la instalación concreta del usuario y el diagnóstico debe confirmar cada archivo requerido.
