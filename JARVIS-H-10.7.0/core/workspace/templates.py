from __future__ import annotations

import shutil
import uuid
from pathlib import Path
from typing import Any

from core.workspace.projects import ProjectStore


class TemplateError(ValueError):
    pass


TEMPLATES: dict[str, dict[str, Any]] = {
    "html_canvas_game": {
        "name": "Juego 2D · HTML Canvas",
        "description": "Prototipo vertical jugable con menú, pausa, vidas, enemigos, puntuación, controles táctiles y diseño responsive.",
        "files": {
            "index.html": """<!doctype html>
<html lang=\"es\">
<head>
  <meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1,viewport-fit=cover\">
  <meta name=\"theme-color\" content=\"#090f1c\"><title>Neon Run · Prototipo</title>
  <link rel=\"stylesheet\" href=\"style.css\">
</head>
<body>
  <main class=\"game-shell\">
    <header><p class=\"eyebrow\">GAME STUDIO / PROTOTIPO 01</p><h1>NEON <span>RUN</span></h1><p>Recoge los núcleos, esquiva los drones y sobrevive.</p></header>
    <section class=\"hud\" aria-label=\"Estado de partida\">
      <div><small>PUNTOS</small><b id=\"score\">0000</b></div><div><small>VIDAS</small><b id=\"lives\">♥ ♥ ♥</b></div><div><small>TIEMPO</small><b id=\"time\">00:00</b></div><div><small>ESTADO</small><b id=\"state\">MENÚ</b></div>
    </section>
    <div class=\"canvas-frame\"><canvas id=\"game\" width=\"960\" height=\"600\" tabindex=\"0\" role=\"img\" aria-label=\"Juego Neon Run. Usa WASD, las flechas o los controles táctiles para moverte.\"></canvas>
      <div id=\"overlay\" class=\"overlay\"><h2 id=\"overlay-title\">PREPARADO?</h2><p id=\"overlay-copy\">Recoge los núcleos y evita los drones.</p><button id=\"start\" type=\"button\">INICIAR PARTIDA</button></div>
    </div>
    <nav class=\"controls\" aria-label=\"Controles del juego\"><button id=\"pause\" type=\"button\">PAUSAR</button><button id=\"restart\" type=\"button\">REINICIAR</button><span>WASD / FLECHAS · P PARA PAUSAR</span></nav>
    <div class=\"touch-pad\" aria-label=\"Controles táctiles\"><button data-control=\"up\" aria-label=\"Arriba\">▲</button><div><button data-control=\"left\" aria-label=\"Izquierda\">◀</button><button data-control=\"down\" aria-label=\"Abajo\">▼</button><button data-control=\"right\" aria-label=\"Derecha\">▶</button></div></div>
    <p id=\"live-status\" class=\"sr-only\" aria-live=\"polite\">Juego preparado.</p>
    <footer>HTML CANVAS · DELTA TIME · INPUT MULTIPLATAFORMA · SIN RECURSOS EXTERNOS</footer>
  </main>
  <script src=\"game.js\" defer></script>
</body></html>
""",
            "style.css": """*{box-sizing:border-box}body{margin:0;min-height:100vh;padding:24px;background:radial-gradient(circle at 50% -15%,#283a67 0,transparent 44%),#080d17;color:#eaf3ff;font:15px/1.5 system-ui,sans-serif;display:grid;place-items:center}.game-shell{width:min(100%,1040px)}header{text-align:center;margin:0 0 16px}.eyebrow{font:10px ui-monospace,monospace;letter-spacing:2px;color:#91a5d5}h1{margin:4px 0;font-size:clamp(32px,6vw,54px);letter-spacing:7px}h1 span{color:#63e6eb}header p:last-child{margin:4px;color:#aebbd3}.hud{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin-bottom:9px}.hud div{padding:9px 12px;border:1px solid #283958;border-radius:9px;background:#111b2d}.hud small{display:block;color:#8293b4;font:9px ui-monospace,monospace;letter-spacing:1px}.hud b{color:#f3d58b;font:700 17px ui-monospace,monospace}.canvas-frame{position:relative;overflow:hidden;border:1px solid #42577c;border-radius:15px;background:#091322;box-shadow:0 20px 55px #0008}.canvas-frame canvas{display:block;width:100%;height:auto;aspect-ratio:8/5;touch-action:none;outline:none}.overlay{position:absolute;inset:0;display:grid;align-content:center;justify-items:center;padding:18px;text-align:center;background:#071020d9;backdrop-filter:blur(4px)}.overlay.hidden{display:none}.overlay h2{margin:0;color:#f4d88e;font-size:clamp(23px,4vw,38px);letter-spacing:3px}.overlay p{color:#bdc9df}.overlay button,.controls button,.touch-pad button{border:1px solid #70e4e8;border-radius:8px;background:linear-gradient(145deg,#226575,#153747);color:white;padding:10px 16px;font-weight:800;cursor:pointer}.overlay button:hover,.controls button:hover,.touch-pad button:hover{filter:brightness(1.2)}.controls{display:flex;align-items:center;gap:9px;margin-top:10px}.controls button{padding:8px 13px;font-size:11px}.controls span{margin-left:auto;color:#8494b3;font:9px ui-monospace,monospace}.touch-pad{display:none;justify-content:space-between;align-items:center;margin-top:12px}.touch-pad>div{display:flex;gap:6px}.touch-pad button{width:45px;height:42px;padding:0;touch-action:none}.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}footer{text-align:center;margin-top:16px;color:#637595;font:9px ui-monospace,monospace;letter-spacing:1px}@media(max-width:680px){body{padding:13px}.hud b{font-size:14px}.hud div{padding:7px}.touch-pad{display:flex}.controls span{font-size:8px}}@media(prefers-reduced-motion:reduce){*{scroll-behavior:auto!important;transition:none!important}}
""",
            "game.js": """'use strict';
(() => {
  const canvas = document.querySelector('#game');
  const ctx = canvas && canvas.getContext('2d');
  const ui = {
    score: document.querySelector('#score'), lives: document.querySelector('#lives'),
    time: document.querySelector('#time'), state: document.querySelector('#state'),
    overlay: document.querySelector('#overlay'), title: document.querySelector('#overlay-title'),
    copy: document.querySelector('#overlay-copy'), live: document.querySelector('#live-status')
  };
  if (!canvas || !ctx || Object.values(ui).some((node) => !node)) return;

  const WIDTH = canvas.width, HEIGHT = canvas.height;
  const input = new Set();
  const player = {x: WIDTH / 2, y: HEIGHT / 2, radius: 16, speed: 275, invulnerable: 0};
  let cores = [], drones = [], score = 0, lives = 3, elapsed = 0, mode = 'ready', previous = 0, animation = 0;
  const random = (min, max) => min + Math.random() * (max - min);
  const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
  const distance = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);

  function spawnCore() { return {x: random(34, WIDTH - 34), y: random(34, HEIGHT - 34), radius: 10, pulse: 0}; }
  function spawnDrone(index) { return {x: random(55, WIDTH - 55), y: random(55, HEIGHT - 55), radius: 18, speed: 55 + index * 10, phase: random(0, Math.PI * 2)}; }
  function syncHud() {
    ui.score.textContent = String(score).padStart(4, '0');
    ui.lives.textContent = `${'♥ '.repeat(lives)}${'· '.repeat(3 - lives)}`.trim();
    const seconds = Math.floor(elapsed); ui.time.textContent = `${String(Math.floor(seconds / 60)).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`;
    ui.state.textContent = ({ready:'MENÚ', running:'EN CURSO', paused:'PAUSA', over:'FIN'})[mode];
  }
  function setMode(next, title, copy) {
    mode = next; ui.overlay.classList.toggle('hidden', next === 'running');
    if (title) ui.title.textContent = title; if (copy) ui.copy.textContent = copy;
    syncHud(); ui.live.textContent = ({ready:'Juego preparado.', running:'Partida iniciada.', paused:'Partida pausada.', over:`Partida terminada. Puntuación ${score}.`})[mode];
  }
  function reset() {
    score = 0; lives = 3; elapsed = 0; player.x = WIDTH / 2; player.y = HEIGHT / 2; player.invulnerable = 0;
    cores = Array.from({length: 5}, spawnCore); drones = Array.from({length: 2}, (_, i) => spawnDrone(i));
    input.clear(); previous = 0; setMode('ready', 'PREPARADO?', 'Recoge los núcleos y evita los drones.'); draw();
  }
  function start() { if (mode === 'over' || mode === 'ready') reset(); setMode('running'); canvas.focus(); }
  function togglePause() { if (mode === 'running') setMode('paused', 'PAUSA', 'Pulsa CONTINUAR o P para volver.'); else if (mode === 'paused') setMode('running'); }
  function update(dt) {
    if (mode !== 'running') return;
    elapsed += dt; player.invulnerable = Math.max(0, player.invulnerable - dt);
    let dx = Number(input.has('right') || input.has('d') || input.has('arrowright')) - Number(input.has('left') || input.has('a') || input.has('arrowleft'));
    let dy = Number(input.has('down') || input.has('s') || input.has('arrowdown')) - Number(input.has('up') || input.has('w') || input.has('arrowup'));
    const magnitude = Math.hypot(dx, dy) || 1; dx /= magnitude; dy /= magnitude;
    player.x = clamp(player.x + dx * player.speed * dt, player.radius, WIDTH - player.radius);
    player.y = clamp(player.y + dy * player.speed * dt, player.radius, HEIGHT - player.radius);
    for (const drone of drones) {
      drone.phase += dt; const angle = Math.atan2(player.y - drone.y, player.x - drone.x) + Math.sin(drone.phase) * 0.18;
      drone.x = clamp(drone.x + Math.cos(angle) * drone.speed * dt, drone.radius, WIDTH - drone.radius);
      drone.y = clamp(drone.y + Math.sin(angle) * drone.speed * dt, drone.radius, HEIGHT - drone.radius);
      if (player.invulnerable <= 0 && distance(player, drone) < player.radius + drone.radius - 3) {
        lives -= 1; player.invulnerable = 1.25; player.x = WIDTH / 2; player.y = HEIGHT / 2;
        if (lives <= 0) { setMode('over', 'FIN DE LA PARTIDA', `Puntuación final: ${score}. Pulsa reiniciar para otra ronda.`); break; }
      }
    }
    if (mode !== 'running') return;
    cores = cores.filter((core) => {
      if (distance(player, core) < player.radius + core.radius) { score += 10; cores.push(spawnCore()); return false; }
      return true;
    });
    for (const core of cores) core.pulse += dt;
    syncHud();
  }
  function draw() {
    ctx.clearRect(0, 0, WIDTH, HEIGHT);
    const gradient = ctx.createLinearGradient(0, 0, WIDTH, HEIGHT); gradient.addColorStop(0, '#101e38'); gradient.addColorStop(1, '#080f1d');
    ctx.fillStyle = gradient; ctx.fillRect(0, 0, WIDTH, HEIGHT);
    ctx.strokeStyle = '#8bb3dd12'; ctx.lineWidth = 1;
    for (let x = 0; x <= WIDTH; x += 40) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, HEIGHT); ctx.stroke(); }
    for (let y = 0; y <= HEIGHT; y += 40) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(WIDTH, y); ctx.stroke(); }
    for (const core of cores) { const radius = core.radius + Math.sin(core.pulse * 4) * 2; ctx.beginPath(); ctx.arc(core.x, core.y, radius, 0, Math.PI * 2); ctx.fillStyle = '#f4d477'; ctx.shadowColor = '#f4d477'; ctx.shadowBlur = 18; ctx.fill(); ctx.shadowBlur = 0; }
    for (const drone of drones) { ctx.beginPath(); ctx.arc(drone.x, drone.y, drone.radius, 0, Math.PI * 2); ctx.fillStyle = '#d86b88'; ctx.shadowColor = '#d86b88'; ctx.shadowBlur = 17; ctx.fill(); ctx.shadowBlur = 0; ctx.fillStyle = '#25172b'; ctx.fillRect(drone.x - 7, drone.y - 3, 14, 6); }
    if (player.invulnerable <= 0 || Math.floor(player.invulnerable * 12) % 2 === 0) { ctx.beginPath(); ctx.arc(player.x, player.y, player.radius, 0, Math.PI * 2); ctx.fillStyle = '#62e8ef'; ctx.shadowColor = '#62e8ef'; ctx.shadowBlur = 20; ctx.fill(); ctx.shadowBlur = 0; ctx.fillStyle = '#10253a'; ctx.beginPath(); ctx.arc(player.x + 5, player.y - 4, 4, 0, Math.PI * 2); ctx.fill(); }
  }
  function frame(now) { const dt = previous ? clamp((now - previous) / 1000, 0, 0.05) : 0; previous = now; update(dt); draw(); animation = requestAnimationFrame(frame); }
  window.addEventListener('keydown', (event) => { const key = event.key.toLowerCase(); if (['arrowup','arrowdown','arrowleft','arrowright',' '].includes(key)) event.preventDefault(); input.add(key); if (key === 'p' || key === 'escape') togglePause(); if (key === 'enter' && mode !== 'running') start(); });
  window.addEventListener('keyup', (event) => input.delete(event.key.toLowerCase()));
  window.addEventListener('blur', () => { input.clear(); if (mode === 'running') setMode('paused', 'PAUSA', 'La ventana perdió el foco. Reanuda cuando estés listo.'); });
  document.querySelector('#start').addEventListener('click', () => mode === 'paused' ? setMode('running') : start());
  document.querySelector('#pause').addEventListener('click', togglePause);
  document.querySelector('#restart').addEventListener('click', () => { reset(); start(); });
  document.querySelectorAll('[data-control]').forEach((button) => {
    const key = button.dataset.control;
    button.addEventListener('pointerdown', (event) => { event.preventDefault(); button.setPointerCapture?.(event.pointerId); input.add(key); });
    ['pointerup','pointercancel','lostpointercapture'].forEach((name) => button.addEventListener(name, () => input.delete(key)));
  });
  document.addEventListener('visibilitychange', () => { if (document.hidden && mode === 'running') togglePause(); });
  reset(); animation = requestAnimationFrame(frame);
  window.addEventListener('pagehide', () => cancelAnimationFrame(animation), {once:true});
})();
""",
            "README.md": """# Neon Run · Juego 2D HTML Canvas\n\nAbre `index.html` en un navegador moderno. Es un prototipo vertical que incluye menú, pausa, reinicio, puntuación, vidas, núcleos coleccionables, drones perseguidores, controles de teclado y controles táctiles.\n\n## Controles\n- WASD o flechas: mover\n- P o Escape: pausar/reanudar\n- Enter: iniciar/reanudar desde el teclado\n- En móvil: usa el pad táctil\n\n## Arquitectura\n- `game.js`: estado, actualización, colisiones, entrada y renderizado\n- `style.css`: interfaz responsive y HUD\n- `index.html`: estructura accesible y controles\n\n## Verificación\nLa plantilla puede pasar por el auditor estático de GAME STUDIO. Eso no sustituye ejecutar el juego y probarlo en los navegadores y dispositivos objetivo.\n""",
        },
    },
    "pygame_2d": {
        "name": "Juego 2D · Python/Pygame",
        "description": "Prototipo jugable con estados, oleadas, colisiones, delta time, pausa y cierre seguro.",
        "files": {
            "main.py": """from __future__ import annotations\n\nimport random\nimport pygame\n\nWIDTH, HEIGHT = 960, 600\nFPS = 60\nPLAYER_SPEED = 300.0\n\n\ndef spawn_orb() -> pygame.Vector2:\n    return pygame.Vector2(random.randint(30, WIDTH - 30), random.randint(30, HEIGHT - 30))\n\n\ndef main() -> None:\n    pygame.init()\n    screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.RESIZABLE)\n    pygame.display.set_caption(\"Neon Run · Pygame\")\n    clock = pygame.time.Clock()\n    font = pygame.font.Font(None, 30)\n    title_font = pygame.font.Font(None, 64)\n    player = pygame.Rect(WIDTH // 2 - 16, HEIGHT // 2 - 16, 32, 32)\n    orb = spawn_orb()\n    drones = [pygame.Vector2(150, 130), pygame.Vector2(800, 470)]\n    score, lives, elapsed = 0, 3, 0.0\n    state = \"ready\"\n    running = True\n\n    try:\n        while running:\n            dt = min(clock.tick(FPS) / 1000.0, 0.05)\n            for event in pygame.event.get():\n                if event.type == pygame.QUIT:\n                    running = False\n                elif event.type == pygame.KEYDOWN:\n                    if event.key in (pygame.K_ESCAPE, pygame.K_p):\n                        state = \"paused\" if state == \"running\" else \"running\" if state == \"paused\" else state\n                    elif event.key in (pygame.K_RETURN, pygame.K_SPACE) and state in (\"ready\", \"over\"):\n                        player.center = (WIDTH // 2, HEIGHT // 2)\n                        drones = [pygame.Vector2(150, 130), pygame.Vector2(800, 470)]\n                        score, lives, elapsed = 0, 3, 0.0\n                        state = \"running\"\n                    elif event.key == pygame.K_r:\n                        state = \"ready\"\n                        score, lives, elapsed = 0, 3, 0.0\n                        player.center = (WIDTH // 2, HEIGHT // 2)\n                        orb = spawn_orb()\n                elif event.type == pygame.VIDEORESIZE:\n                    screen = pygame.display.set_mode((max(640, event.w), max(420, event.h)), pygame.RESIZABLE)\n\n            if state == \"running\":\n                elapsed += dt\n                keys = pygame.key.get_pressed()\n                direction = pygame.Vector2(float(keys[pygame.K_RIGHT] or keys[pygame.K_d]) - float(keys[pygame.K_LEFT] or keys[pygame.K_a]),\n                                           float(keys[pygame.K_DOWN] or keys[pygame.K_s]) - float(keys[pygame.K_UP] or keys[pygame.K_w]))\n                if direction.length_squared():\n                    player.centerx += round((direction.normalize() * PLAYER_SPEED * dt).x)\n                    player.centery += round((direction.normalize() * PLAYER_SPEED * dt).y)\n                player.clamp_ip(pygame.Rect(0, 0, WIDTH, HEIGHT))\n                if player.collidepoint(orb):\n                    score += 10\n                    orb = spawn_orb()\n                for drone in drones:\n                    vector = pygame.Vector2(player.center) - drone\n                    if vector.length_squared() > 4:\n                        drone += vector.normalize() * (65 + score * 0.2) * dt\n                    if player.collidepoint(round(drone.x), round(drone.y)):\n                        lives -= 1\n                        player.center = (WIDTH // 2, HEIGHT // 2)\n                        if lives <= 0:\n                            state = \"over\"\n                        break\n\n            screen.fill((12, 18, 32))\n            for x in range(0, WIDTH, 40):\n                pygame.draw.line(screen, (22, 36, 58), (x, 0), (x, HEIGHT))\n            for y in range(0, HEIGHT, 40):\n                pygame.draw.line(screen, (22, 36, 58), (0, y), (WIDTH, y))\n            pygame.draw.circle(screen, (246, 211, 119), (round(orb.x), round(orb.y)), 12)\n            for drone in drones:\n                pygame.draw.circle(screen, (216, 107, 136), (round(drone.x), round(drone.y)), 18)\n            pygame.draw.rect(screen, (98, 225, 235), player, border_radius=7)\n            hud = font.render(f\"Puntos: {score:04d}    Vidas: {lives}    Tiempo: {int(elapsed)} s\", True, (235, 241, 255))\n            screen.blit(hud, (18, 16))\n            if state != \"running\":\n                message = {\"ready\": \"PULSA ENTER PARA EMPEZAR\", \"paused\": \"PAUSA · P PARA CONTINUAR\", \"over\": \"FIN · R PARA REINICIAR\"}[state]\n                text = title_font.render(message, True, (245, 214, 143))\n                screen.blit(text, text.get_rect(center=screen.get_rect().center))\n            pygame.display.flip()\n    finally:\n        pygame.quit()\n\n\nif __name__ == \"__main__\":\n    main()\n""",
            "requirements.txt": "pygame>=2.5,<3\n",
            "README.md": """# Neon Run · Pygame 2D\n\nInstala con `python -m pip install -r requirements.txt` y ejecuta `python main.py`.\n\nControles: WASD/flechas para mover, Enter para iniciar, P/Escape para pausar y R para volver al menú. El prototipo incluye HUD, orbe coleccionable, drones perseguidores, puntuación, vidas y limpieza de Pygame en `finally`.\n\nEjecuta el juego desde un entorno virtual. La auditoría estática ayuda a detectar defectos frecuentes, pero la jugabilidad debe verificarse ejecutando Pygame en tu equipo.\n""",
        },
    },
    "godot_2d": {
        "name": "Juego 2D · Godot 4",
        "description": "Proyecto mínimo de Godot 4 con escena principal y movimiento básico.",
        "files": {
            "project.godot": """config_version=5\n\n[application]\nconfig/name=\"Mi juego 2D\"\nrun/main_scene=\"res://Main.tscn\"\n\n[display]\nwindow/size/viewport_width=800\nwindow/size/viewport_height=500\n\n[rendering]\nrenderer/rendering_method=\"gl_compatibility\"\nrenderer/rendering_method.mobile=\"gl_compatibility\"\n""",
            "Main.tscn": """[gd_scene load_steps=2 format=3]\n\n[ext_resource type=\"Script\" path=\"res://main.gd\" id=\"1\"]\n\n[node name=\"Main\" type=\"Node2D\"]\nscript = ExtResource(\"1\")\n""",
            "main.gd": """extends Node2D\n\nvar player_position := Vector2(400, 250)\n@export var speed := 260.0\n\nfunc _process(delta: float) -> void:\n    var direction := Input.get_vector(\"ui_left\", \"ui_right\", \"ui_up\", \"ui_down\")\n    player_position += direction * speed * delta\n    player_position.x = clampf(player_position.x, 16.0, 784.0)\n    player_position.y = clampf(player_position.y, 16.0, 484.0)\n    queue_redraw()\n\nfunc _draw() -> void:\n    draw_rect(Rect2(Vector2.ZERO, Vector2(800, 500)), Color(0.06, 0.09, 0.15))\n    draw_circle(player_position, 18.0, Color(0.36, 0.85, 0.9))\n""",
            "README.md": """# Juego 2D Godot 4\n\nAbre esta carpeta con Godot 4 y ejecuta el proyecto. El jugador se mueve con las acciones UI predeterminadas.\n\nSiguiente: reemplaza el círculo por una escena CharacterBody2D, añade colisiones, cámara, input map, recursos y niveles.\n""",
        },
    },
    "web_portfolio": {
        "name": "Sitio web · Portfolio",
        "description": "Web responsive inicial con secciones de presentación, proyectos y contacto.",
        "files": {
            "index.html": """<!doctype html>\n<html lang=\"es\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>Mi portfolio</title><link rel=\"stylesheet\" href=\"styles.css\"></head><body><header><a class=\"brand\" href=\"#inicio\">MI PORTFOLIO</a><nav><a href=\"#proyectos\">Proyectos</a><a href=\"#contacto\">Contacto</a></nav></header><main id=\"inicio\"><p class=\"eyebrow\">CREACIÓN · TECNOLOGÍA · IDEAS</p><h1>Construyo cosas que merecen existir.</h1><p>Presenta aquí quién eres, qué sabes hacer y qué problemas te gusta resolver.</p><section id=\"proyectos\"><h2>Proyectos seleccionados</h2><div class=\"cards\"><article><h3>Proyecto uno</h3><p>Explica el reto, tu solución y el resultado.</p></article><article><h3>Proyecto dos</h3><p>Añade imágenes, enlaces y tecnologías.</p></article></div></section><section id=\"contacto\"><h2>Contacto</h2><p>Agrega aquí tus canales de contacto públicos.</p></section></main><footer>© Mi portfolio</footer></body></html>\n""",
            "styles.css": """*{box-sizing:border-box}body{margin:0;background:#101521;color:#edf3ff;font:17px/1.6 system-ui}header{display:flex;justify-content:space-between;align-items:center;padding:22px max(5vw,20px);border-bottom:1px solid #2b3548}a{color:inherit;text-decoration:none;margin-left:18px}.brand,.eyebrow{letter-spacing:.16em;font-size:.78rem;color:#77dce5}main{max-width:980px;margin:10vh auto;padding:0 24px}h1{font-size:clamp(2.8rem,8vw,6rem);line-height:1.03;max-width:850px;margin:.2em 0}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:16px}article{padding:24px;border:1px solid #34445d;border-radius:16px;background:#19243a}section{margin:72px 0}footer{text-align:center;padding:30px;color:#91a0b7}@media(max-width:560px){header{align-items:flex-start;gap:12px;flex-direction:column}a{margin:0 16px 0 0}}\n""",
            "README.md": """# Portfolio web\n\nEdita `index.html` y `styles.css`. Sustituye los textos de ejemplo y añade enlaces/imagenes propias.\n""",
        },
    },
    "fastapi_service": {
        "name": "API · FastAPI",
        "description": "Servicio HTTP inicial con healthcheck, validación Pydantic y ejemplo de endpoint.",
        "files": {
            "main.py": """from fastapi import FastAPI\nfrom pydantic import BaseModel, Field\n\napp = FastAPI(title=\"Mi API\", version=\"0.1.0\")\n\nclass EchoRequest(BaseModel):\n    message: str = Field(min_length=1, max_length=2000)\n\n@app.get(\"/health\")\ndef health():\n    return {\"status\": \"ok\"}\n\n@app.post(\"/echo\")\ndef echo(request: EchoRequest):\n    return {\"message\": request.message}\n""",
            "requirements.txt": "fastapi>=0.110,<1\nuvicorn[standard]>=0.27,<1\n",
            "README.md": """# API FastAPI\n\nCrea un entorno virtual, instala `python -m pip install -r requirements.txt` y ejecuta `uvicorn main:app --reload`.\n\nAñade autenticación, límites de solicitudes, pruebas y configuración segura antes de desplegar fuera de localhost.\n""",
        },
    },
}


# Extended creator packs for the three main studios.
from core.workspace.extra_templates import EXTENDED_TEMPLATES
TEMPLATES.update(EXTENDED_TEMPLATES)

# Advanced educational 2D engine starter (real reusable files, not a mock UI).
from core.workspace.game_engine_template import GAME_ENGINE_TEMPLATE
TEMPLATES["html5_2d_engine"] = GAME_ENGINE_TEMPLATE


class WorkspaceTemplateFactory:
    def __init__(self, projects: ProjectStore) -> None:
        self.projects = projects

    def catalog(self) -> list[dict[str, str]]:
        return [{"id": key, "name": value["name"], "description": value["description"]}
                for key, value in TEMPLATES.items()]

    def apply(self, project_id: str, template_id: str) -> dict[str, Any]:
        if template_id not in TEMPLATES:
            raise TemplateError("Plantilla no reconocida.")
        project_dir = self.projects.project_dir(project_id)
        if not project_dir.is_dir():
            raise KeyError("Proyecto no encontrado.")
        template = TEMPLATES[template_id]
        root = project_dir / "templates"
        root.mkdir(parents=True, exist_ok=True)
        if root.is_symlink():
            raise PermissionError("La carpeta de plantillas no puede ser un enlace simbólico.")
        final_dir = root / template_id
        if final_dir.exists() or final_dir.is_symlink():
            raise TemplateError("Esta plantilla ya existe en el proyecto; exporta el ZIP o elimina la carpeta antes de repetirla.")
        staging = root / f".tmp-{uuid.uuid4().hex}"
        staging.mkdir(mode=0o700)
        try:
            for relative, content in template["files"].items():
                path = Path(relative)
                if path.is_absolute() or ".." in path.parts or len(path.parts) != 1:
                    raise TemplateError("Ruta de plantilla inválida.")
                target = staging / path.name
                target.write_text(content, encoding="utf-8", newline="\n")
            staging.replace(final_dir)
        except Exception:
            shutil.rmtree(staging, ignore_errors=True)
            raise
        files = sorted(str((Path("templates") / template_id / name).as_posix()) for name in template["files"])
        return {"template_id": template_id, "name": template["name"], "files": files,
                "project_export": f"/api/projects/{project_id}/export", "executed": False}
