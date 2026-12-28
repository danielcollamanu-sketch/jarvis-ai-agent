/* 2D Engine Lab — core abstractions, fixed-step simulation, rendering and diagnostics. */
'use strict';
(() => {
  let nextEntityId = 1;
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const aabb = (a, b) => a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y;
  class Input {
    constructor(target=window) {
      this.down = new Set(); this.pressed = new Set(); this.released = new Set();
      target.addEventListener('keydown', e => { const k=e.key.toLowerCase(); if(!this.down.has(k)) this.pressed.add(k); this.down.add(k); if(['arrowup','arrowdown','arrowleft','arrowright',' '].includes(k)) e.preventDefault(); });
      target.addEventListener('keyup', e => { const k=e.key.toLowerCase(); this.down.delete(k); this.released.add(k); });
      target.addEventListener('blur', () => { this.down.clear(); this.pressed.clear(); this.released.clear(); });
    }
    held(...keys){return keys.some(k=>this.down.has(k.toLowerCase()));}
    tapped(...keys){return keys.some(k=>this.pressed.has(k.toLowerCase()));}
    endStep(){this.pressed.clear();this.released.clear();}
  }
  class Entity {
    constructor({x=0,y=0,w=24,h=24,color='#fff',tag='entity',layer=0}={}) {
      this.id=nextEntityId++; this.x=x;this.y=y;this.w=w;this.h=h;this.color=color;this.tag=tag;this.layer=layer;
      this.active=true;this.visible=true;this.components=[];this.data={};
    }
    add(component){if(!component||typeof component!=='object')throw new TypeError('El componente debe ser un objeto.');this.components.push(component);component.entity=this;return this;}
    get(type){return this.components.find(c=>c.type===type)||null;}
    bounds(){return {x:this.x,y:this.y,w:this.w,h:this.h};}
  }
  class Scene {
    constructor(name='scene'){this.name=name;this.entities=[];this.systems=[];this.pendingAdd=[];this.pendingRemove=new Set();this.started=false;}
    add(entity){if(!(entity instanceof Entity))throw new TypeError('Scene.add requiere Entity.');this.pendingAdd.push(entity);return entity;}
    remove(entity){if(entity)this.pendingRemove.add(entity.id);}
    addSystem(fn){if(typeof fn!=='function')throw new TypeError('El sistema debe ser una función.');this.systems.push(fn);}
    find(tag){return this.entities.find(e=>e.active&&e.tag===tag)||null;}
    all(tag){return this.entities.filter(e=>e.active&&(!tag||e.tag===tag));}
    flush(){if(this.pendingAdd.length){this.entities.push(...this.pendingAdd);this.pendingAdd.length=0;}if(this.pendingRemove.size){this.entities=this.entities.filter(e=>!this.pendingRemove.has(e.id));this.pendingRemove.clear();}}
    update(dt,engine){this.flush();if(!this.started){for(const e of this.entities)for(const c of e.components)c.start?.(engine,e);this.started=true;}for(const system of this.systems)system(dt,engine,this);for(const e of this.entities){if(!e.active)continue;for(const c of e.components)c.update?.(dt,engine,e);}this.flush();}
    render(ctx,engine){const ordered=this.entities.filter(e=>e.active&&e.visible).sort((a,b)=>a.layer-b.layer);for(const e of ordered){ctx.save();if(typeof e.draw==='function')e.draw(ctx,engine,e);else{ctx.fillStyle=e.color;ctx.fillRect(e.x,e.y,e.w,e.h);}for(const c of e.components)c.draw?.(ctx,engine,e);ctx.restore();}}
  }
  class Camera2D {
    constructor(viewW,viewH){this.x=0;this.y=0;this.viewW=viewW;this.viewH=viewH;this.target=null;this.smoothing=7;this.bounds=null;}
    follow(target){this.target=target;}
    update(dt){if(!this.target)return;const tx=this.target.x+this.target.w/2-this.viewW/2,ty=this.target.y+this.target.h/2-this.viewH/2;const t=1-Math.exp(-this.smoothing*dt);this.x+=(tx-this.x)*t;this.y+=(ty-this.y)*t;if(this.bounds){this.x=clamp(this.x,this.bounds.x,this.bounds.x+this.bounds.w-this.viewW);this.y=clamp(this.y,this.bounds.y,this.bounds.y+this.bounds.h-this.viewH);}}
    apply(ctx){ctx.translate(-Math.round(this.x),-Math.round(this.y));}
    screenToWorld(x,y){return {x:x+this.x,y:y+this.y};}
  }
  class TileMap {
    constructor(rows,{tileSize=32,solid='#',colors={ '#':'#293b56','.':'#101d30','C':'#f1d27c','X':'#68e3a1','S':'#4bb5d8','E':'#d47791'}}={}){
      if(!Array.isArray(rows)||!rows.length||rows.length>2000)throw new Error('Tilemap: filas inválidas.');
      const width=rows[0].length;if(!width||width>2000||rows.some(r=>typeof r!=='string'||r.length!==width))throw new Error('Tilemap: el mapa debe ser rectangular y limitado a 2000×2000.');
      this.rows=rows.slice();this.width=width;this.height=rows.length;this.tileSize=tileSize;this.solid=new Set(solid);this.colors=colors;
    }
    cell(x,y){const cx=Math.floor(x/this.tileSize),cy=Math.floor(y/this.tileSize);return this.rows[cy]?.[cx]??'#';}
    isSolidAt(x,y){return this.solid.has(this.cell(x,y));}
    collides(rect){const t=this.tileSize;const x0=Math.floor(rect.x/t),x1=Math.floor((rect.x+rect.w-1)/t),y0=Math.floor(rect.y/t),y1=Math.floor((rect.y+rect.h-1)/t);for(let y=y0;y<=y1;y++)for(let x=x0;x<=x1;x++){if(this.solid.has(this.rows[y]?.[x]??'#'))return true;}return false;}
    draw(ctx){const t=this.tileSize;const startX=Math.max(0,Math.floor(ctx.__cameraX/t)-1),startY=Math.max(0,Math.floor(ctx.__cameraY/t)-1);const endX=Math.min(this.width,Math.ceil((ctx.__cameraX+ctx.__viewW)/t)+1),endY=Math.min(this.height,Math.ceil((ctx.__cameraY+ctx.__viewH)/t)+1);for(let y=startY;y<endY;y++)for(let x=startX;x<endX;x++){const ch=this.rows[y][x];ctx.fillStyle=this.colors[ch]||this.colors['.']||'#101d30';ctx.fillRect(x*t,y*t,t-1,t-1);if(ch==='X'){ctx.strokeStyle='#d9ffdf';ctx.lineWidth=2;ctx.strokeRect(x*t+6,y*t+6,t-13,t-13);}}}
  }
  class AssetLoader {
    constructor(){this.images=new Map();}
    image(key,url){if(this.images.has(key))return this.images.get(key);const promise=new Promise((resolve,reject)=>{const img=new Image();img.onload=()=>resolve(img);img.onerror=()=>reject(new Error(`No se pudo cargar el recurso: ${key}`));img.src=url;});this.images.set(key,promise);return promise;}
    async preload(defs){const keys=Object.keys(defs||{});const rows=await Promise.allSettled(keys.map(k=>this.image(k,defs[k])));return rows.map((r,i)=>({key:keys[i],ok:r.status==='fulfilled',error:r.status==='rejected'?String(r.reason):null}));}
  }
  class ParticleSystem {
    constructor(limit=600){this.limit=limit;this.items=[];}
    burst(x,y,{count=12,color='#f2d27f',speed=130,life=.5,size=3}={}){for(let i=0;i<count&&this.items.length<this.limit;i++){const a=Math.random()*Math.PI*2,v=speed*(.35+Math.random()*.65);this.items.push({x,y,vx:Math.cos(a)*v,vy:Math.sin(a)*v,life,maxLife:life,size,color});}}
    update(dt){for(const p of this.items){p.life-=dt;p.x+=p.vx*dt;p.y+=p.vy*dt;p.vx*=Math.max(0,1-1.7*dt);p.vy*=Math.max(0,1-1.7*dt);}this.items=this.items.filter(p=>p.life>0);}
    draw(ctx){for(const p of this.items){ctx.globalAlpha=clamp(p.life/p.maxLife,0,1);ctx.fillStyle=p.color;ctx.fillRect(p.x,p.y,p.size,p.size);}ctx.globalAlpha=1;}
  }
  class Engine {
    constructor(canvas,{width=960,height=540,fps=60,maxSubSteps=6,debug=true}={}){
      if(!canvas)throw new Error('Canvas no disponible.');this.canvas=canvas;this.ctx=canvas.getContext('2d');if(!this.ctx)throw new Error('Canvas 2D no disponible.');
      this.width=width;this.height=height;this.fixedStep=1/fps;this.maxSubSteps=maxSubSteps;this.maxFrameDelta=.25;this.scene=null;this.input=new Input();this.assets=new AssetLoader();this.particles=new ParticleSystem();this.camera=new Camera2D(width,height);this.debugEnabled=false;this.debugAllowed=debug;this.running=false;this.raf=0;this.last=0;this.accumulator=0;this.stats={fps:0,steps:0,entities:0,droppedTime:0};this.onStep=null;this.onRender=null;this.resize();globalThis.addEventListener('resize',()=>this.resize());
    }
    setScene(scene){if(!(scene instanceof Scene))throw new TypeError('setScene requiere Scene.');this.scene=scene;scene.started=false;scene.flush();}
    resize(){const rect=this.canvas.getBoundingClientRect();const dpr=Math.min(2,globalThis.devicePixelRatio||1);this.canvas.width=Math.max(1,Math.round((rect.width||this.width)*dpr));this.canvas.height=Math.max(1,Math.round((rect.width||this.width)*dpr*this.height/this.width));this.pixelRatio=dpr;this.displayWidth=this.canvas.width/dpr;this.displayHeight=this.canvas.height/dpr;}
    start(){if(this.running)return;this.running=true;this.last=0;this.raf=requestAnimationFrame(t=>this.frame(t));}
    stop(){this.running=false;if(this.raf)cancelAnimationFrame(this.raf);this.raf=0;}
    frame(now){if(!this.running)return;const raw=this.last?Math.max(0,(now-this.last)/1000):0;this.last=now;const frameDt=Math.min(raw,this.maxFrameDelta);if(raw>this.maxFrameDelta)this.stats.droppedTime+=raw-this.maxFrameDelta;this.accumulator+=frameDt;let steps=0;while(this.accumulator>=this.fixedStep&&steps<this.maxSubSteps){if(this.scene)this.scene.update(this.fixedStep,this);this.onStep?.(this.fixedStep,this);this.input.endStep();this.accumulator-=this.fixedStep;steps++;}if(steps===this.maxSubSteps&&this.accumulator>=this.fixedStep){this.accumulator=0;this.stats.droppedTime+=this.fixedStep;}this.camera.update(frameDt);this.particles.update(frameDt);this.render();this.stats.steps=steps;this.stats.entities=this.scene?.entities.length||0;this.stats.fps=raw>0?Math.round(1/raw):0;this.raf=requestAnimationFrame(t=>this.frame(t));}
    render(){const ctx=this.ctx;ctx.setTransform(this.pixelRatio,0,0,this.pixelRatio,0,0);ctx.clearRect(0,0,this.displayWidth,this.displayHeight);ctx.fillStyle='#08111f';ctx.fillRect(0,0,this.displayWidth,this.displayHeight);ctx.save();const sx=this.displayWidth/this.width,sy=this.displayHeight/this.height;ctx.scale(sx,sy);ctx.__cameraX=this.camera.x;ctx.__cameraY=this.camera.y;ctx.__viewW=this.width;ctx.__viewH=this.height;this.camera.apply(ctx);if(this.scene)this.scene.render(ctx,this);this.particles.draw(ctx);ctx.restore();this.onRender?.(ctx,this);if(this.debugEnabled&&this.debugAllowed)this.drawDebug();}
    drawDebug(){const ctx=this.ctx;ctx.save();ctx.setTransform(this.pixelRatio,0,0,this.pixelRatio,0,0);ctx.fillStyle='#000c';ctx.fillRect(8,8,210,74);ctx.fillStyle='#a8f5df';ctx.font='12px monospace';ctx.fillText(`FPS ${this.stats.fps} · entidades ${this.stats.entities}`,18,27);ctx.fillText(`pasos ${this.stats.steps} · delta ${this.fixedStep.toFixed(4)}s`,18,45);ctx.fillText(`tiempo descartado ${this.stats.droppedTime.toFixed(3)}s`,18,63);ctx.restore();}
  }
  globalThis.JH2D={Engine,Scene,Entity,Input,Camera2D,TileMap,AssetLoader,ParticleSystem,aabb,clamp};
})();
