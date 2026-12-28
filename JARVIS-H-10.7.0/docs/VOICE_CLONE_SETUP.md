# Configuración opcional de perfiles de voz XTTS

Esta función no es necesaria para el resto de JARVIS-H. Permanece desactivada por defecto (`voice.voice_clone_enabled: false`). No descarga pesos ni muestras de voz automáticamente.

## Requisitos

- Python 3.10–3.14.
- PyTorch y `torchaudio` instalados en una compilación compatible con el equipo (CPU o CUDA).
- Coqui TTS (`coqui-tts==0.28.0`), que conserva el import `TTS.api`.
- Un modelo XTTS local y su archivo de configuración local, configurados en `config/config.yaml`.
- Una muestra WAV, MP3, OGG, FLAC o M4A importada en `workspace/uploads`.
- Titularidad de la voz o permiso expreso de su titular.

A partir de `coqui-tts` 0.27.4, PyTorch ya no se instala como dependencia automática; debe elegirse e instalarse aparte para la plataforma adecuada. Consulta la instalación oficial de PyTorch para seleccionar CPU/CUDA.

## Instalación sugerida en entorno virtual

1. Crea un entorno virtual nuevo con Python 3.10–3.14.
2. Instala `torch` y `torchaudio` con la variante CPU o CUDA adecuada para el equipo. Usa las instrucciones oficiales de PyTorch; no copies un índice CUDA de otro sistema.
3. Ejecuta `pip install -r requirements-voice-clone.txt`.
4. Coloca los archivos del modelo XTTS localmente y configura `voice.xtts_model_path` y `voice.xtts_config_path`.
5. Revisa el origen de la muestra y confirma que tienes derecho a crear el perfil.
6. Cambia `voice.voice_clone_enabled` a `true` solo cuando todo esté configurado.
7. Reinicia JARVIS-H y registra el perfil desde Voice Profile Lab.

No instales el paquete antiguo `TTS` y `coqui-tts` en el mismo entorno. Ante incompatibilidades, usa un entorno virtual separado para JARVIS-H.

## Consentimiento y privacidad

La casilla de confirmación es una declaración registrada por el usuario; no verifica independientemente la identidad ni la autorización de la persona. La posesión de un vídeo o audio descargado no equivale a consentimiento. Usa solo tu voz o voces con permiso expreso. El perfil guarda el nombre del archivo y su huella SHA-256; la muestra fuente permanece en el espacio de importaciones y no se copia al paquete de distribución. Revocar un perfil bloquea su uso en JARVIS-H, pero no elimina el archivo original.

Los modelos de voz pueden consumir mucha memoria y tardar en CPU. Esta guía no promete latencia ni calidad concreta; debes probarlo con tu hardware. Las pruebas automatizadas del proyecto simulan el backend XTTS para verificar su integración, pero no sustituyen una prueba de audio real con el modelo descargado.

## Documentación oficial consultada

- Instalación y plataformas de Coqui TTS: https://coqui-tts.readthedocs.io/en/latest/installation.html
- Preguntas frecuentes del fork mantenido y compatibilidad con el paquete antiguo: https://coqui-tts.readthedocs.io/en/latest/faq.html
- Selector oficial de PyTorch CPU/CUDA: https://pytorch.org/get-started/locally/
