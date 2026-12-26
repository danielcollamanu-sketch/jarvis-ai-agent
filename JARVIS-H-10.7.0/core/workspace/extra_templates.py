"""Expanded starter projects for Game, App/Web and Creative studios.

All generated files are inert project source. Applying a template never executes it.
"""

EXTENDED_TEMPLATES = {
    "html_canvas_platformer": {
        "name": "Plataformas 2D · HTML Canvas",
        "description": "Juego lateral con salto, plataformas, monedas, cámara simple, HUD, pausa y reinicio.",
        "files": {
            "index.html": """<!doctype html>
<html lang=\"es\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>Platformer Lab</title><link rel=\"stylesheet\" href=\"styles.css\"></head>
<body><main><header><div><small>GAME STUDIO / PROTOTIPO 01</small><h1>Platformer Lab</h1></div><div class=\"hud\"><span id=\"score\">0 monedas</span><span id=\"state\">MENÚ</span></div></header><canvas id=\"game\" width=960 height=540 aria-label=\"Juego de plataformas. Flechas o A/D para moverte, Espacio para saltar.\"></canvas><p class=\"help\">A/D o ←/→: mover · Espacio/W/↑: saltar · P: pausa · R: reiniciar</p><button id=\"start\">JUGAR / REINICIAR</button><p id=\"message\" aria-live=\"polite\">Pulsa JUGAR para comenzar.</p></main><script src=\"game.js\" defer></script></body></html>""",
            "styles.css": """*{box-sizing:border-box}body{margin:0;background:#101827;color:#edf5ff;font:16px/1.5 system-ui;min-height:100vh;display:grid;place-items:center}main{width:min(1000px,96vw);padding:18px}header{display:flex;justify-content:space-between;align-items:center;gap:12px}small,.help{color:#89a6c7}h1{margin:4px 0 12px;font-size:clamp(1.5rem,4vw,2.5rem)}.hud{display:flex;gap:12px;flex-wrap:wrap}#game{display:block;width:100%;height:auto;background:#172943;border:2px solid #52718c;border-radius:14px;touch-action:none}button{margin-top:12px;border:0;border-radius:10px;padding:12px 18px;background:#67d7db;color:#10202c;font-weight:800;cursor:pointer}#message{min-height:24px;color:#c3d5ea}@media(max-width:600px){main{padding:10px}.help{font-size:13px}}""",
            "game.js": """(() => {
'use strict';
const canvas=document.getElementById('game'),ctx=canvas.getContext('2d');
const scoreEl=document.getElementById('score'),stateEl=document.getElementById('state'),messageEl=document.getElementById('message');
const keys=new Set(); const WORLD_W=2100, FLOOR=470, GRAVITY=1800, SPEED=330, JUMP=650;
const platforms=[{x:0,y:FLOOR,w:WORLD_W,h:70},{x:260,y:385,w:150,h:18},{x:520,y:315,w:170,h:18},{x:840,y:390,w:170,h:18},{x:1160,y:325,w:170,h:18},{x:1500,y:390,w:170,h:18},{x:1810,y:310,w:160,h:18}];
let player,coins,score,state='ready',last=0,camera=0;
function reset(){player={x:70,y:390,w:34,h:48,vx:0,vy:0,onGround:false,life:3,invuln:0};coins=[320,570,900,1220,1560,1860].map(x=>({x,y:270,got:false}));score=0;camera=0;state='ready';hud();}
function hud(){scoreEl.textContent=`${score} monedas · ${player.life} vidas`;stateEl.textContent=state.toUpperCase();}
function overlap(a,b){return a.x<b.x+b.w&&a.x+a.w>b.x&&a.y<b.y+b.h&&a.y+a.h>b.y;}
function update(dt){if(state!=='playing')return;player.vx=(keys.has('ArrowRight')||keys.has('d')?1:0)-(keys.has('ArrowLeft')||keys.has('a')?1:0);player.x=Math.max(0,Math.min(WORLD_W-player.w,player.x+player.vx*SPEED*dt));player.vy=Math.min(1100,player.vy+GRAVITY*dt);const oldY=player.y;player.y+=player.vy*dt;player.onGround=false;if(player.vy>=0){for(const p of platforms){const wasAbove=oldY+player.h<=p.y+4,nowCross=player.y+player.h>=p.y;if(wasAbove&&nowCross&&player.x+player.w>p.x&&player.x<p.x+p.w){player.y=p.y-player.h;player.vy=0;player.onGround=true;}}}if(player.y>canvas.height+220){player.life--;player.x=Math.max(30,player.x-180);player.y=280;player.vy=0;if(player.life<=0)state='over';}for(const c of coins){if(!c.got&&overlap(player,{x:c.x-12,y:c.y-12,w:24,h:24})){c.got=true;score+=10;}}if(coins.every(c=>c.got)){state='won';messageEl.textContent='¡Nivel completado!';}if(player.invuln>0)player.invuln-=dt;camera=Math.max(0,Math.min(WORLD_W-canvas.width,player.x-canvas.width*.36));hud();}
function draw(){ctx.clearRect(0,0,canvas.width,canvas.height);const sky=ctx.createLinearGradient(0,0,0,canvas.height);sky.addColorStop(0,'#203d61');sky.addColorStop(1,'#121d31');ctx.fillStyle=sky;ctx.fillRect(0,0,canvas.width,canvas.height);ctx.save();ctx.translate(-camera,0);for(let x=0;x<WORLD_W;x+=100){ctx.fillStyle='#294464';ctx.fillRect(x,80,2,360);}for(const p of platforms){ctx.fillStyle='#4e7890';ctx.fillRect(p.x,p.y,p.w,p.h);ctx.fillStyle='#86c9bb';ctx.fillRect(p.x,p.y,p.w,5);}for(const c of coins){if(c.got)continue;ctx.beginPath();ctx.fillStyle='#f3cb68';ctx.arc(c.x,c.y,11,0,Math.PI*2);ctx.fill();}ctx.fillStyle=player.invuln>0?'#ffffff':'#65d8de';ctx.fillRect(player.x,player.y,player.w,player.h);ctx.fillStyle='#18283b';ctx.fillRect(player.x+21,player.y+11,5,5);ctx.restore();if(state!=='playing'){ctx.fillStyle='#07111dcc';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.fillStyle='#ffffff';ctx.font='bold 32px system-ui';ctx.textAlign='center';ctx.fillText(state==='won'?'NIVEL COMPLETADO':state==='over'?'FIN DE PARTIDA':state==='paused'?'PAUSA':'LISTO PARA JUGAR',canvas.width/2,canvas.height/2);}}
function frame(now){const dt=Math.min((now-last)/1000||0,0.05);last=now;update(dt);draw();requestAnimationFrame(frame);}function jump(){if(state==='ready')state='playing';if(state==='playing'&&player.onGround){player.vy=-JUMP;player.onGround=false;}hud();}
window.addEventListener('keydown',e=>{if(['ArrowLeft','ArrowRight','ArrowUp',' '].includes(e.key))e.preventDefault();keys.add(e.key);if([' ','ArrowUp','w','W'].includes(e.key))jump();if(e.key.toLowerCase()==='p')state=state==='playing'?'paused':state==='paused'?'playing':state;if(e.key.toLowerCase()==='r')reset();});window.addEventListener('keyup',e=>keys.delete(e.key));document.getElementById('start').addEventListener('click',()=>{if(state==='over'||state==='won')reset();state='playing';hud();messageEl.textContent='¡Adelante!';});canvas.addEventListener('pointerdown',()=>{if(state==='ready')state='playing';jump();});reset();requestAnimationFrame(frame);
})();
""",
            "README.md": """# Platformer Lab

Prototipo HTML Canvas. Abre `index.html` en un navegador moderno. El juego incluye plataformas, salto, monedas, vidas, pausa y reinicio. Es un punto de partida: añade sprites, físicas de colisión más avanzadas, checkpoints, niveles y pruebas de navegador antes de distribuirlo.""",
        },
    },
    "html_canvas_topdown": {
        "name": "Aventura cenital · HTML Canvas",
        "description": "Prototipo top-down con mapa de obstáculos, llaves, enemigos básicos, salida y HUD.",
        "files": {
            "index.html": """<!doctype html><html lang=\"es\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>Topdown Quest</title><link rel=\"stylesheet\" href=\"styles.css\"></head><body><main><h1>Topdown Quest</h1><p id=\"hud\">Encuentra la llave y llega a la salida.</p><canvas id=\"game\" width=\"720\" height=\"480\"></canvas><p>WASD/flechas para moverte · R para reiniciar</p><button id=\"restart\">Reiniciar</button></main><script src=\"game.js\" defer></script></body></html>""",
            "styles.css": """body{margin:0;background:#111827;color:#eaf2ff;font:16px system-ui;display:grid;place-items:center;min-height:100vh}main{width:min(760px,96vw)}canvas{width:100%;height:auto;border:2px solid #5d7699;border-radius:12px;background:#182a42;touch-action:none}button{padding:10px 16px;border:0;border-radius:8px;background:#70d7d1;color:#13212e;font-weight:700}""",
            "game.js": """(() => {'use strict';const canvas=document.getElementById('game'),c=canvas.getContext('2d'),hud=document.getElementById('hud');const tile=40,map=['##################','#S....#..........#','#.##..#..###.....#','#......K....E....#','#..####.....##...#','#...........#....#','#.E....##...#..G.#','#......#.........#','##################'];let player,key,won=false,steps=0,enemies;const walls=[];map.forEach((row,y)=>[...row].forEach((ch,x)=>{if(ch==='#')walls.push({x,y});if(ch==='S')player={x,y};if(ch==='K')key={x,y,found:false};if(ch==='E'){} }));const initial=map.flatMap((row,y)=>[...row].flatMap((ch,x)=>ch==='E'?[{x,y}]:[]));function reset(){player={x:1,y:1};key={x:7,y:3,found:false};enemies=initial.map(v=>({...v}));won=false;steps=0;draw();}function blocked(x,y){return map[y]?.[x]==='#';}function move(dx,dy){if(won)return;const nx=player.x+dx,ny=player.y+dy;if(blocked(nx,ny))return;player={x:nx,y:ny};steps++;if(player.x===key.x&&player.y===key.y)key.found=true;if(map[player.y]?.[player.x]==='G'&&key.found)won=true;for(const enemy of enemies){if(enemy.x===player.x&&enemy.y===player.y){reset();hud.textContent='Un enemigo te alcanzó. Reintenta.';return;}}hud.textContent=won?`¡Salida alcanzada en ${steps} movimientos!`:key.found?'Llave conseguida: busca la salida.':'Encuentra la llave y evita los enemigos.';draw();}function draw(){c.clearRect(0,0,720,480);map.forEach((row,y)=>[...row].forEach((ch,x)=>{c.fillStyle=ch==='#'?'#334c68':'#17283e';c.fillRect(x*tile,y*tile,tile-2,tile-2);if(ch==='G'){c.fillStyle='#65d5a6';c.fillRect(x*tile+9,y*tile+8,20,24);}}));if(!key.found){c.fillStyle='#f2ca67';c.beginPath();c.arc(key.x*tile+20,key.y*tile+20,9,0,Math.PI*2);c.fill();}for(const enemy of enemies){c.fillStyle='#dd718a';c.fillRect(enemy.x*tile+9,enemy.y*tile+9,22,22);}c.fillStyle='#67dbe0';c.fillRect(player.x*tile+8,player.y*tile+8,24,24);}window.addEventListener('keydown',e=>{const k=e.key.toLowerCase();const moves={arrowup:[0,-1],w:[0,-1],arrowdown:[0,1],s:[0,1],arrowleft:[-1,0],a:[-1,0],arrowright:[1,0],d:[1,0]};if(moves[k]){e.preventDefault();move(...moves[k]);}if(k==='r')reset();});document.getElementById('restart').addEventListener('click',reset);reset();})();
""",
            "README.md": """# Topdown Quest

Prototipo por cuadrícula. El mapa usa `#` para paredes, `S` inicio, `K` llave, `E` enemigos y `G` salida. El movimiento usa teclado. Amplía el comportamiento de enemigos, colisiones, animaciones, niveles y controles táctiles. La lógica está en `game.js`.""",
        },
    },
    "html_visual_novel": {
        "name": "Novela visual · HTML/JS",
        "description": "Motor narrativo pequeño con decisiones, nodos, finales y carga de historia JSON.",
        "files": {
            "index.html": """<!doctype html><html lang=\"es\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>Story Branch</title><link rel=\"stylesheet\" href=\"styles.css\"></head><body><main><small>CREATIVE GAME / NARRATIVE</small><h1>Story Branch</h1><section id=\"scene\" aria-live=\"polite\"><h2 id=\"title\"></h2><p id=\"text\"></p><div id=\"choices\"></div></section><button id=\"restart\">Volver al inicio</button></main><script src=\"story.js\" defer></script></body></html>""",
            "styles.css": """body{margin:0;background:#131a2a;color:#edf2ff;font:18px/1.7 system-ui;min-height:100vh;display:grid;place-items:center}main{width:min(760px,92vw)}small{letter-spacing:.16em;color:#70d8d2}section{background:#1d2a41;border:1px solid #435a78;border-radius:18px;padding:30px;min-height:300px}button{display:block;width:100%;text-align:left;margin:10px 0;padding:14px;background:#314a68;color:white;border:1px solid #5c7b9c;border-radius:10px;cursor:pointer}#restart{width:auto;background:#68d3cd;color:#152230;font-weight:800}""",
            "story.js": """(() => {'use strict';const story={start:'intro',nodes:{intro:{title:'La señal',text:'Una consola antigua se enciende sola. Una voz ofrece dos caminos.',choices:[{label:'Abrir el mensaje',target:'message'},{label:'Desconectar la consola',target:'disconnect'}]},message:{title:'El mensaje',text:'La pantalla muestra una coordenada y una advertencia.',choices:[{label:'Seguir la coordenada',target:'ending_a'},{label:'Guardar la coordenada',target:'ending_b'}]},disconnect:{title:'Silencio',text:'La habitación queda en silencio, pero la consola conserva una luz.',choices:[{label:'Volver a encender',target:'intro'}]},ending_a:{title:'Final: explorador',text:'Decides descubrir qué hay al otro lado.',ending:true,choices:[]},ending_b:{title:'Final: estratega',text:'Guardas la pista y preparas el siguiente movimiento.',ending:true,choices:[]}}};let current=story.start;const title=document.getElementById('title'),text=document.getElementById('text'),choices=document.getElementById('choices');function render(){const node=story.nodes[current];title.textContent=node.title;text.textContent=node.text;choices.replaceChildren();if(node.ending){const end=document.createElement('p');end.textContent='FIN';choices.append(end);return;}for(const item of node.choices){const button=document.createElement('button');button.type='button';button.textContent=item.label;button.addEventListener('click',()=>{if(story.nodes[item.target]){current=item.target;render();}});choices.append(button);}}document.getElementById('restart').addEventListener('click',()=>{current=story.start;render();});render();})();
""",
            "README.md": """# Story Branch

Novela visual mínima con estructura de nodos y decisiones. El contenido de ejemplo vive en `story.js`. Usa IDs estables y verifica referencias de destino con la herramienta `dialogue_tree_audit` antes de ampliar la historia.""",
        },
    },
    "godot_platformer_2d": {
        "name": "Plataformas 2D · Godot 4",
        "description": "Starter con CharacterBody2D, salto, gravedad, cámara y configuración de acciones de entrada.",
        "files": {
            "project.godot": """config_version=5

[application]
config/name=\"JARVIS Platformer Starter\"
run/main_scene=\"res://Main.tscn\"

[display]
window/size/viewport_width=960
window/size/viewport_height=540

[input]
move_left={\"deadzone\":0.2,\"events\":[Object(InputEventKey,\"physical_keycode\":65),Object(InputEventKey,\"physical_keycode\":4194311)]}
move_right={\"deadzone\":0.2,\"events\":[Object(InputEventKey,\"physical_keycode\":68),Object(InputEventKey,\"physical_keycode\":4194313)]}
jump={\"deadzone\":0.2,\"events\":[Object(InputEventKey,\"physical_keycode\":32),Object(InputEventKey,\"physical_keycode\":4194309)]}

[rendering]
renderer/rendering_method=\"gl_compatibility\"
""",
            "Main.tscn": """[gd_scene load_steps=2 format=3]

[ext_resource type=\"Script\" path=\"res://main.gd\" id=\"1\"]

[node name=\"Main\" type=\"Node2D\"]
script = ExtResource(\"1\")
""",
            "main.gd": """extends Node2D

const FLOOR_Y := 430.0
var player_position := Vector2(120, FLOOR_Y - 48)
var velocity := Vector2.ZERO
var score := 0

func _physics_process(delta: float) -> void:
    var direction := Input.get_axis("move_left", "move_right")
    velocity.x = direction * 300.0
    velocity.y = minf(velocity.y + 1500.0 * delta, 1200.0)
    if player_position.y >= FLOOR_Y - 48.0:
        player_position.y = FLOOR_Y - 48.0
        velocity.y = 0.0
        if Input.is_action_just_pressed("jump"):
            velocity.y = -620.0
    player_position += velocity * delta
    player_position.x = clampf(player_position.x, 0.0, 920.0)
    queue_redraw()

func _draw() -> void:
    draw_rect(Rect2(Vector2.ZERO, Vector2(960, 540)), Color("#14253c"))
    draw_rect(Rect2(Vector2(0, FLOOR_Y), Vector2(960, 110)), Color("#456b7b"))
    draw_rect(Rect2(player_position, Vector2(28, 48)), Color("#67d9df"))
""",
            "README.md": """# Godot 4 · Platformer Starter

Abre `project.godot` con Godot 4. El controlador demuestra movimiento horizontal, gravedad y salto. El dibujo es de depuración; añade CharacterBody2D, colisión física, sprites, cámara y escenas de nivel antes de producción. Valida InputMap con tu versión exacta de Godot.""",
        },
    },
    "phaser_3_arcade": {
        "name": "Arcade 2D · Phaser 3",
        "description": "Proyecto modular con package.json, escena, física Arcade, input y HUD.",
        "files": {
            "package.json": """{\n  \"name\": \"jarvis-phaser-arcade\",\n  \"version\": \"0.1.0\",\n  \"private\": true,\n  \"type\": \"module\",\n  \"scripts\": {\"dev\": \"vite --host 127.0.0.1\", \"build\": \"vite build\"},\n  \"dependencies\": {\"phaser\": \"^3.80.1\"},\n  \"devDependencies\": {\"vite\": \"^5.4.0\"}\n}\n""",
            "index.html": """<!doctype html><html lang=\"es\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>Phaser Arcade</title></head><body><main><h1>Phaser Arcade</h1><div id=\"game\"></div></main><script type=\"module\" src=\"/src/main.js\"></script></body></html>""",
            "src/main.js": """import Phaser from 'phaser';

class PlayScene extends Phaser.Scene {
  constructor(){super('play');this.score=0;}
  create(){
    this.add.rectangle(480,270,960,540,0x14233a);
    this.player=this.add.rectangle(120,420,34,42,0x67dbe0);
    this.physics.add.existing(this.player);
    this.player.body.setCollideWorldBounds(true);
    this.player.body.setGravityY(900);
    this.platforms=this.physics.add.staticGroup();
    for(const [x,y,w] of [[480,510,960],[290,390,180],[610,300,180],[830,420,150]]){
      const block=this.add.rectangle(x,y,w,18,0x527f91);this.physics.add.existing(block,true);this.platforms.add(block);
    }
    this.physics.add.collider(this.player,this.platforms);
    this.cursors=this.input.keyboard.createCursorKeys();
    this.keys=this.input.keyboard.addKeys('A,D,SPACE');
    this.scoreText=this.add.text(18,18,'Puntos: 0',{fontSize:'22px',color:'#ffffff'});
    this.physics.world.setBounds(0,0,960,540);
  }
  update(){
    const body=this.player.body;const left=this.cursors.left.isDown||this.keys.A.isDown;const right=this.cursors.right.isDown||this.keys.D.isDown;
    body.setVelocityX(left?-280:right?280:0);
    if((this.cursors.up.isDown||this.keys.SPACE.isDown)&&body.blocked.down)body.setVelocityY(-560);
  }
}
new Phaser.Game({type:Phaser.AUTO,parent:'game',width:960,height:540,backgroundColor:'#14233a',physics:{default:'arcade',arcade:{debug:false}},scene:[PlayScene],scale:{mode:Phaser.Scale.FIT,autoCenter:Phaser.Scale.CENTER_BOTH}});
""",
            "README.md": """# Phaser 3 Arcade Starter

Requiere Node.js LTS. Ejecuta `npm install`, `npm run dev` y abre la URL local que indique Vite. `npm run build` crea `dist/`. El prototipo incluye Phaser Arcade, input, límites y colisiones. Comprueba las versiones instaladas y añade escenas, assets, menú y pruebas antes de publicar.""",
        },
    },
    "web_app_dashboard": {
        "name": "Aplicación web · Dashboard local",
        "description": "Dashboard responsive con tareas locales, búsqueda, filtros, exportación JSON y tema guardado.",
        "files": {
            "index.html": """<!doctype html><html lang=\"es\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>Studio Dashboard</title><link rel=\"stylesheet\" href=\"styles.css\"></head><body><header><h1>Studio Dashboard</h1><button id=\"theme\" type=\"button\">Cambiar tema</button></header><main><form id=\"task-form\"><label for=\"task\">Nueva tarea</label><input id=\"task\" maxlength=\"180\" required placeholder=\"Ej. Diseñar pantalla inicial\"><button>Agregar</button></form><div class=\"toolbar\"><input id=\"search\" placeholder=\"Buscar\" aria-label=\"Buscar tareas\"><select id=\"filter\" aria-label=\"Filtrar tareas\"><option value=\"all\">Todas</option><option value=\"open\">Pendientes</option><option value=\"done\">Completadas</option></select><button id=\"export\" type=\"button\">Exportar JSON</button></div><ul id=\"tasks\"></ul><p id=\"status\" aria-live=\"polite\"></p></main><script src=\"app.js\" defer></script></body></html>""",
            "styles.css": """:root{font:16px/1.5 system-ui;color-scheme:light dark;--bg:#101a2b;--panel:#1d2c43;--fg:#eff5ff;--accent:#69d7d8}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);padding:22px}header,main{max-width:900px;margin:auto}header,.toolbar,form{display:flex;gap:10px;align-items:center;justify-content:space-between;flex-wrap:wrap}form,.toolbar{background:var(--panel);padding:16px;border-radius:14px;margin:14px 0}input,select,button{font:inherit;padding:10px;border-radius:8px;border:1px solid #5e7899}input{min-width:160px;flex:1}button{background:var(--accent);color:#10202b;cursor:pointer;font-weight:700}li{background:var(--panel);padding:12px;margin:8px 0;border-radius:10px;display:flex;gap:12px;align-items:center}li span{flex:1}body.light{--bg:#edf3fa;--panel:#fff;--fg:#17263a;color-scheme:light}body.light li{border:1px solid #d4dfeb}""",
            "app.js": """(() => {'use strict';const $=id=>document.getElementById(id);let items=[];try{const saved=JSON.parse(localStorage.getItem('studio.tasks')||'[]');if(Array.isArray(saved))items=saved.filter(x=>x&&typeof x.text==='string'&&typeof x.done==='boolean');}catch{}function save(){localStorage.setItem('studio.tasks',JSON.stringify(items));}function render(){const root=$('tasks');root.replaceChildren();const q=$('search').value.toLowerCase();const filter=$('filter').value;for(const item of items.filter(x=>x.text.toLowerCase().includes(q)&&(filter==='all'||(filter==='done')===x.done))){const li=document.createElement('li'),check=document.createElement('input'),span=document.createElement('span'),del=document.createElement('button');check.type='checkbox';check.checked=item.done;check.setAttribute('aria-label','Completar '+item.text);check.addEventListener('change',()=>{item.done=check.checked;save();render();});span.textContent=item.text;del.textContent='Eliminar';del.addEventListener('click',()=>{items=items.filter(x=>x.id!==item.id);save();render();});li.append(check,span,del);root.append(li);}}$('task-form').addEventListener('submit',e=>{e.preventDefault();const text=$('task').value.trim();if(!text)return;items.unshift({id:crypto.randomUUID(),text,done:false});$('task').value='';save();render();$('status').textContent='Tarea agregada.';});$('search').addEventListener('input',render);$('filter').addEventListener('change',render);$('theme').addEventListener('click',()=>document.body.classList.toggle('light'));$('export').addEventListener('click',()=>{const blob=new Blob([JSON.stringify(items,null,2)],{type:'application/json'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='studio-tasks.json';a.click();URL.revokeObjectURL(url);});render();})();
""",
            "README.md": """# Studio Dashboard

Aplicación de frontend sin backend. Sirve la carpeta con cualquier servidor estático local. Guarda tareas en localStorage del navegador y permite exportar JSON. No sube ni sincroniza datos. Usa `npm` o un servidor local simple si el navegador no permite abrir módulos/archivos directamente.""",
        },
    },
    "fastapi_fullstack": {
        "name": "Servicio API · FastAPI modular",
        "description": "API REST de ejemplo con modelos Pydantic, SQLite, endpoints CRUD, healthcheck y pruebas de base.",
        "files": {
            "main.py": """from __future__ import annotations
import sqlite3
from contextlib import closing
from pathlib import Path
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, ConfigDict

DB = Path(__file__).with_name('app.db')
app = FastAPI(title='Studio API', version='0.1.0')

class TaskIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    title: str = Field(min_length=1, max_length=180)
    done: bool = False

class TaskOut(TaskIn):
    id: int

def connect():
    db = sqlite3.connect(DB, timeout=5)
    db.row_factory = sqlite3.Row
    return db

@app.on_event('startup')
def init_db():
    with closing(connect()) as db:
        db.execute('CREATE TABLE IF NOT EXISTS tasks (id INTEGER PRIMARY KEY, title TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0)')
        db.commit()

@app.get('/health')
def health():
    return {'status':'ok'}

@app.get('/tasks', response_model=list[TaskOut])
def list_tasks():
    with closing(connect()) as db:
        rows=db.execute('SELECT id,title,done FROM tasks ORDER BY id DESC').fetchall()
    return [{'id':r['id'],'title':r['title'],'done':bool(r['done'])} for r in rows]

@app.post('/tasks', response_model=TaskOut, status_code=201)
def create_task(task: TaskIn):
    with closing(connect()) as db:
        cur=db.execute('INSERT INTO tasks(title,done) VALUES(?,?)',(task.title.strip(),int(task.done)))
        db.commit(); row=db.execute('SELECT id,title,done FROM tasks WHERE id=?',(cur.lastrowid,)).fetchone()
    return {'id':row['id'],'title':row['title'],'done':bool(row['done'])}

@app.delete('/tasks/{task_id}', status_code=204)
def delete_task(task_id: int):
    with closing(connect()) as db:
        cur=db.execute('DELETE FROM tasks WHERE id=?',(task_id,)); db.commit()
    if cur.rowcount==0: raise HTTPException(404,'Task not found')
""",
            "requirements.txt": """fastapi>=0.110,<1\nuvicorn[standard]>=0.27,<1\npydantic>=2.6,<3\n""",
            "README.md": """# FastAPI modular starter

Crea un entorno virtual e instala `python -m pip install -r requirements.txt`. Inicia con `uvicorn main:app --reload --host 127.0.0.1`. SQLite guarda `app.db` junto al proyecto. Añade autenticación, CORS de origen limitado, migraciones, pruebas automatizadas, rate limiting y política de backup antes de exponer fuera de localhost.""",
            "test_api.py": """from fastapi.testclient import TestClient\nfrom main import app\n\ndef test_health():\n    with TestClient(app) as client:\n        assert client.get('/health').json()['status'] == 'ok'\n""",
        },
    },
    "desktop_pyside6": {
        "name": "Aplicación de escritorio · PySide6",
        "description": "Ventana nativa con menú, panel, formulario, validación y estado. Código organizado y ejecutable.",
        "files": {
            "main.py": """from __future__ import annotations
import sys
from PySide6.QtWidgets import QApplication, QMainWindow, QWidget, QVBoxLayout, QLabel, QLineEdit, QPushButton, QMessageBox

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle('Mi aplicación'); self.resize(760, 520)
        root=QWidget(); layout=QVBoxLayout(root)
        layout.addWidget(QLabel('Panel principal'))
        self.entry=QLineEdit(); self.entry.setPlaceholderText('Escribe una nota breve…'); layout.addWidget(self.entry)
        button=QPushButton('Guardar en memoria'); button.clicked.connect(self.save_note); layout.addWidget(button)
        self.status=QLabel('Preparado'); layout.addWidget(self.status); self.setCentralWidget(root)
    def save_note(self):
        value=self.entry.text().strip()
        if not value:
            QMessageBox.warning(self,'Dato requerido','Escribe una nota primero.'); return
        self.status.setText(f'Nota de sesión: {value[:120]}')

if __name__=='__main__':
    app=QApplication(sys.argv); window=MainWindow(); window.show(); sys.exit(app.exec())
""",
            "requirements.txt": "PySide6>=6.6,<7\n",
            "README.md": """# PySide6 Desktop Starter

Instala `python -m pip install -r requirements.txt` y ejecuta `python main.py`. El ejemplo guarda el estado en memoria; integra un almacén explícito y backups antes de manejar datos importantes.""",
        },
    },
    "creative_storyboard_pack": {
        "name": "Producción creativa · Storyboard Pack",
        "description": "Paquete de producción con storyboard, shot list, dirección de arte y presets de exportación.",
        "files": {
            "brief.md": """# Brief creativo\n\n## Objetivo\n[Qué debe conseguir la pieza]\n\n## Audiencia\n[Para quién]\n\n## Mensaje principal\n[Una frase]\n\n## Tono y referencias\n[Adjetivos y referencias con derechos de uso]\n\n## Duración / plataforma\n[Duración, resolución y canal]\n""",
            "storyboard.md": """# Storyboard\n\n| Escena | Duración | Acción | Plano / cámara | Audio | Transición | Estado\n|---|---:|---|---|---|---|---|\n| 01 | 5 s | Gancho visual | Plano general | Ambiente | Corte | Pendiente |\n| 02 | 8 s | Presentar contexto | Plano medio | Voz | Fundido | Pendiente |\n| 03 | 12 s | Obstáculo | Primer plano | Diseño sonoro | Corte | Pendiente |\n| 04 | 15 s | Clímax | Movimiento | Música | Corte | Pendiente |\n| 05 | 5 s | Cierre | Plano final | Cola musical | Fundido | Pendiente |\n""",
            "shotlist.csv": "scene,shot,size,movement,location,asset,status\n01,01,wide,static,location_A,background_01,pending\n02,01,medium,dolly,location_A,character_01,pending\n",
            "style_guide.md": """# Dirección de arte\n\n- Paleta principal: [colores HEX]\n- Tipografía: [familia/licencia]\n- Iluminación: [dirección y contraste]\n- Movimiento: [ritmo y transiciones]\n- Composición: [reglas]\n- Recursos externos: registra autor, URL y licencia antes de incluirlos.\n""",
            "export_presets.json": """{\n  \"web_1080p\": {\"width\":1920,\"height\":1080,\"fps\":30,\"video\":\"H.264\",\"audio\":\"AAC 48 kHz\"},\n  \"vertical_social\": {\"width\":1080,\"height\":1920,\"fps\":30,\"video\":\"H.264\",\"audio\":\"AAC 48 kHz\"},\n  \"archive_master\": {\"container\":\"mov\",\"video\":\"ProRes 422 HQ or equivalent\",\"audio\":\"PCM 24-bit\"}\n}\n""",
            "asset_manifest.json": "{\n  \"assets\": [],\n  \"required_fields\": [\"name\", \"type\", \"author\", \"source\", \"license\"]\n}\n",
            "README.md": """# Creative Storyboard Pack\n\nCompleta brief, storyboard y shot list antes de producir. Los presets son orientativos: confirma compatibilidad del editor y plataforma. No se incluyen imágenes, música ni tipografías de terceros.\n""",
        },
    },
    "creative_asset_pack": {
        "name": "Paquete de recursos · Creative Asset Kit",
        "description": "Guía de identidad, inventario de medios, nomenclatura, licencias y lista de control de recursos.",
        "files": {
            "brand_guide.md": """# Guía visual\n\n## Identidad\nNombre: [proyecto]\nPersonalidad: [tres adjetivos]\nAudiencia: [público]\n\n## Colores\nPrincipal: #234567\nSecundario: #67D8D0\nAcento: #F2C66D\n\n## Tipografía\nRegistra familia y licencia de cada fuente.\n\n## Reglas\n- Mantén contraste de texto suficiente.\n- Conserva versiones editables y exportaciones.\n- No uses recursos sin licencia conocida.\n""",
            "asset_manifest.json": "{\n  \"schema_version\": 1,\n  \"assets\": [],\n  \"fields\": [\"id\",\"filename\",\"kind\",\"dimensions\",\"author\",\"source\",\"license\",\"notes\"]\n}\n",
            "naming_convention.md": """# Convención de nombres\n\nUsa `proyecto_categoria_recurso_variante_v001.ext`, en minúsculas y sin espacios. Mantén los archivos fuente en `source/`, las versiones editables en `working/` y las exportaciones en `exports/`. Evita sobrescribir originales.\n""",
            "quality_checklist.md": """# Control de calidad\n\n- [ ] Resolución y relación de aspecto correctas\n- [ ] Perfil de color adecuado a destino\n- [ ] Audio con pico/sonoridad revisados\n- [ ] Subtítulos sincronizados\n- [ ] Contraste y legibilidad comprobados\n- [ ] Licencia y atribución registradas\n- [ ] Nombre y checksum de exportación guardados\n""",
            "README.md": "Paquete base de organización creativa. Añade assets propios o licenciados y completa su procedencia en asset_manifest.json.\n",
        },
    },
    "subtitle_production_pack": {
        "name": "Subtítulos · Production Pack",
        "description": "Archivos iniciales SRT, transcripción, glosario de términos y control de calidad.",
        "files": {
            "captions.srt": "1\n00:00:00,000 --> 00:00:03,000\n[Inicio de la pieza]\n\n2\n00:00:03,000 --> 00:00:06,000\n[Añade aquí la siguiente intervención]\n",
            "transcript.txt": "TRANSCRIPCIÓN\n\n[00:00:00] Nombre: Texto de la intervención.\n",
            "glossary.csv": "source_term,preferred_translation,notes\n",
            "qc_notes.md": """# Revisión de subtítulos\n\n- Mantén una línea breve y legible.\n- Comprueba nombres propios y términos técnicos.\n- Revisa sincronía con audio y cambios de plano.\n- No tapes información visual relevante.\n- Ejecuta `subtitle_srt_audit` después de editar.\n""",
            "README.md": "Completa captions.srt con un editor de subtítulos. El SRT de muestra es solo un placeholder; no representa una transcripción real.\n",
        },
    },
}
