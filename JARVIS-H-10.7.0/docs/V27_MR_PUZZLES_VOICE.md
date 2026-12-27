# v27 — Voz Mr. Puzzles (RVC local) integrada en JARVIS-H

Tu JARVIS ya puede hablar con la voz de un modelo **RVC** local, no con
un MP3: genera el audio con un TTS local en español y lo transforma con
tu modelo `.pth` (+ `.index`). Integrado sobre el JARVIS-H real
(Python + web), con tu GPU **NVIDIA** y TTS **100% local** por defecto.

## Arquitectura

```
┌──────────────┐   ┌───────────────────┐   ┌──────────────────────┐
│ Cerebro IA   │──▶│ TTS local (es)    │──▶│ RVC (tu modelo)      │
│ (respuestas) │   │ XTTS-v2 (+ref.)   │   │ Mr_Puzzles_v2.pth    │
└──────────────┘   │ o Piper si no hay │   │ + .index (opcional)  │
                   └───────────────────┘   └──────────┬───────────┘
                                                      ▼
                              WAV final en runtime/voice/ → la web lo
                              reproduce (panel VOZ MR. PUZZLES · RVC)
                              o el PC con speak(play_audio)
```

Módulos en `voice/`: `rvc_config.py` (configuración YAML+entorno y
estado), `rvc_engine.py` (wrapper seguro de `infer/cli.py`),
`tts_engine.py` (XTTS local + respaldo Piper), `mr_puzzles_pipeline.py`
(`MrPuzzlesVoice.synthesize/speak/aspeak`, con pitch por emoción) y
`player.py` (reproducción en el PC, opcional). Endpoints:
`GET /api/voice/mr-puzzles/status`,
`POST /api/voice/mr-puzzles/synthesize` (CSRF + rate-limit),
`GET /api/voice/mr-puzzles/audio/mr_puzzles_*.wav`.

## Instalación en tu PC (NVIDIA, local)

1. **PyTorch con CUDA** para tu tarjeta (selector oficial de PyTorch,
   acorde a tu driver). Es un requisito previo separado, no va en pip
   requirements de este repo a propósito.
2. **Dependencias de voz del wrapper**:
   `pip install -r requirements-voice-clone.txt`
   (coqui-tts para XTTS, sounddevice/soundfile para el reproductor de PC).
3. **Motor RVC**: clona el proyecto oficial
   `RVC-Project/Retrieval-based-Voice-Conversion-WebUI` en
   `vendor/Retrieval-based-Voice-Conversion-WebUI` y sigue SU guía para
   sus dependencias/modelos auxiliares. Si RVC vive en otro entorno
   virtual, apunta `RVC_PYTHON` a ese intérprete (o `rvc_python` en YAML).
   Verifica con `python infer/cli.py --help` dentro de esa carpeta.
4. **Tu modelo**: coloca `Mr_Puzzles_v2.pth` y el `.index` en
   `voice/models/mr_puzzles/` (esas carpetas están en `.gitignore`:
   tu modelo nunca se sube al repo por accidente).
5. **Voz base para XTTS**: un WAV limpio en español en
   `voice/reference/neutral_es.wav` (no tiene que ser Mr. Puzzles; es la
   voz que XTTS sintetiza y RVC transforma). Sin XTTS/referencia, Piper
   local puede hacer de voz base.
6. **Activa** en `config/config.yaml` → `voice.mr_puzzles.enabled: true`
   (o `MR_PUZZLES_VOICE_ENABLED=1` en tu `.env`).
7. **Comprueba**: `python main.py --doctor` debe decir
   «Voz Mr. Puzzles (RVC): ok». Luego abre la interfaz → panel
   **VOZ MR. PUZZLES · RVC**, escribe un texto y pulsa
   **HABLAR CON VOZ MR. PUZZLES**.

## Variables (con prioridad sobre el YAML)

`RVC_ROOT`, `RVC_PYTHON`, `MR_PUZZLES_MODEL`, `MR_PUZZLES_INDEX`,
`JARVIS_TTS_REFERENCE`, `JARVIS_VOICE_WORK` (salida, defecto
`runtime/voice`), `JARVIS_TTS_LANGUAGE` (`es`), `JARVIS_TTS_DEVICE`
(`cuda`), `JARVIS_VOICE_PLAY` (reproducir también en el PC),
`MR_PUZZLES_PITCH` (semitonos, defecto 0), `MR_PUZZLES_INDEX_RATE`
(0.65–0.75 recomendado), `MR_PUZZLES_F0_METHOD` (`rmvpe`),
`MR_PUZZLES_PROTECT` (0.33), `MR_PUZZLES_RMS_MIX_RATE` (1.0),
`MR_PUZZLES_TIMEOUT` (600 s). Inventario completo en `.env.example`.

## Uso desde código

```python
from voice.mr_puzzles_pipeline import MrPuzzlesVoice

voice = MrPuzzlesVoice(app_config)          # tu config.yaml ya cargada
wav = voice.synthesize("Buenas tardes. Sistemas operativos.")
voice.speak("¿En qué puedo ayudarte?", emotion="excited")  # pitch +2
```

## Seguridad y límites (honestos)

- **Apagado por defecto** y sin descargas automáticas: si faltan el motor
  RVC, el `.pth` o el TTS, el panel y el endpoint lo dicen con la lista
  exacta de piezas que faltan (503), no explotan con traceback.
- La conversión ejecuta **solo** `infer/cli.py` con argv fijo
  (`shell=False`), timeout y cwd en la carpeta RVC. El texto está
  acotado (1000 caracteres) y la API tiene CSRF + rate-limit propio.
- Los WAV salen solo a `runtime/voice/` (fuera de git), con retención de
  los últimos 20; el endpoint de audio solo sirve nombres
  `mr_puzzles_*.wav` de ese directorio.
- **Derechos**: un modelo RVC de una voz/personaje es responsabilidad de
  quien lo obtiene y usa. Este repo no incluye ningún `.pth` ni `.index`
  y no concede derechos sobre voces ajenas; úsalo solo con voces que
  tengas derecho a usar. JARVIS-H sigue sin fingir que la voz es una
  persona real.

## Verificación de esta entrega

`tests/test_133_v27_mr_puzzles_voice.py` (13 tests): resolución
YAML/entorno con tus rutas exactas, parseo tolerante, estado con piezas
faltantes, argv RVC fijo con/sin índice, ejecución sin shell y con
timeout (subproceso falso), pipeline completo con TTS/RVC falsos
(incluye pitch por emoción: base +2 con «excited»), validación de texto,
gating HTTP 403/503, servir audio solo desde el directorio de trabajo,
chequeo del doctor y pins del panel en la interfaz. La conversión real
con GPU/modelo **no** se ejecutó en el sandbox de desarrollo (sin GPU ni
`.pth`): se prueba en tu PC con el paso 7 anterior.
