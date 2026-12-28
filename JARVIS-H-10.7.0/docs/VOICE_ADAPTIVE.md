# JARVIS-H 7.0.0 — voz adaptativa heredada de 6.1

Emotion-to-prosody is a lightweight heuristic over response text, not a model mood detector. It has seven categories:
neutral, curious, excited, playful, confident, concern, empathetic.

Browser speech synthesis: maps each category to small rate/pitch/volume shifts. These are bounded to conservative ranges.
Local Piper: synthesis remains unchanged; playback rate and volume are adjusted slightly after generation. This can alter perceived pitch/timbre but may affect naturalness. No emotional prosody model is trained in this release.

Use the **VOZ ADAPTATIVA** control to disable the mapping. The chosen preference is stored in local browser storage. No emotion labels are uploaded or saved.

Tests: `node tests/frontend/test_emotion_voice.cjs`; pytest includes this test when Node.js is available.


## Conversación local en segundo plano 7.0

`voice/background_listener.py` implementa un servicio opcional de micrófono: VAD por energía, Faster-Whisper para transcripción y Piper opcional para responder con audio. Instala `requirements-voice-local.txt`; descarga/configura el modelo Whisper y el modelo Piper compatibles con tu idioma y equipo. Después habilita `background_voice.enabled: true` de forma consciente y usa los controles de iniciar/detener del HUD.

El modo no tiene wake word: no se activa solo al oír una frase. La captura empieza tras una orden explícita y se detiene con el control de parada. Los bloques se procesan en memoria y no se guardan como grabación. La disponibilidad real depende del micrófono, drivers, dispositivo de salida, modelos descargados y recursos del equipo. No se ha certificado el funcionamiento con todos los dispositivos Windows.

La imitación/clonación de una voz concreta no se incluye en esta versión. Requiere un flujo separado de consentimiento y derechos de uso de las muestras.
