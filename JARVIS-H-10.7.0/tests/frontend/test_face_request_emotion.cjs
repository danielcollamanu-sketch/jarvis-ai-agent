'use strict';
// v22: la cara y la voz reaccionan a lo que el usuario pide Y a cómo lo dice
// (mayúsculas, exclamaciones, emoji, urgencia) — sin botones.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const voiceCode = fs.readFileSync(__dirname + '/../../frontend/static/emotion_voice.js', 'utf8');
const faceCode = fs.readFileSync(__dirname + '/../../frontend/static/face_expressions.js', 'utf8');

async function main() {
  const faceNode = { dataset: {}, removeAttribute(name) { delete this.dataset[name]; }, setAttribute(name, value) { this[name] = value; } };
  const imageNode = { hidden: true, src: '', removeAttribute(name) { if (name === 'src') this.src = ''; } };
  const bundledImageNode = { hidden: true, src: '', removeAttribute(name) { if (name === 'src') this.src = ''; } };
  const badgeNode = { textContent: '', hidden: true };
  const lookup = {
    'showrunner-face': faceNode,
    'showrunner-original-face': imageNode,
    'showrunner-bundled-face': bundledImageNode,
    'face-expression-name': { textContent: '' },
    'face-expression-context': { textContent: '' },
    'face-assets-status': { textContent: '' },
    'face-auto-badge': badgeNode,
  };
  const handlers = {};
  const document = { hidden: false, getElementById(id) { return lookup[id] || null; }, addEventListener(type, fn) { handlers[type] = fn; } };
  const window = {
    document,
    Date,
    matchMedia: () => ({ matches: false }),
    setInterval: () => 7,
    clearInterval() {},
    setTimeout,
    clearTimeout,
    fetch: async () => ({ ok: true, json: async () => ({ assets: {}, state_map: {} }) }),
  };
  const sandbox = { window, document, setTimeout, clearTimeout, setInterval: window.setInterval, Date };
  vm.runInNewContext(voiceCode, sandbox);
  vm.runInNewContext(faceCode, sandbox);
  const face = window.JHFace;
  const voice = window.JHVoice;
  assert.ok(face && voice, 'JHFace y JHVoice cargan en el mismo contexto');

  // --- deliveryCues: cómo lo dice ---
  const shout = face.deliveryCues('ESTO NO FUNCIONA!!! 😡');
  assert.equal(shout.shouting, true);
  assert.ok(shout.capsRatio > 0.9);
  assert.equal(shout.exclamations, 3);
  assert.equal(shout.emoji.angry, true);
  assert.equal(face.deliveryCues('Necesito el informe ahora mismo, es urgente').urgent, true);
  assert.equal(face.deliveryCues('una frase tranquila y normal').shouting, false);

  // --- requestEmotion: qué pide + cómo lo dice ---
  assert.equal(face.requestEmotion('ESTOY MUY ENFADADO, ESTO NO FUNCIONA!!! 😡').emotion, 'clenched');
  assert.equal(face.requestEmotion('Me siento mal, estoy triste y frustrado 😢').emotion, 'concerned');
  assert.equal(face.requestEmotion('¡Estoy feliz, qué alegría! 😊').emotion, 'happy');
  assert.equal(face.requestEmotion('jajaja qué gracioso 😂').emotion, 'laughing');
  const urgent = face.requestEmotion('Necesito el informe ahora mismo, es urgente');
  assert.equal(urgent.emotion, 'concerned');
  assert.equal(urgent.cues.urgent, true);
  assert.equal(face.requestEmotion('Cuéntame cómo funciona el motor').emotion, 'curious');
  assert.equal(face.requestEmotion('El resultado quedó registrado en la tabla mensual.').emotion, 'neutral');
  assert.ok(face.requestEmotion('¡Estoy feliz! 😊').intensity >= 50);

  // --- onRequest: la expresión de apertura sale del propio mensaje ---
  face.onRequest('¡Estoy feliz, qué alegría! 😊');
  assert.equal(face.current, 'happy');
  face.onRequest('ESTOY MUY ENFADADO, ESTO NO FUNCIONA!!! 😡');
  assert.equal(face.current, 'clenched');
  face.onRequest('Me siento mal, estoy triste 😢');
  assert.equal(face.current, 'concerned');

  // --- fromConversation: la respuesta lidera, el tono negativo se honra ---
  face.fromConversation('ESTOY MUY ENFADADO 😡', 'Entendido, lo reviso con calma paso a paso.');
  assert.equal(face.current, 'clenched');
  face.fromConversation('Me siento mal y estoy triste 😢', 'Claro, lo revisamos paso a paso con cuidado.');
  assert.equal(face.current, 'concerned');
  face.fromConversation('¿Cómo funciona el motor?', 'Funciona girando un eje con magnetos, paso a paso.');
  assert.equal(face.current, 'curious'); // pedido curioso + respuesta neutra: se honra el pedido
  face.fromConversation('Muéstrame el resultado en una tabla.', 'Aquí está el resultado, paso a paso.');
  assert.equal(face.current, 'confident'); // respuesta neutra + pedido neutro = cierre seguro

  // --- voz: prosodia según el tono del usuario (la respuesta preocupante manda) ---
  assert.equal(voice.detect('Análisis completo, sin novedades.', 'Me siento mal y estoy triste 😢'), 'empathetic');
  assert.equal(voice.detect('Cuidado, hay un riesgo importante.', '¡Estoy feliz! 😊'), 'concern');
  assert.equal(voice.detect('Todo listo por aquí.', '¡¡Qué alegría!! 🎉'), 'excited');
  assert.equal(voice.detect('Confirmado, esta es la solución.', '¡¡Qué alegría!! 🎉'), 'confident');

  // --- expressSweep: la primera frase hablada nace de tu pedido ---
  face.set('neutral', 'BASE');
  face.expressSweep('Texto totalmente neutro y tranquilo, sin ninguna emoción.', {
    requestText: '¡Estoy feliz, qué alegría! 😊', perWordMs: 1, minDelayMs: 1, maxDelayMs: 5,
  });
  assert.equal(face.current, 'happy'); // sembrada desde el pedido, no desde la frase neutra
  face.setSpeaking(false);

  // --- speakingText (streaming): siembra el pedido en el primer chunk ---
  face.set('neutral', 'BASE');
  face.setSpeaking(false);
  face.speakingText('Respuesta neutra sin emociones claras.', '¡Estoy feliz, qué alegría! 😊');
  assert.equal(face.current, 'happy');
  face.setSpeaking(false);

  console.log('face request emotion (v22 delivery): assertions passed');
}

main().then(() => process.exit(0)).catch((error) => { console.error(error); process.exit(1); });
