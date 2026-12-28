# 2D Engine Lab — motor gráfico didáctico HTML5

Esta plantilla crea un motor 2D modular, no solo un prototipo. Abre `index.html` desde un servidor estático (por ejemplo, `python -m http.server 8000`) y visita `http://localhost:8000`.

## Subsistemas incluidos

- **Game loop de paso fijo:** simulación a 60 Hz, acumulador, límite de subpasos y delta máximo.
- **ECS-lite:** entidades con componentes, etiquetas, capas y datos separados.
- **Escenas y sistemas:** administración de entidades y funciones de actualización.
- **Input:** teclas pulsadas, mantenidas y liberadas.
- **Colisiones AABB:** detección entre rectángulos y contra tilemap; movimiento resuelto por eje.
- **Tilemap:** cuadrícula rectangular con símbolos y celdas configurables.
- **Cámara 2D:** seguimiento suavizado, límites y transformación pantalla/mundo.
- **Assets:** carga asíncrona con errores explícitos.
- **Partículas:** ráfagas con límite máximo y ciclo de vida.
- **Debug HUD:** FPS, entidades, subpasos y tiempo descartado (F3).

## Controles

WASD/flechas para mover; P/Escape para pausar; F3 para diagnóstico. Recoge los cristales y llega a la salida verde.

## Estructura

- `engine.js`: abstracciones reutilizables.
- `game.js`: ejemplo construido sobre el motor.
- `index.html`: canvas, HUD y explicación didáctica.
- `style.css`: interfaz responsive.

## Cómo ampliarlo

1. Añade `Animator` para cambiar sprites por estado.
2. Añade `RigidBody` y `Collider` para física más completa.
3. Integra `AudioMixer` y transiciones de escena.
4. Crea un editor de niveles que exporte JSON.
5. Implementa pruebas de colisiones, pausa, guardado y determinismo.
6. Perfila actualización/render antes de optimizar.

## Límites

Es un motor educativo Canvas con AABB simple. No incluye física continua, editor visual, iluminación dinámica, multijugador ni exportador nativo. Debe probarse en navegadores y resoluciones objetivo; no se afirma compatibilidad con Godot, Unity o WebGL.
