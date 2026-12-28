'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const code = fs.readFileSync(__dirname + '/../../frontend/static/face_expressions.js', 'utf8');

async function main() {
  const faceNode = { dataset: {}, removeAttribute(name) { delete this.dataset[name]; }, setAttribute(name, value) { this[name] = value; } };
  const imageNode = { hidden: true, src: '', removeAttribute(name) { if (name === 'src') this.src = ''; } };
  const bundledImageNode = { hidden: true, src: '', removeAttribute(name) { if (name === 'src') this.src = ''; } };
  const statusNode = { textContent: '' };
  const lookup = {
    'showrunner-face': faceNode,
    'showrunner-original-face': imageNode,
    'showrunner-bundled-face': bundledImageNode,
    'face-expression-name': { textContent: '' },
    'face-expression-context': { textContent: '' },
    'face-assets-status': statusNode,
  };
  const document = { getElementById(id) { return lookup[id] || null; }, addEventListener() {} };
  const window = {
    document,
    matchMedia: () => ({ matches: true }),
    setInterval: () => 1,
    setTimeout,
    clearTimeout,
    fetch: async (url) => {
      if (url.includes('/facepacks/imported/')) return { ok: true, json: async () => ({
        assets: {
          neutral: { url: '/static/facepacks/imported/neutral.png', sha256: 'sheetneutral123' },
          maniacal: { url: '/static/facepacks/imported/maniacal.png', sha256: 'sheetmaniacal456' },
        },
        state_map: { neutral: 'neutral', maniacal: 'maniacal' },
      }) };
      if (url.includes('/static/facepacks/')) return { ok: true, json: async () => ({
        assets: { normal: { url: '/static/facepacks/showrunner/normal.png' }, maniacal: { url: '/static/facepacks/showrunner/maniacal.png' } },
        state_map: { neutral: 'normal', maniacal: 'maniacal' },
      }) };
      return { ok: true, json: async () => ({ available: false, assets: {}, state_map: {} }) };
    },
  };
  vm.runInNewContext(code, { window, document, setTimeout, clearTimeout, setInterval });
  const face = window.JHFace;
  const result = await face.loadOriginalAssets(true);
  assert.equal(result.sheet_imported_count, 2);
  assert.equal(result.imported_count, 0);
  assert.equal(result.bundled_count, 2);
  assert.equal(result.count, 4);
  assert.equal(face.assetCounts.sheet_imported, 2);
  assert.match(statusNode.textContent, /2 SPRITES DE TU HOJA/);

  face.set('neutral', 'HOJA DEL USUARIO GANA AL BUNDLED');
  assert.equal(faceNode.dataset.faceSource, 'imported');
  assert.equal(imageNode.hidden, false);
  assert.match(imageNode.src, /^\/static\/facepacks\/imported\/neutral\.png\?v=sheetneutral123/);
  assert.equal(bundledImageNode.hidden, true);

  face.set('maniacal', 'MOTE');
  assert.match(imageNode.src, /^\/static\/facepacks\/imported\/maniacal\.png\?v=sheetmaniacal456/);
  console.log('face sheet pack priority: 10 assertions passed');
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
