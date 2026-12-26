/* JARVIS-H 6.1 emotion-to-prosody adapter. Heuristic, not emotion mind-reading. */
(function (global) {
  'use strict';
  const rules = [
    ['concern', /\b(precaución|cuidado|riesgo|peligro|lo siento|preocup|lamentablemente|error crítico|urgente)\b|⚠️/i],
    ['curious', /\b(interesante|curioso|misterio|pista|¿por qué|¿cómo|descubr|investigu|analicemos)\b|\?{2}/i],
    ['excited', /\b(¡|genial|excelente|increíble|fantástico|lo logramos|perfecto|victoria|brillante)\b|!{2,}/i],
    ['playful', /\b(acertijo|truco|sorpresa|revelación|escenario|juego|desafío|puzzle)\b/i],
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
  });
  function detect(text) {
    const safeText = String(text ?? '');
    for (const [emotion, pattern] of rules) if (pattern.test(safeText)) return emotion;
    return 'neutral';
  }
  global.JHVoice = Object.freeze({detect,prosody});
})(typeof window !== 'undefined' ? window : globalThis);
