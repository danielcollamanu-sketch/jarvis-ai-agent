/* JARVIS-H 10.1: face acting controller. User-supplied original sprites take priority; CSS is a fallback only. */
(function (global) {
  'use strict';
  const expressions = Object.freeze({
    neutral:      {label:'NEUTRAL', context:'EN ESPERA · MIRADA AL FRENTE'},
    thinking:     {label:'PENSANDO', context:'ANALIZANDO LAS PIEZAS DEL TABLERO'},
    curious:      {label:'CURIOSO', context:'UNA PISTA LLAMA MI ATENCIÓN'},
    playful:      {label:'TRAVIESO', context:'PREPARANDO UNA JUGADA INGENIOSA'},
    smug:         {label:'PRESUMIDO', context:'UNA SOLUCIÓN ELEGANTE'},
    happy:        {label:'COMPLACIDO', context:'RESULTADO POSITIVO'},
    surprised:    {label:'SORPRENDIDO', context:'GIRO INESPERADO'},
    concerned:    {label:'PREOCUPADO', context:'HE DETECTADO UN PROBLEMA'},
    confident:    {label:'SEGURO', context:'EVIDENCIA Y RESULTADO COHERENTES'},
    triumphant:   {label:'TRIUNFAL', context:'OBJETIVO CONSEGUIDO · ESCENA FINAL'},
    skeptical:    {label:'ESCÉPTICO', context:'ESA EXPLICACIÓN NO ME CONVENCE'},
    laughing:     {label:'RIÉNDOSE', context:'JA · JA · QUÉ RESULTADO TAN CURIOSO'},
    irritated:    {label:'MOLESTO', context:'UN DETALLE REQUIERE CORRECCIÓN'},
    scheming:     {label:'CALCULADOR', context:'TENGO UNA JUGADA ALTERNATIVA'},
    wink:         {label:'GUIÑO', context:'UN PEQUEÑO SECRETO ENTRE ALIADOS'},
    disappointed: {label:'DECEPCIONADO', context:'NO ERA EL RESULTADO ESPERADO'},
    maniacal:     {label:'MANIÁTICO', context:'UNA VICTORIA TEATRALMENTE EXAGERADA'},
    narcissistic:{label:'VANIDOSO', context:'ADMIRANDO UNA JUGADA MAESTRA'},
    sadistic:     {label:'VILLANESCO', context:'UNA BROMA DE ANTAGONISTA, SIN DAÑO REAL'},
    shocked:      {label:'ATÓNITO', context:'UN GIRO IMPREVISTO EN EL TABLERO'},
    clenched:     {label:'CONTENIÉNDOSE', context:'MANTENIENDO LA CALMA ANTE UN FALLO'},
    insane:       {label:'CAÓTICO', context:'MODO DRAMÁTICO · SOLO ACTUACIÓN'},
    blushing:     {label:'SONROJADO', context:'UN MOMENTO INCÓMODO'},
    proud:        {label:'ORGULLOSO', context:'UN RESULTADO BIEN CONSTRUIDO'}
  });
  const rules = [
    ['insane', /\b(modo ca[oó]tico|caos total|modo locura|insane face|desquiciado|perd[ií] la paciencia|qué locura)\b/i],
    ['disappointed', /\b(lo siento|lamento|no salió|no se logró|resultado incompleto|aún falta|todavía no)\b/i],
    ['clenched', /\b(conteniendo la ira|apretando los dientes|frustraci[oó]n contenida|mantener la compostura)\b/i],
    ['maniacal', /\b(risa malvada|risa man[ií]aca|victoria absoluta|ja ja ja|dominaci[oó]n teatral)\b/i],
    ['narcissistic', /\b(soy brillante|genio incomparable|vanidoso|admirando mi trabajo|obra maestra propia)\b/i],
    ['sadistic', /\b(villanesco|villanesca|broma de villano|crueldad teatral|antagonista)\b/i],
    ['shocked', /\b(qu[eé] acaba de pasar|totalmente at[oó]nito|giro impactante|impactante revelaci[oó]n)\b/i],
    ['blushing', /\b(me sonroj[oó]|sonrojado|verg[uü]enza|qu[eé] verg[uü]enza|ruborizado)\b/i],
    ['proud', /\b(orgulloso|orgullosa|buen trabajo|bien construido|gran logro|lo construimos|avance notable)\b/i],
    ['blushing', /\b(gracias por el elogio|qué amable|me halagas|qué cumplido)\b/i],
    ['laughing', /\b(ja{2,}|jajaja|jaja|jeje|jiji|qué gracioso|eso fue divertido)\b/i],
    ['concerned', /\b(no pude|no se pudo|fall[oó]|error|problema|riesgo|peligro|bloqueado|inconsisten|no est[aá] disponible|precauci[oó]n|preocup)\b/i],
    ['disappointed', /\b(no funcion[oó]|resultado insuficiente|no era lo esperado|no sali[oó] como|decepcionante)\b/i],
    ['triumphant', /\b(objetivo conseguido|lo logramos|completado con [eé]xito|todo funciona|pruebas superadas|resultado final correcto|misi[oó]n cumplida)\b/i],
    ['surprised', /\b(sorpresa|inesperado|incre[ií]ble|no lo esperaba|revelaci[oó]n|descubrimiento inesperado)\b/i],
    ['laughing', /\b(jajaja|ja,? ja|me hizo re[ií]r|qu[eé] gracioso|broma excelente)\b/i],
    ['irritated', /\b(esto es frustrante|repetido error|fallo persistente|inaceptable|otra vez el mismo error)\b/i],
    ['skeptical', /\b(no estoy convencido|no me convence|dudoso|poco fiable|sin evidencia|afirmaci[oó]n no demostrada)\b/i],
    ['scheming', /\b(estrategia alternativa|segunda jugada|plan alternativo|varias jugadas|anticipar|tres pasos adelante)\b/i],
    ['wink', /(?:;-\)|;\)|\b(gui[nñ]o|entre nosotros|peque[nñ]o secreto)\b)/i],
    ['playful', /\b(acertijo|puzzle|juego|jugada|travieso|truco|desaf[ií]o|escenario|showrunner)\b/i],
    ['curious', /\b(interesante|curioso|investiguemos|exploremos|pista|¿por qu[eé]|¿c[oó]mo|descubramos|me pregunto|veamos qué)\b/i],
    ['smug', /\b(una soluci[oó]n elegante|he aqu[ií]|como hab[ií]a previsto|predecible|exactamente como plane[eé])\b/i],
    ['happy', /\b(excelente|genial|fant[aá]stico|perfecto|bien hecho|muy bien|maravilloso|con gusto)\b/i],
    ['confident', /\b(confirmado|verificado|comprobado|con certeza|la evidencia|resultado validado)\b/i],
    ['thinking', /\b(analizando|evaluando|comparando|descomponiendo|planificando|revisando|calculando|arquitectura|primero debemos|paso siguiente)\b/i]
  ];
  let current = 'neutral';
  let previewTimer = null;
  let blinkTimer = null;
  let idleTimer = null;
  let speaking = false;
  let lastChunkAt = 0;
  let driftIndex = 0;
  let lastDriftAt = 0;
  let sweepTimer = null;
  let sweepToken = 0;
  function nowMs() {
    try { if (global.Date && typeof global.Date.now === 'function') return global.Date.now(); } catch (_) { /* no-op */ }
    return 0;
  }
  let lastInteractionAt = nowMs();
  // ---- v35: la voz mueve el sprite (medidor real o pulso suave) ----
  let talkLevel = 0;
  let talkTimer = null;
  let meterRaf = 0;
  let meterCtx = null;
  let meterRunning = false;
  function applyTalkLevel(value) {
    talkLevel = Math.max(0, Math.min(1, value));
    const refs = elements();
    if (refs.face && refs.face.style && typeof refs.face.style.setProperty === 'function') {
      refs.face.style.setProperty('--talk', talkLevel.toFixed(3));
    }
  }
  function stopTalkPulse() {
    if (talkTimer !== null) { global.clearInterval(talkTimer); talkTimer = null; }
  }
  function startTalkPulse() {
    if (typeof global.setInterval !== 'function') return;
    stopTalkPulse();
    talkTimer = global.setInterval(() => {
      if (meterRunning) return;
      const target = speaking ? 0.3 + Math.random() * 0.55 : 0;
      applyTalkLevel(talkLevel + (target - talkLevel) * 0.4);
      if (!speaking && talkLevel < 0.02) { applyTalkLevel(0); stopTalkPulse(); }
    }, 110);
  }
  function stopTalkMeter() {
    meterRunning = false;
    if (meterRaf && typeof global.cancelAnimationFrame === 'function') { global.cancelAnimationFrame(meterRaf); meterRaf = 0; }
    if (meterCtx) { try { meterCtx.close(); } catch (_) { /* no-op */ } meterCtx = null; }
    applyTalkLevel(0);
  }
  function startTalkMeter(audioEl) {
    try {
      const AC = global.AudioContext || global.webkitAudioContext;
      if (!audioEl || !AC || typeof global.requestAnimationFrame !== 'function') return false;
      meterCtx = new AC();
      const source = meterCtx.createMediaElementSource(audioEl);
      const analyser = meterCtx.createAnalyser();
      analyser.fftSize = 256;
      source.connect(analyser);
      analyser.connect(meterCtx.destination);
      const buffer = new Uint8Array(analyser.frequencyBinCount);
      meterRunning = true;
      const cleanup = () => stopTalkMeter();
      audioEl.addEventListener('ended', cleanup, { once: true });
      audioEl.addEventListener('error', cleanup, { once: true });
      const step = () => {
        if (!meterRunning) return;
        analyser.getByteTimeDomainData(buffer);
        let sum = 0;
        for (let i = 0; i < buffer.length; i += 2) { const v = (buffer[i] - 128) / 128; sum += v * v; }
        const rms = Math.sqrt(sum / Math.max(1, buffer.length / 2));
        applyTalkLevel(talkLevel + (Math.min(1, rms * 2.4) - talkLevel) * 0.5);
        meterRaf = global.requestAnimationFrame(step);
      };
      meterRaf = global.requestAnimationFrame(step);
      return true;
    } catch (_) {
      meterRunning = false;
      return false;
    }
  }
  let originalAssets = {};
  let originalStateMap = {};
  let bundledAssets = {};
  let bundledStateMap = {};
  let sheetAssets = {};
  let sheetStateMap = {};
  let manifestLoaded = false;
  function elements() {
    if (!global.document) return {};
    return {
      face: global.document.getElementById('showrunner-face'),
      label: global.document.getElementById('face-expression-name'),
      context: global.document.getElementById('face-expression-context'),
      image: global.document.getElementById('showrunner-original-face'),
      bundledImage: global.document.getElementById('showrunner-bundled-face'),
      assetStatus: global.document.getElementById('face-assets-status'),
      autoBadge: global.document.getElementById('face-auto-badge')
    };
  }
  function clearPreview() {
    if (previewTimer !== null) { global.clearTimeout(previewTimer); previewTimer = null; }
  }
  function preloadSprite(url) {
    try { const im = new global.Image(); im.decoding = 'async'; im.src = url; } catch (_) { /* no-op */ }
  }
  function renderOriginalSprite(refs, state) {
    if (!refs.face) return;
    // Imported user textures are facial/screen assets. The bundled pack contains full avatar portraits.
    const userKey = originalStateMap[state];
    const bundledKey = bundledStateMap[state];
    const userAsset = userKey && originalAssets[userKey];
    const bundledAsset = bundledKey && bundledAssets[bundledKey];
    if (userAsset && typeof userAsset.url === 'string' && /^\/api\/face-assets\/[a-zA-Z0-9_%_-]+$/.test(userAsset.url)) {
      const revision = String(userAsset.sha256 || userAsset.size_bytes || 'local').slice(0, 20);
      if (refs.image) { refs.image.src = `${userAsset.url}?v=${encodeURIComponent(revision)}`; refs.image.hidden = false; }
      if (refs.bundledImage) { refs.bundledImage.removeAttribute('src'); refs.bundledImage.hidden = true; }
      refs.face.dataset.faceSource = 'imported';
      return;
    }
    const sheetKey = sheetStateMap[state] || (Object.prototype.hasOwnProperty.call(sheetAssets, state) ? state : null);
    const sheetAsset = sheetKey && sheetAssets[sheetKey];
    if (sheetAsset && typeof sheetAsset.url === 'string' && /^\/static\/facepacks\/imported\/[a-z0-9_-]+\.png$/.test(sheetAsset.url)) {
      const revision = String(sheetAsset.sha256 || sheetAsset.size_bytes || 'sheet').slice(0, 20);
      if (refs.image) { refs.image.src = `${sheetAsset.url}?v=${encodeURIComponent(revision)}`; refs.image.hidden = false; }
      if (refs.bundledImage) { refs.bundledImage.removeAttribute('src'); refs.bundledImage.hidden = true; }
      refs.face.dataset.faceSource = 'imported';
      return;
    }
    if (bundledAsset && refs.bundledImage && typeof bundledAsset.url === 'string' && /^\/static\/facepacks\/showrunner\/[a-z0-9_-]+\.png$/.test(bundledAsset.url)) {
      const revision = String(bundledAsset.sha256 || bundledAsset.size_bytes || 'bundled').slice(0, 20);
      refs.bundledImage.src = `${bundledAsset.url}?v=${encodeURIComponent(revision)}`;
      refs.bundledImage.hidden = false;
      if (refs.image) { refs.image.removeAttribute('src'); refs.image.hidden = true; }
      refs.face.dataset.faceSource = 'bundled';
      return;
    }
    if (refs.image) { refs.image.removeAttribute('src'); refs.image.hidden = true; }
    if (refs.bundledImage) { refs.bundledImage.removeAttribute('src'); refs.bundledImage.hidden = true; }
    delete refs.face.dataset.faceSource;
  }
  async function loadOriginalAssets(force = false) {
    if (!global.document || typeof global.fetch !== 'function') return { available: false, count: 0 };
    if (manifestLoaded && !force) return { available: true, count: Object.keys(originalAssets).length + Object.keys(bundledAssets).length + Object.keys(sheetAssets).length };
    let userManifest = null;
    let bundledManifest = null;
    let sheetManifest = null;
    const outcomes = await Promise.allSettled([
      global.fetch('/static/facepacks/showrunner/manifest.json', { credentials: 'same-origin', cache: 'no-store' }),
      global.fetch('/api/face-assets/manifest', { credentials: 'same-origin', cache: 'no-store' }),
      global.fetch('/static/facepacks/imported/manifest.json', { credentials: 'same-origin', cache: 'no-store' })
    ]);
    if (outcomes[0].status === 'fulfilled' && outcomes[0].value.ok) {
      try { bundledManifest = await outcomes[0].value.json(); } catch (_) { bundledManifest = null; }
    }
    if (outcomes[1].status === 'fulfilled' && outcomes[1].value.ok) {
      try { userManifest = await outcomes[1].value.json(); } catch (_) { userManifest = null; }
    }
    if (outcomes[2] && outcomes[2].status === 'fulfilled' && outcomes[2].value.ok) {
      try { sheetManifest = await outcomes[2].value.json(); } catch (_) { sheetManifest = null; }
    }
    bundledAssets = bundledManifest && bundledManifest.assets && typeof bundledManifest.assets === 'object' ? bundledManifest.assets : {};
    bundledStateMap = bundledManifest && bundledManifest.state_map && typeof bundledManifest.state_map === 'object' ? bundledManifest.state_map : {};
    originalAssets = userManifest && userManifest.assets && typeof userManifest.assets === 'object' ? userManifest.assets : {};
    originalStateMap = userManifest && userManifest.state_map && typeof userManifest.state_map === 'object' ? userManifest.state_map : {};
    sheetAssets = {};
    const rawSheetAssets = sheetManifest && sheetManifest.assets && typeof sheetManifest.assets === 'object' ? sheetManifest.assets : {};
    for (const [key, asset] of Object.entries(rawSheetAssets)) {
      if (asset && typeof asset.url === 'string' && /^\/static\/facepacks\/imported\/[a-z0-9_-]+\.png$/.test(asset.url)) sheetAssets[key] = asset;
    }
    sheetStateMap = sheetManifest && sheetManifest.state_map && typeof sheetManifest.state_map === 'object' ? sheetManifest.state_map : {};
    manifestLoaded = Boolean(bundledManifest || userManifest || sheetManifest);
    const refs = elements();
    const importedCount = Object.keys(originalAssets).length;
    const bundledCount = Object.keys(bundledAssets).length;
    const sheetCount = Object.keys(sheetAssets).length;
    if (refs.assetStatus) refs.assetStatus.textContent = importedCount
      ? `${importedCount} SPRITES PROPIOS · ${bundledCount} DE BASE · PRIORIDAD A LOS IMPORTADOS`
      : sheetCount ? `${sheetCount} SPRITES DE TU HOJA · ${bundledCount} DE BASE · PRIORIDAD A LOS IMPORTADOS`
      : bundledCount ? `${bundledCount} EXPRESIONES INCLUIDAS · LISTAS DESDE EL PRIMER INICIO`
      : 'SIN PAQUETE VISUAL · FALLBACK CSS ACTIVO';
    for (const asset of [...Object.values(bundledAssets), ...Object.values(sheetAssets), ...Object.values(originalAssets)]) {
      if (asset && typeof asset.url === 'string') {
        const rev = String(asset.sha256 || asset.size_bytes || 'v1').slice(0, 20);
        preloadSprite(`${asset.url}?v=${encodeURIComponent(rev)}`);
      }
    }
    renderOriginalSprite(refs, current);
    return { available: importedCount + bundledCount + sheetCount > 0, count: importedCount + bundledCount + sheetCount,
      imported_count: importedCount, bundled_count: bundledCount, sheet_imported_count: sheetCount, manifest: userManifest || sheetManifest || bundledManifest };
  }
  function set(name, context, options) {
    clearPreview();
    const autonomous = Boolean(options && options.autonomous);
    // External calls (conversation phases, tools, manual preview) count as
    // interaction and hold the idle drift; the autonomy layer passes
    // {autonomous:true} so its own moves never postpone themselves.
    if (!autonomous) lastInteractionAt = nowMs();
    const key = Object.prototype.hasOwnProperty.call(expressions, name) ? name : 'neutral';
    current = key;
    const refs = elements();
    const details = expressions[key];
    if (refs.face) {
      refs.face.dataset.expression = key;
      refs.face.removeAttribute('data-blink');
      refs.face.setAttribute('aria-label', `Avatar del Showrunner: ${details.label.toLowerCase()}`);
    }
    if (refs.label) refs.label.textContent = details.label;
    if (refs.face && typeof refs.face.querySelector === 'function') {
      const counter = refs.face.querySelector('.face-tv-count');
      if (counter) {
        const keys = Object.keys(expressions);
        counter.textContent = `${keys.indexOf(key) + 1}/${keys.length}`;
      }
    }
    renderOriginalSprite(refs, key);
    if (refs.context) refs.context.textContent = String(context || details.context).slice(0, 90);
    if (refs.autoBadge) {
      refs.autoBadge.textContent = speaking ? 'HABLANDO · EXPRESIÓN AUTOMÁTICA' : 'AUTÓNOMO · EN ESPERA ACTIVA';
      refs.autoBadge.hidden = !(autonomous || speaking);
    }
    return key;
  }
  const phaseExpressions = Object.freeze({
    analysis:'thinking', orchestration:'thinking', structured_planning:'scheming',
    retrieval:'curious', reasoning:'thinking', verification:'confident',
    targeted_repair:'concerned', response:'happy', game_generation:'playful',
    tool_failure:'concerned', recovery:'scheming', completion:'triumphant',
    game_design:'curious', game_prototype:'playful', game_test:'skeptical', game_success:'triumphant',
    learning:'curious', tutoring:'happy', user_correction:'thinking', memory_retrieval:'curious',
    waiting:'smug', listening:'curious', speaking:'playful', interruption:'surprised',
    empathetic_response:'concerned', celebration:'triumphant', debugging:'thinking',
    planning:'scheming', explaining:'happy', uncertainty:'skeptical'
  });
  const emotionWeights = Object.freeze({
    insane:2, disappointed:4, clenched:5, maniacal:5, narcissistic:4, sadistic:3,
    shocked:4, blushing:5, proud:4, laughing:6, concerned:5, triumphant:6,
    surprised:4, irritated:5, skeptical:5, scheming:4, wink:3, playful:3,
    curious:2, smug:3, happy:4, confident:3, thinking:2
  });
  const extraSignals = [
    ['concerned', /\b(me siento mal|estoy triste|estoy frustrad[oa]|me frustra|me cuesta|no puedo|me sale mal|estoy agotad[oa]|me preocupa|estoy preocupado|me siento abrumad[oa])\b/i, 7],
    ['blushing', /\b(me halagas|qué lindo|que lindo|te aprecio|qué amable|que amable|un abrazo|gracias por estar)\b/i, 5],
    ['happy', /\b(me emociona|estoy emocionad[oa]|qué ilusión|que ilusion|me encanta|estoy feliz|qué alegría|que alegria)\b/i, 5],
    ['disappointed', /\b(estoy cansad[oa]|qué aburrido|que aburrido|me decepciona|estoy desanimad[oa])\b/i, 4],
    ['curious', /\b(no entiendo|no lo entiendo|qué significa|que significa|cómo funciona|como funciona|por qué ocurre|por que ocurre)\b/i, 3],
    ['confident', /\b(al fin|por fin|menos mal|ya funciona|lo conseguimos|funcionó correctamente)\b/i, 4],
    ['playful', /\b(juguemos|te reto|vamos a jugar|buen chiste|qué travesura|que travesura)\b/i, 4],
    ['irritated', /\b(me estás hartando|me estas hartando|esto me enfada|qué fastidio|que fastidio)\b/i, 5],
    ['happy', /\b(qué buena noticia|buenas noticias|me alegra|qué bien|felicidades|enhorabuena|great news|good news)\b/i, 5],
    ['surprised', /\b(no lo sabía|no tenía idea|vaya|qué sorpresa|had no idea|no idea)\b/i, 4],
    ['curious', /\b(cuéntame más|cuentame mas|profundiza|explícame mejor|tell me more|go on)\b/i, 4],
    ['thinking', /\b(déjame pensar|pensándolo bien|por un lado|let me think|on the other hand)\b/i, 4],
    ['concerned', /\b(ten cuidado|ojo con|lamentablemente|por desgracia|unfortunately|be careful)\b/i, 5],
    ['confident', /\b(sin duda|por supuesto|claro que sí|of course|definitely)\b/i, 4],
    ['disappointed', /\b(qué lástima|que lastima|una pena|qué mal|too bad)\b/i, 4]
  ];
  function detect(text, context = {}) {
    const raw = String(text || '').slice(0, 12000);
    // Avoid interpreting explicit negations such as "no hay ningún error" as an incident.
    const source = raw.replace(/\b(?:no hay|sin|ning[uú]n|ni)\s+(?:ning[uú]n\s+)?(?:error|problema|riesgo|fallo)\b/gi, ' ');
    const scores = new Map();
    const add = (name, weight) => scores.set(name, (scores.get(name) || 0) + weight);
    for (const [name, pattern] of rules) {
      pattern.lastIndex = 0;
      if (pattern.test(source)) add(name, emotionWeights[name] || 1);
    }
    for (const [name, pattern, weight] of extraSignals) {
      pattern.lastIndex = 0;
      if (pattern.test(source)) add(name, weight);
    }
    const phaseName = String(context.phase || '').toLowerCase();
    if (phaseName && phaseExpressions[phaseName]) add(phaseExpressions[phaseName], 12);
    if (context.qualityGate && context.qualityGate.passed === false) add('concerned', 15);
    if (context.source === 'user') {
      if (/\b(me siento mal|estoy triste|estoy frustrad[oa]|me preocupa|estoy agotad[oa])\b/i.test(raw)) add('concerned', 12);
      if (/\b(jajaja|jeje|me hizo re[ií]r|qué gracioso|que gracioso)\b/i.test(raw)) add('laughing', 8);
      if (/\b(gracias|te felicito|buen trabajo|excelente trabajo|eres genial)\b/i.test(raw)) add('blushing', 6);
    }
    if (!scores.size && /\?/.test(source)) return 'curious';
    if (!scores.size) return 'neutral';
    const tieOrder = ['concerned','skeptical','thinking','curious','happy','playful','laughing','confident','triumphant'];
    return [...scores.entries()].sort((a, b) => b[1] - a[1] || tieOrder.indexOf(a[0]) - tieOrder.indexOf(b[0]))[0][0];
  }
  function fromText(text, fallback = 'thinking') {
    const found = detect(text, { source: 'assistant' });
    return set(found === 'neutral' ? fallback : found);
  }
  // ---- v22: the face also reacts to HOW the user asked (delivery) ----
  // deliveryCues measures the delivery itself: shouting caps, exclamation
  // storms, repeated question marks, emoji, urgency words, trailing dots.
  function deliveryCues(text) {
    const raw = String(text || '');
    const letters = (raw.match(/[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]/g) || []).length;
    const uppers = (raw.match(/[A-ZÁÉÍÓÚÜÑ]/g) || []).length;
    const capsRatio = letters ? uppers / letters : 0;
    return {
      letters,
      capsRatio: Math.round(capsRatio * 100) / 100,
      shouting: letters >= 8 && capsRatio >= 0.55,
      exclamations: (raw.match(/!/g) || []).length + (raw.match(/¡/g) || []).length,
      questions: (raw.match(/\?/g) || []).length + (raw.match(/¿/g) || []).length,
      urgent: /\b(urgente|urgencia|deprisa|rápido|rapido|ahora mismo|inmediatamente|emergencia|asap|ya mismo)\b/i.test(raw),
      ellipsis: /(\.\.\.|…)/.test(raw),
      emoji: {
        happy: /[😊🙂😄😃😀🎉🚀✨]/.test(raw),
        laughing: /[😂🤣😆]/.test(raw),
        love: /[😍🥰❤️💛💖]/.test(raw),
        sad: /[😢😭😞😔🙁]/.test(raw),
        angry: /[😡😠🤬]/.test(raw),
        surprised: /[😮😲🤯]/.test(raw)
      }
    };
  }
  // requestEmotion reads the user's own message: what they ask (lexicon via
  // detect with source 'user') weighted by how they say it (deliveryCues).
  function requestEmotion(text) {
    const raw = String(text || '').slice(0, 6000);
    const cues = deliveryCues(raw);
    const scores = new Map();
    const add = (name, weight) => scores.set(name, (scores.get(name) || 0) + weight);
    const base = detect(raw, { source: 'user' });
    if (base !== 'neutral') add(base, 10);
    if (cues.shouting) {
      add('concerned', 6);
      if (/\b(enfadad[oa]|enojad[oa]|harto|odio|frustrad[oa]|no funciona|esto no funciona)\b/i.test(raw)) add('clenched', 12);
      else if (/\b(genial|excelente|fantástico|increíble|felicidades|gracias|logramos|ganamos|enhorabuena)\b/i.test(raw)) { add('triumphant', 9); add('concerned', -4); }
    }
    if (cues.exclamations >= 3) add('surprised', 4);
    else if (cues.exclamations === 2) add('happy', 4);
    else if (cues.exclamations === 1) add('happy', 2);
    if (/\?{2,}/.test(raw)) add('surprised', 5);
    if (cues.emoji.laughing) add('laughing', 10);
    if (cues.emoji.happy) add('happy', 8);
    if (cues.emoji.love) add('blushing', 8);
    if (cues.emoji.sad) add('concerned', 10);
    if (cues.emoji.angry) add('clenched', 10);
    if (cues.emoji.surprised) add('surprised', 8);
    if (cues.urgent) add('concerned', cues.shouting ? 8 : 5);
    if (cues.ellipsis && base === 'neutral') add('thinking', 4);
    const parts = [];
    if (cues.shouting) parts.push('EN MAYÚSCULAS');
    if (cues.exclamations >= 2) parts.push('EXCLAMACIONES');
    if (cues.questions >= 2) parts.push('PREGUNTAS INSISTENTES');
    if (cues.urgent) parts.push('URGENCIA');
    if (cues.emoji.happy || cues.emoji.laughing) parts.push('EMOJI ALEGRE');
    if (cues.emoji.sad) parts.push('EMOJI TRISTE');
    if (cues.emoji.angry) parts.push('EMOJI DE ENOJO');
    if (cues.ellipsis) parts.push('PUNTOS SUSPENSIVOS');
    const label = parts.length ? `SEGÚN TU TONO · ${parts.join(' · ')}` : 'SEGÚN TU PEDIDO';
    if (!scores.size) return { emotion: 'neutral', intensity: 0, cues, label: 'TONO NEUTRO' };
    const tieOrder = ['concerned','clenched','skeptical','thinking','curious','happy','playful','laughing','blushing','confident','triumphant','surprised','disappointed','irritated','proud','shocked','smug','scheming','wink','insane','maniacal','narcissistic','sadistic'];
    const sorted = [...scores.entries()].sort((a, b) => b[1] - a[1] || tieOrder.indexOf(a[0]) - tieOrder.indexOf(b[0]));
    if (sorted[0][1] <= 0) return { emotion: 'neutral', intensity: 0, cues, label: 'TONO NEUTRO' };
    return { emotion: sorted[0][0], intensity: Math.max(5, Math.min(100, Math.round(sorted[0][1] * 6))), cues, label };
  }
  // onRequest sets the opening expression from the user's own message the
  // moment they hit send: what they ask + how they ask it.
  function onRequest(userText) {
    const req = requestEmotion(userText);
    if (req.emotion === 'neutral') return set('thinking', 'RECIBIENDO OBJETIVO · PREPARANDO EL TABLERO');
    const context = req.cues.urgent ? 'SOLICITUD URGENTE · MANOS A LA OBRA'
      : req.cues.shouting ? 'TE ESCUCHO · TONO MARCADO, VAMOS A ELLO'
      : req.label;
    set(req.emotion, context, { autonomous: true });
    return req;
  }
  // seedRequest plants the request emotion as the first frame of a spoken
  // answer, before the sentence-by-sentence sweep takes over.
  function seedRequest(requestText) {
    requestSeeded = true;
    const req = requestEmotion(requestText);
    if (req.emotion !== 'neutral') set(req.emotion, 'EXPRESIÓN SEGÚN TU PEDIDO Y TU TONO', { autonomous: true });
    return req;
  }
  function fromConversation(userText, assistantText, qualityGate = {}) {
    const userSignals = String(userText || '').slice(0, 6000);
    const answer = String(assistantText || '').slice(0, 12000);
    if (qualityGate && qualityGate.passed === false) return set('concerned', 'HE DETECTADO ALGO QUE TODAVÍA DEBEMOS REVISAR');
    // React to clearly expressed user distress with tact; do not diagnose from ambiguous wording.
    if (/\b(me siento mal|estoy triste|estoy frustrad[oa]|me preocupa|estoy agotad[oa]|me siento abrumad[oa])\b/i.test(userSignals)) {
      return set('concerned', 'RESPUESTA EMPÁTICA · VAMOS PASO A PASO');
    }
    if (/\b(jajaja|jeje|me hizo re[ií]r|qué gracioso|que gracioso)\b/i.test(userSignals)) {
      return set('laughing', 'EL HUMOR TAMBIÉN ES PARTE DEL ESPECTÁCULO');
    }
    if (/\b(te felicito|buen trabajo|excelente trabajo|eres genial|gracias por ayudarme)\b/i.test(userSignals)) {
      return set('blushing', 'UN CUMPLIDO BIEN RECIBIDO');
    }
    const req = requestEmotion(userSignals);
    const found = detect(answer, { source: 'assistant' });
    if (found !== 'neutral') {
      // The answer leads, but a strongly negative user tone keeps the
      // closing face empathetic instead of celebratory.
      if (req.emotion === 'concerned' && req.intensity >= 55 && found !== 'concerned') {
        return set('concerned', 'RESPUESTA EMPÁTICA · SEGÚN TU TONO');
      }
      return set(found, (req.cues.shouting || req.cues.urgent) ? 'SEGÚN TU PEDIDO, TU TONO Y LA RESPUESTA' : undefined);
    }
    return set(req.emotion === 'neutral' ? 'confident' : req.emotion,
      req.emotion === 'neutral' ? undefined : 'EXPRESIÓN SEGÚN TU PEDIDO Y TU TONO');
  }
  function fromVoiceEmotion(emotion) {
    const map = {neutral:'neutral', curious:'curious', excited:'happy', enthusiasm:'happy', happy:'happy', playful:'playful', confident:'confident', calm:'confident', relief:'confident', proud:'happy', concern:'concerned', worried:'concerned', concerned:'concerned', empathetic:'concerned', sadness:'disappointed', sad:'disappointed', tired:'disappointed', anger:'irritated', angry:'irritated', frustration:'clenched', surprise:'surprised', surprised:'surprised', amusement:'laughing', laughing:'laughing', affection:'blushing', embarrassment:'blushing'};
    return set(map[String(emotion || '').toLowerCase()] || 'neutral', 'EXPRESIÓN ADAPTADA A LA PROSODIA DE VOZ');
  }
  function phase(stage, label) {
    return set(phaseExpressions[String(stage || '').toLowerCase()] || 'thinking', label || undefined);
  }
  function reset() { clearPreview(); return set('neutral'); }
  function bindPreviewButtons() {
    if (!global.document) return;
    global.document.addEventListener('click', event => {
      const button = event.target && event.target.closest ? event.target.closest('[data-face-preview]') : null;
      if (!button) return;
      const value = button.getAttribute('data-face-preview');
      set(value, 'PREVISUALIZACIÓN MANUAL · AUTOMÁTICA AL CONTINUAR');
      clearPreview();
      previewTimer = global.setTimeout(() => { previewTimer = null; set('neutral'); }, 2800);
    });
  }
  function startIdleBlink() {
    if (!global.document || typeof global.setInterval !== 'function') return;
    try { if (global.matchMedia && global.matchMedia('(prefers-reduced-motion: reduce)').matches) return; } catch (_) { /* no-op */ }
    blinkTimer = global.setInterval(() => {
      const refs = elements();
      if (!refs.face || !['neutral','thinking','curious','confident'].includes(current)) return;
      refs.face.dataset.blink = 'true';
      global.setTimeout(() => { if (refs.face) refs.face.removeAttribute('data-blink'); }, 240);
    }, 5200);
  }
  // ---- Autonomy: the avatar acts on its own while speaking / on idle ----
  // No button needed: app.js feeds streamed text through speakingText()
  // and toggles setSpeaking() around voice playback; detect() (the same
  // lexicon used at the end of a turn) picks the expression from what is
  // actually being said. On idle it softly drifts expressions, but never
  // while the user is interacting (20s grace) or while speaking.
  let requestSeeded = false;
  function setSpeaking(on) {
    const next = Boolean(on);
    if (next && !speaking) requestSeeded = false;
    speaking = next;
    if (!speaking) stopTalkMeter();
    startTalkPulse();
    if (!speaking) stopExpressSweep();
    const refs = elements();
    if (refs.face && refs.face.dataset) {
      if (speaking) refs.face.dataset.speaking = 'true';
      else delete refs.face.dataset.speaking;
    }
    if (refs.autoBadge) {
      refs.autoBadge.textContent = speaking ? 'HABLANDO · EXPRESIÓN AUTOMÁTICA' : '';
      refs.autoBadge.hidden = !speaking;
    }
    if (speaking) lastChunkAt = nowMs();
    return speaking;
  }
  function speakingText(text, requestText) {
    const value = String(text || '');
    if (!value) return current;
    lastChunkAt = nowMs();
    if (!speaking) setSpeaking(true);
    if (requestText && !requestSeeded) seedRequest(requestText);
    const found = detect(value.slice(-2500), { source: 'assistant' });
    if (found !== 'neutral') set(found, undefined, { autonomous: true });
    return current;
  }
  let lastSweepText = '';
  let lastSweepOptions = null;
  function stopExpressSweep() {
    sweepToken += 1;
    if (sweepTimer !== null) { global.clearTimeout(sweepTimer); sweepTimer = null; }
  }
  // Voice sweep: while audio plays, walk the spoken text sentence by
  // sentence and let detect() re-act the face from the content itself.
  // Timing follows reading pace (~400 ms/word, 1.2-8 s per sentence);
  // setSpeaking(false) stops the sweep from app.js on ended/error.
  function expressSweep(text, options) {
    stopExpressSweep();
    const token = sweepToken;
    const value = String(text || '');
    if (value.trim()) { lastSweepText = value; lastSweepOptions = options || null; }
    if (!value.trim()) return current;
    const sentences = value.match(/[^.!?…]+(?:[.!?…]+["')\]]*)?/g) || [value];
    const perWordMs = options && options.perWordMs ? options.perWordMs : 400;
    const minDelayMs = options && options.minDelayMs ? options.minDelayMs : 1200;
    const maxDelayMs = options && options.maxDelayMs ? options.maxDelayMs : 8000;
    const limit = Math.min(sentences.length, 40);
    let index = 0;
    let seeded = false;
    const step = () => {
      sweepTimer = null;
      if (token !== sweepToken || index >= limit) return;
      if (options && options.requestText && !seeded) {
        seeded = true;
        const req = requestEmotion(options.requestText);
        if (req.emotion !== 'neutral') set(req.emotion, 'EXPRESIÓN SEGÚN TU PEDIDO Y TU TONO', { autonomous: true });
      }
      const sentence = sentences[index].trim();
      index += 1;
      if (sentence) {
        const found = detect(sentence, { source: 'assistant' });
        if (found !== 'neutral') set(found, undefined, { autonomous: true });
      }
      if (index >= limit) return;
      const words = Math.max(1, sentences[index - 1].split(/\s+/).filter(Boolean).length);
      const delay = Math.max(minDelayMs, Math.min(maxDelayMs, words * perWordMs));
      sweepTimer = global.setTimeout(step, delay);
    };
    step();
    return current;
  }
  function idleTick(nowValue) {
    const t = typeof nowValue === 'number' ? nowValue : nowMs();
    if (speaking || t - lastChunkAt < 4000) return current;
    if (t - lastInteractionAt < 20000) return current;
    if (t - lastDriftAt < 14000) return current;
    lastDriftAt = t;
    const cycle = ['curious', 'smug', 'playful', 'wink', 'neutral', 'skeptical'];
    const next = cycle[driftIndex % cycle.length];
    driftIndex += 1;
    if (next !== current) set(next, 'MODO AUTÓNOMO · EN ESPERA ACTIVA', { autonomous: true });
    return current;
  }
  function startIdleAutonomy() {
    if (!global.document || typeof global.setInterval !== 'function' || idleTimer !== null) return;
    try { if (global.matchMedia && global.matchMedia('(prefers-reduced-motion: reduce)').matches) return; } catch (_) { /* no-op */ }
    idleTimer = global.setInterval(() => idleTick(), 4000);
  }
  function bindVisibilityPause() {
    // Hidden tab: pause the voice sweep (timers get throttled anyway, and
    // replaying on return keeps the face in sync with what is being said).
    if (!global.document || typeof global.document.addEventListener !== 'function') return;
    global.document.addEventListener('visibilitychange', () => {
      if (global.document.hidden) { stopExpressSweep(); stopTalkPulse(); applyTalkLevel(0); return; }
      if (speaking && lastSweepText) expressSweep(lastSweepText, lastSweepOptions || undefined);
    });
  }
  bindPreviewButtons();
  bindVisibilityPause();
  loadOriginalAssets();
  startIdleBlink();
  startIdleAutonomy();
  global.JHFace = Object.freeze({ expressions, detect, set, fromText, fromConversation, fromVoiceEmotion, phase, reset, loadOriginalAssets,
    speakingText, setSpeaking, idleTick, expressSweep, stopExpressSweep,
    startTalkMeter, stopTalkMeter, setTalkLevel: applyTalkLevel,
    deliveryCues, requestEmotion, onRequest,
    get assetCounts() { return { imported: Object.keys(originalAssets).length, bundled: Object.keys(bundledAssets).length, sheet_imported: Object.keys(sheetAssets).length }; },
    get current() { return current; }, get blinkTimerActive() { return blinkTimer !== null; },
    get speaking() { return speaking; }, get idleTimerActive() { return idleTimer !== null; } });
})(typeof window !== 'undefined' ? window : globalThis);
