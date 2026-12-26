"""Estado e información del sistema de voz del navegador.

El micrófono se activa únicamente cuando el usuario pulsa el botón de voz. La
síntesis de voz se puede activar o desactivar desde la interfaz.
"""
from dataclasses import dataclass


@dataclass
class VoiceStatus:
    stt_provider: str = "browser_web_speech"
    tts_provider: str = "browser_speech_synthesis"
    available: bool = True
    always_listening: bool = False
    note: str = (
        "La entrada de voz solo se activa por solicitud del usuario. "
        "La salida hablada se controla desde la interfaz. La disponibilidad depende del navegador."
    )


class VoiceManager:
    def __init__(self, config: dict | None = None) -> None:
        config = config or {}
        voice = config.get("voice", {})
        self.language = voice.get("language", "es-PE")
        self.status = VoiceStatus(
            stt_provider="local_faster_whisper" if voice.get("local_stt_enabled", False) else "browser_web_speech",
            tts_provider="local_piper" if voice.get("local_tts_enabled", False) else "browser_speech_synthesis",
            note=("Los proveedores locales están configurados; se cargan bajo demanda. "
                  "El micrófono solo se activa manualmente y no hay escucha permanente.")
                 if voice.get("local_stt_enabled", False) or voice.get("local_tts_enabled", False)
                 else VoiceStatus.note,
        )

    def get_status(self) -> dict:
        return {"language": self.language, **self.status.__dict__}
