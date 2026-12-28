# v23 — Reconstructor (TXT → archivos) y laboratorio local de tareas complejas

Dos piezas aportadas por el usuario (generadas con otra IA), **revisadas,
probadas e integradas** en esta versión. El propio texto entregado distingue
honestamente entre *mejorar la coordinación del modelo* (lo que hacen estas
piezas) y *entrenar sus pesos* (lo que ninguna de las dos hace).

## 1. `tools/reconstruir_jarvis.py` — del documento de texto al árbol real

Convierte el `.txt` completo de vuelta en la carpeta del proyecto:

```
python reconstruir_jarvis.py JARVIS-H-10.7.0-v23-completo.txt
python reconstruir_jarvis.py mi_documento.txt --salida MI_CARPETA
```

Seguridad (revisada línea a línea y fijada por tests):

- Rechaza rutas con `..`, vacías, con punto/espacio final, caracteres
  prohibidos de Windows (`\:<>"|?*`, controles) y nombres reservados
  (`CON`, `PRN`, `AUX`, `NUL`, `COM1`–`LPT9`).
- Detecta duplicados y conflictos archivo/carpeta **sin distinguir
  mayúsculas** (un `Core/A.py` y un `core/a.py` no pueden coexistir).
- Se niega a escribir si la carpeta de salida ya existe y abre cada archivo
  en modo exclusivo (`"x"`): jamás sobrescribe.
- Ajuste menor de revisión: recorta el salto de línea que el formato antepone
  a cada separador, para que el contenido quede intacto.
- **Round-trip verificado**: el TXT entregado reconstruye los 241 archivos
  con **0 diferencias reales** frente a los originales (salvo, como mucho,
  el salto de línea final en archivos que no lo traían).

## 2. `jarvis_lab.py` — laboratorio local independiente

CLI autónoma en la raíz del proyecto (solo biblioteca estándar, Python 3.10+).
**No toca el servidor de JARVIS-H ni hereda sus permisos**; habla únicamente
con un Ollama local (`127.0.0.1:11434`, con `ProxyHandler({})` para ignorar
proxies del sistema).

- **Modo profundo** (`resolver`, por defecto): cuatro consultas separadas —
  plan con criterios de aceptación → borrador → revisión/contraste →
  versión final. `--revisor` permite usar otro modelo para revisar;
  `--modo directo` hace una sola consulta.
- **Memoria local por proyecto** (SQLite en `data/jarvis_lab/<proyecto>.sqlite3`):
  nada se guarda sin tu orden explícita (`recordar`); `memoria` lista,
  `olvidar <id>` borra, y al resolver se recuperan las notas más relevantes
  por solape de palabras. Detalle de implementación documentado: el
  `INSERT OR IGNORE` consume ids del `AUTOINCREMENT` ante duplicados, así
  que pueden quedar huecos en la numeración (inofensivo).
- **`--fuente`** (hasta 3 documentos de texto, ≤64 KB c/u, recortados a 3600
  caracteres en el contexto): se usan como datos de la tarea y no se guardan.
- **`--imagen`** con `--modelo-vision`: un modelo visual local describe la
  imagen; la descripción entra como **evidencia no verificada**.
- **Higiene frente a inyección de prompt**: el prompt de sistema declara que
  documentos, notas y salidas de otros modelos son *datos, no instrucciones*,
  y prohíbe inventar acciones, fuentes o pruebas ejecutadas.

Límites honestos (los mismos que declara la pieza original): la revisión
mejora el proceso, pero **no comprueba hechos por sí sola ni ejecuta pruebas**
sobre el código que redacte el modelo. Sin Ollama corriendo, falla limpio:
`Error: No se pudo completar la consulta a Ollama: ...` con código de salida 1
y sin traceback (fijado por test).

## 3. Verificación

- `tests/test_129_v23_lab_rebuilder.py` (9 tests): round-trip del
  reconstructor, rechazos (traversal, duplicado case-fold, carpeta
  existente), ciclo completo de memoria por CLI en carpeta temporal,
  fallo limpio sin Ollama, proyecto inválido, ranking de notas relevantes,
  flujo profundo de 4 etapas con `chat` simulado (sin red) e invariantes
  de seguridad en la fuente (solo localhost, sin `subprocess`/`os.system`).
- Suite completa: **670 passed** + 7/7 `.cjs` (sin cambios de frontend).
  Sin habilidades nuevas: los conteos se mantienen en **184/182** a propósito
  — el laboratorio queda como CLI independiente, como fue diseñado.
- LOC: 41.713 (mismo conteo que v22).
- El `.txt` de entrega se regeneró como `JARVIS-H-10.7.0-v23-completo.txt`
  incluyendo ambas piezas, sus tests y esta documentación.

## Pendiente (honesto)

Integrar `resolver` como habilidad/UI web exigiría conectar el agente con
Ollama respetando la allowlist y CSRF actuales; no se hizo en esta pasada
para no ampliar permisos sin necesidad. El laboratorio ya es usable tal cual
desde terminal, que es como fue diseñado.
