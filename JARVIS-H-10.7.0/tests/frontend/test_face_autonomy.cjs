'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const code = fs.readFileSync(__dirname + '/../../frontend/static/face_expressions.js', 'utf8');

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
  let intervalCallback = null;
  const window = {
    document,
    Date,
    matchMedia: () => ({ matches: false }),
    setInterval: (fn) => { intervalCallback = fn; return 7; },
    clearInterval() {},
    setTimeout,
    clearTimeout,
    fetch: async (url) => {
      if (url.includes('/facepacks/imported/')) return { ok: true, json: async () => ({
        assets: {
          neutral: { url: '/static/facepacks/imported/neutral.png', sha256: 'n1' },
          happy: { url: '/static/facepacks/imported/happy.png', sha256: 'h1' },
          concerned: { url: '/static/facepacks/imported/concerned.png', sha256: 'c1' },
          laughing: { url: '/static/facepacks/imported/laughing.png', sha256: 'l1' },
          curious: { url: '/static/facepacks/imported/curious.png', sha256: 'cu1' },
          smug: { url: '/static/facepacks/imported/smug.png', sha256: 's1' },
        },
        state_map: { neutral: 'neutral', happy: 'happy', concerned: 'concerned', laughing: 'laughing', curious: 'curious', smug: 'smug' },
      }) };
      if (url.includes('/static/facepacks/')) return { ok: true, json: async () => ({ assets: {}, state_map: {} }) };
      return { ok: true, json: async () => ({ available: false, assets: {}, state_map: {} }) };
    },
  };
  vm.runInNewContext(code, { window, document, setTimeout, clearTimeout, setInterval: window.setInterval });
  const face = window.JHFace;
  await face.loadOriginalAssets(true);

  // mientras habla: la expresión sigue al texto, sin botones
  face.speakingText('El resultado salió excelente y fantástico, perfecto.');
  assert.equal(face.current, 'happy');
  assert.equal(faceNode.dataset.speaking, 'true');
  assert.equal(badgeNode.hidden, false);
  assert.match(badgeNode.textContent, /HABLANDO/);
  assert.match(imageNode.src, /^\/static\/facepacks\/imported\/happy\.png\?v=h1/);

  face.speakingText('He detectado un error y un riesgo; no pude completarlo.');
  assert.equal(face.current, 'concerned');
  face.speakingText('Ja ja ja, qué gracioso.');
  assert.equal(face.current, 'laughing');

  face.setSpeaking(false);
  assert.equal(faceNode.dataset.speaking, undefined);
  assert.equal(badgeNode.hidden, true);

  // idle autónomo: deriva suave solo tras 20s sin interacción, cada 14s
  const t0 = Date.now();
  face.set('neutral', 'EN ESPERA');
  face.idleTick(t0 + 5000);
  assert.equal(face.current, 'neutral');
  face.idleTick(t0 + 21000);
  assert.equal(face.current, 'curious');
  face.idleTick(t0 + 22000);
  assert.equal(face.current, 'curious'); // aún dentro de la ventana de 14s
  face.idleTick(t0 + 37000);
  assert.equal(face.current, 'smug');

  // hablando: el idle no interfiere
  face.setSpeaking(true);
  face.idleTick(t0 + 300000);
  assert.equal(face.current, 'smug');
  face.setSpeaking(false);

  // una acción real del usuario suprime la deriva unos segundos
  face.set('happy', 'RESULTADO');
  const t1 = Date.now();
  face.idleTick(t1 + 10000);
  assert.equal(face.current, 'happy');

  assert.equal(typeof intervalCallback, 'function'); // el scheduler quedó armado
  // v16: expressSweep sigue el contenido frase a frase mientras suena la voz
  face.setSpeaking(true);
  face.expressSweep('Esto es un texto neutro y tranquilo. ¡Qué alegría, qué buena noticia! Ja ja ja, qué gracioso.', { perWordMs: 1, minDelayMs: 1, maxDelayMs: 5 });
  await new Promise((resolve) => setTimeout(resolve, 80));
  assert.equal(face.current, 'laughing');
  face.setSpeaking(false); // al terminar la voz, el barrido se detiene solo
  face.set('happy', 'BASE');
  await new Promise((resolve) => setTimeout(resolve, 40));
  assert.equal(face.current, 'happy');
  // léxico v16
  assert.equal(face.detect('qué buena noticia, enhorabuena'), 'happy');
  assert.equal(face.detect('lamentablemente hubo un problema serio'), 'concerned');
  assert.equal(face.detect('déjame pensar, por un lado sí'), 'thinking');

  // v17: escribiendo por chunks, la expresión sigue al texto sin botones
  face.speakingText('Estamos analizando la situación con calma y paso a paso.');
  assert.equal(face.current, 'thinking');
  face.speakingText('Estamos analizando la situación con calma. ¡Excelente, quedó perfecto!');
  assert.equal(face.current, 'happy');

  // v18: pestaña oculta pausa el barrido de voz; al volver se retoma solo
  face.set('neutral', 'BASE');
  face.setSpeaking(true);
  face.expressSweep('Texto neutro y tranquilo, sin emociones. Ja ja ja, qué gracioso.', { perWordMs: 1, minDelayMs: 30, maxDelayMs: 40 });
  assert.equal(typeof handlers.visibilitychange, 'function');
  document.hidden = true;
  handlers.visibilitychange();
  await new Promise((resolve) => setTimeout(resolve, 100));
  assert.equal(face.current, 'neutral'); // pausado: nunca llegó a la frase risueña
  document.hidden = false;
  handlers.visibilitychange();
  await new Promise((resolve) => setTimeout(resolve, 140));
  assert.equal(face.current, 'laughing'); // retomado al volver a la pestaña
  face.setSpeaking(false);

  console.log('face autonomy (speaking + idle): assertions passed');
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
