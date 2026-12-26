# Expresiones del Showrunner e importación de sprites

## Qué viene incluido

Desde JARVIS-H 10.6.0, la interfaz incluye un pack visual fan-made de **16 retratos** integrado en `frontend/static/facepacks/showrunner/`. Se genera a partir del concepto visual que compartiste y está asignado a los **24 estados** del director de expresiones (neutral, curiosidad, pensamiento, sonrisa traviesa, sorpresa, risa, preocupación, escepticismo, enfado, orgullo y otros). El navegador carga este pack desde el primer inicio; no necesitas importar nada para ver un avatar expresivo.

Estas imágenes son ilustraciones nuevas de fans para el proyecto, **no son sprites oficiales ni una extracción del juego o de un Steam Workshop Face Pack**. Por eso no las presento como las expresiones originales exactas de Mr. Puzzles.

## Cómo usar tus expresiones originales

1. Usa los enlaces de Steam Workshop que aparecen en el panel para consultar el modelo y Face Packs, y comprueba permisos y condiciones antes de utilizarlos.
2. Si la textura viene en `.vtf`, expórtala a PNG con una herramienta compatible como VTFEdit. El importador acepta PNG, JPEG y WebP.
3. En el panel derecho, selecciona uno o varios archivos y pulsa **IMPORTAR EXPRESIONES**. Se reconocen automáticamente nombres conocidos como `mp-wink`, `mp-worried`, `mp-wideeye`, `mp-winksmirk`, `mp-what` y `mp-wahwahwah`.
4. Si el nombre no se reconoce, selecciona un estado facial y un sprite en los dos controles y pulsa **ASIGNAR SPRITE AL ESTADO**.
5. Los sprites importados se guardan localmente en `data/face_assets/mr_puzzles/` y **tienen prioridad** sobre las expresiones fan-made que vienen incluidas. Los sprites de cara se dibujan dentro de la pantalla del televisor; el pack de base contiene retratos completos y se muestra sobre el avatar.

## Límites y privacidad

- Máximo 5 MB por imagen, 4096 píxeles por lado y 16 megapíxeles.
- SVG, VTF directo, HTML y archivos ejecutables no se aceptan en el importador.
- Los sprites importados no se envían al proveedor LLM. SHA-256 identifica el archivo, pero no verifica autoría o licencia.
- El ZIP de distribución incluye el pack fan-made del proyecto, pero excluye imágenes originales importadas por el usuario y archivos personales.

## Referencias para recursos oficiales

- Modelo de Mr. Puzzles publicado por SMG4 Official: https://steamcommunity.com/sharedfiles/filedetails/?id=3232999356
- Face Extension Pack Part 1: https://steamcommunity.com/sharedfiles/filedetails/?id=3370485047
- Custom Face Pack Part 3: https://steamcommunity.com/sharedfiles/filedetails/?id=3352622477
- Custom Face Pack Part 6: https://steamcommunity.com/sharedfiles/filedetails/?id=3393640167

La disponibilidad y los términos de Workshop pueden cambiar. JARVIS-H no descarga ni redistribuye dichos recursos.
