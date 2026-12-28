/* JARVIS-H 6.1 emotion-to-prosody adapter. Heuristic, not emotion mind-reading. */
(function (global) {
  'use strict';
  const rules = [
    ['concern', /\b(precaución|cuidado|riesgo|peligro|lo siento|preocup|lamentablemente|error crítico|urgente)\b|⚠️/i],
    ['curious', /\b(interesante|curioso|misterio|pista|¿por qué|¿cómo|descubr|investigu|analicemos|consciente|conciencia|despierto|te sientes|quién eres|quien eres|autoconoc)\b|\?{2}/i],  // v42: lo autorreflexivo suena curioso
    ['excited', /\b(¡|genial|excelente|increíble|fantástico|lo logramos|perfecto|victoria|brillante)\b|!{2,}/i],
    ['proud', /\b(lo hiciste|bien hecho|orgullos[oa]|lo lograste|lo logré|estoy feliz|felicidades|bravo|excelente trabajo|felicitaciones)\b/i],  // v42
    ['playful', /\b(acertijo|truco|sorpresa|revelación|escenario|juego|desafío|puzzle|espectáculo|telón|redoble|damas y caballeros|ta-dá|tada|showrunner|presentador|juguemos)\b/i],  // v43: anfitrión
    ['confident', /\b(confirmado|verificado|solución|con certeza|he comprobado|resultado|en resumen)\b/i],
    ['empathetic', /\b(entiendo|estoy contigo|tranquilo|tranquila|no estás solo|no estás sola|ánimo|apoyo)\b/i],
  ];
  const prosody = Object.freeze({
    neutral: {rate:0.98,pitch:1.00,volume:0.92,playback:1.00,label:'NEUTRA'},
    curious: {rate:1.01,pitch:1.07,volume:0.94,playback:1.02,label:'CURIOSA'},
    excited: {rate:1.08,pitch:1.12,volume:0.98,playback:1.05,label:'ENTUSIASMADA'},
    playful: {rate:1.03,pitch:1.10,volume:0.94,playback:1.03,label:'JUGUETONA'},
    confident:{rate:0.94,pitch:0.94,volume:0.96,playback:0.97,label:'SEGURA'},
    concern: {rate:0.91,pitch:0.93,volume:0.90,playback:0.95,label:'PREOCUPADA'},
    empathetic:{rate:0.93,pitch:1.00,volume:0.90,playback:0.98,label:'EMPÁTICA'},
    proud:     {rate:0.97,pitch:1.06,volume:0.97,playback:1.00,label:'ORGULLOSA'},  // v42
  });
  function deliveryExcited(t) {
    const exclamations = (t.match(/!/g) || []).length + (t.match(/¡/g) || []).length;
    if (exclamations >= 3) return true;
    if (/[😊🙂😄😃🎉🚀✨]/.test(t)) return true;
    const letters = (t.match(/[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]/g) || []).length;
    const uppers = (t.match(/[A-ZÁÉÍÓÚÜÑ]/g) || []).length;
    return letters >= 8 && (uppers / letters) >= 0.6
      && /\b(genial|excelente|fantástico|increíble|felicidades|gracias|logramos|ganamos|vamos)\b/i.test(t);
  }
  // v22: the user's own tone steers the prosody too — how they asked sets
  // the voice (excited request, warm voice; distressed request, empathetic
  // voice), while a concerned answer always wins.
  function requestTone(requestText) {
    const safe = String(requestText ?? '').slice(0, 6000);
    if (!safe.trim()) return 'neutral';
    for (const [emotion, pattern] of rules) if (pattern.test(safe)) return emotion;
    if (/\b(me siento mal|estoy triste|triste|frustrad[oa]|me preocupa|preocupad[oa]|agotad[oa]|abrumad[oa]|llorando|ansioso|ansiosa)\b/i.test(safe)
      || /[😢😭😞😔]/.test(safe)) return 'empathetic';
    if (deliveryExcited(safe)) return 'excited';
    if (/\b(juego|juguemos|reto|chiste|diviert|ríete|sonríe|gracioso)\b/i.test(safe)) return 'playful';
    return 'neutral';
  }
  function detect(text, requestText) {
    const safeText = String(text ?? '').slice(0, 6000);
    let answer = 'neutral';
    for (const [emotion, pattern] of rules) { if (pattern.test(safeText)) { answer = emotion; break; } }
    if (answer === 'concern') return 'concern';
    const tone = requestTone(requestText);
    if (tone === 'empathetic') return 'empathetic';
    if (answer !== 'neutral') return answer;
    if (deliveryExcited(safeText)) return 'excited';
    if (tone === 'excited') return 'excited';
    if (tone === 'playful') return 'playful';
    return 'neutral';
  }
  global.JHVoice = Object.freeze({detect,prosody});
})(typeof window !== 'undefined' ? window : globalThis);
