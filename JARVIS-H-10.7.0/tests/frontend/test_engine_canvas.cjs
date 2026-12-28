'use strict';
const fs = require('node:fs');
const vm = require('node:vm');
const root = __dirname + '/../../assets/project_templates/html5_2d_engine/';
const engineCode = fs.readFileSync(root + 'engine.js', 'utf8');
const gameCode = fs.readFileSync(root + 'game.js', 'utf8');
const frames = [];
const listeners = {};
const makeNode = () => ({ textContent:'', hidden:false, listeners:{}, classList:{add(){},remove(){}}, addEventListener(name,fn){this.listeners[name]=fn;}, focus(){}, click(){this.listeners.click?.();} });
const ctx = { fillStyle:'', strokeStyle:'', lineWidth:1, globalAlpha:1, font:'',
  setTransform(){}, clearRect(){}, fillRect(){}, save(){}, restore(){}, scale(){}, translate(){},
  beginPath(){}, arc(){}, fill(){}, strokeRect(){}, fillText(){} };
const canvas = makeNode(); canvas.getContext=()=>ctx; canvas.getBoundingClientRect=()=>({width:960,height:540}); canvas.width=960; canvas.height=540;
const selectors = {'#game':canvas,'#hud-state':makeNode(),'#hud-health':makeNode(),'#hud-score':makeNode(),'#hud-fps':makeNode(),
  '#overlay':makeNode(),'#overlay-title':makeNode(),'#overlay-copy':makeNode(),'#start':makeNode(),'#pause':makeNode(),'#restart':makeNode()};
const document = { querySelector(s){return selectors[s]||null;} };
const sandbox = { console, document, Math, Set, Map, Promise, Image:class{}, devicePixelRatio:1,
  requestAnimationFrame(fn){frames.push(fn);return frames.length;}, cancelAnimationFrame(){},
  addEventListener(name,fn){(listeners[name]??=[]).push(fn);}, location:{reload(){}},
};
sandbox.window=sandbox; sandbox.globalThis=sandbox;
vm.runInNewContext(engineCode,sandbox,{filename:'engine.js'});
vm.runInNewContext(gameCode,sandbox,{filename:'game.js'});
const runFrame=(t)=>{const fn=frames.shift();if(!fn)throw new Error('No RAF callback queued');fn(t);};
runFrame(16.7);
const initial=selectors['#hud-state'].textContent;
selectors['#start'].click();
runFrame(33.4);
const running=selectors['#hud-state'].textContent;
for(const fn of (listeners.keydown||[])) fn({key:'p',preventDefault(){}});
runFrame(50.1);
const paused=selectors['#hud-state'].textContent;
if(initial!=='MENÚ'||running!=='EN CURSO'||paused!=='PAUSA') throw new Error(JSON.stringify({initial,running,paused}));
console.log('2D engine fake-canvas smoke: menu → running → pause passed; render loop executed');
