from __future__ import annotations

import queue
import threading
from typing import Any, Callable


class BackgroundVoiceListener:
    """Explicitly enabled local VAD/STT/TTS loop. Audio is processed in memory and not recorded."""
    def __init__(self, config: dict[str, Any] | None = None) -> None:
        cfg = (config or {}).get("background_voice", {})
        self.enabled = cfg.get("enabled", False) is True
        self.language = str(cfg.get("language", "es"))[:8]
        self.sample_rate = max(8000, min(int(cfg.get("sample_rate", 16000)), 48000))
        self.block_ms = max(20, min(int(cfg.get("block_ms", 100)), 200))
        self.silence_ms = max(400, min(int(cfg.get("silence_ms", 900)), 3000))
        self.energy_threshold = max(100, min(int(cfg.get("energy_threshold", 550)), 6000))
        self.max_utterance_seconds = max(3, min(int(cfg.get("max_utterance_seconds", 18)), 45))
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._queue: queue.Queue[bytes] = queue.Queue(maxsize=80)
        self._stream = None
        self._status = "stopped"
        self._last_error: str | None = None
        self._last_transcript: str = ""
        self._lock = threading.Lock()
        self._model = None
        self._callback: Callable[[str], str] | None = None

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {"enabled_by_config": self.enabled, "state": self._status,
                    "last_error": self._last_error, "last_transcript": self._last_transcript,
                    "audio_saved": False, "requires_explicit_start": True}

    def start(self, callback: Callable[[str], str]) -> dict[str, Any]:
        if not self.enabled:
            raise RuntimeError("La voz persistente está desactivada. Configura background_voice.enabled: true.")
        if not callable(callback): raise ValueError("Falta el procesador de voz.")
        if self._thread and self._thread.is_alive(): return self.status()
        import importlib.util as _importlib_util
        try:
            _voice_missing = any(_importlib_util.find_spec(_name) is None
                                 for _name in ("sounddevice", "numpy", "faster_whisper"))
        except Exception:
            _voice_missing = True
        if _voice_missing:
            raise RuntimeError("Faltan extras de voz local. Instala requirements-voice-local.txt.")
        self._callback = callback
        # Discard any stale buffered microphone chunks from a previous run.
        while True:
            try: self._queue.get_nowait()
            except queue.Empty: break
        self._stop.clear(); self._last_error = None
        with self._lock: self._status = "starting"
        self._thread = threading.Thread(target=self._run, name="jarvis-background-voice", daemon=True)
        self._thread.start()
        return self.status()

    def stop(self) -> dict[str, Any]:
        self._stop.set()
        stream = self._stream
        if stream is not None:
            try: stream.stop(); stream.close()
            except Exception: pass
            self._stream = None
        while True:
            try: self._queue.get_nowait()
            except queue.Empty: break
        thread = self._thread
        if thread and thread.is_alive() and thread is not threading.current_thread(): thread.join(timeout=4)
        with self._lock:
            if not thread or not thread.is_alive(): self._status = "stopped"
        return self.status()

    def _run(self) -> None:
        import numpy as np
        import sounddevice as sd
        from faster_whisper import WhisperModel
        cfg_device = "cpu"
        try:
            from core.settings import get_config
            voice_cfg = get_config().get("voice", {})
            cfg_device = str(voice_cfg.get("whisper_device", "cpu"))
            model_name = str(voice_cfg.get("whisper_model", "small"))
            compute_type = str(voice_cfg.get("whisper_compute_type", "int8"))
        except Exception:
            model_name, compute_type = "small", "int8"
        try:
            self._model = WhisperModel(model_name, device=cfg_device, compute_type=compute_type)
            block = int(self.sample_rate * self.block_ms / 1000)
            def audio_callback(indata, frames, time_info, status):
                if status: self._last_error = "Aviso de entrada de audio."
                try: self._queue.put_nowait(bytes(indata))
                except queue.Full:
                    with self._lock: self._last_error = "Se descartó audio por saturación de cola."
            self._stream = sd.RawInputStream(samplerate=self.sample_rate, blocksize=block, channels=1,
                                             dtype="int16", callback=audio_callback)
            self._stream.start()
            with self._lock: self._status = "listening"
            active: list[bytes] = []; silent_ms = 0; active_ms = 0
            while not self._stop.is_set():
                try: chunk = self._queue.get(timeout=0.2)
                except queue.Empty: continue
                samples = np.frombuffer(chunk, dtype=np.int16)
                rms = int(np.sqrt(np.mean(samples.astype(np.float32) ** 2))) if samples.size else 0
                if rms >= self.energy_threshold:
                    active.append(chunk); active_ms += self.block_ms; silent_ms = 0
                elif active:
                    active.append(chunk); silent_ms += self.block_ms; active_ms += self.block_ms
                if active and (silent_ms >= self.silence_ms or active_ms >= self.max_utterance_seconds * 1000):
                    if active_ms >= 350:
                        raw = b"".join(active)
                        self._transcribe_and_respond(raw)
                    active = []; silent_ms = 0; active_ms = 0
            with self._lock: self._status = "stopped"
        except Exception as exc:
            with self._lock:
                self._last_error = f"{type(exc).__name__}: {str(exc)[:220]}"
                self._status = "error"
        finally:
            if self._stream is not None:
                try: self._stream.stop(); self._stream.close()
                except Exception: pass
                self._stream = None

    def _transcribe_and_respond(self, raw_pcm: bytes) -> None:
        import numpy as np
        import sounddevice as sd
        if self._model is None: return
        # faster-whisper accepts an in-memory float32 waveform; no source audio file is persisted.
        audio = np.frombuffer(raw_pcm, dtype=np.int16).astype(np.float32) / 32768.0
        segments, _info = self._model.transcribe(audio, language=self.language, beam_size=3, vad_filter=True)
        text = " ".join(segment.text.strip() for segment in segments if segment.text.strip()).strip()
        if not text: return
        with self._lock:
            self._last_transcript = text[:500]; self._status = "processing"
        callback = self._callback
        if not callback: return
        response = str(callback(text))[:5000]
        # TTS is optional; STT/response still works without a local synthesizer.
        try:
            from core.settings import get_config
            voice_cfg = get_config().get("voice", {})
            if voice_cfg.get("background_tts_enabled", False):
                from voice.local_voice import LocalVoiceService
                import base64
                import io
                import soundfile as sf
                service = LocalVoiceService(get_config())
                service.enabled_tts = True
                speech = service.synthesize(response)
                audio, rate = sf.read(io.BytesIO(base64.b64decode(speech["audio_base64"])), dtype="float32")
                sd.play(audio, rate, blocking=True)
        except Exception as exc:
            with self._lock: self._last_error = f"TTS: {type(exc).__name__}"
        with self._lock: self._status = "listening" if not self._stop.is_set() else "stopped"
