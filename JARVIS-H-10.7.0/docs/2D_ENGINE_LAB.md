# 2D Engine Lab — tutorial de construcción

## Crear el motor

1. Entra en **Workspace**, crea o abre un proyecto y selecciona `Motor gráfico 2D · HTML5 Engine Lab`.
2. Pulsa **CREAR BASE**. La plantilla genera cinco archivos en `templates/html5_2d_engine/`.
3. Exporta el proyecto y abre la carpeta de la plantilla desde tu editor. Ejecuta un servidor estático en esa carpeta (por ejemplo `python -m http.server 8000`) y abre `http://localhost:8000`.

## Cómo fluye el motor

`requestAnimationFrame` agenda cada fotograma. El motor suma el tiempo transcurrido a un acumulador y ejecuta simulaciones de tamaño fijo (1/60 s por defecto), con un límite de subpasos para evitar que una pestaña bloqueada intente simular demasiado tiempo de golpe. Después renderiza la escena.

- **Entity:** objeto del mundo con posición, tamaño, etiqueta, capa y componentes.
- **Component:** módulos opcionales con `start`, `update` y `draw`; separan comportamiento de la entidad.
- **Scene:** mantiene entidades y sistemas. Los cambios pendientes se aplican al final del paso para evitar modificar listas durante su iteración.
- **Input:** distingue teclas mantenidas de pulsaciones nuevas.
- **Camera2D:** sigue un objetivo suavemente y aplica el desplazamiento al mundo.
- **TileMap:** valida mapas rectangulares y colisiona cajas contra paredes.
- **AABB:** detección de intersección entre dos cajas rectangulares.
- **AssetLoader:** gestiona cargas asíncronas de imágenes y errores.
- **ParticleSystem:** emite partículas con límite y duración.
- **Debug HUD:** muestra FPS, cantidad de entidades, subpasos y tiempo descartado mediante F3.

## Pruebas didácticas

1. Cambia `player.speed` y observa el movimiento; la velocidad se expresa en píxeles por segundo.
2. Cambia `fps` en el constructor de `Engine` y compara el paso fijo con los FPS de render.
3. Cambia un `#` por `.` en `rows` para abrir un pasillo. Comprueba que `TileMap` rechaza mapas con filas de diferente longitud.
4. Cambia el `smoothing` de la cámara para comparar seguimiento lento y directo.
5. Cambia la cantidad de partículas y su `life`; observa el límite de memoria del emisor.
6. Pulsa F3 para inspeccionar FPS, subpasos y entidades.

## Límites

Es un motor de aprendizaje Canvas 2D, no un sustituto completo de Godot o Unity. Las colisiones son AABB simples, no hay física continua, rigid bodies, editor visual de niveles, iluminación, audio de producción, multijugador, scripting sandbox ni exportación nativa. Antes de un juego comercial, añade pruebas deterministas, controles de rendimiento, accesibilidad y pruebas reales en los navegadores objetivo.
