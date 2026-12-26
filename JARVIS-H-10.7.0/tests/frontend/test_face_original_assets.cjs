'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const code = fs.readFileSync(__dirname + '/../../frontend/static/face_expressions.js', 'utf8');

async function main() {
  const faceNode = { dataset: {}, removeAttribute(name) { delete this.dataset[name]; }, setAttribute(name, value) { this[name] = value; } };
  const imageNode = { hidden: true, src: '', removeAttribute(name) { if (name === 'src') this.src = ''; } };
  const bundledImageNode = { hidden: true, src: '', removeAttribute(name) { if (name === 'src') this.src = ''; } };
  const labelNode = { textContent: '' };
  const contextNode = { textContent: '' };
  const statusNode = { textContent: '' };
  const lookup = {
    'showrunner-face': faceNode,
    'showrunner-original-face': imageNode,
    'showrunner-bundled-face': bundledImageNode,
    'face-expression-name': labelNode,
    'face-expression-context': contextNode,
    'face-assets-status': statusNode,
  };
  const document = { getElementById(id) { return lookup[id] || null; }, addEventListener() {} };
  const window = {
    document,
    matchMedia: () => ({ matches: true }),
    setInterval: () => 1,
    setTimeout,
    clearTimeout,
    fetch: async (url) => ({ ok: true, json: async () => url.includes('/static/facepacks/') ? ({
      assets: { normal: { url: '/static/facepacks/showrunner/normal.png' }, wink: { url: '/static/facepacks/showrunner/wink.png' } },
      state_map: { neutral: 'normal', wink: 'wink' },
    }) : ({
      available: true,
      assets: { wink: { url: '/api/face-assets/wink', sha256: 'abcdef123456', size_bytes: 4096 } },
      state_map: { wink: 'wink' },
    }) }),
  };
  vm.runInNewContext(code, { window, document, setTimeout, clearTimeout, setInterval });
  const face = window.JHFace;
  const result = await face.loadOriginalAssets(true);
  assert.equal(result.available, true);
  assert.equal(result.count, 3);
  assert.equal(result.bundled_count, 2);
  assert.equal(result.imported_count, 1);
  face.set('neutral', 'BUNDLED FACE PACK');
  assert.equal(faceNode.dataset.faceSource, 'bundled');
  assert.equal(bundledImageNode.hidden, false);
  assert.match(bundledImageNode.src, /^\/static\/facepacks\/showrunner\/normal\.png\?v=/);
  face.set('wink', 'USER SPRITE OVERRIDES BUNDLED');
  assert.equal(faceNode.dataset.faceSource, 'imported');
  assert.equal(imageNode.hidden, false);
  assert.match(imageNode.src, /^\/api\/face-assets\/wink\?v=abcdef123456/);
  assert.equal(bundledImageNode.hidden, true);
  assert.match(statusNode.textContent, /1 SPRITES PROPIOS/);
  face.set('neutral');
  assert.equal(faceNode.dataset.faceSource, 'bundled');
  assert.equal(imageNode.hidden, true);
  assert.equal(imageNode.src, '');
  assert.equal(bundledImageNode.hidden, false);
  console.log('face bundled/imported assets: 14 assertions passed');
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
