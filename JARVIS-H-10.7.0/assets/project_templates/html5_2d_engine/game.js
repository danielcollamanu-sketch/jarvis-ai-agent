/* Example game demonstrating how to use the 2D Engine Lab abstractions. */
'use strict';
(() => {
  const {Engine,Scene,Entity,TileMap,aabb}=globalThis.JH2D;
  const canvas=document.querySelector('#game');if(!canvas)return;
  const ui={state:document.querySelector('#hud-state'),health:document.querySelector('#hud-health'),score:document.querySelector('#hud-score'),fps:document.querySelector('#hud-fps'),overlay:document.querySelector('#overlay'),title:document.querySelector('#overlay-title'),copy:document.querySelector('#overlay-copy')};
  const engine=new Engine(canvas,{width:960,height:540,fps:60,maxSubSteps:6,debug:true});
  const rows=['###############################','#S....C.......#.............X##','#.######.####.#.######.####...#','#......#......#......#....#...#','###.##.########.####.#.##.#.###','#...##......C...#....#....#...#','#.##########.####.##########..#','#......E.....#......C........##','###############################'];
  const tile=32,map=new TileMap(rows,{tileSize:tile,solid:'#'}),scene=new Scene('nivel_01');scene.map=map;
  const startCell=rows.flatMap((r,y)=>[...r].map((c,x)=>c==='S'?{x,y}:null).filter(Boolean))[0]||{x:1,y:1};
  const player=new Entity({x:startCell.x*tile+5,y:startCell.y*tile+5,w:22,h:22,color:'#6de4ed',tag:'player',layer:3});player.speed=190;player.health=100;player.invuln=0;scene.add(player);engine.camera.bounds={x:0,y:0,w:map.width*tile,h:map.height*tile};engine.camera.follow(player);
  const coins=[],enemies=[];let score=0,mode='ready',time=0;
  const exitCell=rows.flatMap((row,y)=>[...row].map((ch,x)=>ch==='X'?{x:x*tile,y:y*tile,w:tile,h:tile}:null).filter(Boolean))[0]||null;
  rows.forEach((row,y)=>[...row].forEach((ch,x)=>{if(ch==='C'){const c=new Entity({x:x*tile+10,y:y*tile+10,w:12,h:12,color:'#f3d178',tag:'coin',layer:2});scene.add(c);coins.push(c);}if(ch==='E'){const e=new Entity({x:x*tile+5,y:y*tile+5,w:22,h:22,color:'#e27d99',tag:'enemy',layer:3});e.speed=65;scene.add(e);enemies.push(e);}}));
  function updateHud(){ui.state.textContent=({ready:'MENÚ',run:'EN CURSO',pause:'PAUSA',won:'VICTORIA',lost:'FIN'})[mode];ui.health.textContent=String(player.health);ui.score.textContent=String(score);ui.fps.textContent=engine.stats.fps||'—';}
  function showOverlay(title,copy){ui.title.textContent=title;ui.copy.textContent=copy;ui.overlay.classList.remove('hidden');}function hideOverlay(){ui.overlay.classList.add('hidden');}
  function finish(next){mode=next;showOverlay(next==='won'?'NIVEL COMPLETADO':'FIN DE PARTIDA',next==='won'?`¡Buen trabajo! Cristales: ${score}.`:`Cristales: ${score}. Reinicia para volver a intentarlo.`);updateHud();}
  scene.addSystem((dt,eng)=>{if(mode!=='run')return;time+=dt;player.invuln=Math.max(0,player.invuln-dt);const input=eng.input;let dx=Number(input.held('d','arrowright'))-Number(input.held('a','arrowleft')),dy=Number(input.held('s','arrowdown'))-Number(input.held('w','arrowup'));const len=Math.hypot(dx,dy)||1;dx/=len;dy/=len;
    const oldX=player.x;player.x+=dx*player.speed*dt;if(map.collides(player.bounds()))player.x=oldX;const oldY=player.y;player.y+=dy*player.speed*dt;if(map.collides(player.bounds()))player.y=oldY;
    for(const c of coins)if(c.active&&aabb(player.bounds(),c.bounds())){c.active=false;score++;eng.particles.burst(c.x+6,c.y+6,{count:16,color:'#f4d37b',speed:95,life:.35});}
    for(const e of enemies){if(!e.active)continue;const vx=player.x-e.x,vy=player.y-e.y,d=Math.hypot(vx,vy)||1;if(d>24){const ox=e.x,oy=e.y;e.x+=vx/d*e.speed*dt;if(map.collides(e.bounds()))e.x=ox;e.y+=vy/d*e.speed*dt;if(map.collides(e.bounds()))e.y=oy;}if(player.invuln<=0&&aabb(player.bounds(),e.bounds())){player.health=Math.max(0,player.health-20);player.invuln=1;eng.particles.burst(player.x+11,player.y+11,{count:12,color:'#e27d99',speed:110});if(player.health===0)finish('lost');}}
    if(exitCell&&aabb(player.bounds(),exitCell)&&coins.every(c=>!c.active))finish('won');updateHud();});
  scene.addSystem((dt,eng)=>{if(eng.input.tapped('f3'))eng.debugEnabled=!eng.debugEnabled;if(eng.input.tapped('p','escape')&&mode==='run'){mode='pause';showOverlay('PAUSA','Pulsa continuar o P para reanudar.');updateHud();}else if(eng.input.tapped('p','escape')&&mode==='pause'){mode='run';hideOverlay();updateHud();}});
  const renderBase=scene.render.bind(scene);scene.render=(ctx,eng)=>{ctx.save();ctx.fillStyle='#0a1628';ctx.fillRect(0,0,map.width*tile,map.height*tile);map.draw(ctx);ctx.restore();renderBase(ctx,eng);};
  player.draw=ctx=>{ctx.fillStyle=player.invuln>0&&Math.floor(player.invuln*12)%2===0?'#fff':player.color;ctx.fillRect(player.x,player.y,player.w,player.h);ctx.fillStyle='#0c2535';ctx.fillRect(player.x+14,player.y+5,4,4);};
  coins.forEach(c=>c.draw=ctx=>{ctx.fillStyle=c.color;ctx.beginPath();ctx.arc(c.x+6,c.y+6,5+Math.sin(time*5)*1.2,0,Math.PI*2);ctx.fill();});
  enemies.forEach(e=>e.draw=ctx=>{ctx.fillStyle=e.color;ctx.beginPath();ctx.arc(e.x+11,e.y+11,11,0,Math.PI*2);ctx.fill();ctx.fillStyle='#301725';ctx.fillRect(e.x+5,e.y+7,4,4);ctx.fillRect(e.x+13,e.y+7,4,4);});
  engine.setScene(scene);engine.start();
  document.querySelector('#start').addEventListener('click',()=>{if(mode==='pause'){mode='run';hideOverlay();}else if(mode==='ready'){mode='run';hideOverlay();}else{location.reload();}updateHud();});
  document.querySelector('#pause').addEventListener('click',()=>{if(mode==='run'){mode='pause';showOverlay('PAUSA','Pulsa continuar o P para reanudar.');}else if(mode==='pause'){mode='run';hideOverlay();}updateHud();});
  document.querySelector('#restart').addEventListener('click',()=>location.reload());window.addEventListener('pagehide',()=>engine.stop(),{once:true});updateHud();
})();
