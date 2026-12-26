import base64
import pytest
from voice.local_voice import LocalVoiceService


def test_local_voice_disabled_by_default():
    service = LocalVoiceService({"voice": {}})
    with pytest.raises(RuntimeError, match="desactivado"):
        service.transcribe(base64.b64encode(b"audio").decode())
    with pytest.raises(RuntimeError, match="desactivada"):
        service.synthesize("Hola")


def test_audio_base64_validation():
    with pytest.raises(ValueError):
        LocalVoiceService._decode_audio("not base64!!!")
    with pytest.raises(ValueError):
        LocalVoiceService._decode_audio("")
