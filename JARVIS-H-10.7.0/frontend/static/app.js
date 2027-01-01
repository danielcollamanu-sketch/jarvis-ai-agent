'use strict';

// Dock primary navigation into the workspace sidebar for the 6.7 editorial layout.
(() => {
  const nav = document.querySelector('.nav-tabs');
  const rail = document.querySelector('.left-rail');
  if (nav && rail && !nav.dataset.docked) {
    nav.dataset.docked = 'true';
    nav.classList.add('sidebar-navigation');
    rail.insertBefore(nav, rail.firstChild);
  }
})();

const $ = (id) => {
  const element = document.getElementById(id);
  if (!element) console.warn(`[JARVIS-H] Elemento DOM no encontrado: #${id}`);
  return element;
};

function readLocalSetting(key, fallback = '') {
  try { return localStorage.getItem(key) ?? fallback; }
  catch (error) {
    console.warn(`[JARVIS-H] No se pudo leer el ajuste ${key}.`, error);
    return fallback;
  }
}

function writeLocalSetting(key, value) {
  try { localStorage.setItem(key, String(value)); return true; }
  catch (error) {
    console.warn(`[JARVIS-H] No se pudo guardar el ajuste ${key}.`, error);
    return false;
  }
}

const TOKEN = document.querySelector('meta[name="jarvis-token"]')?.content || '';
// Token de API del despliegue (vacío en el modo local por defecto; el
// backend lo exige en /api/* solo cuando JARVIS_API_TOKEN está configurado).
const API_TOKEN = document.querySelector('meta[name="jarvis-api-token"]')?.content || '';
let SESSION_ID = (() => {
  try {
    const existing = sessionStorage.getItem('jarvis_session_id');
    if (existing) return existing;
    const generated = `session_${window.crypto?.randomUUID?.() || `${Date.now()}_${Math.random().toString(36).slice(2)}`}`;
    sessionStorage.setItem('jarvis_session_id', generated);
    return generated;
  } catch (error) {
    console.warn('[JARVIS-H] El almacenamiento de sesión no está disponible.', error);
    return `session_temporary_${Date.now()}`;
  }
})();
let ACTIVE_PROFILE = readLocalSetting('jarvis_profile_id', 'default');
const sessionLabel = $('session-label');
if (sessionLabel) sessionLabel.textContent = SESSION_ID.slice(-8).toUpperCase();
let busy = false;
let lastCompletedTurn = null;
let pendingApproval = null;
let recognition = null;
let mediaRecorder = null;
let recordedChunks = [];
let localRecordingTimer = null;
let speakNextResponse = false;
let autoSpeak = readLocalSetting('jarvis_auto_speak') === 'true';
let notificationsEnabled = readLocalSetting('jarvis_notifications') === 'true';
let selectedVoiceURI = readLocalSetting('jarvis_voice_uri') || '';
let adaptiveVoice = readLocalSetting('jarvis_adaptive_voice', 'true') !== 'false';
let evolutionApproval = null;
let chatActionApproval = null;
let latestGeneratedPlan = '';
let pendingAttachment = null;
const storedThinkingMode = readLocalSetting('jarvis_thinking_mode', 'auto');
let thinkingMode = ['auto', 'fast', 'deep'].includes(storedThinkingMode) ? storedThinkingMode : 'auto';
const storedResponseStyle = readLocalSetting('jarvis_response_style', 'adaptive');
let responseStyle = ['adaptive', 'executive', 'scholarly', 'creative'].includes(storedResponseStyle) ? storedResponseStyle : 'adaptive';
const storedInitiativeLevel = readLocalSetting('jarvis_initiative_level', 'proactive');
let initiativeLevel = ['balanced', 'proactive', 'bold'].includes(storedInitiativeLevel) ? storedInitiativeLevel : 'proactive';

async function api(path, options = {}) {
  const headers = new Headers(options.headers || {});
  headers.set('X-Jarvis-Token', TOKEN);
  if (API_TOKEN) headers.set('X-Jarvis-Api-Token', API_TOKEN);
  // Los endpoints actuales reciben JSON. No forzar el tipo sobre FormData/Blob.
  const bodyIsNativePayload = (typeof FormData !== 'undefined' && options.body instanceof FormData)
    || (typeof Blob !== 'undefined' && options.body instanceof Blob)
    || (typeof URLSearchParams !== 'undefined' && options.body instanceof URLSearchParams)
    || options.body instanceof ArrayBuffer
    || ArrayBuffer.isView(options.body);
  if (options.body !== undefined && !headers.has('Content-Type') && !bodyIsNativePayload) {
    headers.set('Content-Type', 'application/json');
  }

  const response = await fetch(path, {
    ...options,
    headers,
    credentials: 'same-origin',
  });
  const rawText = await response.text();
  let payload = {};
  if (rawText) {
    try {
      payload = JSON.parse(rawText);
    } catch {
      // Conserva una respuesta HTML/texto útil para diagnóstico, con límite.
      payload = { detail: rawText.trim().slice(0, 1000) || `Respuesta HTTP ${response.status}` };
    }
  }
  if (!payload || typeof payload !== 'object') payload = { data: payload };

  if (!response.ok) {
    const detail = typeof payload.detail === 'string' ? payload.detail
      : typeof payload.error === 'string' ? payload.error
      : typeof payload.message === 'string' ? payload.message
      : `Error HTTP ${response.status}`;
    throw new Error(detail.slice(0, 1000));
  }
  return payload;
}

function logActivity(message, isError = false) {
  const activityLog = $('activity-log');
  if (!activityLog) return;
  const line = document.createElement('div');
  line.className = 'log-line';
  line.textContent = `[${new Date().toLocaleTimeString()}] ${message}`;
  if (isError) line.style.color = '#df8792';
  activityLog.appendChild(line);
  while (activityLog.children.length > 40) activityLog.removeChild(activityLog.firstChild);
  activityLog.scrollTop = activityLog.scrollHeight;
}

function addDecisionSignal(title, detail = '', tone = 'normal') {
  const stream = $('decision-stream');
  if (!stream) return;
  const item = document.createElement('div');
  item.className = `decision-event ${tone}`;
  const marker = document.createElement('i');
  const content = document.createElement('div');
  const heading = document.createElement('b'); heading.textContent = String(title).slice(0, 90);
  const note = document.createElement('small'); note.textContent = String(detail).slice(0, 180);
  content.append(heading, note); item.append(marker, content); stream.prepend(item);
  while (stream.children.length > 6) stream.removeChild(stream.lastElementChild);
}

function updateExecutiveControls() {
  const note = $('protocol-note');
  const copy = {
    balanced: 'Equilibrado · resuelve lo solicitado y añade solo lo que aporte valor.',
    proactive: 'Proactivo · anticipa obstáculos y propone el siguiente paso sin actuar por su cuenta.',
    bold: 'Audaz · cuestiona premisas débiles y recomienda una ruta clara, sin exagerar certeza.',
  };
  if (note) note.textContent = copy[initiativeLevel] || copy.proactive;
  const presence = $('executive-presence');
  const presenceCopy = {
    adaptive: 'Adapto la profundidad al desafío. Precisión primero; estilo después.',
    executive: 'Conclusión primero. Impacto, riesgos y decisión: sin rodeos.',
    scholarly: 'Defino, contrasto y separo evidencia de inferencia. La precisión es la prioridad.',
    creative: 'Exploro caminos poco obvios y los someto a una prueba de viabilidad.',
  };
  if (presence) presence.textContent = presenceCopy[responseStyle] || presenceCopy.adaptive;
}

function resetCognitivePanel() {
  const state = $('cognitive-state'); if (state) state.textContent = 'ANALIZANDO SOLICITUD…';
  const type = $('cognitive-type'); if (type) type.textContent = 'CLASIFICANDO';
  const complexity = $('cognitive-complexity'); if (complexity) complexity.textContent = '—';
  const fill = $('cognitive-meter-fill'); if (fill) fill.style.width = '0%';
  const risk = $('cognitive-risk'); if (risk) { risk.textContent = 'PENDIENTE'; risk.className = ''; }
  const strategy = $('cognitive-strategy'); if (strategy) strategy.textContent = thinkingMode === 'deep' ? 'ANÁLISIS PROFUNDO' : thinkingMode === 'fast' ? 'RESPUESTA DIRECTA' : 'RUTA AUTOMÁTICA';
  document.querySelectorAll('.cognition-step').forEach((step) => step.classList.remove('active', 'done'));
}

function updateCognitiveProfile(profile = {}) {
  const labels = { conversation: 'CONVERSACIÓN', quick: 'CONSULTA RÁPIDA', coding: 'PROGRAMACIÓN', planning: 'PLANIFICACIÓN', summary: 'RESUMEN', creative: 'CREATIVIDAD', technical: 'TÉCNICA', reasoning: 'RAZONAMIENTO', study: 'APRENDIZAJE', classification: 'CLASIFICACIÓN' };
  const category = String(profile.task_type || profile.category || 'conversation');
  const type = $('cognitive-type'); if (type) type.textContent = labels[category] || category.toUpperCase();
  const score = Math.round(Math.max(0, Math.min(1, Number(profile.complexity || 0))) * 100);
  const complexity = $('cognitive-complexity'); if (complexity) complexity.textContent = `${score}%`;
  const fill = $('cognitive-meter-fill'); if (fill) fill.style.width = `${score}%`;
  const risk = $('cognitive-risk');
  if (risk) {
    const level = String(profile.risk_level || 'bajo');
    risk.textContent = level.toUpperCase(); risk.className = `risk-${level === 'alto' ? 'high' : level === 'medio' ? 'medium' : 'low'}`;
  }
  const strategy = $('cognitive-strategy');
  if (strategy) strategy.textContent = profile.review_required ? 'RESOLUCIÓN + AUTO-REVISIÓN' : profile.thinking_mode === 'fast' ? 'RUTA RÁPIDA' : 'RESOLUCIÓN ADAPTATIVA';
  const intentLabels = { respond: 'RESPONDER', debug: 'DEPURAR', compare: 'COMPARAR', plan: 'PLANIFICAR', create: 'CREAR', explain: 'EXPLICAR', summarize: 'SINTETIZAR', evaluate: 'EVALUAR', decide: 'DECIDIR' };
  const intent = $('cognitive-intent'); if (intent) intent.textContent = intentLabels[String(profile.intent || 'respond')] || String(profile.intent || 'respond').toUpperCase();
  const secondary = $('cognitive-secondary');
  if (secondary) secondary.textContent = Array.isArray(profile.secondary_categories) && profile.secondary_categories.length
    ? profile.secondary_categories.map((item) => labels[item] || String(item).toUpperCase()).join(' / ')
    : 'NINGUNA';
  const budgetLabels = { compact: 'COMPACTO', standard: 'ESTÁNDAR', extended: 'AMPLIADO' };
  const budget = $('cognitive-budget'); if (budget) budget.textContent = `${budgetLabels[String(profile.reasoning_budget || 'standard')] || 'ESTÁNDAR'} · ${Number(profile.output_token_budget || 0) || 'AUTO'} TOK`;
  const formats = $('cognitive-format'); if (formats) formats.textContent = Array.isArray(profile.format_requirements) && profile.format_requirements.length
    ? profile.format_requirements.map((item) => String(item).toUpperCase()).join(' / ')
    : 'ADAPTATIVO';
  const workModes = { focused: 'ENFOCADO', multi_stage: 'MULTIETAPA', program_scale: 'ESCALA DE PROYECTO' };
  const workMode = $('cognitive-work-mode'); if (workMode) workMode.textContent = workModes[String(profile.work_mode || 'focused')] || 'ENFOCADO';
  const verificationModes = { basic: 'BÁSICA', standard: 'ESTÁNDAR', rigorous: 'RIGUROSA', adversarial: 'ADVERSARIAL' };
  const verification = $('cognitive-verification-depth'); if (verification) verification.textContent = verificationModes[String(profile.verification_depth || 'basic')] || 'BÁSICA';
  const badge = $('cognitive-review-badge');
  if (badge) badge.textContent = profile.review_required ? 'AUTO-REVISIÓN: ACTIVADA' : profile.thinking_mode === 'fast' ? 'AUTO-REVISIÓN: OMITIDA EN MODO RÁPIDO' : 'AUTO-REVISIÓN: NO NECESARIA';
  const state = $('cognitive-state'); if (state) state.textContent = `RUTA ${String(profile.thinking_mode || thinkingMode).toUpperCase()} · CLASIFICACIÓN ${Math.round(Number(profile.classification_confidence || 0) * 100)}%`;
  if (profile.response_style) responseStyle = profile.response_style;
  if (profile.initiative_level) initiativeLevel = profile.initiative_level;
  addDecisionSignal('PERFIL COGNITIVO', `${labels[category] || category} · ${score}% complejidad · riesgo ${String(profile.risk_level || 'bajo')}`);
}

function updateCognitivePhase(stage, label = '') {
  const order = ['analysis', 'orchestration', 'retrieval', 'reasoning', 'verification', 'response'];
  const index = order.indexOf(stage);
  const signalMap = { analysis: 'ANÁLISIS', orchestration: 'ORQUESTACIÓN', retrieval: 'MEMORIA Y CONTEXTO', reasoning: 'RESOLUCIÓN', verification: 'REVISIÓN', response: 'ENTREGA' };
  if (stage && signalMap[stage]) addDecisionSignal(signalMap[stage], label || 'Etapa completada o en curso', stage === 'verification' ? 'review' : 'normal');
  document.querySelectorAll('.cognition-step').forEach((step) => {
    const current = order.indexOf(step.dataset.stage);
    step.classList.toggle('done', index >= 0 && current < index);
    step.classList.toggle('active', index >= 0 && current === index);
  });
  const state = $('cognitive-state');
  if (state && label) state.textContent = label;
}

function appendInlineMarkdown(parent, value) {
  // Formato Markdown limitado, construido con nodos de texto; nunca interpreta HTML.
  const pattern = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g;
  let offset = 0;
  for (const match of value.matchAll(pattern)) {
    const index = match.index ?? 0;
    if (index > offset) parent.appendChild(document.createTextNode(value.slice(offset, index)));
    const token = match[0];
    let node;
    if (token.startsWith('**')) {
      node = document.createElement('strong'); node.textContent = token.slice(2, -2);
    } else if (token.startsWith('`')) {
      node = document.createElement('code'); node.textContent = token.slice(1, -1);
    } else {
      node = document.createElement('em'); node.textContent = token.slice(1, -1);
    }
    parent.appendChild(node);
    offset = index + token.length;
  }
  if (offset < value.length) parent.appendChild(document.createTextNode(value.slice(offset)));
}

function renderMessageContent(container, rawValue) {
  const lines = String(rawValue ?? '').replace(/\r\n?/g, '\n').split('\n');
  let paragraph = [];
  let list = null;
  let listType = '';
  const flushParagraph = () => {
    if (!paragraph.length) return;
    const p = document.createElement('p');
    appendInlineMarkdown(p, paragraph.join(' '));
    container.appendChild(p);
    paragraph = [];
  };
  const closeList = () => { list = null; listType = ''; };

  for (let index = 0; index < lines.length; index += 1) {
    const line = lines[index];
    if (line.trim().startsWith('```')) {
      flushParagraph(); closeList();
      const codeLines = [];
      index += 1;
      while (index < lines.length && !lines[index].trim().startsWith('```')) {
        codeLines.push(lines[index]); index += 1;
      }
      const pre = document.createElement('pre');
      const code = document.createElement('code');
      code.textContent = codeLines.join('\n');
      pre.appendChild(code); container.appendChild(pre);
      continue;
    }
    if (!line.trim()) { flushParagraph(); closeList(); continue; }
    const heading = line.match(/^(#{1,3})\s+(.+)$/);
    if (heading) {
      flushParagraph(); closeList();
      const h = document.createElement(heading[1].length === 1 ? 'h3' : 'h4');
      appendInlineMarkdown(h, heading[2]); container.appendChild(h); continue;
    }
    const bullet = line.match(/^\s*[-*]\s+(.+)$/);
    const ordered = line.match(/^\s*\d+[.)]\s+(.+)$/);
    if (bullet || ordered) {
      flushParagraph();
      const kind = bullet ? 'ul' : 'ol';
      if (!list || listType !== kind) {
        closeList(); list = document.createElement(kind); listType = kind; container.appendChild(list);
      }
      const item = document.createElement('li');
      appendInlineMarkdown(item, (bullet || ordered)[1]); list.appendChild(item); continue;
    }
    const quote = line.match(/^\s*&gt;\s*(.*)$/) || line.match(/^\s*>\s*(.*)$/);
    if (quote) {
      flushParagraph(); closeList();
      const block = document.createElement('blockquote'); appendInlineMarkdown(block, quote[1]);
      container.appendChild(block); continue;
    }
    closeList(); paragraph.push(line);
  }
  flushParagraph();
}

// v52: botones de copiar (código y mensajes) estilo terminal.
function bubblePlainText(node) {
  const clone = node.cloneNode(true);
  clone.querySelectorAll('button').forEach((b) => b.remove());
  return clone.innerText || clone.textContent || '';
}
async function copyBubbleText(text, btn) {
  const original = btn.textContent;
  try { await navigator.clipboard.writeText(text); }
  catch {
    const ta = document.createElement('textarea');
    ta.value = text; document.body.appendChild(ta); ta.select();
    try { document.execCommand('copy'); } catch { /* portapapeles no disponible */ }
    ta.remove();
  }
  btn.textContent = '¡Copiado!'; btn.classList.add('copied');
  setTimeout(() => { btn.textContent = original; btn.classList.remove('copied'); }, 1400);
}
function decorateBubble(bubble) {
  if (!bubble) return;
  bubble.querySelectorAll('pre').forEach((pre) => {
    if (pre.dataset.v52Copy) return;
    pre.dataset.v52Copy = '1';
    pre.classList.add('code-block');
    const btn = document.createElement('button');
    btn.type = 'button'; btn.className = 'code-copy-btn'; btn.textContent = 'Copiar';
    btn.addEventListener('click', (ev) => { ev.stopPropagation(); copyBubbleText(bubblePlainText(pre), btn); });
    pre.appendChild(btn);
  });
  if (bubble.dataset.v52Decorated || !(bubble.innerText || '').trim()) return;
  bubble.dataset.v52Decorated = '1';
  const btn = document.createElement('button');
  btn.type = 'button'; btn.className = 'msg-copy-btn'; btn.textContent = 'Copiar texto';
  btn.addEventListener('click', (ev) => { ev.stopPropagation(); copyBubbleText(bubblePlainText(bubble), btn); });
  bubble.appendChild(btn);
}

function appendMessage(text, sender, label = '') {
  try { estudioFaceFromText(text, sender); } catch (error) { /* v54: la cara nunca rompe el chat */ }
  const row = document.createElement('div');
  row.className = `message ${sender}`;
  const avatar = document.createElement('div');
  avatar.className = 'message-avatar';
  avatar.textContent = sender === 'user' ? 'U' : 'JH';
  const content = document.createElement('div');
  content.className = 'message-content';
  const heading = document.createElement('div');
  heading.className = 'message-label';
  heading.textContent = sender === 'user' ? 'USUARIO' : 'JARVIS-H';
  if (label) {
    const suffix = document.createElement('span');
    suffix.textContent = label;
    heading.appendChild(suffix);
  }
  const bubble = document.createElement('div');
  bubble.className = 'message-bubble';
  renderMessageContent(bubble, text);
  decorateBubble(bubble);
  content.append(heading, bubble);
  row.append(avatar, content);
  $('chat-container').appendChild(row);
  $('chat-container').scrollTop = $('chat-container').scrollHeight;
  return content;
}

function appendFeedbackControls(parent, userInput, assistantOutput, skillIds = []) {
  if (!parent || !userInput || !assistantOutput) return;
  const actions = document.createElement('div'); actions.className = 'approval-buttons';
  actions.style.marginTop = '7px';
  const choices = [
    { label: 'ÚTIL', rating: 5 },
    { label: '¡TE FELICITO!', rating: 5, notes: 'Elogio explícito del usuario: reforzar la estrategia y calidad de esta respuesta en la recuperación supervisada.' },
    { label: 'NO ÚTIL', rating: 1 },
    { label: 'CORREGIR', rating: 2, correction: true },
  ];
  choices.forEach((choice) => {
    const button = document.createElement('button'); button.className = 'mini-button'; button.textContent = choice.label;
    button.addEventListener('click', async () => {
      let corrected = null;
      if (choice.correction) {
        corrected = window.prompt('Escribe la respuesta correcta o el formato que debería haber utilizado:');
        if (!corrected || !corrected.trim()) return;
      }
      actions.querySelectorAll('button').forEach((item) => { item.disabled = true; });
      try {
        await api('/api/learning/feedback', { method: 'POST', body: JSON.stringify({
          session_id: SESSION_ID, user_input: userInput, assistant_output: assistantOutput,
          rating: choice.rating, corrected_output: corrected, task_type: 'conversation', notes: choice.notes || '', skill_ids: skillIds,
        }) });
        actions.textContent = choice.notes ? 'ELOGIO REGISTRADO · SEÑAL POSITIVA DE APRENDIZAJE' : 'VALORACIÓN REGISTRADA · APRENDIZAJE LOCAL';
        logActivity(`Feedback registrado: ${choice.label.toLowerCase()}.`);
        loadSkillEvolution();
      } catch (error) {
        actions.textContent = `NO SE PUDO REGISTRAR: ${error.message}`;
        logActivity(`Error de aprendizaje: ${error.message}`, true);
      }
    });
    actions.appendChild(button);
  });
  parent.appendChild(actions);
}

function setBusy(value) {
  busy = value;
  $('btn-send').disabled = value;
  $('btn-send').textContent = value ? 'PROCESANDO…' : 'ENVIAR ↗';
}

let activeStreamController = null;

let lastUserMessage = '';
async function sendMessage(fromVoice = false) {
  if (busy) return;
  const visibleMessage = $('user-input').value.trim();
  const attachment = pendingAttachment;
  if (!visibleMessage && !attachment) return;
  const message = attachment
    ? `${visibleMessage || 'Analiza el documento adjunto y prepara un resumen estructurado.'}\n\nArchivo adjunto: ${attachment.name}\nUsa el contenido de este documento como fuente prioritaria y señala si no contiene la información solicitada.`
    : visibleMessage;
  if (!attachment && (birthdayHandle(visibleMessage) || pocketHandle(visibleMessage))) { $('user-input').value = ''; $('user-input').style.height = 'auto'; return; } // v54+v55: bolsillo y cumpleaños antes que nada
  const praisePattern = /\b(te felicito|felicidades|bien hecho|buen trabajo|excelente trabajo|lo hiciste genial|muy bien jarvis|eres genial|me encanto|me encant[oó]|perfecto jarvis)\b/i;
  if (praisePattern.test(visibleMessage) && lastCompletedTurn && !lastCompletedTurn.rewarded) {
    try {
      await api('/api/learning/feedback', { method: 'POST', body: JSON.stringify({
        session_id: SESSION_ID, user_input: lastCompletedTurn.userInput,
        assistant_output: lastCompletedTurn.assistantOutput, rating: 5, task_type: 'conversation',
        skill_ids: lastCompletedTurn.skillIds || [], notes: 'Elogio espontáneo detectado en el siguiente turno. Señal positiva de refuerzo supervisado.'
      }) });
      lastCompletedTurn.rewarded = true;
      logActivity('ELOGIO DETECTADO · SEÑAL POSITIVA REGISTRADA PARA APRENDIZAJE SUPERVISADO.');
    } catch (error) { logActivity(`No se pudo registrar el elogio: ${error.message}`, true); }
  }
  appendMessage(`${visibleMessage || 'Analiza el documento adjunto.'}${attachment ? `\n\n📎 ${attachment.name}` : ''}`, 'user');
  pendingAttachment = null;
  const attachmentStatus = $('attachment-status');
  if (attachmentStatus) attachmentStatus.textContent = 'Documento indexado en la biblioteca local.';
  lastUserMessage = message;
  $('user-input').value = '';
  $('user-input').style.height = 'auto';
  setBusy(true);
  resetCognitivePanel();
  const objective = $('active-objective'); if (objective) objective.textContent = message.length > 92 ? `${message.slice(0, 89)}…` : message;
  addDecisionSignal('SOLICITUD RECIBIDA', `${new Date().toLocaleTimeString()} · ${message.trim().split(/\s+/).length} palabras`);
  if (window.JHFace) {
    if (typeof window.JHFace.onRequest === 'function') window.JHFace.onRequest(message);
    else window.JHFace.set('thinking', 'RECIBIENDO OBJETIVO · PREPARANDO EL TABLERO');
  }
  logActivity(`Consulta enviada · ${thinkingMode} · ${responseStyle} · iniciativa ${initiativeLevel}.`);
  let assistantContent = null;
  let bubble = null;
  let accumulated = '';
  let streamFaceAt = 0;
  let finalData = {};
  try {
    activeStreamController = new AbortController();
    const stopGenerationBtn = $('btn-stop-generation');
    if (stopGenerationBtn) stopGenerationBtn.hidden = false;
    const response = await fetch('/api/agent/stream', {
      method: 'POST',
      headers: { 'X-Jarvis-Token': TOKEN, ...(API_TOKEN ? { 'X-Jarvis-Api-Token': API_TOKEN } : {}), 'Content-Type': 'application/json', 'Accept': 'text/event-stream' },
      credentials: 'same-origin',
      signal: activeStreamController.signal,
      body: JSON.stringify({ message, session_id: SESSION_ID, profile_id: ACTIVE_PROFILE, task_type: 'conversation', thinking_mode: thinkingMode, response_style: responseStyle, initiative_level: initiativeLevel }),
    });
    if (!response.ok) {
      let detail = `HTTP ${response.status}`;
      try { const payload = await response.json(); detail = payload.detail || detail; } catch { /* ignore */ }
      throw new Error(detail);
    }
    assistantContent = appendMessage('', 'assistant', 'GENERANDO RESPUESTA');
    bubble = assistantContent.querySelector('.message-bubble');
    bubble.classList.add('streaming-bubble');
    if (!response.body) throw new Error('El navegador no permite leer la respuesta en streaming.');
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    const processFrame = (frame) => {
      let eventName = 'message';
      const dataLines = [];
      for (const line of frame.split(/\r?\n/)) {
        if (line.startsWith('event:')) eventName = line.slice(6).trim();
        else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim());
      }
      if (!dataLines.length) return;
      let data;
      try { data = JSON.parse(dataLines.join('\n')); } catch { return; }
      if (eventName === 'chunk') {
        accumulated += String(data.text || '');
        bubble.textContent = accumulated;
        // Autonomous face: while the answer streams in ("speaking"), the
        // expression follows what is being said — no button presses.
        if (window.JHFace && typeof window.JHFace.speakingText === 'function') {
          const stamp = typeof performance !== 'undefined' ? performance.now() : Date.now();
          if (!streamFaceAt || stamp - streamFaceAt > 700) {
            streamFaceAt = stamp;
            window.JHFace.speakingText(accumulated, message);
          }
        }
        $('chat-container').scrollTop = $('chat-container').scrollHeight;
      } else if (eventName === 'cognition') {
        updateCognitiveProfile(data);
        if (window.JHFace) window.JHFace.phase('analysis', 'CLASIFICANDO TAREA · PREPARANDO RUTA');
        logActivity(`Ruta cognitiva: ${data.task_type || data.category || 'general'} · complejidad ${Math.round(Number(data.complexity || 0) * 100)}%.`);
      } else if (eventName === 'phase') {
        updateCognitivePhase(String(data.stage || ''), String(data.label || ''));
        if (window.JHFace) window.JHFace.phase(String(data.stage || ''), String(data.label || ''));
      } else if (eventName === 'tool') {
        updateCognitivePhase('reasoning', 'CONSULTANDO HABILIDAD SEGURA');
        if (window.JHFace) window.JHFace.set(data.ok ? 'curious' : 'concerned', data.ok ? 'CONSULTANDO UNA PIEZA DEL TABLERO' : 'UNA HERRAMIENTA HA FALLADO');
        const label = data.tool || 'herramienta';
        logActivity(`${label}: ${data.ok ? 'completado' : 'bloqueado o fallido'}`, data.ok === false);
        addDecisionSignal(data.ok ? 'HERRAMIENTA COMPLETADA' : 'HERRAMIENTA CON INCIDENCIA', label, data.ok ? 'success' : 'warning');
      } else if (eventName === 'approval') {
        if (data.request) appendChatActionApproval(data.request);
      } else if (eventName === 'memory') {
        logActivity(`Recuerdo guardado por petición explícita: ${data.saved_fact || 'confirmado'}`);
      } else if (eventName === 'end') {
        finalData = data || {};
        const gate = finalData.quality_gate || {};
        if (window.JHFace) window.JHFace.set(gate.passed === false ? 'concerned' : 'confident', gate.passed === false ? 'LA REVISIÓN DETECTÓ PUNTOS PENDIENTES' : 'REVISIÓN AUTOMÁTICA COMPLETADA');
        const passed = gate.passed === true;
        const issueCount = Array.isArray(gate.issues) ? gate.issues.length : 0;
        const gateLabel = passed ? 'CONTROL DE CALIDAD SUPERADO' : `CONTROL DE CALIDAD: ${issueCount} INCIDENCIA(S)`;
        logActivity(gateLabel, !passed);
        addDecisionSignal(passed ? 'SALIDA VERIFICADA' : 'REVISIÓN PENDIENTE',
          passed ? 'Las comprobaciones automáticas aplicables pasaron.' : (gate.issues || []).join(' · ') || 'No hay informe de calidad disponible.',
          passed ? 'success' : 'warning');
        const badge = $('cognitive-review-badge');
        if (badge && gate.passed === false) badge.textContent = 'CALIDAD: REVISIÓN PENDIENTE';
        const grounding = finalData.grounding_audit || {};
        if (grounding.verdict) {
          const grounded = grounding.verdict === 'ok';
          logActivity(grounded ? 'RESPALDO: SIN OBSERVACIONES DE FUENTES' : 'RESPALDO DÉBIL: afirma datos sin fuentes suficientes', !grounded);
          addDecisionSignal(grounded ? 'RESPALDO CORRECTO' : 'RESPALDO DÉBIL',
            (grounding.suggestions || []).join(' ') || `Veredicto de respaldo: ${grounding.verdict}`,
            grounded ? 'success' : 'warning');
        }
      } else if (eventName === 'error') {
        throw new Error(data.message || 'Error interno durante la respuesta.');
      }
    };
    while (true) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
      let boundary;
      while ((boundary = buffer.search(/\r?\n\r?\n/)) >= 0) {
        const frame = buffer.slice(0, boundary);
        const delimiter = buffer.slice(boundary).match(/^\r?\n\r?\n/)[0];
        buffer = buffer.slice(boundary + delimiter.length);
        processFrame(frame);
      }
      if (done) break;
    }
    if (buffer.trim()) processFrame(buffer);
    if (!assistantContent) assistantContent = appendMessage(accumulated || 'Respuesta vacía.', 'assistant');
    bubble.classList.remove('streaming-bubble'); decorateBubble(bubble);
    bubble.replaceChildren();
    renderMessageContent(bubble, accumulated || finalData.text || 'No recibí contenido de respuesta.');
    const answer = accumulated || String(finalData.text || '');
    if (window.JHFace) {
      if (typeof window.JHFace.fromConversation === 'function') window.JHFace.fromConversation(message, answer, finalData.quality_gate || {});
      else window.JHFace.fromText(answer, finalData.quality_gate && finalData.quality_gate.passed === false ? 'concerned' : 'confident');
    }
    if (window.JHFace && window.JHFace.setSpeaking) window.JHFace.setSpeaking(false);
    lastCompletedTurn = { userInput: message, assistantOutput: answer, rewarded: false, skillIds: Array.isArray(finalData.tool_trace) ? [...new Set(finalData.tool_trace.map(item => String(item.tool || '').replace(/^skill\./, '')).filter(Boolean))].slice(0, 8) : [] };
    const label = assistantContent.querySelector('.message-label');
    if (label) {
      const suffix = document.createElement('span');
      suffix.textContent = `${Number(finalData.duration_ms || 0)} MS · ${finalData.model || 'AGENTE'}`;
      label.appendChild(suffix);
    }
    updateCognitivePhase('response', finalData.review_performed ? 'RESPUESTA REVISADA' : 'RESPUESTA COMPLETADA');
    const cognitiveBadge = $('cognitive-review-badge');
    if (cognitiveBadge && finalData.cognitive_profile) {
      cognitiveBadge.textContent = finalData.review_changed ? 'AUTO-REVISIÓN: CORRECCIÓN APLICADA'
        : finalData.review_performed ? 'AUTO-REVISIÓN: COMPROBADA SIN CAMBIOS'
        : ['skipped_length_limit', 'length_limit'].includes(finalData.review_status) ? 'AUTO-REVISIÓN: OMITIDA POR LONGITUD'
        : finalData.cognitive_profile.review_required ? 'AUTO-REVISIÓN: NO DISPONIBLE'
        : 'AUTO-REVISIÓN: NO NECESARIA';
    }
    if (Array.isArray(finalData.tool_trace) && finalData.tool_trace.length) {
      const trace = document.createElement('div');
      trace.className = 'inline-tool-trace';
      trace.title = 'Clic para contraer o expandir la traza';
      trace.textContent = finalData.tool_trace.map(item => `${item.tool}: ${item.ok ? 'OK' : 'ERROR'}`).join('  ·  ');
      assistantContent.appendChild(trace);
    }
    const qualityMeta = document.createElement('div'); qualityMeta.className = 'response-intelligence-meta';
    const metaItems = [
      `MODELO ${String(finalData.model || 'AGENTE')}`,
      `MEMORIA ${Number(finalData.retrieved_items || 0)} BLOQUES`,
      finalData.review_performed ? 'REVISIÓN REALIZADA' : 'REVISIÓN NO APLICADA',
      `${Number(finalData.duration_ms || 0)} MS`,
    ];
    metaItems.forEach((value) => { const tag = document.createElement('span'); tag.textContent = value; qualityMeta.appendChild(tag); });
    assistantContent.appendChild(qualityMeta);
    appendFeedbackControls(assistantContent, message, answer, lastCompletedTurn.skillIds);
    addDecisionSignal('RESPUESTA ENTREGADA', `${finalData.model || 'Agente'} · ${Number(finalData.duration_ms || 0)} ms`, 'success');
    notifyIfHidden();
    if (finalData.memory_used) logActivity('Contexto de memoria y recuperación aplicado.');
    logActivity(`Respuesta recibida en ${Number(finalData.duration_ms || 0)} ms.`);
    if (autoSpeak || speakNextResponse || fromVoice) speakText(answer);
  } catch (error) {
    if (error && error.name === 'AbortError') {
      if (bubble) {
        bubble.classList.remove('streaming-bubble'); decorateBubble(bubble);
        bubble.textContent = `${accumulated || 'Generación detenida.'}\n\n[Generación detenida por el usuario]`;
      } else appendMessage('Generación detenida por el usuario.', 'assistant', 'DETENIDA');
      if (window.JHFace) { window.JHFace.setSpeaking(false); window.JHFace.set('concerned', 'GENERACIÓN DETENIDA POR EL USUARIO'); }
      updateCognitivePhase('', 'GENERACIÓN DETENIDA');
      logActivity('Generación detenida por el usuario.', true);
    } else {
    if (window.JHFace) window.JHFace.set('concerned', 'ERROR DE PROCESAMIENTO · REVISANDO INCIDENCIA');
    if (bubble) {
      bubble.classList.remove('streaming-bubble'); decorateBubble(bubble);
      bubble.textContent = `No pude completar la consulta. ${error.message}`;
    } else appendMessage(`No pude completar la consulta. ${error.message}`, 'assistant', 'ERROR');
    updateCognitivePhase('', 'PROCESO INTERRUMPIDO');
    logActivity(`Error de conversación: ${error.message}`, true);
    }
  } finally {
    speakNextResponse = false;
    if ($('btn-stop-generation')) $('btn-stop-generation').hidden = true;
    activeStreamController = null;
    setBusy(false);
    estudioOnReplyDone(); // v55: aviso si la respuesta llego con la pestaña oculta
    $('user-input').focus();
  }
}

function appendChatActionApproval(request) {
  const row = document.createElement('div'); row.className = 'message assistant';
  const avatar = document.createElement('div'); avatar.className = 'message-avatar'; avatar.textContent = 'JH';
  const content = document.createElement('div'); content.className = 'message-content';
  const heading = document.createElement('div'); heading.className = 'message-label'; heading.textContent = 'CONFIRMACIÓN DE CONTROL DEL PC';
  const card = document.createElement('div'); card.className = 'chat-action-card';
  const details = document.createElement('p');
  details.textContent = `${request.description || 'Acción sobre el escritorio'}\n${JSON.stringify(request.arguments)}\nCaduca en ${request.expires_in_seconds} segundos. Solo se permite dentro de las zonas que autorizaste.`;
  const buttons = document.createElement('div'); buttons.className = 'approval-buttons';
  const confirm = document.createElement('button'); confirm.className = 'button danger-button'; confirm.textContent = 'CONFIRMAR';
  const cancel = document.createElement('button'); cancel.className = 'button neutral-button'; cancel.textContent = 'CANCELAR';
  chatActionApproval = {
    tool: request.tool, arguments: request.arguments, approval_token: request.approval_token,
  };
  confirm.addEventListener('click', async () => {
    if (!chatActionApproval) return;
    confirm.disabled = true; cancel.disabled = true; confirm.textContent = 'EJECUTANDO…';
    try {
      const result = await api('/api/actions/confirm', {
        method: 'POST', body: JSON.stringify(chatActionApproval),
      });
      appendMessage(result.status === 'executed'
        ? `Acción procesada: ${JSON.stringify(result.result)}`
        : `Acción no ejecutada: ${result.error || result.status}`, 'assistant', result.status.toUpperCase());
      logActivity(result.status === 'executed' ? 'Acción de escritorio ejecutada tras confirmación.' : 'Acción de escritorio rechazada.', result.status !== 'executed');
    } catch (error) {
      appendMessage(`No se pudo ejecutar la acción: ${error.message}`, 'assistant', 'ERROR');
      logActivity(`Error al confirmar acción: ${error.message}`, true);
    } finally { chatActionApproval = null; confirm.textContent = 'PROCESADA'; }
  });
  cancel.addEventListener('click', () => {
    chatActionApproval = null; confirm.disabled = true; cancel.disabled = true;
    cancel.textContent = 'CANCELADA';
    logActivity('Solicitud de control del PC cancelada por el usuario.');
  });
  buttons.append(confirm, cancel); card.append(details, buttons); content.append(heading, card);
  row.append(avatar, content); $('chat-container').appendChild(row);
  $('chat-container').scrollTop = $('chat-container').scrollHeight;
}

function populateSpeechVoices() {
  const select = $('voice-select');
  if (!select || !('speechSynthesis' in window)) return;
  const voices = window.speechSynthesis.getVoices();
  const previous = selectedVoiceURI || select.value;
  select.replaceChildren(new Option('Voz predeterminada del sistema', ''));
  const ordered = [...voices].sort((a, b) => {
    const aSpanish = /^es([_-]|$)/i.test(a.lang) ? 0 : 1;
    const bSpanish = /^es([_-]|$)/i.test(b.lang) ? 0 : 1;
    return aSpanish - bSpanish || a.name.localeCompare(b.name);
  });
  ordered.forEach((voice) => {
    const option = new Option(`${voice.name} · ${voice.lang}`, voice.voiceURI);
    select.add(option);
  });
  if (ordered.some((voice) => voice.voiceURI === previous)) select.value = previous;
  else {
    const spanish = ordered.find((voice) => /^es([_-]|$)/i.test(voice.lang));
    select.value = spanish?.voiceURI || '';
    selectedVoiceURI = select.value;
    writeLocalSetting('jarvis_voice_uri', selectedVoiceURI);
  }
}

function getVoiceProsody(text, requestText = '') {
  const emotion = adaptiveVoice ? JHVoice.detect(text, requestText) : 'neutral';
  if (window.JHFace) window.JHFace.fromVoiceEmotion(emotion);
  const base = JHVoice.prosody[emotion] || JHVoice.prosody.neutral;
  // v42: la puntuación expresiva modula la prosodia (¡→energía, ¿→curiosidad).
  const safe = String(text ?? '');
  const bangs = Math.min(3, ((safe.match(/!/g) || []).length + (safe.match(/¡/g) || []).length));
  const questions = Math.min(3, (safe.match(/\?/g) || []).length);
  const clampProsody = (v) => Math.max(0.85, Math.min(1.18, v));
  return { emotion, ...base,
    rate: clampProsody(base.rate + bangs * 0.012),
    pitch: clampProsody(base.pitch + bangs * 0.015 + questions * 0.008) };
}

async function speakText(text) {
  if ($('voice-output-mode')?.value === 'local') {
    try {
      $('voice-state').textContent = 'VOZ: GENERANDO AUDIO LOCAL…';
      const data = await api('/api/voice/synthesize', {
        method: 'POST', body: JSON.stringify({ text: String(text).slice(0, 5000) }),
      });
      const prosody = getVoiceProsody(text, lastUserMessage);
      const audio = new Audio(`data:${data.mime_type};base64,${data.audio_base64}`);
      // Playback-rate changes subtly affect timbre/pitch on local Piper output.
      audio.playbackRate = prosody.playback; audio.volume = prosody.volume;
      const indicator = $('voice-emotion-indicator'); if (indicator) indicator.textContent = `EMOCIÓN: ${prosody.label}`;
      audio.onended = () => { $('voice-state').textContent = 'VOZ: EN ESPERA'; if (window.JHFace && window.JHFace.setSpeaking) window.JHFace.setSpeaking(false); };
      audio.onerror = () => { $('voice-state').textContent = 'VOZ: ERROR DE AUDIO'; if (window.JHFace && window.JHFace.setSpeaking) window.JHFace.setSpeaking(false); };
      window.jarvisCurrentAudio?.pause();
      window.jarvisCurrentAudio = audio;
      if (window.JHFace && window.JHFace.setSpeaking) window.JHFace.setSpeaking(true);
      if (window.JHFace && window.JHFace.expressSweep) window.JHFace.expressSweep(text, { requestText: lastUserMessage });
      $('voice-state').textContent = 'VOZ: JARVIS-H HABLANDO (LOCAL)';
      if (window.JHFace && window.JHFace.startTalkMeter) window.JHFace.startTalkMeter(audio);
      await audio.play();
      return;
    } catch (error) {
      $('voice-state').textContent = 'VOZ: ERROR LOCAL';
      logActivity(`Síntesis local no disponible: ${error.message}`, true);
      return;
    }
  }
  if (!('speechSynthesis' in window)) {
    $('voice-state').textContent = 'VOZ: SÍNTESIS NO DISPONIBLE';
    return;
  }
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(String(text).slice(0, 5000));
  const prosody = getVoiceProsody(text, lastUserMessage);
  utterance.lang = 'es-PE';
  utterance.rate = prosody.rate; utterance.pitch = prosody.pitch; utterance.volume = prosody.volume;
  const indicator = $('voice-emotion-indicator'); if (indicator) indicator.textContent = `EMOCIÓN: ${prosody.label}`;
  const voice = window.speechSynthesis.getVoices().find((item) => item.voiceURI === selectedVoiceURI);
  if (voice) { utterance.voice = voice; utterance.lang = voice.lang || 'es-PE'; }
  utterance.onstart = () => { $('voice-state').textContent = 'VOZ: JARVIS-H HABLANDO'; if (window.JHFace && window.JHFace.setSpeaking) window.JHFace.setSpeaking(true); if (window.JHFace && window.JHFace.expressSweep) window.JHFace.expressSweep(text, { requestText: lastUserMessage }); };
  utterance.onend = () => { $('voice-state').textContent = 'VOZ: EN ESPERA'; if (window.JHFace && window.JHFace.setSpeaking) window.JHFace.setSpeaking(false); };
  utterance.onerror = () => { $('voice-state').textContent = 'VOZ: ERROR DE AUDIO'; if (window.JHFace && window.JHFace.setSpeaking) window.JHFace.setSpeaking(false); };
  window.speechSynthesis.speak(utterance);
}

function notifyIfHidden() {
  if (!notificationsEnabled || !document.hidden || !('Notification' in window) || Notification.permission !== 'granted') return;
  try {
    const notice = new Notification('JARVIS-H', {
      body: 'Tengo una respuesta lista. Abre la ventana para continuar.',
      tag: 'jarvis-h-response',
      silent: true,
    });
    notice.onclick = () => { window.focus(); notice.close(); };
  } catch (error) {
    logActivity(`No se pudo mostrar la notificación: ${error.message}`, true);
  }
}

function stopSpeech() {
  if ('speechSynthesis' in window) window.speechSynthesis.cancel();
  if (window.jarvisCurrentAudio) { window.jarvisCurrentAudio.pause(); window.jarvisCurrentAudio.currentTime = 0; }
  $('voice-state').textContent = 'VOZ: AUDIO DETENIDO';
}

if ($('thinking-mode')) {
  $('thinking-mode').value = thinkingMode;
  $('thinking-mode').addEventListener('change', () => {
    thinkingMode = ['auto', 'fast', 'deep'].includes($('thinking-mode').value) ? $('thinking-mode').value : 'auto';
    writeLocalSetting('jarvis_thinking_mode', thinkingMode);
    const strategy = $('cognitive-strategy');
    if (strategy) strategy.textContent = thinkingMode === 'deep' ? 'ANÁLISIS PROFUNDO' : thinkingMode === 'fast' ? 'RESPUESTA DIRECTA' : 'RUTA AUTOMÁTICA';
    logActivity(`Modo cognitivo cambiado a ${thinkingMode}.`);
  });
}
if ($('response-style')) {
  $('response-style').value = responseStyle;
  $('response-style').addEventListener('change', () => {
    responseStyle = ['adaptive', 'executive', 'scholarly', 'creative'].includes($('response-style').value) ? $('response-style').value : 'adaptive';
    writeLocalSetting('jarvis_response_style', responseStyle); updateExecutiveControls();
    logActivity(`Estilo de respuesta: ${responseStyle}.`);
  });
}
if ($('initiative-level')) {
  $('initiative-level').value = initiativeLevel;
  $('initiative-level').addEventListener('change', () => {
    initiativeLevel = ['balanced', 'proactive', 'bold'].includes($('initiative-level').value) ? $('initiative-level').value : 'proactive';
    writeLocalSetting('jarvis_initiative_level', initiativeLevel); updateExecutiveControls();
    logActivity(`Nivel de iniciativa: ${initiativeLevel}.`);
  });
}
updateExecutiveControls();
// (v30: los accesos directos ya no rellenan el chat; abren su herramienta.)

// ------------------------------------------------------------------- labs (v29)
// Cada tarjeta del launcher abre su laboratorio con controles reales
// (ya no son prompts): las vistas se muestran en #lab-panel y llaman a
// los endpoints existentes; el de investigación es /api/research (v29).
const LAB_INFO = {
  game: { title: 'GAME LAB · VIDEOJUEGOS', desc: 'Planifica tu juego, crea el proyecto desde una plantilla y abre el taller guiado completo cuando lo necesites.', studio: 'game', prefix: 'game' },
  app_web: { title: 'APP & WEB LAB', desc: 'Diseña la arquitectura, crea el proyecto desde una plantilla y abre el taller guiado completo.', studio: 'app_web', prefix: 'appweb' },
  creative: { title: 'CREATIVE LAB · MULTIMEDIA', desc: 'Planifica tu pieza visual o audiovisual y abre el taller guiado multimedia completo.', studio: 'creative', prefix: 'creative' },
  office: { title: 'OFFICE LAB · DOCUMENTOS', desc: 'Genera documentos reales (TXT, MD, JSON, DOCX, PDF) dentro de un proyecto y descárgalos al momento.' },
  audio: { title: 'AUDIO LAB', desc: 'Analiza, convierte y extrae el audio de los archivos del espacio de trabajo con FFmpeg, si está instalado.' },
  video: { title: 'VIDEO LAB', desc: 'Analiza videos, extrae su pista de audio y conviértelos a otros formatos.' },
  learning: { title: 'LEARNING LAB', desc: 'Estadísticas, ejemplos supervisados y valoración de respuestas para enseñar al agente con tu criterio.' },
  research: { title: 'RESEARCH LAB', desc: 'Investiga un tema: en la web si BRAVE_SEARCH_API_KEY está configurada y siempre en tu base de conocimiento y tu memoria locales.' },
  pc_control: { title: 'PC CONTROL', desc: 'Aplicaciones de la lista permitida y apertura de direcciones en el navegador, siempre con tu confirmación.' },
  voice: { title: 'VOICE LAB', desc: 'Perfiles de voz autorizados y voz Mr. Puzzles (RVC local): estado aquí, síntesis en los paneles completos.' },
  projects: { title: 'PROJECT COMMAND', desc: 'Tus proyectos y sus tareas: selecciona uno, crea hitos y sigue su estado.' },
};
let activeLab = null;
let labTemplatesLoaded = false;
let labActiveProjectId = null;

function labSet(id, text) { const el = $(id); if (el) el.textContent = text; }
function labRow(title, meta) {
  const row = document.createElement('div'); row.className = 'lab-row';
  const name = document.createElement('span'); name.className = 'lab-row-name'; name.textContent = title;
  const detail = document.createElement('span'); detail.className = 'lab-row-meta'; detail.textContent = meta || '';
  row.append(name, detail); return row;
}
function labEmpty(target, text) { const p = document.createElement('p'); p.className = 'lab-line'; p.textContent = text; target.replaceChildren(p); }
function labDownload(container, href, label) {
  const link = document.createElement('a'); link.className = 'mini-button'; link.href = href; link.textContent = label; link.download = '';
  container.replaceChildren(link); return link;
}
function labMediaResult(prefix, media) {
  const out = $(`lab-${prefix}-out`);
  if (out) out.textContent = JSON.stringify(media || {}, null, 2);
  const holder = $(`lab-${prefix}-download`);
  if (holder) holder.replaceChildren();
  if (holder && media) {
    const candidate = media.output_file || media.output || media.filename || media.file || media.path || media.result;
    if (typeof candidate === 'string' && candidate.trim()) {
      const name = candidate.split(/[\\/]/).pop();
      if (name) labDownload(holder, `/api/media/exports/${encodeURIComponent(name)}`, 'DESCARGAR RESULTADO');
    }
  }
}

function openLab(id, opts = {}) {
  const info = LAB_INFO[id]; if (!info) return;
  activeLab = id;
  writeLocalSetting('jarvis_active_lab', id);
  document.querySelectorAll('.lab-view').forEach((view) => { view.hidden = view.id !== `lab-view-${id}`; });
  labSet('lab-panel-title', info.title);
  labSet('lab-panel-desc', info.desc);
  const panel = $('lab-panel'); if (!panel) return;
  panel.hidden = false;
  if (!opts.silent) panel.scrollIntoView({ behavior: 'auto', block: 'nearest' });
  if (info.studio) loadLabStudio(info.prefix);
  else if (id === 'office') loadLabOfficeProjects();
  else if (id === 'audio' || id === 'video') loadLabMedia(id);
  else if (id === 'learning') loadLabLearning();
  else if (id === 'pc_control') loadLabPc();
  else if (id === 'voice') loadLabVoice();
  else if (id === 'projects') loadLabProjects();
  if (id === 'game') ensureGameFrameLoaded(false);
  logActivity(`Laboratorio abierto: ${info.title}.`);
}
function ensureGameFrameLoaded(forceReload) {
  const frame = document.getElementById('lab-game-frame');
  if (!frame || !frame.dataset || !frame.dataset.src) return;
  if (forceReload) {
    frame.src = `${frame.dataset.src}?v=${Date.now()}`;
    frame.dataset.loaded = '1';
    return;
  }
  if (!frame.dataset.loaded) {
    frame.src = frame.dataset.src;
    frame.dataset.loaded = '1';
  }
}
document.getElementById('lab-game-reload')?.addEventListener('click', () => ensureGameFrameLoaded(true));
document.getElementById('face-voice-test')?.addEventListener('click', () => {
  speakText('Hola, soy JARVIS-H. Esta es mi voz integrada en el sprite. ¿En qué te ayudo hoy?');
});
document.getElementById('face-voice-stop')?.addEventListener('click', () => {
  stopSpeech();
  if (window.JHFace && window.JHFace.setSpeaking) window.JHFace.setSpeaking(false);
});
document.querySelectorAll('[data-lab]').forEach((button) => {
  button.addEventListener('click', () => openLab(button.dataset.lab));
});
$('btn-lab-close')?.addEventListener('click', () => { const p = $('lab-panel'); if (p) p.hidden = true; activeLab = null; writeLocalSetting('jarvis_active_lab', ''); });

// --- Labs de estudio: game / app_web / creative --------------------------
async function loadLabStudio(prefix) {
  if (labTemplatesLoaded) return;
  labTemplatesLoaded = true;
  try {
    const data = await api('/api/project-templates');
    ['game', 'appweb', 'creative'].forEach((p) => {
      const select = $(`lab-${p}-template`); if (!select) return;
      select.replaceChildren();
      const none = document.createElement('option'); none.value = ''; none.textContent = 'Sin plantilla'; select.appendChild(none);
      (data.templates || []).forEach((item) => {
        const option = document.createElement('option'); option.value = item.id;
        option.textContent = `${item.name} — ${item.description}`; select.appendChild(option);
      });
    });
  } catch (error) { logActivity(`No se pudieron cargar las plantillas: ${error.message}`, true); }
}
[['game', 'game'], ['appweb', 'app_web'], ['creative', 'creative']].forEach(([prefix, studio]) => {
  $(`lab-${prefix}-plan-btn`)?.addEventListener('click', async () => {
    const goal = $(`lab-${prefix}-goal`)?.value.trim() || '';
    const out = $(`lab-${prefix}-plan-out`);
    if (!goal) { if (out) out.textContent = 'Describe primero qué quieres crear.'; $(`lab-${prefix}-goal`)?.focus(); return; }
    if (out) out.textContent = 'Diseñando plan de producción…';
    try {
      const response = await api('/api/studios/plan', { method: 'POST', body: JSON.stringify({
        studio, goal, platform: $(`lab-${prefix}-platform`)?.value.trim() || '',
        engine: $(`lab-${prefix}-engine`)?.value.trim() || '', scope: $(`lab-${prefix}-scope`)?.value || 'standard',
      } ) });
      if (out) out.textContent = formatCreatorPlan(response.plan);
      const templateSelect = $(`lab-${prefix}-template`);
      if (templateSelect && response.plan?.recommended_template
          && [...templateSelect.options].some((o) => o.value === response.plan.recommended_template)) {
        templateSelect.value = response.plan.recommended_template;
      }
      logActivity(`Plan de ${studio} preparado (${response.plan?.workflow?.length || 0} etapas). No se han creado archivos.`);
    } catch (error) { if (out) out.textContent = `No se pudo diseñar el plan: ${error.message}`; }
  });
  $(`lab-${prefix}-wizard-btn`)?.addEventListener('click', () => {
    const select = $('studio-select'); if (select) select.value = studio;
    $('studio-wizard-title')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    logActivity('Taller guiado completo abierto en tu pantalla.');
  });
  $(`lab-${prefix}-create-btn`)?.addEventListener('click', async () => {
    const status = $(`lab-${prefix}-create-status`);
    const name = $(`lab-${prefix}-proj-name`)?.value.trim() || '';
    if (!name) { labSet(`lab-${prefix}-create-status`, 'Escribe un nombre para el proyecto.'); return; }
    labSet(`lab-${prefix}-create-status`, 'Creando proyecto…');
    try {
      const created = await api('/api/projects', { method: 'POST', body: JSON.stringify({
        name, goal: $(`lab-${prefix}-goal`)?.value.trim() || '', tags: [],
      } ) });
      const projectId = created.project?.id;
      const templateId = $(`lab-${prefix}-template`)?.value || '';
      let note = `Proyecto «${created.project?.name || name}» creado.`;
      if (projectId && templateId) {
        await api(`/api/projects/${encodeURIComponent(projectId)}/templates`, { method: 'POST', body: JSON.stringify({ template_id: templateId }) });
        note += ' Plantilla aplicada.';
      }
      labSet(`lab-${prefix}-create-status`, note);
      loadLabOfficeProjects(); loadLabProjects();
    } catch (error) { labSet(`lab-${prefix}-create-status`, `Error: ${error.message}`); }
  });
});

// --- Office: documentos reales como artefactos -----------------------------
async function loadLabOfficeProjects() {
  const select = $('lab-office-project'); if (!select) return;
  try {
    const data = await api('/api/projects');
    select.replaceChildren();
    const projects = data.projects || [];
    if (!projects.length) { const o = document.createElement('option'); o.value = ''; o.textContent = 'Sin proyectos (crea uno en APP & WEB o PROJECT COMMAND)'; select.appendChild(o); return; }
    projects.forEach((project) => { const o = document.createElement('option'); o.value = project.id; o.textContent = project.name; select.appendChild(o); });
  } catch (error) { labSet('lab-office-status', `No se pudieron cargar proyectos: ${error.message}`); }
}
$('lab-office-create-btn')?.addEventListener('click', async () => {
  const projectId = $('lab-office-project')?.value || '';
  const title = $('lab-office-title')?.value.trim() || '';
  const holder = $('lab-office-download'); if (holder) holder.replaceChildren();
  if (!projectId) { labSet('lab-office-status', 'Selecciona primero un proyecto.'); return; }
  if (!title) { labSet('lab-office-status', 'Escribe un título para el documento.'); return; }
  labSet('lab-office-status', 'Generando documento…');
  try {
    const result = await api(`/api/projects/${encodeURIComponent(projectId)}/artifacts`, { method: 'POST', body: JSON.stringify({
      format: $('lab-office-format')?.value || 'txt', title,
      content: $('lab-office-content')?.value || '', rows: null,
    } ) });
    const filename = result.artifact?.filename || '';
    labSet('lab-office-status', filename ? `Documento creado: ${filename}` : 'Documento creado.');
    if (filename) labDownload(holder, `/api/projects/${encodeURIComponent(projectId)}/artifacts/${encodeURIComponent(filename)}/download`, 'DESCARGAR DOCUMENTO');
  } catch (error) { labSet('lab-office-status', `No se pudo generar: ${error.message}`); }
});

// --- Audio / Video: media real con FFmpeg ----------------------------------
async function loadLabMedia(kind) {
  try {
    const data = await api('/api/media/status');
    labSet(`lab-${kind}-status`, `FFmpeg: ${data.ffmpeg ? 'DISPONIBLE' : 'NO INSTALADO'} · ffprobe: ${data.ffprobe ? 'DISPONIBLE' : 'NO INSTALADO'} · Formatos de salida: ${(data.output_formats || []).join(', ') || '—'}`);
  } catch (error) { labSet(`lab-${kind}-status`, `No se pudo comprobar media: ${error.message}`); }
}
['audio', 'video'].forEach((kind) => {
  const run = async (path, payload) => {
    const out = $(`lab-${kind}-out`); if (out) out.textContent = 'Trabajando…';
    try { const result = await api(path, { method: 'POST', body: JSON.stringify(payload) }); labMediaResult(kind, result.media); }
    catch (error) { if (out) out.textContent = `Error: ${error.message}`; }
  };
  $(`lab-${kind}-inspect-btn`)?.addEventListener('click', () => {
    const filename = $(`lab-${kind}-filename`)?.value.trim() || '';
    if (filename) run('/api/media/inspect', { filename });
  });
  $(`lab-${kind}-convert-btn`)?.addEventListener('click', () => {
    const filename = $(`lab-${kind}-filename`)?.value.trim() || '';
    if (filename) run('/api/media/convert', { filename, output_format: $(`lab-${kind}-format`)?.value || 'mp3' });
  });
  $(`lab-${kind}-extract-btn`)?.addEventListener('click', () => {
    const filename = $(`lab-${kind}-filename`)?.value.trim() || '';
    if (filename) run('/api/media/extract-audio', { filename });
  });
});

// --- Learning ---------------------------------------------------------------
async function loadLabLearning() {
  try {
    const stats = await api('/api/learning/stats');
    labSet('lab-learn-stats', JSON.stringify(stats, null, 2));
  } catch (error) { labSet('lab-learn-stats', `No se pudieron cargar las estadísticas: ${error.message}`); }
  const target = $('lab-learn-examples'); if (!target) return;
  try {
    const data = await api('/api/learning/examples?limit=30');
    const examples = data.examples || [];
    target.replaceChildren();
    if (!examples.length) { labEmpty(target, 'Todavía no hay ejemplos supervisados. Añade el primero abajo.'); return; }
    examples.forEach((example) => {
      const meta = `${example.task_type || 'general'}${example.rating ? ` · valoración ${example.rating}/5` : ''}${example.active === false ? ' · inactivo' : ''}`;
      target.appendChild(labRow(String(example.user_input || '(sin entrada)').slice(0, 90), meta));
    });
  } catch (error) { labSet('lab-learn-status', `No se pudieron cargar los ejemplos: ${error.message}`); }
}
$('lab-learn-refresh-btn')?.addEventListener('click', loadLabLearning);
$('lab-learn-add-btn')?.addEventListener('click', async () => {
  const userInput = $('lab-learn-new-user')?.value.trim() || '';
  const ideal = $('lab-learn-new-ideal')?.value.trim() || '';
  if (!userInput || !ideal) { labSet('lab-learn-status', 'Escribe la entrada y la respuesta ideal.'); return; }
  try {
    await api('/api/learning/examples', { method: 'POST', body: JSON.stringify({ user_input: userInput, ideal_output: ideal, task_type: 'conversation', notes: 'Creado desde LEARNING LAB' }) });
    labSet('lab-learn-status', 'Ejemplo guardado. La recuperación supervisada lo usará como referencia.');
    if ($('lab-learn-new-user')) $('lab-learn-new-user').value = '';
    if ($('lab-learn-new-ideal')) $('lab-learn-new-ideal').value = '';
    loadLabLearning();
  } catch (error) { labSet('lab-learn-status', `No se pudo guardar: ${error.message}`); }
});
$('lab-learn-fb-btn')?.addEventListener('click', async () => {
  const userInput = $('lab-learn-fb-user')?.value.trim() || '';
  const assistant = $('lab-learn-fb-assistant')?.value.trim() || '';
  if (!userInput || !assistant) { labSet('lab-learn-status', 'Necesito tu mensaje y la respuesta de JARVIS para valorarla.'); return; }
  try {
    const result = await api('/api/learning/feedback', { method: 'POST', body: JSON.stringify({
      session_id: 'lab-learning', user_input: userInput, assistant_output: assistant,
      rating: Number($('lab-learn-fb-rating')?.value || 3), task_type: 'conversation', notes: 'Valorado desde LEARNING LAB',
    } ) });
    labSet('lab-learn-status', result.status === 'saved' ? 'Valoración guardada.' : 'Valoración procesada.');
  } catch (error) { labSet('lab-learn-status', `No se pudo guardar la valoración: ${error.message}`); }
});
$('lab-learn-export-btn')?.addEventListener('click', async () => {
  try {
    const data = await api('/api/learning/export');
    const blob = new Blob([data.jsonl || ''], { type: 'application/jsonl' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a'); link.href = url; link.download = 'jarvis-ejemplos.jsonl';
    document.body.appendChild(link); link.click(); link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
    labSet('lab-learn-status', `Exportados ${data.examples || 0} ejemplos (.jsonl).`);
  } catch (error) { labSet('lab-learn-status', `No se pudo exportar: ${error.message}`); }
});

// --- Research ----------------------------------------------------------------
function labHitRow(item) {
  const title = item.title || item.name || item.heading || 'Sin título';
  const body = item.body || item.content || item.text || item.snippet || item.description || '';
  const row = labRow(String(title), String(body).slice(0, 220));
  if (typeof item.url === 'string' && /^https?:\/\//i.test(item.url)) {
    const link = document.createElement('a'); link.className = 'mini-button'; link.href = item.url;
    link.target = '_blank'; link.rel = 'noopener noreferrer'; link.textContent = 'ABRIR';
    row.appendChild(link);
  }
  return row;
}
$('lab-research-btn')?.addEventListener('click', async () => {
  const query = $('lab-research-query')?.value.trim() || '';
  if (query.length < 2) { labSet('lab-research-status', 'Escribe al menos 2 caracteres para investigar.'); return; }
  labSet('lab-research-status', 'Investigando…');
  try {
    const data = await api('/api/research', { method: 'POST', body: JSON.stringify({
      query, count: Number($('lab-research-count')?.value || 5),
    } ) });
    const webBox = $('lab-research-web'); const knowBox = $('lab-research-knowledge'); const memBox = $('lab-research-memory');
    [webBox, knowBox, memBox].forEach((box) => { if (box) box.replaceChildren(); });
    if (webBox) {
      if (data.web?.available && (data.web.results || []).length) {
        data.web.results.forEach((item) => {
          const row = labHitRow(item);
          const pub = document.createElement('span'); pub.className = 'lab-row-meta'; pub.textContent = item.published || ''; row.appendChild(pub);
          webBox.appendChild(row);
        });
      } else if (data.web?.available) labEmpty(webBox, 'La web respondió sin resultados para este tema.');
      else labEmpty(webBox, `Búsqueda web no disponible: ${data.web?.error || 'sin configurar'}. Se muestra lo local.`);
    }
    if (knowBox) {
      const hits = data.knowledge || [];
      if (!hits.length) labEmpty(knowBox, 'Sin coincidencias en tu base de conocimiento.');
      hits.forEach((item) => knowBox.appendChild(labHitRow(item)));
    }
    if (memBox) {
      const hits = data.memory || [];
      if (!hits.length) labEmpty(memBox, 'Sin coincidencias en tu memoria.');
      hits.forEach((item) => memBox.appendChild(labHitRow(typeof item === 'string' ? { content: item } : item)));
    }
    labSet('lab-research-status', `Investigado: «${query}». Contrasta las fuentes antes de concluir.`);
  } catch (error) { labSet('lab-research-status', `La investigación falló: ${error.message}`); }
});

// --- PC Control ---------------------------------------------------------------
async function loadLabPc() {
  const target = $('lab-pc-apps'); if (!target) return;
  try {
    const data = await api('/api/system/apps');
    labSet('lab-pc-state', data.enabled ? 'PC CONTROL HABILITADO en configuración. Cada apertura pide tu confirmación.' : 'PC CONTROL DESHABILITADO en configuración: las apps no se abrirán hasta habilitarlo.');
    target.replaceChildren();
    const apps = data.applications || [];
    if (!apps.length) labEmpty(target, 'No hay aplicaciones en la lista permitida.');
    apps.forEach((app) => {
      const row = labRow(app.label, `${app.id} · ${app.available ? 'DISPONIBLE' : 'NO ENCONTRADA'}`);
      const button = document.createElement('button'); button.className = 'mini-button'; button.textContent = 'ABRIR';
      button.disabled = !data.enabled || !app.available;
      button.addEventListener('click', async () => {
        if (!confirm(`¿Abrir ${app.label}?`)) return;
        try {
          const result = await api(`/api/system/apps/${encodeURIComponent(app.id)}/launch`, { method: 'POST', body: '{}' });
          labSet('lab-pc-out', JSON.stringify(result, null, 2));
        } catch (error) { labSet('lab-pc-out', `Error: ${error.message}`); }
      });
      row.appendChild(button); target.appendChild(row);
    });
  } catch (error) { labSet('lab-pc-state', `No se pudo comprobar PC Control: ${error.message}`); }
}
$('lab-pc-open-btn')?.addEventListener('click', async () => {
  const url = $('lab-pc-url')?.value.trim() || '';
  if (!url) return;
  if (!confirm('¿Abrir esta dirección en el navegador predeterminado?')) return;
  try {
    const result = await api('/api/system/open-url', { method: 'POST', body: JSON.stringify({ url }) });
    labSet('lab-pc-out', JSON.stringify(result, null, 2));
  } catch (error) { labSet('lab-pc-out', `Error: ${error.message}`); }
});

// --- Voice ----------------------------------------------------------------------
async function loadLabVoice() {
  try {
    const data = await api('/api/voice/profiles');
    const profiles = Array.isArray(data.profiles) ? data.profiles : (Array.isArray(data) ? data : []);
    const names = profiles.map((p) => p.label || p.name || p.id).filter(Boolean);
    labSet('lab-voice-profiles', profiles.length
      ? `Perfiles de voz autorizados: ${profiles.length}${names.length ? ` (${names.join(', ')})` : ''}.`
      : 'Todavía no hay perfiles de voz: créalos en VOICE PROFILE LAB.');
  } catch (error) { labSet('lab-voice-profiles', `Perfiles no disponibles: ${error.message}`); }
  try {
    const data = await api('/api/voice/mr-puzzles/status');
    if (!data.enabled) labSet('lab-voice-mrp', 'Voz Mr. Puzzles: apagada en configuración (voice.mr_puzzles.enabled). Los paneles completos explican cómo activarla en tu GPU.');
    else if (data.ready) labSet('lab-voice-mrp', 'Voz Mr. Puzzles: lista (motor RVC, modelo y TTS local detectados).');
    else labSet('lab-voice-mrp', `Voz Mr. Puzzles: activada pero faltan piezas: ${(data.missing || []).join(' · ') || 'revisa el panel completo'}.`);
  } catch (error) { labSet('lab-voice-mrp', `Estado de Mr. Puzzles no disponible: ${error.message}`); }
}
$('lab-voice-goto-profiles')?.addEventListener('click', () => $('voice-profile-lab-panel')?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
$('lab-voice-goto-mrp')?.addEventListener('click', () => $('mr-puzzles-panel')?.scrollIntoView({ behavior: 'smooth', block: 'start' }));

// --- Project Command --------------------------------------------------------------
async function loadLabProjects() {
  const target = $('lab-proj-list'); if (!target) return;
  try {
    const data = await api('/api/projects');
    const projects = data.projects || [];
    target.replaceChildren();
    if (!projects.length) { labEmpty(target, 'Todavía no hay proyectos. Crea el primero desde APP & WEB LAB.'); return; }
    projects.forEach((project) => {
      const row = labRow(project.name, `${project.status || 'active'} · ${project.id}`);
      const button = document.createElement('button'); button.className = 'mini-button'; button.textContent = 'SELECCIONAR';
      button.addEventListener('click', () => selectLabProject(project.id));
      row.appendChild(button); target.appendChild(row);
    });
  } catch (error) { labSet('lab-proj-status', `No se pudieron cargar proyectos: ${error.message}`); }
}
async function selectLabProject(projectId) {
  labActiveProjectId = projectId;
  const target = $('lab-proj-tasks'); if (!target) return;
  try {
    const data = await api(`/api/projects/${encodeURIComponent(projectId)}`);
    const project = data.project || {};
    const tasks = project.tasks || [];
    target.replaceChildren();
    if (!tasks.length) { labEmpty(target, `«${project.name || projectId}» no tiene tareas todavía. Añade el primer hito.`); return; }
    tasks.forEach((task) => {
      target.appendChild(labRow(task.title, `${String(task.priority || '').toUpperCase()} · ${String(task.status || '').toUpperCase()}${task.description ? ` · ${task.description}` : ''}`));
    });
    labSet('lab-proj-status', `Proyecto activo en el lab: ${project.name || projectId}.`);
  } catch (error) { labSet('lab-proj-status', `No se pudo abrir el proyecto: ${error.message}`); }
}
$('lab-proj-refresh-btn')?.addEventListener('click', loadLabProjects);
$('lab-proj-add-btn')?.addEventListener('click', async () => {
  const title = $('lab-proj-task-title')?.value.trim() || '';
  if (!labActiveProjectId) { labSet('lab-proj-status', 'Selecciona primero un proyecto de la lista.'); return; }
  if (!title) { labSet('lab-proj-status', 'Escribe un título para la tarea.'); return; }
  try {
    await api(`/api/projects/${encodeURIComponent(labActiveProjectId)}/tasks`, { method: 'POST', body: JSON.stringify({
      title, priority: $('lab-proj-task-priority')?.value || 'normal',
    } ) });
    if ($('lab-proj-task-title')) $('lab-proj-task-title').value = '';
    labSet('lab-proj-status', 'Tarea añadida.');
    selectLabProject(labActiveProjectId);
  } catch (error) { labSet('lab-proj-status', `No se pudo añadir la tarea: ${error.message}`); }
});


// --- Universo de herramientas: cada tarjeta abre su interfaz (v30) ---
// Con panel dedicado: se abre y enfoca ese panel. Sin panel: se abre el
// EJECUTOR con la herramienta precargada y su ejemplo de argumentos.
const SKILL_PANEL_FOCUS = {
  calculator: 'skill-calc-expression', unit_converter: 'skill-convert-value',
  text_analyzer: 'skill-text-input', json_formatter: 'skill-json-input',
  system_diagnostics: 'btn-skill-system', date_calculator: 'skill-date-value',
  csv_analyzer: 'skill-csv-input', python_syntax_check: 'skill-python-input',
  time_now: 'btn-skill-time', text_diff: 'skill-diff-original',
  hash_text: 'skill-hash-input', base64_codec: 'skill-base64-input',
  csv_to_json: 'skill-csv-json-input', json_diff: 'skill-json-diff-a',
  url_inspector: 'skill-url-input', uuid_generator: 'skill-uuid-count',
  secure_token: 'skill-token-bytes', web_search: 'skill-web-query',
};
let skillRunnerLoaded = false;
function skillById(id) { return (window.JARVIS_SKILLS || []).find((item) => item.id === id) || null; }
function runnerPrefill(skillId) {
  const skill = skillById(skillId);
  const select = $('skill-runner-select'); if (select) select.value = skillId;
  const hint = skill?.input_hint || '';
  let argsText = '{}';
  try {
    const parsed = JSON.parse(hint);
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) argsText = JSON.stringify(parsed, null, 2);
  } catch (error) { /* sin ejemplo JSON en el catálogo */ }
  const argsEl = $('skill-runner-args'); if (argsEl) argsEl.value = argsText;
  const info = $('skill-runner-info');
  if (info) {
    info.textContent = skill
      ? `${skill.name} · ${skill.category || 'general'} — ${skill.description || ''}${hint && argsText === '{}' ? ` Entrada: ${hint}` : ''}`
      : 'Herramienta no encontrada en el catálogo; elige una de la lista.';
  }
}
async function loadSkillRunner() {
  if (skillRunnerLoaded) return;
  skillRunnerLoaded = true;
  const select = $('skill-runner-select'); if (!select) return;
  try {
    if (!Array.isArray(window.JARVIS_SKILLS) || !window.JARVIS_SKILLS.length) {
      const data = await api('/api/skills');
      window.JARVIS_SKILLS = data.skills || [];
    }
    select.replaceChildren();
    const placeholder = document.createElement('option');
    placeholder.value = ''; placeholder.textContent = 'Elige una herramienta…';
    select.appendChild(placeholder);
    [...window.JARVIS_SKILLS]
      .sort((a, b) => String(a.name).localeCompare(String(b.name), 'es'))
      .forEach((skill) => {
        const option = document.createElement('option');
        option.value = skill.id;
        option.textContent = `${skill.name} (${skill.category || 'general'})`;
        select.appendChild(option);
      });
  } catch (error) {
    const info = $('skill-runner-info');
    if (info) info.textContent = `No se pudo cargar el catálogo: ${error.message}`;
  }
}
function flashPanel(panel) {
  if (!panel) return;
  panel.classList.remove('panel-flash');
  void panel.offsetWidth;
  panel.classList.add('panel-flash');
}
function openSkillRunner(skillId) {
  loadSkillRunner().finally(() => {
    if (skillId) runnerPrefill(skillId);
    const panel = $('skill-runner-panel');
    panel?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    flashPanel(panel);
    setTimeout(() => $('skill-runner-args')?.focus({ preventScroll: true }), 420);
  });
  logActivity(`Ejecutor de herramientas abierto${skillId ? ` con ${skillId}` : ''}.`);
}
function openTool(skillId) {
  const focusId = SKILL_PANEL_FOCUS[skillId];
  if (focusId) {
    const el = $(focusId);
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'center' });
      flashPanel(el.closest('.panel'));
      setTimeout(() => el.focus({ preventScroll: true }), 420);
      logActivity(`Herramienta abierta en su panel: ${skillId}.`);
      return;
    }
  }
  openSkillRunner(skillId);
}
document.querySelectorAll('[data-tool]').forEach((button) => {
  button.addEventListener('click', () => openTool(button.dataset.tool));
});
$('skill-runner-select')?.addEventListener('change', (event) => runnerPrefill(event.target.value));
$('btn-skill-runner')?.addEventListener('click', async () => {
  const skillId = $('skill-runner-select')?.value || '';
  if (!skillId) { labSet('skill-runner-status', 'Elige primero una herramienta.'); return; }
  let argsValue;
  try { argsValue = JSON.parse($('skill-runner-args')?.value || '{}'); }
  catch (error) { labSet('skill-runner-status', 'Los argumentos no son JSON válido; corrígelos y reintenta.'); return; }
  if (!argsValue || typeof argsValue !== 'object' || Array.isArray(argsValue)) {
    labSet('skill-runner-status', 'Los argumentos deben ser un objeto JSON, por ejemplo {"query": "..."}.');
    return;
  }
  labSet('skill-runner-status', `Ejecutando ${skillId}…`);
  await runSkill(skillId, argsValue, 'skill-runner-output');
  labSet('skill-runner-status', 'Ejecución terminada (revisa la salida).');
});
// Hero: los atajos preparan el objetivo en el panel de especialistas (v30)
document.querySelectorAll('[data-objective]').forEach((button) => {
  button.addEventListener('click', () => {
    const text = button.dataset.objective || '';
    document.querySelector('[data-view="workspace-view"]')?.click();
    const objective = $('specialist-objective');
    if (objective) objective.value = text;
    setTimeout(() => {
      objective?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      objective?.focus({ preventScroll: true });
    }, 90);
    logActivity('Objetivo preparado en el panel de especialistas: ajústalo y pulsa DISEÑAR EQUIPO.');
  });
});


// --- Paleta de comandos (Ctrl+K) y badge vivo del modelo (v32) ---
function normSearchText(value) {
  return String(value || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
}
let paletteIndex = [];
let paletteSelected = 0;
let palettePreviousFocus = null;
function paletteEntries() {
  const entries = [];
  Object.entries(LAB_INFO).forEach(([id, info]) => {
    entries.push({ kind: 'Lab', label: info.title, detail: info.desc || '', run: () => openLab(id) });
  });
  document.querySelectorAll('.nav-tab[data-view]').forEach((tab) => {
    entries.push({ kind: 'Vista', label: tab.textContent.trim(), detail: tab.dataset.view, run: () => tab.click() });
  });
  (window.JARVIS_SKILLS || []).forEach((skill) => {
    entries.push({ kind: 'Herramienta', label: skill.name, detail: `${skill.category || 'general'} · ${skill.id}`, run: () => openTool(skill.id) });
  });
  return entries;
}
function renderPaletteResults() {
  const input = $('command-palette-input');
  const host = $('command-palette-results');
  if (!input || !host) return;
  const query = normSearchText(input.value);
  const matches = paletteIndex.filter((entry) => !query
    || normSearchText(`${entry.kind} ${entry.label} ${entry.detail}`).includes(query)).slice(0, 12);
  host.replaceChildren();
  if (!matches.length) {
    const empty = document.createElement('p');
    empty.className = 'field-hint';
    empty.textContent = 'Sin resultados para esta búsqueda.';
    host.appendChild(empty);
    host.dataset.count = '0';
    return;
  }
  if (paletteSelected >= matches.length) paletteSelected = matches.length - 1;
  if (paletteSelected < 0) paletteSelected = 0;
  matches.forEach((entry, index) => {
    const item = document.createElement('button');
    item.type = 'button';
    item.className = `palette-item${index === paletteSelected ? ' selected' : ''}`;
    const kind = document.createElement('span'); kind.className = 'palette-kind'; kind.textContent = entry.kind.toUpperCase();
    const label = document.createElement('span'); label.className = 'palette-label'; label.textContent = entry.label;
    const detail = document.createElement('span'); detail.className = 'palette-detail'; detail.textContent = entry.detail;
    item.append(kind, label, detail);
    item.addEventListener('click', () => { closeCommandPalette(); entry.run(); });
    item.addEventListener('mouseenter', () => {
      if (paletteSelected !== index) { paletteSelected = index; renderPaletteResults(); }
    });
    host.appendChild(item);
  });
  host.dataset.count = String(matches.length);
}
function openCommandPalette() {
  const box = $('command-palette'); const input = $('command-palette-input');
  if (!box || !input) return;
  palettePreviousFocus = document.activeElement;
  paletteIndex = paletteEntries();
  paletteSelected = 0;
  input.value = '';
  box.hidden = false;
  renderPaletteResults();
  input.focus();
  input.select?.();
}
function closeCommandPalette() {
  const box = $('command-palette');
  if (box) box.hidden = true;
  if (palettePreviousFocus && typeof palettePreviousFocus.focus === 'function') palettePreviousFocus.focus();
}
function paletteStep(delta) {
  const host = $('command-palette-results');
  const count = Number(host?.dataset.count || 0);
  if (!count) return;
  paletteSelected = (paletteSelected + delta + count) % count;
  renderPaletteResults();
}
$('btn-command-palette')?.addEventListener('click', openCommandPalette);
$('command-palette-input')?.addEventListener('input', () => { paletteSelected = 0; renderPaletteResults(); });
$('command-palette-input')?.addEventListener('keydown', (event) => {
  if (event.key === 'ArrowDown') { event.preventDefault(); paletteStep(1); }
  else if (event.key === 'ArrowUp') { event.preventDefault(); paletteStep(-1); }
  else if (event.key === 'Enter') {
    event.preventDefault();
    const host = $('command-palette-results');
    const buttons = host ? [...host.querySelectorAll('.palette-item')] : [];
    const target = buttons[paletteSelected] || buttons[0];
    if (target) target.click();
  }
});
$('command-palette')?.addEventListener('click', (event) => {
  if (event.target.id === 'command-palette') closeCommandPalette();
});
document.addEventListener('keydown', (event) => {
  const palette = $('command-palette');
  const isOpen = palette && !palette.hidden;
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault();
    if (isOpen) closeCommandPalette(); else openCommandPalette();
  } else if (event.key === 'Escape' && isOpen) {
    closeCommandPalette();
  }
});
// v52: Ctrl+/ ayuda de atajos · '/' abre la paleta sin escribir · clic en trazas y en ? ATAJOS.
function setShortcutsOpen(open) {
  const el = document.querySelector('.shortcuts-overlay');
  if (el) el.hidden = !open;
}
document.addEventListener('keydown', (event) => {
  const target = event.target;
  const typing = Boolean(target && (/^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName || '') || target.isContentEditable));
  const shortcuts = document.querySelector('.shortcuts-overlay');
  if ((event.ctrlKey || event.metaKey) && event.key === '/') {
    event.preventDefault();
    setShortcutsOpen(Boolean(shortcuts && shortcuts.hidden));
  } else if (event.key === 'Escape') {
    setShortcutsOpen(false);
  } else if (event.key === '/' && !typing && !event.ctrlKey && !event.metaKey && !event.altKey && (!shortcuts || shortcuts.hidden)) {
    const palette = $('command-palette');
    if (!palette || palette.hidden) { event.preventDefault(); openCommandPalette(); }
  }
});
document.addEventListener('click', (event) => {
  if (event.target.closest('.shortcuts-open-btn')) { setShortcutsOpen(true); return; }
  if (event.target.closest('.shortcuts-close') || (event.target.classList && event.target.classList.contains('shortcuts-overlay'))) { setShortcutsOpen(false); return; }
  const trace = event.target.closest('.inline-tool-trace');
  if (trace) trace.classList.toggle('collapsed');
});
// v53: historial del composer estilo shell (↑/↓) y Ctrl+L limpia la conversación visible.
const composerHistory = [];
let composerHistoryIndex = -1;
document.addEventListener('keydown', (event) => {
  const input = $('user-input');
  if (!input || event.target !== input) return;
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'l') {
    event.preventDefault();
    if (window.confirm('¿Borrar la conversación visible? (la memoria y el registro no se tocan)')) {
      const box = $('chat-container');
      if (box) box.innerHTML = '';
    }
    return;
  }
  if (event.key === 'Enter' && !event.shiftKey) {
    const value = input.value.trim();
    if (value && composerHistory[composerHistory.length - 1] !== value) composerHistory.push(value);
    composerHistoryIndex = -1;
    return;
  }
  if (event.key === 'ArrowUp' && composerHistory.length) {
    event.preventDefault();
    composerHistoryIndex = composerHistoryIndex < 0 ? composerHistory.length - 1 : Math.max(0, composerHistoryIndex - 1);
    input.value = composerHistory[composerHistoryIndex];
  } else if (event.key === 'ArrowDown' && composerHistoryIndex >= 0) {
    event.preventDefault();
    composerHistoryIndex += 1;
    if (composerHistoryIndex < composerHistory.length) {
      input.value = composerHistory[composerHistoryIndex];
    } else {
      input.value = '';
      composerHistoryIndex = -1;
    }
  }
});
// Badge vivo del motor de lenguaje: refleja Ollama/conectividad real (v32)
async function refreshBackendBadge() {
  if (document.hidden) return;
  const badge = $('backend-badge'); if (!badge) return;
  try {
    const data = await api('/api/connectivity');
    const online = Boolean(data.llm_configured && data.online);
    badge.textContent = data.llm_configured
      ? (online ? 'MODELO EN LÍNEA' : 'SIN CONEXIÓN · LOCAL')
      : 'MODO LOCAL · SIN MODELO';
    badge.classList.toggle('badge-online', online);
    badge.classList.toggle('badge-local', !online);
    badge.title = data.reason ? `Motor de lenguaje: ${data.reason}` : 'Estado del motor de lenguaje';
  } catch (error) {
    badge.textContent = 'ESTADO SIN CONEXIÓN';
    badge.classList.remove('badge-online');
  }
}
refreshBackendBadge();
setInterval(refreshBackendBadge, 20000);
// Ctrl+Enter ejecuta la herramienta sin salir del editor de argumentos (v32)
$('skill-runner-args')?.addEventListener('keydown', (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') {
    event.preventDefault();
    $('btn-skill-runner')?.click();
  }
});

if ($('toggle-auto-speak')) $('toggle-auto-speak').checked = autoSpeak;
if ($('toggle-notifications')) $('toggle-notifications').checked = notificationsEnabled;
populateSpeechVoices();
if ('speechSynthesis' in window) window.speechSynthesis.addEventListener('voiceschanged', populateSpeechVoices);
$('voice-select')?.addEventListener('change', (event) => {
  selectedVoiceURI = event.currentTarget.value;
  writeLocalSetting('jarvis_voice_uri', selectedVoiceURI);
  logActivity(selectedVoiceURI ? 'Voz de salida actualizada.' : 'Se usará la voz predeterminada del sistema.');
});
$('toggle-notifications')?.addEventListener('change', async () => {
  const toggle = $('toggle-notifications');
  if (!toggle.checked) {
    notificationsEnabled = false;
    writeLocalSetting('jarvis_notifications', 'false');
    logActivity('Avisos en segundo plano desactivados.');
    return;
  }
  if (!('Notification' in window)) {
    toggle.checked = false;
    logActivity('Este navegador no admite notificaciones de escritorio.', true);
    return;
  }
  try {
    const permission = Notification.permission === 'granted' ? 'granted' : await Notification.requestPermission();
    notificationsEnabled = permission === 'granted';
    toggle.checked = notificationsEnabled;
    writeLocalSetting('jarvis_notifications', notificationsEnabled);
    logActivity(notificationsEnabled ? 'Avisos en segundo plano activados.' : 'Permiso de notificaciones no concedido.');
  } catch (error) {
    notificationsEnabled = false; toggle.checked = false;
    writeLocalSetting('jarvis_notifications', 'false');
    logActivity(`No se pudieron activar los avisos: ${error.message}`, true);
  }
});
$('toggle-auto-speak')?.addEventListener('change', () => {
  autoSpeak = $('toggle-auto-speak').checked;
  writeLocalSetting('jarvis_auto_speak', autoSpeak);
  logActivity(autoSpeak ? 'Respuesta hablada activada.' : 'Respuesta hablada desactivada.');
  if (!autoSpeak) stopSpeech();
});
$('btn-stop-speech')?.addEventListener('click', stopSpeech);

async function startVoiceInput() {
  if ($('voice-input-mode')?.value === 'local') {
    if (mediaRecorder && mediaRecorder.state === 'recording') {
      if (localRecordingTimer) clearTimeout(localRecordingTimer);
      mediaRecorder.stop();
      $('voice-state').textContent = 'VOZ: PROCESANDO AUDIO LOCAL…';
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      logActivity('Este navegador no admite grabación local de audio.', true);
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      recordedChunks = [];
      mediaRecorder = new MediaRecorder(stream);
      mediaRecorder.ondataavailable = (event) => { if (event.data.size) recordedChunks.push(event.data); };
      mediaRecorder.onstop = async () => {
        stream.getTracks().forEach((track) => track.stop());
        try {
          const blob = new Blob(recordedChunks, { type: mediaRecorder.mimeType || 'audio/webm' });
          if (blob.size > 15 * 1024 * 1024) throw new Error('El audio supera 15 MB.');
          const encoded = await new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => resolve(String(reader.result).split(',')[1] || '');
            reader.onerror = () => reject(new Error('No se pudo leer el audio grabado.'));
            reader.readAsDataURL(blob);
          });
          const data = await api('/api/voice/transcribe', {
            method: 'POST', body: JSON.stringify({ audio_base64: encoded, language: 'es' }),
          });
          if (!data.text) throw new Error('Whisper no detectó voz inteligible.');
          $('user-input').value = data.text;
          speakNextResponse = true;
          $('voice-state').textContent = 'VOZ: TRANSCRIPCIÓN LOCAL LISTA';
          sendMessage(true);
        } catch (error) {
          $('voice-state').textContent = 'VOZ: ERROR LOCAL';
          logActivity(`Transcripción local no disponible: ${error.message}`, true);
        } finally {
          mediaRecorder = null; recordedChunks = [];
          if (localRecordingTimer) clearTimeout(localRecordingTimer);
          localRecordingTimer = null;
          $('btn-voice').classList.remove('listening');
        }
      };
      mediaRecorder.start(250);
      localRecordingTimer = setTimeout(() => {
        if (mediaRecorder && mediaRecorder.state === 'recording') {
          $('voice-state').textContent = 'VOZ: LÍMITE DE 60 S · PROCESANDO…';
          mediaRecorder.stop();
        }
      }, 60000);
      $('voice-state').textContent = 'VOZ: GRABANDO LOCAL · PULSA PARA TERMINAR';
      $('btn-voice').classList.add('listening');
      logActivity('Grabación local iniciada por el usuario. Pulsa de nuevo para transcribir.');
    } catch (error) {
      $('voice-state').textContent = 'VOZ: MICRÓFONO BLOQUEADO';
      logActivity(`No se pudo activar el micrófono: ${error.message}`, true);
    }
    return;
  }
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Recognition) {
    $('voice-state').textContent = 'VOZ: NO DISPONIBLE';
    logActivity('El navegador no ofrece reconocimiento de voz. Usa Chrome o Edge actualizado.', true);
    return;
  }
  if (recognition) {
    try { recognition.stop(); } catch { /* no-op */ }
    recognition = null;
    return;
  }
  recognition = new Recognition();
  recognition.lang = 'es-PE';
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;
  recognition.onstart = () => {
    $('voice-state').textContent = 'VOZ: ESCUCHANDO…';
    $('btn-voice').classList.add('listening');
    logActivity('Micrófono activado por solicitud del usuario.');
  };
  recognition.onresult = (event) => {
    const transcript = event.results?.[0]?.[0]?.transcript || '';
    $('user-input').value = transcript;
    speakNextResponse = true;
    sendMessage(true);
  };
  recognition.onerror = (event) => {
    $('voice-state').textContent = `VOZ: ${event.error || 'ERROR'}`;
    logActivity(`Reconocimiento de voz: ${event.error || 'error desconocido'}`, true);
  };
  recognition.onend = () => {
    $('voice-state').textContent = 'VOZ: EN ESPERA';
    $('btn-voice').classList.remove('listening');
    recognition = null;
  };
  try { recognition.start(); }
  catch (error) { logActivity(`No se pudo iniciar el micrófono: ${error.message}`, true); }
}

// Navegación entre paneles.
document.querySelectorAll('.nav-tab').forEach((button) => {
  button.addEventListener('click', () => {
    document.querySelectorAll('.nav-tab').forEach((item) => item.classList.remove('active'));
    document.querySelectorAll('.view').forEach((view) => view.classList.remove('active-view'));
    button.classList.add('active');
    const targetView = document.getElementById(button.dataset.view || '');
    if (targetView) targetView.classList.add('active-view');
    window.scrollTo({ top: 0, behavior: 'smooth' });
    if (button.dataset.view) writeLocalSetting('jarvis_active_view', button.dataset.view);
    if (button.dataset.view === 'workspace-view') loadWorkspace();
    if (button.dataset.view === 'skills-view') loadSkills();
    if (button.dataset.view === 'tasks-view') loadTasks();
    if (button.dataset.view === 'memory-view') { loadMemory(); loadAdaptiveTraining(); loadSessions(); }
    if (button.dataset.view === 'automation-view') { loadReminders(); loadNotifications(); }
    if (button.dataset.view === 'knowledge-view') loadKnowledge();
    if (button.dataset.view === 'workflows-view') { loadWorkflows(); loadWorkflowRuns(); }
    if (button.dataset.view === 'settings-view') { loadStatus(); loadDesktopRegions(); loadObserverStatus(); loadSelfStatus(); }  // v42
    if (button.dataset.view === 'evolution-view') loadEvolutionProposals();
  });
});

// v32: restaura la última pestaña (y el laboratorio abierto) al recargar.
(function restoreActiveView() {
  try {
    const savedView = readLocalSetting('jarvis_active_view', '');
    if (savedView && savedView !== 'chat-view') {
      document.querySelector(`[data-view="${savedView}"]`)?.click();
    }
    const savedLab = readLocalSetting('jarvis_active_lab', '');
    if (savedLab && LAB_INFO[savedLab]) openLab(savedLab, { silent: true });
  } catch (error) { /* almacenamiento no disponible: vista por defecto */ }
})();

let activeWorkspaceProjectId = null;

function makeWorkspaceRow(titleText, detailText = '') {
  const row = document.createElement('div'); row.className = 'project-row';
  const main = document.createElement('div'); main.className = 'project-row-main';
  const title = document.createElement('b'); title.textContent = titleText;
  const detail = document.createElement('small'); detail.textContent = detailText;
  main.append(title, detail); row.append(main); return row;
}

async function loadWorkspace() {
  await Promise.all([loadProjects(), loadPcApps(), loadMediaStatus(), loadBackgroundVoiceStatus(), loadVoiceProfiles(), loadMrPuzzlesVoiceStatus(), loadWorkspaceUploads(), loadProjectTemplates()]);
}

async function loadProjects() {
  const target = $('project-list'); if (!target) return;
  try {
    const data = await api('/api/projects'); target.replaceChildren();
    if (!data.projects.length) { emptyRow(target, 'Todavía no hay proyectos. Crea el primero arriba.'); return; }
    data.projects.forEach((project) => {
      const button = document.createElement('button'); button.className = 'project-select-row';
      button.classList.toggle('selected', project.id === activeWorkspaceProjectId);
      const name = document.createElement('b'); name.textContent = project.name;
      const meta = document.createElement('small'); meta.textContent = `${project.status.toUpperCase()} · ${project.tags.join(' · ') || 'Sin etiquetas'}`;
      button.append(name, meta); button.addEventListener('click', () => selectWorkspaceProject(project.id));
      target.appendChild(button);
    });
    if (activeWorkspaceProjectId && data.projects.some((p) => p.id === activeWorkspaceProjectId)) {
      await selectWorkspaceProject(activeWorkspaceProjectId, false);
    } else if (data.projects.length) await selectWorkspaceProject(data.projects[0].id, false);
  } catch (error) { target.textContent = `No se pudieron cargar proyectos: ${error.message}`; }
}

async function selectWorkspaceProject(projectId, refreshList = true) {
  try {
    const data = await api(`/api/projects/${encodeURIComponent(projectId)}`);
    const project = data.project; activeWorkspaceProjectId = project.id;
    $('project-detail')?.classList.add('hidden'); $('project-work-area')?.classList.remove('hidden');
    $('active-project-name').textContent = project.name;
    $('active-project-goal').textContent = project.goal || 'Sin objetivo definido.';
    $('active-project-status').value = project.status;
    const tasks = $('project-task-list'); tasks.replaceChildren();
    if (!project.tasks.length) emptyRow(tasks, 'Sin tareas. Añade el primer hito.');
    project.tasks.forEach((task) => {
      const row = makeWorkspaceRow(task.title, `${task.priority.toUpperCase()} · ${task.status.toUpperCase()}${task.description ? ` · ${task.description}` : ''}`);
      const select = document.createElement('select');
      [['todo','PENDIENTE'],['doing','EN CURSO'],['blocked','BLOQUEADA'],['done','HECHA']].forEach(([value,label]) => { const option = document.createElement('option'); option.value=value; option.textContent=label; select.appendChild(option); });
      select.value = task.status;
      select.addEventListener('change', async () => { try { await api(`/api/projects/${project.id}/tasks/${task.id}`, { method: 'PATCH', body: JSON.stringify({ status: select.value }) }); await selectWorkspaceProject(project.id, false); } catch (error) { logActivity(`No se pudo actualizar la tarea: ${error.message}`, true); } });
      row.appendChild(select); tasks.appendChild(row);
    });
    const artifacts = $('project-artifact-list'); artifacts.replaceChildren();
    if (!project.artifacts.length) emptyRow(artifacts, 'Todavía no hay entregables generados.');
    project.artifacts.forEach((artifact) => {
      const row = makeWorkspaceRow(artifact.filename, `${artifact.artifact_type.toUpperCase()} · ${(artifact.size_bytes / 1024).toFixed(1)} KB`);
      const link = document.createElement('a'); link.className = 'mini-button'; link.href = `/api/projects/${project.id}/artifacts/${encodeURIComponent(artifact.filename)}/download`; link.textContent = 'DESCARGAR';
      row.appendChild(link); artifacts.appendChild(row);
    });
    if (refreshList) await loadProjects();
  } catch (error) { logActivity(`No se pudo abrir el proyecto: ${error.message}`, true); }
}

async function loadProjectTemplates() {
  const select = $('project-template-select'); if (!select) return;
  try {
    const data = await api('/api/project-templates'); select.replaceChildren();
    data.templates.forEach((item) => { const option = document.createElement('option'); option.value = item.id; option.textContent = `${item.name} — ${item.description}`; select.appendChild(option); });
  } catch (error) { select.innerHTML = '<option value="">No se pudieron cargar plantillas</option>'; }
}

let latestCreatorPlan = null;
async function loadCreatorStudioCatalog() {
  try {
    const data = await api('/api/studios');
    const studios = Array.isArray(data.studios) ? data.studios : [];
    const select = $('studio-select');
    if (select && studios.length) {
      [...select.options].forEach((option) => {
        const item = studios.find((studio) => studio.id === option.value);
        if (item) option.title = item.description || item.subtitle || '';
      });
    }
  } catch (error) {
    $('studio-plan-status') && ($('studio-plan-status').textContent = `Catálogo no disponible: ${error.message}`);
  }
}

function formatCreatorPlan(plan) {
  const lines = [
    `${plan.name || plan.studio} · ${String(plan.scope || 'standard').toUpperCase()}`,
    `OBJETIVO: ${plan.goal || ''}`,
    `PLATAFORMA: ${plan.platform || 'Por decidir'} · TECNOLOGÍA: ${plan.engine || 'Por decidir'}`,
    `PLANTILLA RECOMENDADA: ${plan.recommended_template || 'Por decidir'}`,
    '', 'ETAPAS:'
  ];
  (plan.workflow || []).forEach((item, index) => lines.push(`${index + 1}. ${item.name} [${item.id}]${item.depends_on?.length ? ` · depende de ${item.depends_on.join(', ')}` : ''}
   Aceptación: ${item.acceptance || 'Entregable verificable'}`));
  lines.push('', 'ENTREGABLES:', ...(plan.deliverables || []).map((item) => `• ${item}`));
  lines.push('', 'HERRAMIENTAS RECOMENDADAS:', ...(plan.recommended_tools || []).map((item) => `• ${item}`));
  lines.push('', 'CONTROL DE CALIDAD:', ...(plan.quality_gates || []).map((item) => `• ${item}`));
  if (Array.isArray(plan.warnings) && plan.warnings.length) lines.push('', 'NOTAS:', ...plan.warnings.map((item) => `• ${item}`));
  lines.push('', `SIGUIENTE PASO: ${plan.next_step || 'Crear o seleccionar un proyecto.'}`);
  return lines.join('\n');
}

$('btn-studio-plan')?.addEventListener('click', async () => {
  const goal = String($('studio-goal')?.value || '').trim();
  if (!goal) { $('studio-plan-status').textContent = 'Describe primero qué quieres crear.'; $('studio-goal')?.focus(); return; }
  const button = $('btn-studio-plan'); button.disabled = true; button.textContent = 'DISEÑANDO PLAN…';
  $('studio-plan-status').textContent = 'Analizando objetivo, alcance, plataforma y entregables…';
  if (window.JHFace) window.JHFace.phase('structured_planning', 'DISEÑANDO UN PLAN DE PRODUCCIÓN');
  try {
    const response = await api('/api/studios/plan', { method: 'POST', body: JSON.stringify({
      studio: $('studio-select').value, goal, platform: $('studio-platform').value.trim(),
      engine: $('studio-engine').value.trim(), scope: $('studio-scope').value,
    }) });
    latestCreatorPlan = response.plan;
    $('studio-plan-output').textContent = formatCreatorPlan(latestCreatorPlan);
    $('btn-studio-use-plan').disabled = false;
    $('studio-plan-status').textContent = `PLAN PREPARADO · ${latestCreatorPlan.workflow?.length || 0} ETAPAS · NO SE HAN CREADO ARCHIVOS`;
    const template = $('project-template-select');
    if (template && [...template.options].some((option) => option.value === latestCreatorPlan.recommended_template)) {
      template.value = latestCreatorPlan.recommended_template;
    }
    if (window.JHFace) window.JHFace.set('scheming', 'EL PLAN DE PRODUCCIÓN ESTÁ PREPARADO');
    logActivity(`Plan ${latestCreatorPlan.name || latestCreatorPlan.studio} preparado con ${latestCreatorPlan.workflow?.length || 0} etapas.`);
  } catch (error) {
    latestCreatorPlan = null; $('btn-studio-use-plan').disabled = true;
    $('studio-plan-status').textContent = `No se pudo preparar el plan: ${error.message}`;
    $('studio-plan-output').textContent = 'Corrige los datos o inténtalo de nuevo.';
    if (window.JHFace) window.JHFace.set('concerned', 'NO SE PUDO GENERAR EL PLAN');
  } finally { button.disabled = false; button.textContent = 'DISEÑAR PLAN DE PRODUCCIÓN'; }
});
$('btn-studio-use-plan')?.addEventListener('click', () => {
  if (!latestCreatorPlan) return;
  const prompt = `Continúa con este plan de producción. No te limites a repetirlo: inspecciona el proyecto activo, identifica qué archivos existen, crea o modifica solo lo necesario mediante las herramientas disponibles, prueba cada etapa y comunica los bloqueos. No afirmes que ejecutaste algo que no hayas ejecutado.\n\n${formatCreatorPlan(latestCreatorPlan)}`;
  $('user-input').value = prompt.slice(0, 11000);
  document.querySelector('[data-view="chat-view"]')?.click();
  $('user-input')?.focus();
  logActivity('Plan de producción transferido al chat; listo para revisar y enviar.');
});

async function refreshFaceAssetManager() {
  const status = $('face-assets-status');
  try {
    const result = await window.JHFace?.loadOriginalAssets(true);
    const manifest = result?.manifest;
    const assets = manifest?.assets && typeof manifest.assets === 'object' ? manifest.assets : {};
    const select = $('face-map-asset');
    if (select) {
      select.replaceChildren();
      Object.keys(assets).sort().forEach((key) => {
        const option = document.createElement('option'); option.value = key;
        option.textContent = `${key} · ${Math.round(Number(assets[key].size_bytes || 0) / 1024)} KB`;
        select.appendChild(option);
      });
      if (!Object.keys(assets).length) {
        const option = document.createElement('option'); option.value = ''; option.textContent = 'Importa primero una imagen'; select.appendChild(option);
      }
    }
    if (status) status.textContent = Object.keys(assets).length ? `${Object.keys(assets).length} SPRITES LOCALES · LISTOS PARA ASIGNAR` : 'ALTERNATIVA CSS ACTIVA · SIN SPRITES IMPORTADOS';
    return manifest;
  } catch (error) {
    if (status) status.textContent = `CATÁLOGO NO DISPONIBLE: ${error.message}`;
    return null;
  }
}
$('btn-import-face-assets')?.addEventListener('click', async () => {
  const files = [...($('face-asset-files')?.files || [])];
  if (!files.length) { $('face-assets-status').textContent = 'Selecciona uno o varios archivos PNG, JPG o WebP.'; return; }
  let imported = 0; const errors = [];
  for (const file of files.slice(0, 40)) {
    const stem = file.name.replace(/\.[^.]+$/, '').toLowerCase().replace(/[^a-z0-9_-]/g, '').slice(0, 64);
    if (!stem || !['image/png','image/jpeg','image/webp'].includes(file.type)) { errors.push(`${file.name}: formato o nombre no admitido`); continue; }
    try {
      await api(`/api/face-assets/${encodeURIComponent(stem)}`, { method: 'PUT', headers: { 'Content-Type': file.type }, body: file });
      imported += 1;
    } catch (error) { errors.push(`${file.name}: ${error.message}`); }
  }
  $('face-assets-status').textContent = `${imported} IMPORTADAS${errors.length ? ` · ${errors.length} ERROR(ES)` : ''}`;
  await refreshFaceAssetManager();
  if ($('face-asset-files')) $('face-asset-files').value = '';
  logActivity(`Sprites faciales importados: ${imported}/${files.length}.`, errors.length > 0);
});
$('btn-map-face-asset')?.addEventListener('click', async () => {
  const state = $('face-map-state')?.value; const asset = $('face-map-asset')?.value;
  if (!state || !asset) { $('face-assets-status').textContent = 'Selecciona un estado y un sprite importado.'; return; }
  try {
    await api(`/api/face-assets/state-map/${encodeURIComponent(state)}`, { method: 'PUT', body: JSON.stringify({ asset }) });
    await refreshFaceAssetManager();
    window.JHFace?.set(state, 'SPRITE ORIGINAL ASIGNADO AL ESTADO');
    $('face-assets-status').textContent = `${asset.toUpperCase()} → ${state.toUpperCase()}`;
    logActivity(`Sprite ${asset} asignado a la expresión ${state}.`);
  } catch (error) { $('face-assets-status').textContent = `Error de asignación: ${error.message}`; }
});

$('btn-apply-project-template')?.addEventListener('click', async () => {
  if (!activeWorkspaceProjectId) { logActivity('Selecciona primero un proyecto.', true); return; }
  const templateId = $('project-template-select')?.value; if (!templateId) return;
  if (!confirm('Crear los archivos iniciales de esta plantilla dentro del proyecto?')) return;
  try {
    const data = await api(`/api/projects/${activeWorkspaceProjectId}/templates`, { method: 'POST', body: JSON.stringify({ template_id: templateId }) });
    const result = data.template; $('project-template-result').textContent = `CREADA: ${result.name}\n${result.files.join('\n')}\nExporta el proyecto ZIP para descargar todos los archivos.`;
    logActivity(`Plantilla creada: ${result.name}.`);
  } catch (error) { $('project-template-result').textContent = error.message; logActivity(`No se pudo aplicar la plantilla: ${error.message}`, true); }
});

$('btn-audit-game')?.addEventListener('click', async () => {
  if (!activeWorkspaceProjectId) { logActivity('Selecciona primero un proyecto.', true); return; }
  const status = $('game-audit-status'); const output = $('project-template-result');
  if (status) status.textContent = 'ANALIZANDO ARCHIVOS DE JUEGO…';
  try {
    const payload = await api(`/api/projects/${encodeURIComponent(activeWorkspaceProjectId)}/game-audit`);
    const audit = payload.audit || {};
    const findings = Array.isArray(audit.findings) ? audit.findings : [];
    const lines = [`AUDITORÍA ESTÁTICA · NOTA ${audit.average_score ?? 'N/D'} · ${audit.grade || 'N/D'}`,
      `Archivos revisados: ${audit.files_scanned || 0} · Incidencias: ${audit.finding_count || 0}`,
      ...findings.slice(0, 24).map((item) => `[${String(item.severity || 'info').toUpperCase()}] ${item.file || 'archivo'} · ${item.message} → ${item.recommendation}`),
      ...(audit.truncated ? ['El análisis alcanzó el límite de archivos/tamaño; revisa el resto por partes.'] : []),
      'No se ejecutó el código. Prueba el juego en su motor para comprobar la jugabilidad.'];
    if (output) output.textContent = lines.join('\n');
    if (status) status.textContent = audit.files_scanned ? `${audit.files_scanned} ARCHIVOS · ${audit.finding_count || 0} INCIDENCIAS` : 'NO SE ENCONTRÓ CÓDIGO DE JUEGO COMPATIBLE';
    logActivity(`Auditoría del juego: ${audit.files_scanned || 0} archivos · ${audit.finding_count || 0} incidencias.`);
  } catch (error) {
    if (status) status.textContent = `ERROR: ${error.message}`;
    logActivity(`No se pudo auditar el juego: ${error.message}`, true);
  }
});

$('btn-create-project')?.addEventListener('click', async () => {
  const name = $('project-name').value.trim(), goal = $('project-goal').value.trim();
  if (!name) { logActivity('Escribe un nombre para el proyecto.', true); return; }
  try {
    const result = await api('/api/projects', { method: 'POST', body: JSON.stringify({ name, goal, tags: [] }) });
    $('project-name').value = ''; $('project-goal').value = '';
    activeWorkspaceProjectId = result.project.id; await loadProjects(); logActivity(`Proyecto creado: ${result.project.name}.`);
  } catch (error) { logActivity(`No se pudo crear el proyecto: ${error.message}`, true); }
});
$('btn-import-project')?.addEventListener('click', () => $('project-import-input')?.click());
$('project-import-input')?.addEventListener('change', async () => {
  const file = $('project-import-input').files?.[0]; if (!file) return;
  if (file.size > 15 * 1024 * 1024) { logActivity('El ZIP del proyecto no puede superar 15 MB.', true); return; }
  const name = file.name.replace(/\.zip$/i, '').slice(0, 100) || 'Proyecto importado';
  if (!confirm(`Importar “${name}” como archivos inertes. Ningún archivo se ejecutará. ¿Continuar?`)) return;
  try {
    const data = await api(`/api/projects/import?name=${encodeURIComponent(name)}&goal=${encodeURIComponent('Proyecto importado desde ZIP')}`, {
      method: 'POST', headers: { 'Content-Type': 'application/zip' }, body: await file.arrayBuffer(),
    });
    activeWorkspaceProjectId = data.project.id; await loadProjects(); logActivity(`Proyecto importado: ${data.project.name}.`);
  } catch (error) { logActivity(`No se pudo importar el ZIP: ${error.message}`, true); }
  finally { $('project-import-input').value = ''; }
});
$('btn-refresh-projects')?.addEventListener('click', loadProjects);
$('active-project-status')?.addEventListener('change', async () => {
  if (!activeWorkspaceProjectId) return;
  try { await api(`/api/projects/${activeWorkspaceProjectId}`, { method: 'PATCH', body: JSON.stringify({ status: $('active-project-status').value }) }); logActivity('Estado del proyecto actualizado.'); await selectWorkspaceProject(activeWorkspaceProjectId, false); }
  catch (error) { logActivity(`No se pudo actualizar el proyecto: ${error.message}`, true); }
});
$('btn-add-project-task')?.addEventListener('click', async () => {
  if (!activeWorkspaceProjectId) return;
  const title = $('project-task-title').value.trim(); if (!title) return;
  try { await api(`/api/projects/${activeWorkspaceProjectId}/tasks`, { method: 'POST', body: JSON.stringify({ title, priority: $('project-task-priority').value }) }); $('project-task-title').value = ''; await selectWorkspaceProject(activeWorkspaceProjectId, false); logActivity('Hito añadido al proyecto.'); }
  catch (error) { logActivity(`No se pudo añadir la tarea: ${error.message}`, true); }
});
$('btn-create-artifact')?.addEventListener('click', async () => {
  if (!activeWorkspaceProjectId) { logActivity('Selecciona primero un proyecto.', true); return; }
  const format = $('artifact-format').value, title = $('artifact-title').value.trim(), content = $('artifact-content').value;
  let rows;
  if (['csv','xlsx'].includes(format)) {
    try { rows = JSON.parse($('artifact-rows').value || '[]'); } catch (error) { logActivity(`Los datos JSON no son válidos: ${error.message}`, true); return; }
    if (!Array.isArray(rows)) { logActivity('Los datos deben ser una matriz de filas.', true); return; }
  }
  try {
    const result = await api(`/api/projects/${activeWorkspaceProjectId}/artifacts`, { method: 'POST', body: JSON.stringify({ format, title, content, rows }) });
    logActivity(`Entregable creado: ${result.artifact.filename}.`); $('artifact-title').value = ''; await selectWorkspaceProject(activeWorkspaceProjectId, false);
  } catch (error) { logActivity(`No se pudo generar el entregable: ${error.message}`, true); }
});
$('btn-export-project')?.addEventListener('click', () => {
  if (!activeWorkspaceProjectId) return;
  window.location.assign(`/api/projects/${activeWorkspaceProjectId}/export`);
});

async function loadPcApps() {
  const target = $('pc-app-list'); if (!target) return;
  try {
    const data = await api('/api/system/apps'); target.replaceChildren();
    const state = document.createElement('div'); state.className = 'capability-state'; state.textContent = data.enabled ? 'PC CONTROL HABILITADO' : 'PC CONTROL DESHABILITADO EN CONFIGURACIÓN'; target.appendChild(state);
    data.applications.forEach((app) => {
      const row = makeWorkspaceRow(app.label, `${app.id} · ${app.available ? 'DISPONIBLE' : 'NO ENCONTRADA'}`);
      const button = document.createElement('button'); button.className = 'mini-button'; button.textContent = 'ABRIR'; button.disabled = !data.enabled || !app.available;
      button.addEventListener('click', async () => { if (!confirm(`¿Abrir ${app.label}?`)) return; try { const result = await api(`/api/system/apps/${encodeURIComponent(app.id)}/launch`, { method: 'POST', body: '{}' }); $('pc-control-status').textContent = JSON.stringify(result, null, 2); } catch (error) { $('pc-control-status').textContent = error.message; } });
      row.appendChild(button); target.appendChild(row);
    });
    if (!data.applications.length) emptyRow(target, 'No hay aplicaciones configuradas en la lista permitida.');
  } catch (error) { target.textContent = error.message; }
}
$('btn-open-pc-url')?.addEventListener('click', async () => {
  const url = $('pc-open-url').value.trim(); if (!url) return;
  if (!confirm('¿Abrir esta dirección en el navegador predeterminado?')) return;
  try { const result = await api('/api/system/open-url', { method: 'POST', body: JSON.stringify({ url }) }); $('pc-control-status').textContent = JSON.stringify(result, null, 2); }
  catch (error) { $('pc-control-status').textContent = error.message; logActivity(`No se pudo abrir la dirección: ${error.message}`, true); }
});

async function loadMediaStatus() {
  try { const data = await api('/api/media/status'); $('media-status').textContent = `FFmpeg: ${data.ffmpeg ? 'DISPONIBLE' : 'NO INSTALADO'} · ffprobe: ${data.ffprobe ? 'DISPONIBLE' : 'NO INSTALADO'}\nFormatos: ${data.output_formats.join(', ')}`; }
  catch (error) { $('media-status').textContent = error.message; }
}
async function loadWorkspaceUploads() {
  const target = $('workspace-upload-list'); if (!target) return;
  try {
    const data = await api('/api/files/uploads'); target.replaceChildren();
    if (!data.files.length) { emptyRow(target, 'Todavía no has importado archivos.'); return; }
    data.files.forEach((file) => {
      const row = makeWorkspaceRow(file.filename, `${file.extension.toUpperCase()} · ${(file.size_bytes / 1024).toFixed(1)} KB`);
      const link = document.createElement('a'); link.className = 'mini-button';
      link.href = `/api/files/uploads/${encodeURIComponent(file.filename)}/download`; link.textContent = 'EXPORTAR';
      row.appendChild(link); target.appendChild(row);
    });
  } catch (error) { target.textContent = `No se pudo leer la biblioteca: ${error.message}`; }
}

$('btn-upload-media')?.addEventListener('click', async () => $('media-upload-input')?.click());
$('media-upload-input')?.addEventListener('change', async () => {
  const file = $('media-upload-input').files?.[0]; if (!file) return;
  if (file.size > 30 * 1024 * 1024) { logActivity('El archivo importado no puede superar 30 MB.', true); return; }
  try {
    const result = await api(`/api/files/upload?filename=${encodeURIComponent(file.name)}`, {
      method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: await file.arrayBuffer(),
    });
    $('media-filename').value = result.filename;
    $('media-status').textContent = `${result.status.toUpperCase()} · ${result.filename} · ${result.size_bytes} bytes · SHA-256 ${result.sha256}`;
    await loadWorkspaceUploads();
    logActivity(`Archivo importado al workspace: ${result.filename}.`);
  } catch (error) { $('media-status').textContent = error.message; logActivity(`No se pudo importar el archivo: ${error.message}`, true); }
  finally { $('media-upload-input').value = ''; }
});
$('btn-inspect-apk')?.addEventListener('click', async () => {
  const filename = $('media-filename').value.trim(); if (!filename.toLowerCase().endsWith('.apk')) { $('media-status').textContent = 'Selecciona o importa primero un archivo .apk.'; return; }
  try { const data = await api(`/api/packages/apk/inspect?filename=${encodeURIComponent(filename)}`, { method: 'POST', body: '{}' }); $('media-status').textContent = JSON.stringify(data.inspection, null, 2); }
  catch (error) { $('media-status').textContent = error.message; }
});
$('btn-inspect-media')?.addEventListener('click', async () => {
  const filename = $('media-filename').value.trim(); if (!filename) return;
  try { const result = await api('/api/media/inspect', { method: 'POST', body: JSON.stringify({ filename }) }); $('media-status').textContent = JSON.stringify(result.media, null, 2); }
  catch (error) { $('media-status').textContent = error.message; }
});
$('btn-convert-media')?.addEventListener('click', async () => {
  const filename = $('media-filename').value.trim(); if (!filename) return;
  if (!confirm(`¿Convertir ${filename}? Puede tardar y crear un archivo nuevo.`)) return;
  try { const result = await api('/api/media/convert', { method: 'POST', body: JSON.stringify({ filename, output_format: $('media-output-format').value }) });
    $('media-status').replaceChildren(); $('media-status').append(document.createTextNode(`${result.media.filename} · ${result.media.size_bytes} bytes `));
    const link = document.createElement('a'); link.href = result.media.download_path; link.textContent = 'DESCARGAR'; link.className = 'mini-button'; $('media-status').appendChild(link);
  } catch (error) { $('media-status').textContent = error.message; }
});
$('btn-extract-audio')?.addEventListener('click', async () => {
  const filename = $('media-filename').value.trim(); if (!filename) return;
  if (!confirm(`¿Extraer la pista de audio de ${filename} y crear un WAV?`)) return;
  try {
    const result = await api('/api/media/extract-audio', { method: 'POST', body: JSON.stringify({ filename }) });
    $('media-status').replaceChildren();
    $('media-status').append(document.createTextNode(`${result.media.filename} · ${result.media.size_bytes} bytes · WAV `));
    const link = document.createElement('a'); link.href = result.media.download_path; link.textContent = 'DESCARGAR AUDIO'; link.className = 'mini-button'; $('media-status').appendChild(link);
  } catch (error) { $('media-status').textContent = error.message; }
});

async function loadVoiceProfiles() {
  const target = $('voice-profile-select'); if (!target) return;
  try {
    const data = await api('/api/voice/profiles');
    target.replaceChildren();
    const empty = document.createElement('option'); empty.value = ''; empty.textContent = 'Sin perfiles registrados'; target.appendChild(empty);
    (data.profiles || []).forEach((profile) => {
      const option = document.createElement('option'); option.value = profile.id;
      option.textContent = `${profile.label} · ${profile.id}`; target.appendChild(option);
    });
    const status = data.status || {};
    const state = status.enabled ? (status.local_model_ready && status.engine_installed ? 'HABILITADO · MODELO LOCAL DISPONIBLE' : 'HABILITADO · FALTA MOTOR O MODELO LOCAL') : 'DESHABILITADO EN CONFIGURACIÓN';
    $('voice-profile-status').textContent = `${state}
Perfiles: ${(data.profiles || []).length}
${status.note || ''}`;
  } catch (error) { $('voice-profile-status').textContent = error.message; }
}
$('btn-register-voice-profile')?.addEventListener('click', async () => {
  const profile_id = $('voice-profile-id').value.trim();
  const label = $('voice-profile-label').value.trim();
  const sample_filename = $('voice-profile-sample').value.trim();
  const consent_confirmed = $('voice-profile-consent').checked === true;
  if (!consent_confirmed) { $('voice-profile-status').textContent = 'Debes confirmar que eres titular de la voz o tienes autorización expresa.'; return; }
  if (!profile_id || !label || !sample_filename) { $('voice-profile-status').textContent = 'Completa ID, nombre y archivo de muestra importado.'; return; }
  if (!confirm('Confirma que tienes derecho y permiso expreso para crear este perfil de voz. La confirmación quedará registrada.')) return;
  try {
    const data = await api('/api/voice/profiles', { method: 'POST', body: JSON.stringify({ profile_id, label, sample_filename, consent_confirmed: true }) });
    $('voice-profile-status').textContent = `Perfil registrado: ${data.label} · ${data.id}
Huella SHA-256: ${data.sample_sha256}`;
    $('voice-profile-consent').checked = false;
    await loadVoiceProfiles(); $('voice-profile-select').value = data.id;
  } catch (error) { $('voice-profile-status').textContent = error.message; }
});
$('btn-delete-voice-profile')?.addEventListener('click', async () => {
  const profile_id = $('voice-profile-select').value; if (!profile_id) return;
  if (!confirm(`¿Revocar el uso del perfil ${profile_id}? La muestra original importada no se eliminará.`)) return;
  try {
    const data = await api(`/api/voice/profiles/${encodeURIComponent(profile_id)}`, { method: 'DELETE', body: '{}' });
    $('voice-profile-status').textContent = `Perfil revocado: ${data.id}. La muestra original se conservó.`;
    $('voice-profile-player').removeAttribute('src'); $('voice-profile-player').load(); await loadVoiceProfiles();
  } catch (error) { $('voice-profile-status').textContent = error.message; }
});
$('btn-synthesize-voice-profile')?.addEventListener('click', async () => {
  const profile_id = $('voice-profile-select').value;
  const text = $('voice-profile-text').value.trim();
  const language = $('voice-profile-language').value;
  if (!profile_id || !text) { $('voice-profile-status').textContent = 'Selecciona un perfil autorizado y escribe el texto.'; return; }
  try {
    $('voice-profile-status').textContent = 'Generando audio local…';
    const data = await api('/api/voice/synthesize-profile', { method: 'POST', body: JSON.stringify({ profile_id, text, language }) });
    const binary = atob(data.audio_base64); const bytes = new Uint8Array(binary.length);
    for (let index = 0; index < binary.length; index += 1) bytes[index] = binary.charCodeAt(index);
    const previous = $('voice-profile-player').dataset.objectUrl;
    if (previous) URL.revokeObjectURL(previous);
    const url = URL.createObjectURL(new Blob([bytes], { type: data.mime_type || 'audio/wav' }));
    $('voice-profile-player').src = url; $('voice-profile-player').dataset.objectUrl = url;
    $('voice-profile-status').textContent = `Audio generado localmente · perfil ${data.profile_id}.`;
    await $('voice-profile-player').play().catch(() => {});
  } catch (error) { $('voice-profile-status').textContent = error.message; }
});

async function loadMrPuzzlesVoiceStatus() {
  const target = $('mr-puzzles-status');
  if (!target) return;
  try {
    const data = await api('/api/voice/mr-puzzles/status');
    const s = data.status || {};
    if (!s.enabled) {
      target.textContent = 'Desactivada en configuración. Actívala con voice.mr_puzzles.enabled: true (o MR_PUZZLES_VOICE_ENABLED=1) y coloca el motor RVC y tu .pth; guía en docs/V27_MR_PUZZLES_VOICE.md.';
    } else if (s.ready) {
      target.textContent = `Lista · TTS local: ${s.base_tts || '—'} · modelo RVC presente${s.index_present ? ' con índice' : ''}. El audio se genera en tu GPU y se reproduce aquí.`;
    } else {
      target.textContent = `Activada, pero falta: ${(s.missing || []).join('; ')}.`;
    }
  } catch (error) { target.textContent = error.message; }
}
$('btn-mr-puzzles-voice')?.addEventListener('click', async () => {
  const text = $('mr-puzzles-text')?.value.trim();
  if (!text) { $('mr-puzzles-status').textContent = 'Escribe primero el texto que la voz dirá.'; return; }
  const button = $('btn-mr-puzzles-voice');
  try {
    button.disabled = true;
    $('mr-puzzles-status').textContent = 'Generando voz local (TTS → RVC en tu GPU)… puede tardar según el texto.';
    const data = await api('/api/voice/mr-puzzles/synthesize', { method: 'POST', body: JSON.stringify({ text }) });
    $('mr-puzzles-player').src = data.url;
    $('mr-puzzles-status').textContent = 'Audio generado con el modelo RVC. Reprodúcelo o vuelve a generar otro texto.';
    logActivity('Voz Mr. Puzzles (RVC) sintetizada localmente.');
    await $('mr-puzzles-player').play().catch(() => {});
  } catch (error) {
    $('mr-puzzles-status').textContent = error.message;
    logActivity(`Voz Mr. Puzzles: ${error.message}`, true);
  } finally { button.disabled = false; }
});

let backgroundVoicePoll = null;
async function loadBackgroundVoiceStatus() {
  try { const data = await api('/api/voice/background/status'); $('background-voice-status').textContent = `Estado: ${data.state.toUpperCase()} · Configuración: ${data.enabled_by_config ? 'HABILITADA' : 'DESHABILITADA'} · Audio guardado: NO${data.last_error ? `\n${data.last_error}` : ''}${data.last_transcript ? `\nÚltima transcripción: ${data.last_transcript}` : ''}`; }
  catch (error) { $('background-voice-status').textContent = error.message; }
}
$('btn-background-voice-start')?.addEventListener('click', async () => {
  if (!confirm('JARVIS activará el micrófono y escuchará hasta que pulses DETENER. El audio se procesa localmente y no se guarda. ¿Continuar?')) return;
  try { const data = await api('/api/voice/background/start', { method: 'POST', body: JSON.stringify({ session_id: `background-${SESSION_ID}` }) }); $('background-voice-status').textContent = JSON.stringify(data, null, 2); if (!backgroundVoicePoll) backgroundVoicePoll = setInterval(loadBackgroundVoiceStatus, 3000); logActivity('Escucha local en segundo plano iniciada.'); }
  catch (error) { $('background-voice-status').textContent = error.message; logActivity(`No se pudo iniciar la voz persistente: ${error.message}`, true); }
});
$('btn-background-voice-stop')?.addEventListener('click', async () => {
  try { const data = await api('/api/voice/background/stop', { method: 'POST', body: '{}' }); $('background-voice-status').textContent = JSON.stringify(data, null, 2); if (backgroundVoicePoll) { clearInterval(backgroundVoicePoll); backgroundVoicePoll = null; } logActivity('Escucha de segundo plano detenida.'); }
  catch (error) { $('background-voice-status').textContent = error.message; }
});
// Observador en segundo plano (v40): aprende patrones con la ventana minimizada.
// Solo anota la app activa en local; arranca solo con botón + confirmación.
// v41: opciones en caliente + «guardar patrón como recuerdo» (solo con tu OK).
let observerPoll = null;
async function loadObserverStatus() {
  try {
    const data = await api('/api/observer/status');
    const el = $('observer-status');
    if (el) {
      const last = data.last_sample ? `\nÚltima muestra: ${data.last_sample.process} · ${new Date(data.last_sample.ts * 1000).toLocaleTimeString()}` : '';
      el.textContent = `Estado: ${String(data.state).toUpperCase()} · Configuración: ${data.enabled_by_config ? 'HABILITADA' : 'DESHABILITADA (config.yaml)'} · Muestras guardadas: ${data.observations}${last}${data.last_error ? `\n${data.last_error}` : ''}\nQué anota: solo la app activa · Pantalla: NO · Teclas: NO · Audio: NO · Red: NO`;
    }
    // v41: rellena las opciones con los valores vigentes (sin pisar lo que escribas).
    const rellena = (node, value) => { if (node && document.activeElement !== node) node.value = value; };
    rellena($('opt-observer-interval'), data.interval_seconds ?? '');
    rellena($('opt-observer-retention'), data.retention_days ?? '');
    rellena($('opt-observer-maxrows'), data.max_rows ?? '');
    const sysToggle = $('opt-observer-sysmetrics');
    if (sysToggle && document.activeElement !== sysToggle) sysToggle.checked = Boolean(data.system_metrics_enabled);
    const insights = await api('/api/observer/insights');
    const box = $('observer-insights');
    if (box) {
      const sys = insights.system && insights.system.avg_cpu_percent != null
        ? `\nConsumo total del sistema (media): CPU ${insights.system.avg_cpu_percent}% · RAM ${insights.system.avg_mem_percent}%`
        : '';
      box.textContent = insights.total
        ? `Apps más usadas: ${insights.top_apps.map(a => `${a.process} (${a.samples})`).join(' · ')}\nMuestras: ${insights.total} · Datos solo en este equipo.${sys}`
        : 'Sin datos todavía: enciende el observador y deja pasar un rato.';
    }
    // v41: el selector «guardar como recuerdo» se alimenta de los patrones reales.
    const sel = $('observer-learn-select');
    if (sel) {
      const opciones = (insights.top_apps || []).map(a => ({
        valor: a.process,
        texto: `${a.process} — ${a.samples} muestras${a.avg_mem_mb ? ` · ~${a.avg_mem_mb} MB` : ''}`,
      }));
      if (insights.system && insights.system.samples) {
        opciones.push({
          valor: '',
          texto: `Consumo del sistema — CPU media ${insights.system.avg_cpu_percent}% · RAM media ${insights.system.avg_mem_percent}% (${insights.system.samples} muestras)`,
        });
      }
      // v46: opciones vía DOM (textContent) — ningún nombre de proceso entra como HTML.
      sel.replaceChildren();
      const lista = opciones.length ? opciones : [{ valor: '', texto: 'Sin patrones todavía' }];
      for (const o of lista) {
        const opt = document.createElement('option');
        opt.value = o.valor;
        opt.textContent = o.texto;
        sel.append(opt);
      }
    }
  } catch (error) { const el = $('observer-status'); if (el) el.textContent = error.message; }
}
$('btn-observer-start')?.addEventListener('click', async () => {
  if (!confirm('JARVIS anotará cada 30 segundos la app que tengas en primer plano (solo el nombre del proceso, en este equipo) hasta que pulses DETENER. Sin pantallas, teclas ni audio. ¿Continuar?')) return;
  try { const data = await api('/api/observer/start', { method: 'POST', body: '{}' }); $('observer-status').textContent = JSON.stringify(data, null, 2); logActivity('Observador en segundo plano iniciado: aprende tus patrones de uso en local.'); if (!observerPoll) observerPoll = setInterval(() => { if (!document.hidden && document.querySelector('#settings-view.active-view')) loadObserverStatus(); }, 15000); }
  catch (error) { $('observer-status').textContent = error.message; logActivity(`No se pudo iniciar el observador: ${error.message}`, true); }
});
$('btn-observer-stop')?.addEventListener('click', async () => {
  try { const data = await api('/api/observer/stop', { method: 'POST', body: '{}' }); $('observer-status').textContent = JSON.stringify(data, null, 2); if (observerPoll) { clearInterval(observerPoll); observerPoll = null; } logActivity('Observador en segundo plano detenido.'); }
  catch (error) { $('observer-status').textContent = error.message; }
});
$('btn-observer-refresh')?.addEventListener('click', () => loadObserverStatus());
// v41: opciones en caliente (intervalo, retención, máximo de muestras, métricas del sistema).
$('btn-observer-options')?.addEventListener('click', async () => {
  const lee = (node) => { const v = node?.value.trim(); return v === '' || v == null ? null : Number(v); };
  const payload = {
    interval_seconds: lee($('opt-observer-interval')),
    retention_days: lee($('opt-observer-retention')),
    max_rows: lee($('opt-observer-maxrows')),
    system_metrics: Boolean($('opt-observer-sysmetrics')?.checked),
  };
  try {
    const data = await api('/api/observer/options', { method: 'POST', body: JSON.stringify(payload) });
    logActivity(`Opciones del observador aplicadas: cada ${data.interval_seconds} s · retención ${data.retention_days} días · máx. ${data.max_rows} muestras · consumo del sistema ${data.system_metrics_enabled ? 'SÍ' : 'NO'}.`);
    loadObserverStatus();
  } catch (error) { $('observer-status').textContent = error.message; logActivity(`No se pudieron aplicar las opciones: ${error.message}`, true); }
});
// v41: tu idea original con supervisión — un patrón observado se guarda como recuerdo
// SOLO cuando tú pulsas el botón (POST /api/memory/facts, fuente «observador»).
$('btn-observer-learn')?.addEventListener('click', async () => {
  const status = $('observer-learn-status');
  const proceso = $('observer-learn-select')?.value || '';
  try {
    const insights = await api('/api/observer/insights');
    const top = (insights.top_apps || []).find(a => a.process === proceso);
    const texto = top
      ? `Patrón de uso observado: «${top.process}» es una de mis apps más usadas (${top.samples} muestras).`
      : `Patrón de uso observado: consumo total del sistema con CPU media ${insights.system?.avg_cpu_percent ?? '?'}% y RAM media ${insights.system?.avg_mem_percent ?? '?'}% (${insights.system?.samples ?? 0} muestras).`;
    const data = await api('/api/memory/facts', { method: 'POST', body: JSON.stringify({ fact: texto, source: 'observador', confidence: 0.9 }) });
    if (status) status.textContent = `Recuerdo guardado en MEMORIA (fuente: observador). Puedes revisarlo o borrarlo allí cuando quieras.`;
    logActivity('Patrón del observador guardado como recuerdo, con tu aprobación.');
  } catch (error) { if (status) status.textContent = error.message; logActivity(`No se pudo guardar el recuerdo: ${error.message}`, true); }
});
$('btn-observer-purge')?.addEventListener('click', async () => {
  if (!confirm('¿Borrar TODAS las muestras del observador guardadas en este equipo? No se puede recuperar.')) return;
  try { await api('/api/observer/purge', { method: 'POST', body: '{}' }); logActivity('Datos del observador borrados de este equipo.'); loadObserverStatus(); }
  catch (error) { $('observer-status').textContent = error.message; }
});
// v42: autoinforme de autoconocimiento (honesto: sin conciencia real).
async function loadSelfStatus() {
  try {
    const data = await api('/api/self/status');
    const el = $('self-awareness-status');
    if (el) {
      const uso = data.usage && data.usage.total_uses
        ? `\nHerramientas: ${data.usage.total_uses} usos · ${Math.round((data.usage.success_rate || 0) * 100)}% de acierto${data.usage.top_tools?.length ? ` · favorita: «${data.usage.top_tools[0].skill_id}»` : ''}`
        : '';
      const mem = data.memory && data.memory.facts != null
        ? `\nMemoria: ${data.memory.minimum ? 'al menos ' : ''}${data.memory.facts} hecho(s)`
        : '';
      el.textContent = `${data.summary}${uso}${mem}\nConciencia real: NO (autoinforme con datos locales del momento).`;
    }
  } catch (error) { const el = $('self-awareness-status'); if (el) el.textContent = error.message; }
}
$('btn-self-refresh')?.addEventListener('click', () => loadSelfStatus());
$('btn-route-specialists')?.addEventListener('click', async () => {
  const objective = $('specialist-objective').value.trim(); if (!objective) return;
  try { const data = await api('/api/agents/route', { method: 'POST', body: JSON.stringify({ objective }) }); $('specialist-route-result').textContent = `${data.routing.team.map((person, index) => `${index + 1}. ${person.label}: ${person.purpose}`).join('\n')}\n\n${data.routing.note}`; }
  catch (error) { $('specialist-route-result').textContent = error.message; }
});

async function runSkill(skillId, argumentsValue, outputId) {
  const output = $(outputId);
  output.textContent = 'Ejecutando habilidad local…';
  try {
    const payload = await api('/api/skills/run', {
      method: 'POST', body: JSON.stringify({ skill_id: skillId, arguments: argumentsValue }),
    });
    output.textContent = JSON.stringify(payload.result, null, 2);
    logActivity(`Habilidad completada: ${skillId}.`);
    return payload.result;
  } catch (error) {
    output.textContent = `No se pudo completar: ${error.message}`;
    logActivity(`Habilidad ${skillId}: ${error.message}`, true);
    return null;
  }
}

async function loadAdaptiveTraining() {
  const statsTarget = $('adaptive-learning-stats');
  const listTarget = $('adaptive-training-list');
  if (!statsTarget || !listTarget) return;
  try {
    const [stats, listing] = await Promise.all([
      api('/api/learning/stats'), api('/api/learning/examples?limit=50'),
    ]);
    statsTarget.replaceChildren();
    const statValues = [
      [`EJEMPLOS ${stats.active_examples}/${stats.total_examples}`, 'ACTIVOS'],
      [`CORRECCIONES ${stats.corrected_examples}`, 'APRENDIDAS'],
      [`VALORACIÓN ${stats.average_rating}/5`, 'PROMEDIO'],
      [`POSITIVOS ${stats.positive_examples}`, 'REFERENCIAS'],
    ];
    statValues.forEach(([value, label]) => {
      const item = document.createElement('div'); item.className = 'metrics-row';
      const left = document.createElement('span'); left.textContent = value;
      const right = document.createElement('b'); right.textContent = label;
      item.append(left, right); statsTarget.appendChild(item);
    });
    listTarget.replaceChildren();
    if (!listing.examples.length) { emptyRow(listTarget, 'Todavía no hay ejemplos. Valora una respuesta o añade una respuesta ideal.'); return; }
    listing.examples.forEach((example) => {
      const row = document.createElement('div'); row.className = 'fact-item';
      const content = document.createElement('div'); content.style.flex = '1';
      const title = document.createElement('b'); title.textContent = `${example.source === 'manual' ? 'EJEMPLO MANUAL' : 'FEEDBACK'} · ${example.rating}/5 · ${example.task_type}`;
      const prompt = document.createElement('p'); prompt.textContent = `Entrada: ${example.user_input.slice(0, 260)}`;
      const ideal = document.createElement('small'); ideal.textContent = `Referencia: ${(example.corrected_output || example.assistant_output).slice(0, 320)}`;
      const state = document.createElement('small'); state.textContent = example.active ? 'ACTIVO EN RECUPERACIÓN' : 'DESACTIVADO';
      content.append(title, prompt, ideal, state); row.appendChild(content);
      const toggle = document.createElement('button'); toggle.className = 'mini-button'; toggle.textContent = example.active ? 'PAUSAR' : 'ACTIVAR';
      toggle.addEventListener('click', async () => { try { await api(`/api/learning/examples/${encodeURIComponent(example.id)}`, { method: 'PATCH', body: JSON.stringify({ active: !example.active }) }); loadAdaptiveTraining(); } catch (error) { logActivity(error.message, true); } });
      const remove = document.createElement('button'); remove.className = 'mini-button delete'; remove.textContent = 'BORRAR';
      remove.addEventListener('click', async () => { if (!confirm('¿Eliminar permanentemente este ejemplo aprendido?')) return; try { await api(`/api/learning/examples/${encodeURIComponent(example.id)}`, { method: 'DELETE' }); loadAdaptiveTraining(); } catch (error) { logActivity(error.message, true); } });
      row.append(toggle, remove); listTarget.appendChild(row);
    });
  } catch (error) {
    statsTarget.textContent = `No se pudieron leer las métricas: ${error.message}`;
    listTarget.textContent = 'El sistema de aprendizaje no está disponible.';
  }
}

$('btn-save-training-example')?.addEventListener('click', async () => {
  const user_input = $('training-user-input').value.trim();
  const ideal_output = $('training-ideal-output').value.trim();
  if (!user_input || !ideal_output) { logActivity('Completa la petición y la respuesta ideal.', true); return; }
  try {
    await api('/api/learning/examples', { method: 'POST', body: JSON.stringify({
      user_input, ideal_output, task_type: $('training-task-type').value,
      notes: $('training-notes').value.trim(),
    }) });
    ['training-user-input','training-ideal-output','training-notes'].forEach((id) => $(id).value = '');
    logActivity('Ejemplo supervisado agregado al aprendizaje local.');
    await loadAdaptiveTraining();
  } catch (error) { logActivity(`No se pudo guardar el ejemplo: ${error.message}`, true); }
});
$('btn-refresh-training')?.addEventListener('click', loadAdaptiveTraining);

async function loadAgentManual() {
  const status = $('agent-method-status');
  try {
    const data = await api('/api/agent-workspaces/_global/manual');
    if ($('agent-manual-text')) $('agent-manual-text').value = data.manual || '';
    if (status) status.textContent = data.exists
      ? `Manual cargado (${data.chars || 0} caracteres). Se aplica en cada respuesta.`
      : 'Aún no hay manual: pulsa CREAR SI NO EXISTE.';
  } catch (error) {
    if (status) status.textContent = `No se pudo cargar el manual: ${error.message}`;
  }
}
$('btn-refresh-agent-manual')?.addEventListener('click', loadAgentManual);
$('btn-ensure-agent-manual')?.addEventListener('click', async () => {
  try {
    await api('/api/agent-workspaces/ensure', { method: 'POST', body: JSON.stringify({ slug: '_global' }) });
    logActivity('Manual del agente creado (AGENTS.md). Edítalo con tus criterios permanentes.');
    await loadAgentManual();
  } catch (error) { logActivity(`No se pudo crear el manual: ${error.message}`, true); }
});
$('btn-save-agent-manual')?.addEventListener('click', async () => {
  const content = $('agent-manual-text')?.value || '';
  if (!content.trim()) { logActivity('Escribe el manual antes de guardar.', true); return; }
  try {
    await api('/api/agent-workspaces/_global/manual', { method: 'PUT', body: JSON.stringify({ content }) });
    logActivity('Manual del agente guardado. JARVIS-H lo aplicará en cada respuesta.');
    await loadAgentManual();
  } catch (error) { logActivity(`No se pudo guardar el manual: ${error.message}`, true); }
});
$('btn-agent-learn')?.addEventListener('click', async () => {
  const correction = $('agent-learn-text')?.value.trim() || '';
  if (!correction) { logActivity('Escribe una corrección o criterio para que la IA lo aprenda.', true); return; }
  try {
    const data = await api('/api/agent-workspaces/_global/learn', {
      method: 'POST',
      body: JSON.stringify({ correction, skill_name: $('agent-skill-name')?.value.trim() || null }),
    });
    const learning = data.learning || {};
    const status = $('agent-method-status');
    if (status) status.textContent = `Criterios aprendidos: ${learning.criteria_added || 0} nuevo(s), ${learning.criteria_extracted || 0} detectado(s).${learning.skill ? ' Habilidad consolidada.' : ''}`;
    logActivity('Criterio registrado en la memoria del agente.');
    $('agent-learn-text').value = '';
    if ($('agent-skill-name')) $('agent-skill-name').value = '';
  } catch (error) { logActivity(`No se pudo aprender el criterio: ${error.message}`, true); }
});
loadAgentManual();
$('btn-export-training')?.addEventListener('click', async () => {
  try {
    const data = await api('/api/learning/export');
    const blob = new Blob([data.jsonl || ''], { type: 'application/x-ndjson;charset=utf-8' });
    const url = URL.createObjectURL(blob); const link = document.createElement('a');
    link.href = url; link.download = 'jarvis-h-training-examples.jsonl'; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1500);
    logActivity(`Exportados ${data.examples} ejemplos supervisados; no se alteraron pesos del modelo.`);
  } catch (error) { logActivity(`No se pudo exportar el entrenamiento: ${error.message}`, true); }
});

async function refreshConnectivityBadge() {
  if (document.hidden) return;
  const badge = $('connectivity-badge');
  if (!badge) return;
  try {
    const data = await api('/api/connectivity');
    const online = Boolean(data && data.mode === 'online');
    badge.textContent = online ? '● ONLINE' : '○ OFFLINE';
    badge.classList.toggle('online', online);
    const reason = data && data.reason ? String(data.reason) : '';
    badge.title = reason + (data && data.llm_configured ? ' · LLM configurado' : ' · sin LLM configurado');
  } catch {
    badge.textContent = '○ OFFLINE';
    badge.classList.remove('online');
  }
}

async function loadSessions() {
  const target = $('session-list'); if (!target) return;
  try {
    const data = await api(`/api/sessions?limit=50&profile_id=${encodeURIComponent(ACTIVE_PROFILE)}`); target.replaceChildren();
    if (!data.sessions.length) { emptyRow(target, 'No hay sesiones guardadas.'); return; }
    data.sessions.forEach((session) => {
      const row = document.createElement('div'); row.className = 'fact-item';
      const content = document.createElement('div'); content.style.flex = '1';
      const title = document.createElement('b'); title.textContent = `${session.session_id} · ${session.message_count} mensajes`;
      const detail = document.createElement('small'); detail.textContent = `${localDate(session.last_activity)} · ${session.last_message}`;
      content.append(title, detail); row.appendChild(content);
      const pinButton = document.createElement('button');
      pinButton.className = 'mini-button';
      pinButton.textContent = session.pinned ? 'DESFIJAR' : 'FIJAR';
      pinButton.title = session.pinned ? 'Excluir esta sesión de la retención automática' : 'Proteger esta sesión de la limpieza automática';
      pinButton.setAttribute('aria-pressed', session.pinned ? 'true' : 'false');
      pinButton.addEventListener('click', async () => {
        const method = session.pinned ? 'DELETE' : 'POST';
        try {
          await api(`/api/sessions/${encodeURIComponent(session.session_id)}/pin?profile_id=${encodeURIComponent(ACTIVE_PROFILE)}`, { method });
          await loadSessions();
        } catch (error) { logActivity(`No se pudo ${session.pinned ? 'desfijar' : 'fijar'} la sesión: ${error.message}`, true); }
      });
      const exportButton = document.createElement('button'); exportButton.className = 'mini-button'; exportButton.textContent = 'EXPORTAR';
      exportButton.addEventListener('click', async () => {
        try {
          const exported = await api(`/api/sessions/${encodeURIComponent(session.session_id)}/export?profile_id=${encodeURIComponent(ACTIVE_PROFILE)}`);
          const blob = new Blob([JSON.stringify(exported, null, 2)], { type: 'application/json;charset=utf-8' });
          const url = URL.createObjectURL(blob); const link = document.createElement('a');
          link.href = url; link.download = `jarvis-session-${session.session_id.replace(/[^a-zA-Z0-9_-]/g, '_')}.json`; link.click(); setTimeout(() => URL.revokeObjectURL(url), 1500);
        } catch (error) { logActivity(`No se pudo exportar la sesión: ${error.message}`, true); }
      });
      const remove = document.createElement('button'); remove.className = 'mini-button delete'; remove.textContent = 'BORRAR';
      remove.addEventListener('click', async () => {
        if (!confirm(`¿Eliminar los ${session.message_count} mensajes de la sesión ${session.session_id}?`)) return;
        try { await api(`/api/sessions/${encodeURIComponent(session.session_id)}?profile_id=${encodeURIComponent(ACTIVE_PROFILE)}`, { method: 'DELETE' }); await loadSessions(); if (session.session_id === SESSION_ID) $('chat-container').replaceChildren(); }
        catch (error) { logActivity(`No se pudo borrar la sesión: ${error.message}`, true); }
      });
      row.append(pinButton, exportButton, remove); target.appendChild(row);
    });
  } catch (error) { target.textContent = `No se pudieron cargar las sesiones: ${error.message}`; }
}

$('btn-refresh-sessions')?.addEventListener('click', loadSessions);

function createNewSession() {
  lastCompletedTurn = null;
  SESSION_ID = `session_${window.crypto?.randomUUID?.() || `${Date.now()}_${Math.random().toString(36).slice(2)}`}`;
  try { sessionStorage.setItem('jarvis_session_id', SESSION_ID); } catch { /* optional */ }
  if ($('session-label')) $('session-label').textContent = SESSION_ID.slice(-8).toUpperCase();
  $('chat-container')?.replaceChildren();
  appendMessage(`Nueva sesión iniciada en el perfil ${ACTIVE_PROFILE}.`, 'assistant', 'SESIÓN NUEVA');
    if (window.JHFace) window.JHFace.reset();
}

async function loadProfiles() {
  const select = $('profile-select');
  if (!select) return;
  try {
    const data = await api('/api/profiles');
    select.replaceChildren();
    (data.profiles || []).forEach((profile) => {
      const option = document.createElement('option');
      option.value = profile.id; option.textContent = profile.name;
      select.appendChild(option);
    });
    if (![...select.options].some(option => option.value === ACTIVE_PROFILE)) ACTIVE_PROFILE = 'default';
    select.value = ACTIVE_PROFILE;
    writeLocalSetting('jarvis_profile_id', ACTIVE_PROFILE);
  } catch (error) { logActivity(`Perfiles no disponibles: ${error.message}`, true); }
}

$('profile-select')?.addEventListener('change', (event) => {
  ACTIVE_PROFILE = event.target.value || 'default';
  writeLocalSetting('jarvis_profile_id', ACTIVE_PROFILE);
  createNewSession();
  logActivity(`Perfil activo cambiado: ${event.target.selectedOptions[0]?.textContent || ACTIVE_PROFILE}.`);
  loadSessions(); loadMemoryHistory();
});
$('btn-new-profile')?.addEventListener('click', async () => {
  const name = prompt('Nombre para el nuevo perfil:');
  if (!name || !name.trim()) return;
  try {
    const data = await api('/api/profiles', { method: 'POST', body: JSON.stringify({ name: name.trim() }) });
    ACTIVE_PROFILE = data.profile.id;
    await loadProfiles();
    $('profile-select').value = ACTIVE_PROFILE;
    writeLocalSetting('jarvis_profile_id', ACTIVE_PROFILE);
    createNewSession();
    logActivity(`Perfil creado: ${data.profile.name}.`);
  } catch (error) { logActivity(`No se pudo crear el perfil: ${error.message}`, true); }
});
$('btn-new-session')?.addEventListener('click', createNewSession);

async function runIntegrityDiagnostics() {
  const target = $('integrity-diagnostics'); if (!target) return;
  target.textContent = 'Comprobando integridad de almacenes y auditorías…';
  try {
    const data = await api('/api/system/diagnostics'); target.replaceChildren();
    const headline = document.createElement('div'); headline.className = 'metrics-row';
    const label = document.createElement('b'); label.textContent = data.healthy ? 'INTEGRIDAD OPERATIVA' : 'REVISAR ADVERTENCIAS';
    const detail = document.createElement('span'); detail.textContent = `JARVIS-H ${data.version} · ${data.uptime_seconds}s activo`;
    headline.append(label, detail); target.appendChild(headline);
    Object.entries(data.components || {}).forEach(([name, value]) => {
      const row = document.createElement('div'); row.className = 'diagnostic-row';
      const left = document.createElement('span'); left.textContent = name.replaceAll('_', ' ').toUpperCase();
      const right = document.createElement('b'); right.textContent = typeof value === 'boolean' ? (value ? 'OK' : 'NO / DESACTIVADO') : String(value);
      row.append(left, right); target.appendChild(row);
    });
    Object.entries(data.databases || {}).forEach(([name, value]) => {
      const row = document.createElement('div'); row.className = 'diagnostic-row';
      const left = document.createElement('span'); left.textContent = `BD ${name.toUpperCase()}`;
      const right = document.createElement('b'); right.textContent = `${value.status.toUpperCase()} · ${value.integrity || 'SIN DATOS'}`;
      row.append(left, right); target.appendChild(row);
    });
    const audit = document.createElement('div'); audit.className = 'diagnostic-row';
    const auditLeft = document.createElement('span'); auditLeft.textContent = 'CADENAS DE AUDITORÍA';
    const auditRight = document.createElement('b'); auditRight.textContent = `${data.audit.actions_intact ? 'ACCIONES OK' : 'ACCIONES ALTERADAS'} · ${data.audit.jobs_intact ? 'TRABAJOS OK' : 'TRABAJOS ALTERADOS'}`;
    audit.append(auditLeft, auditRight); target.appendChild(audit);
    const disk = document.createElement('div'); disk.className = 'diagnostic-row';
    const diskLeft = document.createElement('span'); diskLeft.textContent = 'ESPACIO LIBRE';
    const diskRight = document.createElement('b'); diskRight.textContent = `${data.disk.free_gb} GB`;
    disk.append(diskLeft, diskRight); target.appendChild(disk);
    logActivity(`Autodiagnóstico completado: ${data.healthy ? 'sin errores' : 'hay componentes para revisar'}.`);
  } catch (error) { target.textContent = `No se pudo completar el autodiagnóstico: ${error.message}`; logActivity(error.message, true); }
}
$('btn-run-integrity')?.addEventListener('click', runIntegrityDiagnostics);


async function loadSkillEvolution() {
  const target = $('skill-evolution-list');
  const summary = $('skill-evolution-summary');
  if (!target) return;
  try {
    const data = await api('/api/skills/evolution');
    if (summary) summary.textContent = `${Number(data.uses || 0)} USOS · ${Math.round(Number(data.success_rate || 0) * 100)}% ÉXITO · ${Number(data.feedback_count || 0)} VALORACIONES`;
    target.replaceChildren();
    const names = new Map((window.JARVIS_SKILLS || []).map(item => [item.id, item.name]));
    (data.leaderboard || []).slice(0, 5).forEach((item, index) => {
      const row = document.createElement('div'); row.className = 'evolution-tool-row';
      const left = document.createElement('div');
      const name = document.createElement('b'); name.textContent = names.get(item.skill_id) || item.skill_id;
      const meta = document.createElement('small'); meta.textContent = `${item.uses} usos · ${Math.round(Number(item.success_rate || 0) * 100)}% éxito · ${Math.round(Number(item.average_ms || 0))} ms`;
      left.append(name, meta);
      const rank = document.createElement('i'); rank.textContent = `0${index + 1}`;
      row.append(left, rank); target.appendChild(row);
    });
    if (!target.children.length) target.textContent = 'Aún no hay suficientes ejecuciones para crear un historial.';
  } catch (error) {
    if (summary) summary.textContent = 'MÉTRICAS NO DISPONIBLES';
    target.textContent = 'El registro adaptativo aparecerá cuando el servicio esté disponible.';
  }
}

function renderSkillDirectory() {
  const host = $('skill-directory-list');
  if (!host) return;
  const search = String($('skill-search')?.value || '').trim().toLocaleLowerCase('es');
  const category = String($('skill-category-filter')?.value || '');
  const skills = Array.isArray(window.JARVIS_SKILLS) ? window.JARVIS_SKILLS : [];
  const filtered = skills.filter((skill) => {
    if (category && skill.category !== category) return false;
    const haystack = `${skill.id} ${skill.name} ${skill.category} ${skill.description}`.toLocaleLowerCase('es');
    return !search || haystack.includes(search);
  }).slice(0, 80);
  host.replaceChildren();
  $('skill-directory-count').textContent = `${filtered.length} / ${skills.length} HERRAMIENTAS`;
  if (!filtered.length) {
    const empty = document.createElement('p'); empty.className = 'field-hint'; empty.textContent = 'No hay herramientas que coincidan. Prueba con otro término.'; host.appendChild(empty); return;
  }
  filtered.forEach((skill) => {
    const card = document.createElement('article'); card.className = 'skill-directory-card';
    const title = document.createElement('b'); title.textContent = skill.name || skill.id;
    const meta = document.createElement('small'); meta.textContent = `${skill.category || 'General'} · ${skill.id}`;
    const desc = document.createElement('p'); desc.textContent = skill.description || 'Herramienta local.';
    const guide = skill.guide && typeof skill.guide === 'object' ? skill.guide : {};
    const lesson = document.createElement('details'); lesson.className = 'skill-directory-guide';
    const lessonTitle = document.createElement('summary'); lessonTitle.textContent = 'APRENDE A USAR ESTA HERRAMIENTA';
    const lessonBody = document.createElement('div'); lessonBody.className = 'skill-directory-guide-body';
    [['CUÁNDO CONVIENE', guide.best_for], ['ANTES DE EMPEZAR', guide.before_you_start], ['PASOS', guide.steps], ['QUÉ OBTENDRÁS', guide.returns], ['CÓMO COMPROBARLO', guide.verify], ['SI FALLA', guide.if_it_fails], ['CUÁNDO NO USARLA', guide.avoid_when], ['DIFICULTAD', guide.difficulty], ['LÍMITES', guide.limits]].forEach(([heading, value]) => {
      if (!value) return; const block = document.createElement('p'); const strong = document.createElement('b'); strong.textContent = `${heading}: `; block.append(strong, document.createTextNode(value)); lessonBody.appendChild(block);
    });
    lesson.append(lessonTitle, lessonBody);
    let exampleArgs = {};
    try { exampleArgs = JSON.parse(skill.input_hint || '{}'); } catch (_) { exampleArgs = {}; }
    const fields = Object.keys(exampleArgs || {});
    const inputGuide = document.createElement('small'); inputGuide.className = 'skill-directory-input-guide';
    inputGuide.textContent = fields.length ? `DATOS QUE NECESITA: ${fields.join(' · ')}` : 'No necesita datos de entrada.';
    const exampleDetails = document.createElement('details'); exampleDetails.className = 'skill-directory-example';
    const exampleSummary = document.createElement('summary'); exampleSummary.textContent = 'VER EJEMPLO DE USO';
    const examplePre = document.createElement('pre'); examplePre.textContent = JSON.stringify(exampleArgs, null, 2);
    exampleDetails.append(exampleSummary, examplePre);
    const actions = document.createElement('div'); actions.className = 'skill-directory-actions';
    const prepare = document.createElement('button'); prepare.type = 'button'; prepare.textContent = 'PREPARAR EN CHAT';
    prepare.addEventListener('click', () => {
      const prompt = `Quiero usar ${skill.name || skill.id} (${skill.id}). ${skill.description || ''} Explícame en una frase qué datos necesitas, pregúntame solo por los datos que falten, valida los argumentos y explica el resultado y sus límites. Ejemplo de entrada: ${JSON.stringify(exampleArgs)} `;
      $('user-input').value = prompt;
      document.querySelector('[data-view="chat-view"]')?.click();
      $('user-input')?.focus();
      logActivity(`Herramienta preparada en el chat: ${skill.id}.`);
    });
    const test = document.createElement('button'); test.type = 'button'; test.textContent = 'PROBAR EJEMPLO';
    test.addEventListener('click', () => {
      try {
        const args = JSON.parse(skill.input_hint || '{}');
        if (!args || typeof args !== 'object' || Array.isArray(args)) throw new Error('El ejemplo no es un objeto JSON.');
        runSkill(skill.id, args, 'skill-directory-output');
      } catch (error) {
        $('skill-directory-output').textContent = `No se pudo cargar el ejemplo: ${error.message}`;
      }
    });
    actions.append(prepare, test); card.append(title, meta, desc, lesson, inputGuide, exampleDetails, actions); host.appendChild(card);
  });
}

async function loadSkills() {
  try {
    const data = await api('/api/skills');
    window.JARVIS_SKILLS = data.skills || [];
    $('skill-count').textContent = `${data.count} ACTIVAS`;
    const category = $('skill-category-filter');
    if (category && category.options.length <= 1) {
      [...new Set(window.JARVIS_SKILLS.map((item) => item.category).filter(Boolean))].sort().forEach((item) => {
        const option = document.createElement('option'); option.value = item; option.textContent = item.toUpperCase(); category.appendChild(option);
      });
    }
    renderSkillDirectory();
    loadSkillEvolution();
  } catch (error) {
    $('skill-count').textContent = 'NO DISPONIBLE';
    logActivity(`No se pudo cargar el registro de habilidades: ${error.message}`, true);
  }
}
$('skill-search')?.addEventListener('input', renderSkillDirectory);
$('skill-category-filter')?.addEventListener('change', renderSkillDirectory);

$('btn-skill-calc')?.addEventListener('click', () => {
  const expression = $('skill-calc-expression').value.trim();
  if (!expression) { $('skill-calc-expression').focus(); return; }
  runSkill('calculator', { expression }, 'skill-calc-output');
});
$('btn-skill-convert')?.addEventListener('click', () => {
  const value = $('skill-convert-value').value;
  const from = $('skill-convert-from').value.trim();
  const to = $('skill-convert-to').value.trim();
  if (value === '' || !from || !to) { $('skill-convert-value').focus(); return; }
  runSkill('unit_converter', { value, from, to }, 'skill-convert-output');
});
$('btn-skill-text')?.addEventListener('click', () => {
  runSkill('text_analyzer', {
    text: $('skill-text-input').value, mode: $('skill-text-mode').value,
  }, 'skill-text-output');
});
$('btn-skill-json')?.addEventListener('click', () => {
  runSkill('json_formatter', { text: $('skill-json-input').value }, 'skill-json-output');
});
$('btn-skill-date')?.addEventListener('click', () => {
  const date = $('skill-date-value').value;
  const rawDays = $('skill-date-days').value;
  if (!date || rawDays === '') { $('skill-date-value').focus(); return; }
  runSkill('date_calculator', { operation: 'add_days', date, days: Number(rawDays) }, 'skill-date-output');
});
$('btn-skill-csv')?.addEventListener('click', () => runSkill('csv_analyzer', {
  text: $('skill-csv-input').value, has_header: $('skill-csv-header').checked,
}, 'skill-csv-output'));
$('btn-skill-python')?.addEventListener('click', () => runSkill('python_syntax_check', {
  code: $('skill-python-input').value,
}, 'skill-python-output'));
$('btn-skill-system')?.addEventListener('click', () => runSkill('system_diagnostics', {}, 'skill-system-output'));
$('btn-skill-time')?.addEventListener('click', () => runSkill('time_now', {}, 'skill-time-output'));
$('btn-skill-diff')?.addEventListener('click', () => runSkill('text_diff', {
  original: $('skill-diff-original').value, modified: $('skill-diff-modified').value,
}, 'skill-diff-output'));
$('btn-skill-hash')?.addEventListener('click', () => runSkill('hash_text', {
  text: $('skill-hash-input').value, algorithm: $('skill-hash-algorithm').value,
}, 'skill-hash-output'));
$('btn-skill-base64')?.addEventListener('click', () => runSkill('base64_codec', {
  text: $('skill-base64-input').value, mode: $('skill-base64-mode').value,
}, 'skill-base64-output'));

$('btn-skill-csv-json')?.addEventListener('click', () => runSkill('csv_to_json', {
  text: $('skill-csv-json-input').value, has_header: $('skill-csv-json-header').checked,
}, 'skill-csv-json-output'));
$('btn-skill-json-diff')?.addEventListener('click', () => runSkill('json_diff', {
  a: $('skill-json-diff-a').value, b: $('skill-json-diff-b').value,
}, 'skill-json-diff-output'));
$('btn-skill-url')?.addEventListener('click', () => runSkill('url_inspector', {
  url: $('skill-url-input').value.trim(),
}, 'skill-url-output'));
$('btn-skill-uuid')?.addEventListener('click', () => runSkill('uuid_generator', {
  count: Number($('skill-uuid-count').value || 1),
}, 'skill-uuid-output'));
$('btn-skill-token')?.addEventListener('click', () => runSkill('secure_token', {
  bytes: Number($('skill-token-bytes').value || 32),
}, 'skill-token-output'));
$('btn-skill-web')?.addEventListener('click', () => runSkill('web_search', {
  query: $('skill-web-query').value.trim(), count: 5,
}, 'skill-web-output'));
$('btn-skill-image')?.addEventListener('click', async () => {
  const prompt = $('skill-image-prompt')?.value.trim();
  const status = $('skill-image-status');
  const button = $('btn-skill-image');
  if (!prompt || prompt.length < 8) { status.textContent = 'Describe la imagen con un poco más de detalle.'; return; }
  button.disabled = true;
  status.textContent = 'JARVIS está preparando la imagen…';
  try {
    const result = await api('/api/images/generate', { method: 'POST', body: JSON.stringify({
      prompt,
      model: $('skill-image-model').value,
      size: $('skill-image-size').value,
      quality: $('skill-image-quality').value,
    }) });
    const preview = $('skill-image-preview');
    const link = $('skill-image-open');
    preview.src = result.url;
    link.href = result.url;
    $('skill-image-result').classList.remove('hidden');
    status.textContent = `Imagen creada · ${result.model} · ${result.size} · ${Math.round(result.bytes / 1024)} KB. Se conserva localmente durante 7 días.`;
  } catch (error) {
    status.textContent = `No se pudo generar la imagen: ${error.message}`;
  } finally {
    button.disabled = false;
  }
});

// Uploads are explicitly user-selected, size-limited, and indexed locally before chat.
$('btn-attach')?.addEventListener('click', () => $('attachment-input')?.click());
$('attachment-input')?.addEventListener('change', async (event) => {
  const file = event.target.files?.[0];
  event.target.value = '';
  if (!file) return;
  const allowed = /\.(txt|md|markdown|csv|pdf|docx)$/i.test(file.name);
  if (!allowed) { $('attachment-status').textContent = 'Formato no admitido. Usa TXT, MD, CSV, PDF o DOCX.'; return; }
  if (file.size <= 0 || file.size > 10 * 1024 * 1024) { $('attachment-status').textContent = 'El documento debe pesar entre 1 byte y 10 MB.'; return; }
  $('attachment-status').textContent = `Indexando ${file.name}…`;
  $('btn-attach').disabled = true;
  try {
    const result = await api(`/api/knowledge/upload?filename=${encodeURIComponent(file.name)}`, {
      method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file,
    });
    pendingAttachment = { name: result.source || file.name, sha256: result.sha256 };
    $('attachment-status').textContent = `✓ ${pendingAttachment.name} · ${result.chunks || 0} fragmentos indexados. Añade una pregunta y envía.`;
    logActivity(`Documento añadido a la biblioteca: ${pendingAttachment.name}.`);
  } catch (error) {
    $('attachment-status').textContent = `No se pudo indexar: ${error.message}`;
    logActivity(`Error al adjuntar documento: ${error.message}`, true);
  } finally { $('btn-attach').disabled = false; }
});

$('btn-send')?.addEventListener('click', () => sendMessage(false));
$('btn-stop-generation')?.addEventListener('click', () => {
  if (activeStreamController) activeStreamController.abort();
});
$('btn-voice')?.addEventListener('click', startVoiceInput);
$('user-input')?.addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); sendMessage(false); }
});
document.addEventListener('keydown', (event) => {
  if ((event.ctrlKey || event.metaKey) && String(event.key || '').toLowerCase() === 'k') {
    const search = $('skill-search');
    if (search) { event.preventDefault(); search.focus(); if (search.select) search.select(); }
  }
});
$('user-input')?.addEventListener('input', () => {
  $('user-input').style.height = 'auto';
  $('user-input').style.height = `${Math.min($('user-input').scrollHeight, 130)}px`;
});

async function loadStatus() {
  if (document.hidden) return;
  try {
    try { const health = await fetch('/api/health', { credentials: 'same-origin' }).then(r => r.json()); const bg = $('background-status'); if (bg) bg.textContent = `Backend ${health.status || 'desconocido'} · versión ${health.version || '—'} · PID ${health.pid || 'no informado'}.`; } catch { const bg = $('background-status'); if (bg) bg.textContent = 'No se pudo consultar el estado del servicio.'; }
    const data = await api('/api/status').then(async (payload) => {
      return payload;
    });
    const active = data.emergency_stop;
    const actionAuditOk = data.security?.audit_chain?.intact !== false;
    const jobAuditOk = data.jobs?.audit_chain?.intact !== false;
    $('audit-integrity-warning')?.classList.toggle('hidden', actionAuditOk && jobAuditOk);
    $('emergency-state').textContent = active ? 'ACTIVA' : 'INACTIVA';
    $('emergency-light').classList.toggle('danger', active);
    $('btn-emergency').classList.toggle('hidden', active);
    $('btn-clear-emergency').classList.toggle('hidden', !active);
    $('system-label').textContent = active ? 'PARADA DE EMERGENCIA ACTIVA' : `NÚCLEO LOCAL · ${(data.personality?.label || 'JARVIS-H').toUpperCase()}`;
    $('right-system-status').textContent = active ? 'DETENIDO' : 'PREPARADO';
    $('llm-status').textContent = data.llm === 'offline' ? 'SIN CONEXIÓN' : 'NO COMPROBADO';
    $('llm-light').classList.toggle('online', data.llm === 'online');
    $('llm-light').style.background = data.llm === 'offline' ? 'var(--red)' : (data.llm === 'online' ? 'var(--green)' : 'var(--amber)');
    if (document.querySelector('#settings-view.active-view')) { renderDiagnostics(data); loadMetrics(); ensureMetricsPoll(); }
  } catch (error) {
    $('system-label').textContent = 'BACKEND NO DISPONIBLE';
    $('right-system-status').textContent = 'SIN CONEXIÓN';
    logActivity(`No se pudo consultar el estado: ${error.message}`, true);
  }
}


// v45: telemetría en vivo mientras SISTEMA está visible (mismo patrón que el observador).
let metricsPoll = null;
function ensureMetricsPoll() {
  if (!metricsPoll) metricsPoll = setInterval(() => { if (!document.hidden && document.querySelector('#settings-view.active-view')) loadMetrics(); }, 5000);
}

async function loadMetrics() {
  try {
    const metrics = await api('/api/system/metrics');
    const rows = [
      ['Sistema', metrics.platform || 'No disponible'],
      ['Versión Python', metrics.python || 'No disponible'],
      ['Núcleos CPU', String(metrics.cpu_count ?? '—')],
      ['Uso CPU', metrics.cpu_percent == null ? 'Instala psutil' : `${metrics.cpu_percent}%`],
      ['Frecuencia CPU', metrics.cpu_frequency_mhz == null ? 'No disponible' : `${metrics.cpu_frequency_mhz} MHz`],
      ['Memoria RAM', metrics.memory_percent == null ? 'Instala psutil' : `${metrics.memory_percent}% · ${metrics.memory_total_gb} GB`],
      ['RAM disponible', metrics.memory_available_gb == null ? 'No disponible' : `${metrics.memory_available_gb} GB`],
      ['Swap', metrics.swap_percent == null ? 'No disponible' : `${metrics.swap_percent}%`],
      ['Procesos', metrics.process_count == null ? 'Instala psutil' : String(metrics.process_count)],
      ['Disco del proyecto', metrics.disk_free_gb == null ? 'No disponible' : `${metrics.disk_free_gb} GB libres / ${metrics.disk_total_gb} GB`],
      ['Tiempo activo del equipo', metrics.uptime_seconds == null ? 'No disponible' : `${Math.floor(metrics.uptime_seconds / 3600)} h ${Math.floor((metrics.uptime_seconds % 3600) / 60)} min`],
      ...(metrics.battery_percent == null ? [] : [['Batería', `${metrics.battery_percent}%${metrics.battery_plugged ? ' · cargando' : ''}`]]),
    ];
    $('metrics-summary').replaceChildren();
    rows.forEach(([name, value]) => {
      const row = document.createElement('div'); row.className = 'metrics-row';
      const left = document.createElement('span'); left.textContent = name;
      const right = document.createElement('b'); right.textContent = value;
      row.append(left, right); $('metrics-summary').appendChild(row);
    });
  } catch (error) {
    $('metrics-summary').textContent = `No se pudieron consultar las métricas: ${error.message}`;
  }
}

function renderDiagnostics(data, modelCheck = null) {
  const rows = [
    ['Backend', 'ONLINE'],
    ['Motor lingüístico', modelCheck?.status?.toUpperCase() || data.llm?.toUpperCase() || 'SIN COMPROBAR'],
    ['Memoria persistente', data.memory?.toUpperCase() || 'ONLINE'],
    ['Motor de acciones', data.actions?.toUpperCase() || 'ONLINE'],
    ['Habilidades locales', `${data.skills?.count ?? 0} REGISTRADAS`],
    ['Parada de emergencia', data.emergency_stop ? 'ACTIVA' : 'INACTIVA'],
    ['Voz', data.voice?.stt_provider?.toUpperCase() || 'NAVEGADOR'],
    ['Tiempo activo', `${data.uptime_seconds || 0} SEGUNDOS`],
  ];
  if (modelCheck?.error) rows[1][1] += ` · ${modelCheck.error}`;
  $('diagnostic-list').replaceChildren();
  rows.forEach(([name, value]) => {
    const row = document.createElement('div');
    row.className = 'diagnostic-row';
    const left = document.createElement('span'); left.textContent = name;
    const right = document.createElement('b'); right.textContent = value;
    row.append(left, right); $('diagnostic-list').appendChild(row);
  });
}

$('btn-emergency')?.addEventListener('click', async () => {
  if (!confirm('¿Activar la parada de emergencia? Las acciones que modifican el equipo quedarán bloqueadas.')) return;
  try {
    await api('/api/system/emergency-stop', { method: 'POST' });
    logActivity('PARADA DE EMERGENCIA ACTIVADA.', true);
    await loadStatus();
  } catch (error) { logActivity(error.message, true); }
});
$('btn-clear-emergency')?.addEventListener('click', async () => {
  if (!confirm('¿Cancelar la parada de emergencia?')) return;
  try {
    await api('/api/system/emergency-stop/cancel', { method: 'POST' });
    logActivity('Parada de emergencia cancelada.');
    await loadStatus();
  } catch (error) { logActivity(error.message, true); }
});

const actionExamples = {
  list_files: ['{"directory":""}', 'Lista el contenido de workspace.'],
  read_file: ['{"path":"ejemplo.txt"}', 'Lee archivos de texto dentro de las carpetas autorizadas.'],
  write_file: ['{"path":"ejemplo.txt","content":"Texto de prueba"}', 'Crear o sobrescribir un archivo. Requiere aprobación.'],
  create_folder: ['{"path":"nueva_carpeta"}', 'Crea una carpeta dentro de una raíz autorizada.'],
  delete_file: ['{"path":"archivo.txt"}', 'Elimina un archivo normal. La eliminación es irreversible.'],
  run_script: ['{"script":"status.py","args":[]}', 'Solo ejecuta archivos .py que estén en la lista blanca.'],
  move_cursor: ['{"x":500,"y":300,"duration":0.25}', 'Control opcional del cursor. Debe habilitarse en config/config.yaml.'],
  click: ['{"x":500,"y":300,"button":"left"}', 'Los clics requieren habilitación adicional en config/config.yaml.'],
};
$('action-tool')?.addEventListener('change', () => {
  const toolSelect = $('action-tool');
  const example = actionExamples[toolSelect?.value] || ['{}', 'Herramienta no reconocida.'];
  if ($('action-args')) $('action-args').value = example[0];
  if ($('action-hint')) $('action-hint').textContent = example[1];
  clearApproval();
});

function showActionResult(payload) {
  $('action-result').textContent = JSON.stringify(payload, null, 2);
  logActivity(`Acción ${payload.tool || $('action-tool').value}: ${payload.status || 'resultado recibido'}`,
    ['blocked', 'invalid', 'denied', 'stopped'].includes(payload.status) || !!payload.error);
}
function clearApproval() {
  pendingApproval = null;
  $('approval-box').classList.add('hidden');
}
$('btn-prepare-action')?.addEventListener('click', async () => {
  let args;
  try { args = JSON.parse($('action-args').value || '{}'); }
  catch (error) { showActionResult({ status: 'invalid', error: `JSON inválido: ${error.message}` }); return; }
  if (!args || Array.isArray(args) || typeof args !== 'object') {
    showActionResult({ status: 'invalid', error: 'Los argumentos deben ser un objeto JSON.' }); return;
  }
  clearApproval();
  $('btn-prepare-action').disabled = true;
  $('btn-prepare-action').textContent = 'PREPARANDO…';
  try {
    const data = await api('/api/actions/prepare', {
      method: 'POST',
      body: JSON.stringify({ tool: $('action-tool').value, arguments: args }),
    });
    showActionResult(data);
    if (data.status === 'approval_required') {
      pendingApproval = { tool: data.tool, arguments: args, approval_token: data.approval_token };
      $('approval-description').textContent = `${data.description}. La aprobación caduca en ${data.expires_in_seconds} segundos.`;
      $('approval-box').classList.remove('hidden');
    }
  } catch (error) { showActionResult({ status: 'error', error: error.message }); }
  finally { $('btn-prepare-action').disabled = false; $('btn-prepare-action').textContent = 'PREPARAR / EJECUTAR'; }
});
$('btn-confirm-action')?.addEventListener('click', async () => {
  if (!pendingApproval) return;
  $('btn-confirm-action').disabled = true;
  try {
    const data = await api('/api/actions/confirm', {
      method: 'POST', body: JSON.stringify(pendingApproval),
    });
    showActionResult(data);
    clearApproval();
  } catch (error) { showActionResult({ status: 'error', error: error.message }); clearApproval(); }
  finally { $('btn-confirm-action').disabled = false; }
});
$('btn-cancel-action')?.addEventListener('click', () => {
  clearApproval();
  showActionResult({ status: 'cancelled', message: 'La interfaz canceló la confirmación. El token temporal no se ha utilizado.' });
});


$('btn-generate-plan')?.addEventListener('click', async () => {
  const objective = $('plan-objective').value.trim();
  if (!objective) { $('plan-objective').focus(); return; }
  $('btn-generate-plan').disabled = true;
  $('btn-generate-plan').textContent = 'ANALIZANDO…';
  $('plan-output').classList.remove('hidden');
  $('plan-output').textContent = 'JARVIS-H está descomponiendo el objetivo. No se ejecutará ninguna acción.';
  try {
    const result = await api('/api/plan', { method: 'POST', body: JSON.stringify({ objective }) });
    const structured = [
      result.steps?.length ? `\n\nPASOS ESTRUCTURADOS (${result.steps.length})\n${result.steps.map((step) => `${step.id}. ${step.title}`).join('\n')}` : '',
      result.assumptions?.length ? `\n\nSUPUESTOS / DEPENDENCIAS\n${result.assumptions.map((item) => `• ${item}`).join('\n')}` : '',
      result.risks?.length ? `\n\nRIESGOS\n${result.risks.map((item) => `• ${item}`).join('\n')}` : '',
      result.success_criteria?.length ? `\n\nCRITERIOS DE ÉXITO\n${result.success_criteria.map((item) => `• ${item}`).join('\n')}` : '',
    ].join('');
    $('plan-output').textContent = `${result.plan}${structured}\n\nESTRUCTURA: ${String(result.structure_quality || 'text_only').toUpperCase()}\n${result.note}\nTiempo: ${result.duration_ms} ms`;
    latestGeneratedPlan = result.plan || '';
    $('plan-task-actions')?.classList.toggle('hidden', !result.available || !latestGeneratedPlan);
    logActivity('Plan generado; no se ejecutó ninguna acción.');
  } catch (error) {
    $('plan-output').textContent = `No se pudo generar el plan: ${error.message}`;
    logActivity(`Error al planificar: ${error.message}`, true);
  } finally {
    $('btn-generate-plan').disabled = false;
    $('btn-generate-plan').textContent = 'GENERAR PLAN';
  }
});


$('btn-convert-plan')?.addEventListener('click', async () => {
  if (!latestGeneratedPlan) return;
  const button = $('btn-convert-plan'); button.disabled = true; button.textContent = 'REVISANDO PASOS…';
  try {
    const preview = await api('/api/plan/task-candidates', {
      method: 'POST', body: JSON.stringify({ plan: latestGeneratedPlan }),
    });
    if (!preview.candidates.length) {
      logActivity('No se detectaron pasos numerados o con viñetas que se puedan convertir.', true);
      return;
    }
    const message = preview.candidates.map((title, index) => `${index + 1}. ${title}`).join('\n');
    if (!confirm(`JARVIS-H propone guardar estas tareas pendientes. Revisa la lista; no se ejecutará ninguna acción:\n\n${message}\n\n¿Crear las ${preview.count} tareas?`)) return;
    const saved = await api('/api/plan/tasks-from-steps', {
      method: 'POST', body: JSON.stringify({ titles: preview.candidates }),
    });
    logActivity(`Se guardaron ${saved.count} tareas desde el plan, pendientes de tu gestión.`);
    await loadTasks();
  } catch (error) { logActivity(`No se pudo convertir el plan: ${error.message}`, true); }
  finally { button.disabled = false; button.textContent = 'CONVERTIR PASOS EN TAREAS'; }
});

$('btn-save-correction')?.addEventListener('click', async () => {
  const contexto = $('correction-context').value.trim();
  const errorText = $('correction-error').value.trim();
  const correccion = $('correction-fix').value.trim();
  if (!contexto || !errorText || !correccion) {
    logActivity('Completa contexto, error y corrección para registrar el aprendizaje.', true);
    return;
  }
  try {
    await api('/api/memory/corrections', {
      method: 'POST',
      body: JSON.stringify({ contexto, error: errorText, correccion }),
    });
    $('correction-context').value = '';
    $('correction-error').value = '';
    $('correction-fix').value = '';
    logActivity('Corrección registrada como aprendizaje.');
    await loadMemory();
  } catch (error) {
    logActivity(`No se pudo registrar la corrección: ${error.message}`, true);
  }
});

async function loadTasks() {
  try {
    const data = await api('/api/tasks');
    $('task-list').replaceChildren();
    if (!data.tasks.length) { $('task-list').innerHTML = '<div class="empty-state">No hay tareas registradas.</div>'; return; }
    data.tasks.forEach((task) => {
      const item = document.createElement('div'); item.className = 'task-item';
      const main = document.createElement('div'); main.className = 'task-main';
      const title = document.createElement('b'); title.textContent = task.title;
      const desc = document.createElement('small'); desc.textContent = task.description || 'Sin descripción';
      main.append(title, desc);
      const meta = document.createElement('div'); meta.className = 'task-meta';
      meta.textContent = `${task.status.toUpperCase()} · ${task.priority.toUpperCase()}`;
      const actions = document.createElement('div'); actions.className = 'task-actions';
      const nextStatus = task.status === 'pending' ? 'in_progress' : (task.status === 'in_progress' ? 'done' : 'pending');
      const nextLabel = task.status === 'done' ? 'REABRIR' : (task.status === 'in_progress' ? 'COMPLETAR' : 'INICIAR');
      const toggle = document.createElement('button'); toggle.className = 'mini-button'; toggle.textContent = nextLabel;
      toggle.addEventListener('click', async () => {
        try { await api(`/api/tasks/${task.id}`, { method: 'PATCH', body: JSON.stringify({ status: nextStatus }) }); loadTasks(); }
        catch (error) { logActivity(error.message, true); }
      });
      const del = document.createElement('button'); del.className = 'mini-button delete'; del.textContent = 'BORRAR';
      del.addEventListener('click', async () => {
        if (!confirm(`¿Eliminar la tarea “${task.title}”?`)) return;
        try { await api(`/api/tasks/${task.id}`, { method: 'DELETE' }); loadTasks(); }
        catch (error) { logActivity(error.message, true); }
      });
      actions.append(toggle, del); item.append(main, meta, actions); $('task-list').appendChild(item);
    });
  } catch (error) { $('task-list').textContent = `No se pudieron cargar las tareas: ${error.message}`; }
}
$('btn-add-task')?.addEventListener('click', async () => {
  const title = $('task-title').value.trim();
  if (!title) { $('task-title').focus(); return; }
  try {
    await api('/api/tasks', { method: 'POST', body: JSON.stringify({
      title, description: $('task-description').value.trim(), priority: $('task-priority').value,
    }) });
    $('task-title').value = ''; $('task-description').value = '';
    logActivity('Nueva tarea registrada.'); await loadTasks();
  } catch (error) { logActivity(`No se pudo crear la tarea: ${error.message}`, true); }
});
$('btn-refresh-tasks')?.addEventListener('click', loadTasks);

async function loadMemory() {
  try {
    const [factsData, experiencesData, insightsData] = await Promise.all([
      api('/api/memory/facts'), api('/api/memory/experiences'), api('/api/memory/learning-insights'),
    ]);
    $('fact-list').replaceChildren();
    if (!factsData.facts.length) $('fact-list').innerHTML = '<div class="empty-state">No hay recuerdos guardados.</div>';
    factsData.facts.forEach((fact) => {
      const row = document.createElement('div'); row.className = 'fact-item';
      const text = document.createElement('div'); text.style.flex = '1';
      const p = document.createElement('p'); p.textContent = fact.fact;
      const small = document.createElement('small'); small.textContent = `${fact.source} · confianza ${Math.round(fact.confidence * 100)}%`;
      text.append(p, small);
      const del = document.createElement('button'); del.className = 'fact-delete'; del.textContent = 'BORRAR';
      del.addEventListener('click', async () => {
        if (!confirm('¿Eliminar este recuerdo de forma permanente?')) return;
        try { await api(`/api/memory/facts/${fact.id}`, { method: 'DELETE' }); loadMemory(); }
        catch (error) { logActivity(error.message, true); }
      });
      row.append(text, del); $('fact-list').appendChild(row);
    });
    $('learning-insights').replaceChildren();
    const summary = document.createElement('div'); summary.className = 'metrics-row';
    const total = document.createElement('span'); total.textContent = `EXPERIENCIAS: ${insightsData.total_experiences}`;
    const rate = document.createElement('b'); rate.textContent = `ÉXITO: ${Math.round(insightsData.success_rate * 100)}%`;
    summary.append(total, rate); $('learning-insights').appendChild(summary);
    (insightsData.by_tool || []).forEach((item) => {
      const row = document.createElement('div'); row.className = 'metrics-row';
      const name = document.createElement('span'); name.textContent = `${item.tool} · ${item.attempts} intentos`;
      const value = document.createElement('b'); value.textContent = `${Math.round(item.success_rate * 100)}% · ${Math.round(item.average_duration_ms)} ms`;
      row.append(name, value); $('learning-insights').appendChild(row);
    });
    if (!insightsData.total_experiences) $('learning-insights').textContent = 'Todavía no hay suficientes experiencias registradas para detectar patrones.';
    $('experience-list').replaceChildren();
    if (!experiencesData.experiences.length) $('experience-list').textContent = 'Sin experiencias registradas.';
    experiencesData.experiences.forEach((experience) => {
      const row = document.createElement('div'); row.className = 'experience-item';
      row.textContent = `${experience.task}: ${experience.result}`;
      const small = document.createElement('small');
      small.textContent = `${experience.tool} · ${experience.success ? 'CORRECTO' : 'REVISAR'} · ${experience.duration_ms} ms`;
      row.appendChild(small); $('experience-list').appendChild(row);
    });
  } catch (error) { $('fact-list').textContent = `No se pudo cargar la memoria: ${error.message}`; }
}
$('btn-save-fact')?.addEventListener('click', async () => {
  const fact = $('fact-input').value.trim();
  if (!fact) return;
  try {
    await api('/api/memory/facts', { method: 'POST', body: JSON.stringify({ fact, source: 'usuario', confidence: 1 }) });
    $('fact-input').value = ''; logActivity('Recuerdo guardado explícitamente.'); await loadMemory();
  } catch (error) { logActivity(`No se pudo guardar el recuerdo: ${error.message}`, true); }
});
$('btn-refresh-memory')?.addEventListener('click', loadMemory);
$('btn-refresh-insights')?.addEventListener('click', loadMemory);
$('btn-search-memory')?.addEventListener('click', async () => {
  const query = $('memory-search-query').value.trim();
  if (!query) return;
  try {
    const data = await api(`/api/memory/search?q=${encodeURIComponent(query)}&limit=10`);
    $('memory-search-results').replaceChildren();
    if (!data.results.length) { $('memory-search-results').textContent = 'No encontré recuerdos relacionados.'; return; }
    data.results.forEach((item) => {
      const row = document.createElement('div'); row.className = 'experience-item';
      row.textContent = `[${item.kind.toUpperCase()} · ${Math.round(item.score * 100)}%] ${item.text}`;
      $('memory-search-results').appendChild(row);
    });
  } catch (error) { $('memory-search-results').textContent = error.message; }
});
$('memory-search-query')?.addEventListener('keydown', (event) => {
  if (event.key === 'Enter') $('btn-search-memory').click();
});
$('btn-consolidate-memory')?.addEventListener('click', async () => {
  if (!confirm('¿Eliminar duplicados exactos de los recuerdos? Se conservará el registro más reciente.')) return;
  try {
    const result = await api('/api/memory/consolidate', { method: 'POST', body: '{}' });
    logActivity(`Memoria optimizada: ${result.duplicates_removed} duplicados y ${result.orphan_embeddings_removed || 0} vectores huérfanos eliminados.`);
    await loadMemory();
  } catch (error) { logActivity(`No se pudo consolidar la memoria: ${error.message}`, true); }
});

async function loadDesktopRegions() {
  try {
    const data = await api('/api/desktop/regions');
    const enabled = data.enabled ? 'ACTIVO EN CONFIGURACIÓN' : 'DESACTIVADO EN CONFIGURACIÓN';
    const click = data.allow_click ? 'clic permitido (requiere confirmar cada acción)' : 'clic desactivado';
    $('desktop-scope-status').textContent = `Control: ${enabled} · ${click} · ${data.regions.length} zonas autorizadas.`;
    $('desktop-region-list').replaceChildren();
    if (!data.regions.length) {
      const empty = document.createElement('div'); empty.className = 'empty-state';
      empty.textContent = 'Todavía no has autorizado ninguna zona de pantalla.';
      $('desktop-region-list').appendChild(empty);
    }
    data.regions.forEach((region) => {
      const row = document.createElement('div'); row.className = 'region-item';
      const description = document.createElement('span');
      description.textContent = `${region.label} · X:${region.x} Y:${region.y} · ${region.width}×${region.height}px`;
      const remove = document.createElement('button'); remove.className = 'mini-button delete'; remove.textContent = 'REVOCAR';
      remove.addEventListener('click', async () => {
        if (!confirm(`¿Revocar la zona “${region.label}”?`)) return;
        try { await api(`/api/desktop/regions/${encodeURIComponent(region.id)}`, { method: 'DELETE' }); loadDesktopRegions(); }
        catch (error) { logActivity(error.message, true); }
      });
      row.append(description, remove); $('desktop-region-list').appendChild(row);
    });
  } catch (error) {
    $('desktop-scope-status').textContent = `No se pudieron consultar las zonas: ${error.message}`;
  }
}

$('btn-add-region')?.addEventListener('click', async () => {
  const payload = {
    label: $('region-label').value.trim(),
    x: Number($('region-x').value), y: Number($('region-y').value),
    width: Number($('region-width').value), height: Number($('region-height').value),
  };
  if (!payload.label || !$('region-x').value || !$('region-y').value || !$('region-width').value || !$('region-height').value) {
    logActivity('Completa nombre, coordenadas, ancho y alto de la zona.', true); return;
  }
  try {
    await api('/api/desktop/regions', { method: 'POST', body: JSON.stringify(payload) });
    ['region-label','region-x','region-y','region-width','region-height'].forEach((id) => $(id).value = '');
    logActivity(`Zona de escritorio autorizada: ${payload.label}.`);
    await loadDesktopRegions();
  } catch (error) { logActivity(`No se pudo autorizar la zona: ${error.message}`, true); }
});

function clearEvolutionProposal() {
  evolutionApproval = null;
  $('evolution-review').classList.add('hidden');
}

async function loadEvolutionProposals() {
  try {
    const data = await api('/api/evolution/proposals');
    if (data.proposals.length) {
      $('evolution-result').querySelector('.result-output').textContent =
        data.proposals.map((p) => `${p.proposal_id}: ${p.summary} · ${p.expires_in_seconds}s`).join('\n');
    }
  } catch (error) { logActivity(`No se pudo consultar autoevolución: ${error.message}`, true); }
}

$('btn-propose-evolution')?.addEventListener('click', async () => {
  const objective = $('evolution-objective').value.trim();
  if (!objective) { $('evolution-objective').focus(); return; }
  clearEvolutionProposal();
  const button = $('btn-propose-evolution');
  button.disabled = true; button.textContent = 'ANALIZANDO CÓDIGO…';
  $('evolution-result').querySelector('.result-output').textContent =
    'JARVIS-H está analizando los módulos permitidos. Todavía no se ha modificado ningún archivo.';
  try {
    const data = await api('/api/evolution/propose', {
      method: 'POST', body: JSON.stringify({ objective }),
    });
    evolutionApproval = { proposal_id: data.proposal_id, approval_token: data.approval_token };
    $('evolution-summary').textContent = `${data.summary}\nCaduca en ${data.expires_in_seconds} segundos. ${data.note}`;
    $('evolution-files').textContent = data.files.map((f) => `${f.path} · ${f.old_chars} → ${f.new_chars} caracteres`).join('\n');
    $('evolution-diff').textContent = data.preview || 'No hay diferencias visibles.';
    $('evolution-review').classList.remove('hidden');
    $('evolution-result').querySelector('.result-output').textContent = 'Propuesta preparada. Revisa el diff antes de aprobar.';
    logActivity('Autoevolución: propuesta generada; código sin modificar.');
  } catch (error) {
    $('evolution-result').querySelector('.result-output').textContent = `No se pudo generar una propuesta segura: ${error.message}`;
    logActivity(`Autoevolución no disponible: ${error.message}`, true);
  } finally { button.disabled = false; button.textContent = 'ANALIZAR Y PREPARAR PROPUESTA'; }
});

$('btn-approve-evolution')?.addEventListener('click', async () => {
  if (!evolutionApproval) return;
  if (!confirm('¿Revisaste los cambios y autorizas aplicarlos? Se hará una copia de seguridad y se ejecutarán las pruebas.')) return;
  const button = $('btn-approve-evolution'); button.disabled = true; button.textContent = 'APLICANDO Y PROBANDO…';
  try {
    const result = await api('/api/evolution/apply', {
      method: 'POST', body: JSON.stringify(evolutionApproval),
    });
    $('evolution-result').querySelector('.result-output').textContent =
      `${result.message || result.error || result.status}\n${result.tests || ''}\nCopia: ${result.backup || '—'}`;
    logActivity(result.status === 'applied' ? 'Autoevolución aplicada; reinicio requerido.' : 'Autoevolución revertida o denegada.', result.status !== 'applied');
    clearEvolutionProposal();
  } catch (error) {
    $('evolution-result').querySelector('.result-output').textContent = `No se aplicó la propuesta: ${error.message}`;
    clearEvolutionProposal();
  } finally { button.disabled = false; button.textContent = 'APROBAR Y APLICAR'; }
});
$('btn-cancel-evolution')?.addEventListener('click', () => {
  clearEvolutionProposal();
  $('evolution-result').querySelector('.result-output').textContent = 'Propuesta rechazada desde la interfaz. No se modificó ningún archivo.';
  logActivity('Propuesta de autoevolución rechazada por el usuario.');
});

$('btn-check-models')?.addEventListener('click', async () => {
  $('btn-check-models').textContent = 'COMPROBANDO…';
  try {
    const result = await api('/api/models/check', { method: 'POST' });
    const status = await api('/api/status');
    renderDiagnostics(status, result);
    loadMetrics();
    $('llm-status').textContent = result.status === 'online' ? 'CONECTADO' : 'SIN CONEXIÓN';
    $('llm-light').classList.toggle('online', result.status === 'online');
    $('llm-light').style.background = result.status === 'online' ? 'var(--green)' : 'var(--red)';
    logActivity(result.status === 'online' ? 'Ollama responde.' : 'No se pudo conectar con Ollama.', result.status !== 'online');
  } catch (error) { logActivity(`Diagnóstico fallido: ${error.message}`, true); }
  finally { $('btn-check-models').textContent = 'COMPROBAR OLLAMA ↻'; }
});



// JARVIS-H 5.6 — aprendizaje supervisado, sesiones y autodiagnóstico.
function localDate(epochSeconds) {
  return new Date(epochSeconds * 1000).toLocaleString('es-PE', { dateStyle: 'medium', timeStyle: 'short' });
}
function emptyRow(container, text) {
  const empty = document.createElement('div'); empty.className = 'empty-state'; empty.textContent = text; container.appendChild(empty);
}
async function loadNotifications() {
  const target = $('notification-list'); if (!target) return;
  try {
    const data = await api('/api/notifications?limit=100');
    $('notification-unread').textContent = `${data.unread} SIN LEER`;
    target.replaceChildren();
    if (!data.notifications.length) { emptyRow(target, 'No hay notificaciones todavía.'); return; }
    data.notifications.forEach((item) => {
      const row = document.createElement('div'); row.className = 'fact-item';
      const content = document.createElement('div'); content.style.flex = '1';
      const title = document.createElement('b'); title.textContent = `${item.read ? '✓ ' : '● '}${item.title}`;
      const body = document.createElement('p'); body.textContent = item.message;
      const meta = document.createElement('small'); meta.textContent = `${item.category.toUpperCase()} · ${item.severity.toUpperCase()} · ${localDate(item.created_at)}`;
      content.append(title, body, meta); row.appendChild(content);
      if (!item.read) {
        const button = document.createElement('button'); button.className = 'mini-button'; button.textContent = 'LEÍDA';
        button.addEventListener('click', async () => { try { await api(`/api/notifications/${item.id}/read`, { method: 'POST', body: '{}' }); loadNotifications(); } catch (error) { logActivity(error.message, true); } });
        row.appendChild(button);
      }
      target.appendChild(row);
    });
  } catch (error) { target.textContent = `No se pudieron cargar las notificaciones: ${error.message}`; }
}
async function loadReminders() {
  const target = $('reminder-list'); if (!target) return;
  try {
    const data = await api('/api/reminders');
    $('scheduler-state').textContent = data.scheduler_alive ? 'ACTIVO' : 'DETENIDO';
    target.replaceChildren();
    if (!data.reminders.length) { emptyRow(target, 'No hay recordatorios programados.'); return; }
    data.reminders.forEach((item) => {
      const row = document.createElement('div'); row.className = 'fact-item';
      const content = document.createElement('div'); content.style.flex = '1';
      const title = document.createElement('b'); title.textContent = item.title;
      const body = document.createElement('p'); body.textContent = item.message;
      const meta = document.createElement('small'); meta.textContent = `${item.enabled ? 'ACTIVO' : 'PAUSADO / COMPLETADO'} · ${localDate(item.due_at)} · ${item.interval_seconds ? `cada ${item.interval_seconds}s` : 'una vez'} · activaciones: ${item.fire_count}`;
      content.append(title, body, meta); row.appendChild(content);
      if (item.interval_seconds !== null || item.enabled) {
        const toggle = document.createElement('button'); toggle.className = 'mini-button'; toggle.textContent = item.enabled ? 'PAUSAR' : 'REANUDAR';
        toggle.addEventListener('click', async () => { try { await api(`/api/reminders/${encodeURIComponent(item.id)}`, { method: 'PATCH', body: JSON.stringify({ enabled: !item.enabled }) }); loadReminders(); } catch (error) { logActivity(error.message, true); } });
        row.appendChild(toggle);
      }
      const remove = document.createElement('button'); remove.className = 'mini-button delete'; remove.textContent = 'ELIMINAR';
      remove.addEventListener('click', async () => { try { await api(`/api/reminders/${encodeURIComponent(item.id)}`, { method: 'DELETE' }); loadReminders(); } catch (error) { logActivity(error.message, true); } });
      row.appendChild(remove); target.appendChild(row);
    });
  } catch (error) { target.textContent = `No se pudieron cargar los recordatorios: ${error.message}`; }
}
$('reminder-repeat')?.addEventListener('change', () => $('reminder-repeat-custom').classList.toggle('hidden', $('reminder-repeat').value !== 'custom'));
$('btn-create-reminder')?.addEventListener('click', async () => {
  const title = $('reminder-title').value.trim();
  const message = $('reminder-message').value.trim();
  const dueValue = $('reminder-due').value;
  const repeatValue = $('reminder-repeat').value;
  let interval = repeatValue === 'custom' ? Number($('reminder-repeat-custom').value) : Number(repeatValue);
  if (!title || !message || !dueValue) { logActivity('Completa título, fecha y mensaje del recordatorio.', true); return; }
  if (repeatValue === 'custom' && (!Number.isInteger(interval) || interval < 60 || interval > 31536000)) { logActivity('El intervalo personalizado debe estar entre 60 y 31536000 segundos.', true); return; }
  const dueAt = new Date(dueValue);
  if (Number.isNaN(dueAt.getTime())) { logActivity('La fecha del recordatorio no es válida.', true); return; }
  try {
    await api('/api/reminders', { method: 'POST', body: JSON.stringify({ title, message, due_at: dueAt.toISOString(), interval_seconds: interval || null }) });
    ['reminder-title','reminder-message','reminder-due','reminder-repeat-custom'].forEach((id) => $(id).value = '');
    $('reminder-repeat').value = '0'; $('reminder-repeat-custom').classList.add('hidden');
    logActivity(`Recordatorio programado: ${title}.`); await loadReminders();
  } catch (error) { logActivity(`No se pudo programar: ${error.message}`, true); }
});
$('btn-refresh-reminders')?.addEventListener('click', loadReminders);
$('btn-refresh-notifications')?.addEventListener('click', loadNotifications);
$('btn-mark-notifications')?.addEventListener('click', async () => { try { await api('/api/notifications/read-all', { method: 'POST', body: '{}' }); loadNotifications(); } catch (error) { logActivity(error.message, true); } });

async function loadKnowledge(query = '') {
  const target = $('knowledge-results'); if (!target) return;
  try {
    const data = query ? await api(`/api/knowledge/search?q=${encodeURIComponent(query)}&limit=100`) : await api('/api/knowledge?limit=200');
    $('knowledge-index-state').textContent = data.fts5 ? 'FTS5 ACTIVO' : 'BÚSQUEDA BÁSICA';
    const notes = query ? data.results : data.notes;
    target.replaceChildren();
    if (!notes.length) { emptyRow(target, query ? 'No encontré notas coincidentes.' : 'Todavía no hay notas guardadas.'); return; }
    notes.forEach((note) => {
      const row = document.createElement('div'); row.className = 'fact-item';
      const content = document.createElement('div'); content.style.flex = '1';
      const title = document.createElement('b'); title.textContent = note.title;
      const body = document.createElement('p'); body.textContent = note.body.length > 900 ? `${note.body.slice(0, 900)}…` : note.body;
      const meta = document.createElement('small'); meta.textContent = `${(note.tags || []).join(' · ') || 'SIN ETIQUETAS'} · actualizado ${localDate(note.updated_at)}`;
      content.append(title, body, meta); row.appendChild(content);
      const remove = document.createElement('button'); remove.className = 'mini-button delete'; remove.textContent = 'BORRAR';
      remove.addEventListener('click', async () => { if (!confirm(`¿Eliminar la nota “${note.title}”?`)) return; try { await api(`/api/knowledge/${note.id}`, { method: 'DELETE' }); loadKnowledge($('knowledge-query').value.trim()); } catch (error) { logActivity(error.message, true); } });
      row.appendChild(remove); target.appendChild(row);
    });
  } catch (error) { target.textContent = `No se pudo consultar la biblioteca: ${error.message}`; }
}
$('btn-save-knowledge')?.addEventListener('click', async () => {
  const title = $('knowledge-title').value.trim(), body = $('knowledge-body').value.trim();
  const tags = $('knowledge-tags').value.split(',').map((value) => value.trim()).filter(Boolean);
  if (!title || !body) { logActivity('La nota necesita título y contenido.', true); return; }
  try {
    await api('/api/knowledge', { method: 'POST', body: JSON.stringify({ title, body, tags }) });
    ['knowledge-title','knowledge-body','knowledge-tags'].forEach((id) => $(id).value = '');
    logActivity(`Nota guardada en la biblioteca: ${title}.`); await loadKnowledge();
  } catch (error) { logActivity(`No se pudo guardar la nota: ${error.message}`, true); }
});
$('btn-search-knowledge')?.addEventListener('click', () => loadKnowledge($('knowledge-query').value.trim()));
$('knowledge-query')?.addEventListener('keydown', (event) => { if (event.key === 'Enter') $('btn-search-knowledge').click(); });
$('btn-refresh-knowledge')?.addEventListener('click', () => { $('knowledge-query').value = ''; loadKnowledge(); });

async function loadWorkflows() {
  const target = $('workflow-list'); if (!target) return;
  try {
    const data = await api('/api/workflows'); target.replaceChildren();
    if (!data.workflows.length) { emptyRow(target, 'Todavía no hay flujos guardados.'); return; }
    data.workflows.forEach((workflow) => {
      const row = document.createElement('div'); row.className = 'fact-item';
      const content = document.createElement('div'); content.style.flex = '1';
      const title = document.createElement('b'); title.textContent = workflow.name;
      const body = document.createElement('p'); body.textContent = workflow.description || 'Sin descripción';
      const meta = document.createElement('small'); meta.textContent = `${workflow.steps.length} pasos · ${workflow.steps.map((step) => step.skill_id).join(' → ')}`;
      content.append(title, body, meta); row.appendChild(content);
      const run = document.createElement('button'); run.className = 'mini-button'; run.textContent = 'EJECUTAR';
      run.addEventListener('click', async () => {
        if (!confirm(`¿Ejecutar el flujo “${workflow.name}”? Se ejecutarán ${workflow.steps.length} habilidades locales seguras.`)) return;
        run.disabled = true; run.textContent = 'EJECUTANDO…';
        let flowInput = {};
        const rawInput = prompt('Datos JSON para {{input}} (deja {} si no se necesitan):', '{}');
        if (rawInput === null) { run.disabled = false; run.textContent = 'EJECUTAR'; return; }
        try { flowInput = JSON.parse(rawInput || '{}'); } catch { logActivity('La entrada del flujo no es JSON válido.', true); run.disabled = false; run.textContent = 'EJECUTAR'; return; }
        if (!flowInput || typeof flowInput !== 'object' || Array.isArray(flowInput)) { logActivity('La entrada del flujo debe ser un objeto JSON.', true); run.disabled = false; run.textContent = 'EJECUTAR'; return; }
        try { const result = await api(`/api/workflows/${encodeURIComponent(workflow.id)}/run`, { method: 'POST', body: JSON.stringify({ input: flowInput }) });
          logActivity(`Flujo ${workflow.name}: ${result.run.status}.`); await loadWorkflowRuns();
          const details = result.run.steps.map((step) => `${step.index}. ${step.label}: ${JSON.stringify(step.result)}`).join('\n');
          alert(`${result.run.status.toUpperCase()}\n${details}${result.run.error ? `\n${result.run.error}` : ''}`);
        } catch (error) { logActivity(`Falló el flujo: ${error.message}`, true); }
        finally { run.disabled = false; run.textContent = 'EJECUTAR'; }
      });
      const remove = document.createElement('button'); remove.className = 'mini-button delete'; remove.textContent = 'BORRAR';
      remove.addEventListener('click', async () => { if (!confirm(`¿Borrar el flujo “${workflow.name}”?`)) return; try { await api(`/api/workflows/${encodeURIComponent(workflow.id)}`, { method: 'DELETE' }); loadWorkflows(); } catch (error) { logActivity(error.message, true); } });
      row.append(run, remove); target.appendChild(row);
    });
  } catch (error) { target.textContent = `No se pudieron cargar los flujos: ${error.message}`; }
}
async function loadWorkflowRuns() {
  const target = $('workflow-runs'); if (!target) return;
  try {
    const data = await api('/api/workflows/runs?limit=30'); target.replaceChildren();
    if (!data.runs.length) { emptyRow(target, 'No hay ejecuciones todavía.'); return; }
    data.runs.forEach((run) => {
      const row = document.createElement('div'); row.className = 'experience-item';
      const detail = run.results.map((step) => `${step.label} (${step.skill_id})`).join(' → ');
      row.textContent = `${run.workflow_name} · ${run.status.toUpperCase()} · ${localDate(run.started_at)} · ${detail}${run.error ? ` · ${run.error}` : ''}`;
      target.appendChild(row);
    });
  } catch (error) { target.textContent = `No se pudo consultar el historial: ${error.message}`; }
}
$('btn-create-workflow')?.addEventListener('click', async () => {
  const name = $('workflow-name').value.trim(), description = $('workflow-description').value.trim();
  let steps;
  try { steps = JSON.parse($('workflow-steps').value); }
  catch (error) { logActivity(`El JSON de los pasos no es válido: ${error.message}`, true); return; }
  try {
    const data = await api('/api/workflows', { method: 'POST', body: JSON.stringify({ name, description, steps }) });
    $('workflow-name').value = ''; $('workflow-description').value = '';
    logActivity(`Flujo guardado: ${data.workflow.name}.`); await loadWorkflows();
  } catch (error) { logActivity(`No se pudo guardar el flujo: ${error.message}`, true); }
});
$('btn-refresh-workflows')?.addEventListener('click', loadWorkflows);


$('btn-ingest-document')?.addEventListener('click', async () => {
  const path = prompt('Ruta del documento dentro de workspace/uploads/ (ej.: workspace/uploads/manual.pdf):');
  if (!path || !path.trim()) return;
  try {
    const result = await api('/api/knowledge/ingest', { method: 'POST', body: JSON.stringify({ path: path.trim(), tags: ['documento', 'ingestado'] }) });
    logActivity(`Documento incorporado: ${result.source} · ${result.created} fragmentos.`);
    await loadKnowledge();
  } catch (error) { logActivity(`No se pudo ingerir el documento: ${error.message}`, true); }
});

async function loadUsageSummary() {
  const target = $('usage-summary'); if (!target) return;
  try {
    const data = await api(`/api/usage/summary?profile_id=${encodeURIComponent(ACTIVE_PROFILE)}`);
    const totals = data.totals || {};
    target.replaceChildren();
    const rows = [
      ['LLAMADAS REGISTRADAS', totals.calls ?? 0],
      ['TOKENS DE ENTRADA', totals.prompt_tokens ?? 0],
      ['TOKENS DE SALIDA', totals.completion_tokens ?? 0],
      ['COSTE USD (CONFIGURADO)', Number(totals.cost_usd || 0).toFixed(6)],
      ['LLAMADAS ESTIMADAS', totals.estimated_calls ?? 0],
      ['DURACIÓN MEDIA', `${Math.round(totals.avg_duration_ms || 0)} ms`],
    ];
    rows.forEach(([label, value]) => {
      const row = document.createElement('div'); row.className = 'diagnostic-row';
      const name = document.createElement('span'); name.textContent = label;
      const val = document.createElement('b'); val.textContent = String(value);
      row.append(name, val); target.appendChild(row);
    });
  } catch (error) { target.textContent = `No se pudieron consultar las métricas: ${error.message}`; }
}
$('btn-refresh-usage')?.addEventListener('click', loadUsageSummary);

async function createFullBackup() {
  const target = $('backup-summary');
  if (target) target.textContent = 'Creando instantáneas SQLite…';
  try {
    const data = await api('/api/backups', { method: 'POST', body: '{}' });
    const backup = data.backup;
    if (target) {
      target.replaceChildren();
      const row = document.createElement('div'); row.className = 'diagnostic-row';
      const left = document.createElement('span'); left.textContent = backup.name;
      const right = document.createElement('b'); right.textContent = `${backup.files.length} BDs · ${(backup.size / 1024).toFixed(1)} KB`;
      row.append(left, right); target.appendChild(row);
      const verify = document.createElement('button'); verify.className = 'mini-button'; verify.textContent = 'VERIFICAR INTEGRIDAD';
      verify.addEventListener('click', async () => {
        try {
          const checked = await api('/api/backups/verify', { method: 'POST', body: JSON.stringify({ name: backup.name }) });
          const status = !checked.verification.valid ? 'no válido' : checked.verification.authenticated ? 'íntegro y autenticado' : 'hashes válidos, pero SIN AUTENTICACIÓN criptográfica';
          logActivity(`Verificación de backup: ${status}.`, !checked.verification.valid || !checked.verification.authenticated);
        } catch (error) { logActivity(`No se pudo verificar el backup: ${error.message}`, true); }
      });
      target.appendChild(verify);
    }
    logActivity(`Backup integral creado: ${backup.files.length} bases SQLite.`);
  } catch (error) { if (target) target.textContent = error.message; logActivity(`Fallo al crear backup: ${error.message}`, true); }
}
$('btn-create-backup')?.addEventListener('click', createFullBackup);

function updateClock() { $('clock').textContent = new Date().toLocaleTimeString('es-PE', { hour12: false }); }
updateClock(); setInterval(updateClock, 1000);
loadStatus(); setInterval(loadStatus, 12000);
refreshConnectivityBadge(); setInterval(refreshConnectivityBadge, 30000);
loadSkills();
loadDesktopRegions();
loadProfiles();
loadUsageSummary();
loadMemoryHistory();

async function loadMemoryHistory() {
  try {
    const data = await api(`/api/memory/recent?session_id=${encodeURIComponent(SESSION_ID)}&profile_id=${encodeURIComponent(ACTIVE_PROFILE)}`);
    if (data.messages.length) {
      $('chat-container').replaceChildren();
      data.messages.forEach((item) => appendMessage(item.content, item.role === 'user' ? 'user' : 'assistant'));
    }
  } catch (error) { logActivity(`No se pudo recuperar el historial: ${error.message}`, true); }
}

$('toggle-emotion-voice')?.addEventListener('change', (event) => { adaptiveVoice = event.target.checked; writeLocalSetting('jarvis_adaptive_voice', adaptiveVoice); });

// 10.1: initialize creative planning and user-supplied original face sprites.
loadCreatorStudioCatalog();
refreshFaceAssetManager();

// v54 · Estudio: bolsillo local (memoria/aviso en este navegador), acentos,
// modo calma, sonidos cortos y escenario de caras del estudio.
const estudioState = {
  accent: localStorage.getItem('jarvisH.accent') || 'ember',
  calm: localStorage.getItem('jarvisH.calm') === '1',
  sound: localStorage.getItem('jarvisH.sound') !== '0',
};
function applyEstudioPrefs() {
  document.documentElement.dataset.accent = estudioState.accent;
  document.documentElement.dataset.calm = estudioState.calm ? '1' : '0';
  const calmToggle = $('toggle-calm'); if (calmToggle) calmToggle.checked = estudioState.calm;
  const soundToggle = $('toggle-sound'); if (soundToggle) soundToggle.checked = estudioState.sound;
}
const estudioAudio = { ctx: null };
function chimeEstudio(kind = 'notify') {
  if (!estudioState.sound) return;
  try {
    const Ctor = window.AudioContext || window.webkitAudioContext;
    if (!Ctor) return;
    if (!estudioAudio.ctx) estudioAudio.ctx = new Ctor();
    const audio = estudioAudio.ctx;
    if (audio.state === 'suspended') audio.resume().catch(() => undefined);
    const now = audio.currentTime;
    const seqs = {
      boot: [[523.25, 0, 0.16], [659.25, 0.14, 0.16], [783.99, 0.28, 0.22]],
      notify: [[880, 0, 0.16], [880, 0.22, 0.2]],
      ok: [[659.25, 0, 0.12]],
      click: [[320, 0, 0.05]],
    };
    for (const [freq, offset, dur] of (seqs[kind] || seqs.notify)) {
      const osc = audio.createOscillator(); const gain = audio.createGain();
      osc.type = 'sine'; osc.frequency.value = freq;
      gain.gain.setValueAtTime(0.0001, now + offset);
      gain.gain.exponentialRampToValueAtTime(kind === 'click' ? 0.05 : 0.12, now + offset + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + offset + dur);
      osc.connect(gain); gain.connect(audio.destination);
      osc.start(now + offset); osc.stop(now + offset + dur + 0.02);
    }
  } catch (error) { /* sin audio: no pasa nada */ }
}
const STUDIO_SPRITES = ['annoyed', 'blushing', 'clenched', 'confused', 'curious', 'evil_smile', 'happy_normal', 'laughing', 'maniacal', 'mp_depressed', 'mp_derpy', 'mp_devious', 'mp_disappointment', 'mp_disgust1', 'mp_disgust2', 'mp_disgust3', 'mp_disgust4', 'mp_dizzy', 'mp_embarrassed', 'mp_erm', 'mp_eye', 'mp_gasp', 'mp_gaspopen', 'mp_glassescool', 'mp_glassesnerd', 'mp_glassesreading', 'mp_goku', 'mp_goofy', 'mp_ha', 'mp_happy', 'mp_heartbroken', 'mp_heh', 'mp_hehe', 'mp_hm', 'mp_hmm', 'mp_hot', 'mp_huh', 'mp_hypnotize1', 'mp_hypnotize2', 'narcissistic', 'normal', 'sad', 'shocked', 'what', 'wink', 'worried']; // v61: +30 caras Mr. Puzzles (lámina D-H) en adición a las 16 de tinta
function estudioSetFace(sprite) {
  const img = $('studio-face');
  if (!img) return;
  const next = `/static/faces/studio/${sprite}.webp`;
  if (!img.src.endsWith(next)) img.src = next;
  const counter = document.querySelector('.studio-tv-count');
  if (counter) {
    const idx = STUDIO_SPRITES.indexOf(sprite);
    if (idx >= 0) counter.textContent = `${idx + 1}/${STUDIO_SPRITES.length}`;
  }
}
// v60: chips de bienvenida del prototipo: rellenan el composer y envían de verdad.
document.querySelectorAll('.welcome-chip').forEach((chip) => {
  chip.addEventListener('click', () => {
    const input = $('user-input');
    if (!input) return;
    input.value = chip.textContent.trim();
    input.focus();
    sendMessage(false);
  });
});
function estudioFaceFromText(text, sender) {
  const t = String(text || '').toLowerCase();
  let sprite = 'normal';
  if (sender === 'user') {
    if (/gracias/.test(t)) sprite = 'blushing';
    else if (/jaj|risas/.test(t)) sprite = 'laughing';
    else if (/chiste|broma/.test(t)) sprite = 'evil_smile';
    else if (/\?/.test(t)) sprite = 'curious';
    else if (/cansad|dormir|sue.o/.test(t)) sprite = 'mp_hmm';
    else if (/piensa|pensando|reflexion/.test(t)) sprite = 'mp_hm';
    else if (/aburrid/.test(t)) sprite = 'mp_derpy';
    else if (/nervios|ansiedad/.test(t)) sprite = 'mp_embarrassed';
    else if (/miedo|asust/.test(t)) sprite = 'mp_gasp';
    else sprite = 'confused';
  } else if (/error|no pude|fall/i.test(t)) sprite = 'annoyed';
  else if (/felicidades|enhorabuena|excelente|perfecto/i.test(t)) sprite = 'happy_normal';
  else if (/orgullos|jugada maestra|brillante/i.test(t)) sprite = 'mp_glassescool';
  else if (/ganamos|victoria|lo logramos|objetivo conseguido/i.test(t)) sprite = 'mp_goku';
  else if (/increible|asombroso|alucinante/i.test(t)) sprite = 'mp_hypnotize1';
  else if (/recuerda|guardado|anotado|recordatorio/i.test(t)) sprite = 'wink';
  estudioSetFace(sprite);
}
const pocketData = (() => {
  try { return JSON.parse(localStorage.getItem('jarvisH.pocket.v54')) || { memories: [], reminders: [], alerts: 0 }; }
  catch (error) { return { memories: [], reminders: [], alerts: 0 }; }
})();
function pocketSave() {
  try { localStorage.setItem('jarvisH.pocket.v54', JSON.stringify(pocketData)); } catch (error) { /* sin espacio: se sigue en memoria */ }
}
function pocketRenderCounts() {
  const m = $('pocket-count-memories'), r = $('pocket-count-reminders'), a = $('pocket-count-alerts');
  if (m) m.textContent = String(pocketData.memories.length);
  if (r) r.textContent = String(pocketData.reminders.length);
  if (a) a.textContent = String(pocketData.alerts);
}
function pocketFire(item, missed) {
  delete pocketTimers[item.id];
  pocketData.reminders = pocketData.reminders.filter((entry) => entry.id !== item.id);
  pocketData.alerts += 1; pocketSave(); pocketRenderCounts();
  chimeEstudio('notify');
  try {
    if (estudioState.sound && 'speechSynthesis' in window) {
      const voice = new SpeechSynthesisUtterance(`Recordatorio: ${item.text}`);
      voice.lang = 'es-ES'; window.speechSynthesis.speak(voice);
    }
  } catch (error) { /* la voz es opcional */ }
  appendMessage(`⏰ Recordatorio${missed ? ' (estaba programado mientras no estabas)' : ''}: ${item.text}`, 'assistant', 'BOLSILLO');
  estudioSetFace('happy_normal');
}
const pocketTimers = {};
function pocketSchedule(item) {
  const delay = item.at - Date.now();
  if (delay <= 0) { pocketFire(item, true); return; }
  const chunk = Math.min(delay, 2147483647);
  pocketTimers[item.id] = setTimeout(() => pocketSchedule(item), chunk);
}
function pocketHandle(rawText) {
  const text = String(rawText || '').trim();
  if (!text) return false;
  if (/^(?:borra|limpia|olvida)(?:\s+todo)?(?:\s|,)?\s*(?:el bolsillo|mis recuerdos(?: del bolsillo)?|los recuerdos del bolsillo)\s*\??$/i.test(text)) {
    for (const item of pocketData.reminders) { if (pocketTimers[item.id]) clearTimeout(pocketTimers[item.id]); }
    pocketData.memories = []; pocketData.reminders = []; pocketData.alerts = 0;
    pocketSave(); pocketRenderCounts();
    appendMessage(text, 'user');
    appendMessage('Bolsillo vaciado: he borrado tus recuerdos y recordatorios guardados en este navegador.', 'assistant', 'BOLSILLO');
    chimeEstudio('ok');
    return true;
  }
  const cancelMatch = text.match(/^(?:cancela|anula|quita)(?:\s+el)?\s+(?:temporizador|recordatorio|aviso)(?:\s+de\s+(.+))?$/i);
  if (cancelMatch) {
    const label = (cancelMatch[1] || '').trim().toLowerCase();
    const idx = pocketData.reminders.findIndex((entry) => !label || entry.text.toLowerCase().includes(label));
    appendMessage(text, 'user');
    if (idx < 0) {
      appendMessage('No tienes recordatorios pendientes en el bolsillo para cancelar.', 'assistant', 'BOLSILLO');
    } else {
      const [item] = pocketData.reminders.splice(idx, 1);
      if (pocketTimers[item.id]) clearTimeout(pocketTimers[item.id]);
      delete pocketTimers[item.id];
      pocketSave(); pocketRenderCounts();
      appendMessage(`Cancelado: «${item.text}».`, 'assistant', 'BOLSILLO');
      chimeEstudio('ok');
    }
    return true;
  }
  const remind = text.match(/^recu[eé]rdame en (\d+(?:[.,]\d+)?)\s*(segundos?|seg|minutos?|min|horas?|h)\b\s*(.*)$/i)
    || text.match(/^(?:pon|crea|inicia)(?:\s+un)?\s+temporizador(?:\s+de)?\s+(\d+(?:[.,]\d+)?)\s*(segundos?|seg|minutos?|min|horas?|h)\b\s*(?:para|de|:)?\s*(.*)$/i);
  if (remind) {
    const amount = parseFloat(remind[1].replace(',', '.'));
    const unit = remind[2].toLowerCase();
    const factor = unit.startsWith('h') ? 3600000 : unit.startsWith('seg') || unit === 'seg' ? 1000 : 60000;
    const label = (remind[3] || '').trim() || 'Tu recordatorio';
    const item = { id: `pocket-${Date.now()}`, text: label, at: Date.now() + amount * factor };
    pocketData.reminders.push(item); pocketSave(); pocketRenderCounts(); pocketSchedule(item);
    appendMessage(text, 'user');
    appendMessage(`De acuerdo. Te aviso dentro de ${remind[1]} ${unit} sobre «${label}». Queda en tu bolsillo, solo en este navegador.`, 'assistant', 'BOLSILLO');
    chimeEstudio('ok');
    return true;
  }
  const list = text.match(/^(?:¿)?\s*(?:qu[ée] recuerdas(?: de m[íi])?|qu[ée] sabes de m[íi]|muestra(?:me)? tu memoria|lista tus recuerdos|mis recuerdos(?: de bolsillo)?|qu[ée] tienes en el bolsillo|muestra(?:me)? el bolsillo|ense(?:ñ|n)ame el bolsillo|que hay en el bolsillo)\s*\??$/i);
  if (list) {
    appendMessage(text, 'user');
    if (!pocketData.memories.length) {
      appendMessage('Todavía no guardo recuerdos tuyos en el bolsillo. Dime «recuerda que…» y lo apuntaré en este navegador.', 'assistant', 'BOLSILLO');
    } else {
      appendMessage(`En tu bolsillo guardo ${pocketData.memories.length} recuerdo(s):\n${pocketData.memories.map((m, i) => `${i + 1}. ${m}`).join('\n')}`, 'assistant', 'BOLSILLO');
    }
    return true;
  }
  const saveMatch = text.match(/^(?:acu[eé]rdate(?:\s+de)?|recu[eé]rdame|recuerda|memoriza|guarda|no olvides)\s+(?:que\s+|:\s*)?(.{3,})$/i);
  if (saveMatch) {
    const note = saveMatch[1].trim();
    pocketData.memories.push(note); pocketSave(); pocketRenderCounts();
    appendMessage(text, 'user');
    appendMessage(`Guardado en tu bolsillo (este navegador): «${note}». Ya llevamos ${pocketData.memories.length} recuerdo(s).${birthdayNoteSuffix(note)}`, 'assistant', 'BOLSILLO');
    chimeEstudio('ok');
    return true;
  }
  return false;
}
function pocketInit() {
  applyEstudioPrefs();
  pocketRenderCounts();
  for (const item of [...pocketData.reminders]) pocketSchedule(item);
  ['ember', 'gold', 'mint'].forEach((name) => {
    $(`accent-${name}`)?.addEventListener('click', () => {
      estudioState.accent = name;
      localStorage.setItem('jarvisH.accent', name);
      applyEstudioPrefs(); chimeEstudio('click'); estudioSetFace('wink');
    });
  });
  $('toggle-calm')?.addEventListener('change', (event) => {
    estudioState.calm = event.target.checked;
    localStorage.setItem('jarvisH.calm', estudioState.calm ? '1' : '0');
    applyEstudioPrefs(); chimeEstudio('click');
  });
  $('toggle-sound')?.addEventListener('change', (event) => {
    estudioState.sound = event.target.checked;
    localStorage.setItem('jarvisH.sound', estudioState.sound ? '1' : '0');
    applyEstudioPrefs(); if (estudioState.sound) chimeEstudio('ok');
  });
  document.querySelectorAll('.studio-panel [data-view], .studio-dock [data-view]').forEach((button) => {
    button.addEventListener('click', () => {
      const tab = document.querySelector(`.nav-tab[data-view="${button.dataset.view}"]`);
      if (tab) tab.click();
    });
  });
}
pocketInit();

// v55 · cumpleaños en el bolsillo, deep-links por hash y aviso en segundo plano.
function parseBirthdayNote(note) {
  const m = String(note || '').match(/cumplea(?:ñ|n)os es (?:el )?(\d{1,2})(?: de (\d{1,2})(?: de (\d{4}))?|[/-](\d{1,2})(?:[/-](\d{2,4}))?)/i);
  if (!m) return null;
  const day = parseInt(m[1], 10);
  const month = parseInt(m[2] || m[4], 10);
  const yearRaw = m[3] || m[5];
  if (!(day >= 1 && day <= 31 && month >= 1 && month <= 12)) return null;
  return { day, month, year: yearRaw ? parseInt(yearRaw, 10) : 0 };
}
function estudioBirthdayNext(stored) {
  const now = new Date();
  const todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  let next = new Date(now.getFullYear(), stored.month - 1, stored.day);
  if (next < todayStart) next = new Date(now.getFullYear() + 1, stored.month - 1, stored.day);
  return { days: Math.round((next - todayStart) / 86400000), date: next };
}
function estudioBirthdaySentence(stored) {
  const { days, date } = estudioBirthdayNext(stored);
  const fecha = date.toLocaleDateString('es-ES', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
  return days === 0 ? ` ¡Hoy es tu cumpleaños (${fecha})!` : ` Faltan ${days} día(s) para tu cumpleaños (${fecha}).`;
}
function birthdayNoteSuffix(note) {
  const stored = parseBirthdayNote(note);
  if (!stored) return '';
  try { localStorage.setItem('jarvisH.pocket.birthday', JSON.stringify(stored)); } catch (error) { /* sin persistencia */ }
  return estudioBirthdaySentence(stored);
}
function birthdayHandle(text) {
  if (!/cu[aá]ntos d[íi]as faltan para (?:mi |tu |su )?cumplea(?:ñ|n)os/i.test(String(text || ''))) return false;
  appendMessage(text, 'user');
  let stored = null;
  try { stored = JSON.parse(localStorage.getItem('jarvisH.pocket.birthday') || 'null'); } catch (error) { stored = null; }
  if (!stored) {
    for (const mem of (pocketData.memories || [])) { stored = parseBirthdayNote(mem); if (stored) break; }
  }
  if (!stored) {
    appendMessage('Aún no sé tu cumpleaños en el bolsillo. Dime «recuerda que mi cumpleaños es el 12 de agosto» y hago la cuenta atrás.', 'assistant', 'BOLSILLO');
  } else {
    appendMessage(`Tu cumpleaños:${estudioBirthdaySentence(stored)}`, 'assistant', 'BOLSILLO');
  }
  return true;
}
const estudioTitleState = { original: null };
function estudioOnReplyDone() {
  if (!document.hidden) return;
  chimeEstudio('notify');
  if (!estudioTitleState.original) estudioTitleState.original = document.title;
  document.title = '● JARVIS-H — respuesta lista';
}
document.addEventListener('visibilitychange', () => {
  if (!document.hidden && estudioTitleState.original) {
    document.title = estudioTitleState.original;
    estudioTitleState.original = null;
  }
});
const hashViewAliases = {
  chat: 'chat-view', conversacion: 'chat-view', habilidades: 'skills-view',
  skills: 'skills-view', labs: 'skills-view', memoria: 'memory-view',
  memory: 'memory-view', tareas: 'tasks-view', tasks: 'tasks-view',
  sistema: 'settings-view', settings: 'settings-view', espacio: 'workspace-view',
  workspace: 'workspace-view', acciones: 'actions-view', flujos: 'workflows-view',
  conocimiento: 'knowledge-view', automatizacion: 'automation-view',
  autoevolucion: 'evolution-view', segundoplano: 'settings-view',
};
function applyHashRoute() {
  const raw = String(location.hash || '').replace(/^#/, '').toLowerCase();
  if (!raw) return;
  const target = hashViewAliases[raw] || raw;
  const tab = document.querySelector(`.nav-tab[data-view="${target}"]`);
  if (tab && !tab.classList.contains('active')) tab.click();
}
document.querySelectorAll('.nav-tab[data-view]').forEach((tab) => {
  tab.addEventListener('click', () => {
    try { history.replaceState(null, '', `#${tab.dataset.view}`); } catch (error) { /* el hash es opcional */ }
  });
});
applyHashRoute();

// v56 · la pestaña LABS abre Habilidades y salta a su rejilla de laboratorios.
document.querySelector('[data-lab-jump]')?.addEventListener('click', () => {
  setTimeout(() => {
    const firstLab = document.querySelector('#skills-view [data-lab]');
    if (firstLab) firstLab.scrollIntoView({ behavior: 'auto', block: 'start' });
  }, 80);
});
