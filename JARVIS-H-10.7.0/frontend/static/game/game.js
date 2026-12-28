/* 2D Engine Lab — juego de ejemplo sobre el motor JH2D.
   v34: 3 niveles (layouts espejados), dash con cooldown (Shift o ⚡),
   sonido sintetizado con WebAudio, récord en localStorage, controles
   táctiles y pausa automática al ocultar la pestaña. */
'use strict';
(() => {
  const {Engine,Scene,Entity,TileMap,aabb}=globalThis.JH2D;
  const canvas=document.querySelector('#game');if(!canvas)return;
  const ui={
    state:document.querySelector('#hud-state'),health:document.querySelector('#hud-health'),
    score:document.querySelector('#hud-score'),fps:document.querySelector('#hud-fps'),
    level:document.querySelector('#hud-level'),record:document.querySelector('#hud-record'),
    dash:document.querySelector('#hud-dash'),
    overlay:document.querySelector('#overlay'),title:document.querySelector('#overlay-title'),
    copy:document.querySelector('#overlay-copy')
  };
  // ---------- sonido sintetizado (sin archivos) ----------
  const SoundFX=(()=>{
    let ctx=null;
    let on=true;
    try{on=localStorage.getItem('jh2d-sound')!=='off';}catch(e){}
    function persist(){try{localStorage.setItem('jh2d-sound',on?'on':'off');}catch(e){}}
    function unlock(){
      if(!ctx){try{ctx=new (globalThis.AudioContext||globalThis.webkitAudioContext)();}catch(e){ctx=null;}}
      if(ctx&&ctx.state==='suspended')ctx.resume().catch(()=>{});
    }
    function tone(f0,f1,dur,type='sine',gain=.12,delay=0){
      if(!on)return;unlock();if(!ctx)return;
      const t=ctx.currentTime+delay;
      const o=ctx.createOscillator(),g=ctx.createGain();
      o.type=type;o.frequency.setValueAtTime(f0,t);
      o.frequency.exponentialRampToValueAtTime(Math.max(30,f1),t+dur);
      g.gain.setValueAtTime(gain,t);g.gain.exponentialRampToValueAtTime(.001,t+dur);
      o.connect(g);g.connect(ctx.destination);o.start(t);o.stop(t+dur+.03);
    }
    return {
      coin(){tone(880,1320,.12,'sine',.10);},
      hurt(){tone(220,90,.18,'sawtooth',.12);},
      dash(){tone(280,920,.14,'square',.05);},
      level(){tone(523,523,.12,'triangle',.11);tone(784,784,.20,'triangle',.11,.12);},
      win(){[523,659,784,1046].forEach((f,i)=>tone(f,f,.17,'triangle',.11,i*.13));},
      isOn:()=>on,
      toggle(){on=!on;persist();if(on)unlock();return on;},
      unlock
    };
  })();
  // ---------- récord persistente ----------
  const store={
    get(k,f){try{const v=localStorage.getItem(k);return v===null?f:v;}catch(e){return f;}},
    set(k,v){try{localStorage.setItem(k,v);}catch(e){}}
  };
  let bestScore=Number(store.get('jh2d-record','0'))||0;
  // ---------- niveles: el base probado + espejos (misma topología) ----------
  const BASE=[
    '###############################',
    '#S....C.......#.............X##',
    '#.######.####.#.######.####...#',
    '#......#......#......#....#...#',
    '###.##.########.####.#.##.#.###',
    '#...##......C...#....#....#...#',
    '#.##########.####.##########..#',
    '#......E.....#......C........##',
    '###############################'
  ];
  const mirrorH=rows=>rows.map(r=>[...r].reverse().join(''));
  const mirrorV=rows=>[...rows].reverse();
  const LEVELS=[BASE,mirrorH(BASE),mirrorV(mirrorH(BASE))];
  const tile=32;
  const engine=new Engine(canvas,{width:960,height:540,fps:60,maxSubSteps:6,debug:true});
  const scene=new Scene('nivel_1');
  let map=null,coins=[],enemies=[],exitCell=null;
  let level=1,score=0,mode='ready',time=0;
  const player=new Entity({x:0,y:0,w:22,h:22,color:'#6de4ed',tag:'player',layer:3});
  player.speed=190;player.health=100;player.invuln=0;player.dashCd=0;player.dashT=0;
  player.draw=ctx=>{ctx.fillStyle=player.invuln>0&&Math.floor(player.invuln*12)%2===0?'#fff':player.color;ctx.fillRect(player.x,player.y,player.w,player.h);ctx.fillStyle='#0c2535';ctx.fillRect(player.x+14,player.y+5,4,4);};
  function cellOf(rows,ch){for(let y=0;y<rows.length;y++){const x=rows[y].indexOf(ch);if(x>=0)return{x,y};}return null;}
  function buildLevel(n){
    level=n;
    const rows=LEVELS[n-1];
    scene.entities.length=0;scene.pendingAdd.length=0;scene.pendingRemove.clear();
    coins=[];enemies=[];
    map=new TileMap(rows,{tileSize:tile,solid:'#'});scene.map=map;scene.name='nivel_'+n;
    const s=cellOf(rows,'S')||{x:1,y:1};
    player.x=s.x*tile+5;player.y=s.y*tile+5;
    player.invuln=0;player.dashCd=0;player.dashT=0;player.active=true;
    scene.add(player);
    rows.forEach((row,y)=>[...row].forEach((ch,x)=>{
      if(ch==='C'){
        const c=new Entity({x:x*tile+10,y:y*tile+10,w:12,h:12,color:'#f3d178',tag:'coin',layer:2});
        c.draw=ctx=>{ctx.fillStyle=c.color;ctx.beginPath();ctx.arc(c.x+6,c.y+6,5+Math.sin(time*5)*1.2,0,Math.PI*2);ctx.fill();};
        scene.add(c);coins.push(c);
      }
      if(ch==='E'){
        const e=new Entity({x:x*tile+5,y:y*tile+5,w:22,h:22,color:'#e27d99',tag:'enemy',layer:3});
        e.speed=(60+(n-1)*15);
        e.draw=ctx=>{ctx.fillStyle='#e27d99';ctx.fillRect(e.x,e.y,e.w,e.h);ctx.fillStyle='#301725';ctx.fillRect(e.x+5,e.y+7,4,4);ctx.fillRect(e.x+13,e.y+7,4,4);};
        scene.add(e);enemies.push(e);
      }
    }));
    const ex=cellOf(rows,'X');
    exitCell=ex?{x:ex.x*tile,y:ex.y*tile,w:tile,h:tile}:null;
    engine.camera.bounds={x:0,y:0,w:map.width*tile,h:map.height*tile};
    engine.camera.follow(player);
  }
  function updateHud(){
    ui.state.textContent=({ready:'MENÚ',run:'EN CURSO',pause:'PAUSA',transition:'NIVEL OK',won:'VICTORIA',lost:'FIN'})[mode]||mode;
    ui.health.textContent=String(player.health);
    ui.score.textContent=String(score);
    ui.fps.textContent=engine.stats.fps||'—';
    if(ui.level)ui.level.textContent=`${level}/3`;
    if(ui.record)ui.record.textContent=String(bestScore);
    if(ui.dash)ui.dash.textContent=player.dashCd<=0?'LISTO ⚡':'···';
  }
  function showOverlay(title,copy){ui.title.textContent=title;ui.copy.textContent=copy;ui.overlay.classList.remove('hidden');}
  function hideOverlay(){ui.overlay.classList.add('hidden');}
  function finish(next){
    mode=next;
    if(score>bestScore){bestScore=score;store.set('jh2d-record',String(bestScore));}
    if(next==='won'){SoundFX.win();showOverlay('VICTORIA TOTAL',`¡Completaste los 3 niveles! Cristales: ${score} · Récord: ${bestScore}.`);}
    else{showOverlay('FIN DE PARTIDA',`Cristales: ${score} · Récord: ${bestScore}. Reinicia para volver a intentarlo.`);}
    updateHud();
  }
  function completeLevel(){
    if(level<3){
      mode='transition';
      SoundFX.level();
      showOverlay(`NIVEL ${level} COMPLETADO`,`Cristales: ${score}. Preparando el nivel ${level+1}…`);
      updateHud();
      globalThis.setTimeout(()=>{
        if(mode!=='transition')return;
        buildLevel(level+1);
        player.health=Math.min(100,player.health+40);
        mode='run';hideOverlay();updateHud();
      },1500);
    }else{
      finish('won');
    }
  }
  // ---------- controles táctiles ----------
  const touch={left:false,right:false,up:false,down:false};
  let touchDash=false;
  document.querySelectorAll('[data-touch-dir]').forEach(btn=>{
    const dir=btn.dataset.touchDir;
    const on=e=>{e.preventDefault();touch[dir]=true;try{canvas.focus({preventScroll:true});}catch(err){}};
    const off=()=>{touch[dir]=false;};
    btn.addEventListener('pointerdown',on);
    btn.addEventListener('pointerup',off);
    btn.addEventListener('pointerleave',off);
    btn.addEventListener('pointercancel',off);
  });
  const dashBtn=document.querySelector('[data-touch-dash]');
  if(dashBtn)dashBtn.addEventListener('pointerdown',e=>{e.preventDefault();touchDash=true;});
  // ---------- sistemas ----------
  const renderBase=scene.render.bind(scene);
  scene.render=(ctx,eng)=>{ctx.save();ctx.fillStyle='#0a1628';ctx.fillRect(0,0,map.width*tile,map.height*tile);map.draw(ctx);ctx.restore();renderBase(ctx,eng);};
  scene.addSystem((dt,eng)=>{
    if(mode!=='run')return;
    time+=dt;
    player.invuln=Math.max(0,player.invuln-dt);
    player.dashCd=Math.max(0,player.dashCd-dt);
    player.dashT=Math.max(0,player.dashT-dt);
    const input=eng.input;
    let dx=Number(input.held('d','arrowright'))-Number(input.held('a','arrowleft'))+(touch.right?1:0)-(touch.left?1:0);
    let dy=Number(input.held('s','arrowdown'))-Number(input.held('w','arrowup'))+(touch.down?1:0)-(touch.up?1:0);
    const len=Math.hypot(dx,dy)||1;dx/=len;dy/=len;
    const moving=dx!==0||dy!==0;
    if((input.held('shift')||touchDash)&&player.dashCd<=0&&moving){
      player.dashT=.18;player.dashCd=1.4;SoundFX.dash();
      eng.particles.burst(player.x+11,player.y+11,{count:12,color:'#9be8ff',speed:120,life:.3});
    }
    touchDash=false;
    const spd=player.speed*(player.dashT>0?2.6:1);
    const oldX=player.x;player.x+=dx*spd*dt;if(map.collides(player.bounds()))player.x=oldX;
    const oldY=player.y;player.y+=dy*spd*dt;if(map.collides(player.bounds()))player.y=oldY;
    for(const c of coins)if(c.active&&aabb(player.bounds(),c.bounds())){c.active=false;score++;SoundFX.coin();eng.particles.burst(c.x+6,c.y+6,{count:16,color:'#f4d37b',speed:95,life:.35});}
    for(const e of enemies){
      if(!e.active)continue;
      const vx=player.x-e.x,vy=player.y-e.y,d=Math.hypot(vx,vy)||1;
      if(d>24){const ox=e.x,oy=e.y;e.x+=vx/d*e.speed*dt;if(map.collides(e.bounds()))e.x=ox;e.y+=vy/d*e.speed*dt;if(map.collides(e.bounds()))e.y=oy;}
      if(player.dashT<=0&&player.invuln<=0&&aabb(player.bounds(),e.bounds())){
        player.health=Math.max(0,player.health-20);player.invuln=1;SoundFX.hurt();
        eng.particles.burst(player.x+11,player.y+11,{count:12,color:'#e27d99',speed:110});
        if(player.health===0)finish('lost');
      }
    }
    if(mode==='run'&&exitCell&&aabb(player.bounds(),exitCell)&&coins.every(c=>!c.active))completeLevel();
    updateHud();
  });
  scene.addSystem((dt,eng)=>{
    if(eng.input.tapped('f3'))eng.debugEnabled=!eng.debugEnabled;
    if(eng.input.tapped('p','escape')&&mode==='run'){mode='pause';showOverlay('PAUSA','Pulsa continuar o P para reanudar.');updateHud();}
    else if(eng.input.tapped('p','escape')&&mode==='pause'){mode='run';hideOverlay();updateHud();}
  });
  // ---------- botones y visibilidad ----------
  const soundBtn=document.querySelector('#sound-toggle');
  function refreshSoundBtn(){if(soundBtn)soundBtn.textContent=SoundFX.isOn()?'SONIDO: ON':'SONIDO: OFF';}
  if(soundBtn)soundBtn.addEventListener('click',()=>{SoundFX.toggle();refreshSoundBtn();});
  refreshSoundBtn();
  document.addEventListener('visibilitychange',()=>{
    if(document.hidden&&mode==='run'){mode='pause';showOverlay('PAUSA','La pestaña quedó oculta. Pulsa continuar o P para reanudar.');updateHud();}
  });
  buildLevel(1);
  engine.setScene(scene);engine.start();
  document.querySelector('#start').addEventListener('click',()=>{
    SoundFX.unlock();
    if(mode==='pause'){mode='run';hideOverlay();}
    else if(mode==='ready'){mode='run';hideOverlay();}
    else if(mode==='transition'){}
    else{location.reload();}
    updateHud();
  });
  document.querySelector('#pause').addEventListener('click',()=>{
    if(mode==='run'){mode='pause';showOverlay('PAUSA','Pulsa continuar o P para reanudar.');}
    else if(mode==='pause'){mode='run';hideOverlay();}
    updateHud();
  });
  document.querySelector('#restart').addEventListener('click',()=>location.reload());
  window.addEventListener('pagehide',()=>engine.stop(),{once:true});
  updateHud();
})();
