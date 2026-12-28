"""Voice interaction state machine combining microphone capture, wake word, STT, and TTS."""

from __future__ import annotations

import logging
import math
import threading
import time
from enum import Enum
from typing import Any, Callable

from jarvis.config import JarvisConfig

from .stt import FasterWhisperSTT
from .tts import PiperTTS
from .wake_word import WakeWordDetector

logger = logging.getLogger("jarvis.voice.engine")


class VoiceState(str, Enum):
    IDLE = "idle"
    MUTED = "muted"
    LISTENING_WAKE = "listening_wake"
    RECORDING = "recording"
    TRANSCRIBING = "transcribing"
    THINKING = "thinking"
    SPEAKING = "speaking"
    ERROR = "error"


class VoiceEngine:
    """User-controlled local audio loop emitting real-time RMS levels and recognized text."""

    def __init__(
        self,
        config: JarvisConfig,
        on_state_change: Callable[[VoiceState, str], None] | None = None,
        on_level: Callable[[float], None] | None = None,
        on_transcript: Callable[[str], None] | None = None,
    ) -> None:
        self.config = config
        self.on_state_change = on_state_change
        self.on_level = on_level
        self.on_transcript = on_transcript

        self.wake_detector = WakeWordDetector(
            wake_word=config.wake_word_name,
            threshold=config.wake_word_threshold,
        )
        self.stt = FasterWhisperSTT(
            model_size=config.whisper_model,
            device=config.whisper_device,
            compute_type=config.whisper_compute_type,
        )
        self.tts = PiperTTS(
            model_path=config.piper_model_path,
            exe_path=config.piper_exe_path,
            speed=config.tts_speed,
        )

        self.state: VoiceState = VoiceState.MUTED if config.mic_muted else VoiceState.IDLE
        self._stop_event = threading.Event()
        self._force_record_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._muted = config.mic_muted or config.privacy_mode
        self._wake_enabled = config.wake_word_enabled

    def set_state(self, state: VoiceState, note: str = "") -> None:
        self.state = state
        if self.on_state_change:
            self.on_state_change(state, note)

    def set_muted(self, muted: bool) -> None:
        self._muted = muted
        if muted:
            self.interrupt_speech()
            self._force_record_event.clear()
            self.set_state(VoiceState.MUTED, "Microphone muted")
            if self.on_level:
                self.on_level(0.0)
        elif self.state == VoiceState.MUTED:
            self.set_state(VoiceState.LISTENING_WAKE if self._wake_enabled and self._thread else VoiceState.IDLE, "Ready")

    def trigger_push_to_talk(self) -> None:
        """Manually begin recording a single utterance even if wake word is disabled."""
        if self._muted:
            self.set_state(VoiceState.MUTED, "Unmute microphone to record")
            return
        self.interrupt_speech()
        self._force_record_event.set()
        if not self._thread or not self._thread.is_alive():
            self.start_loop(wake_enabled=self._wake_enabled)

    def interrupt_speech(self) -> None:
        """Immediately halt JARVIS voice playback."""
        self.tts.interrupt()
        if self.state == VoiceState.SPEAKING:
            self.set_state(VoiceState.IDLE, "Speech interrupted")

    def speak(self, text: str) -> None:
        if not self.config.tts_enabled or self.config.privacy_mode:
            return
        self.set_state(VoiceState.SPEAKING, "Speaking...")
        ok, msg = self.tts.speak(text, level_callback=self.on_level)
        if not ok and msg:
            logger.info("TTS skipped: %s", msg)
        if self._muted:
            self.set_state(VoiceState.MUTED, "Microphone muted")
        else:
            self.set_state(VoiceState.LISTENING_WAKE if self._wake_enabled else VoiceState.IDLE, "Ready")

    def start_loop(self, wake_enabled: bool = False) -> None:
        self._wake_enabled = wake_enabled
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._audio_loop, name="jarvis-voice-loop", daemon=True)
        self._thread.start()

    def stop_loop(self) -> None:
        self._stop_event.set()
        self._force_record_event.clear()
        self.interrupt_speech()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None
        if not self._muted:
            self.set_state(VoiceState.IDLE, "Voice loop stopped")

    def _audio_loop(self) -> None:
        try:
            import numpy as np  # type: ignore
            import sounddevice as sd  # type: ignore
        except ImportError:
            self.set_state(
                VoiceState.ERROR,
                "Audio libraries missing (install sounddevice and numpy).",
            )
            return

        if self._wake_enabled and not self.wake_detector.available:
            ok, msg = self.wake_detector.load()
            if not ok:
                logger.info("Continuing without wake word: %s", msg)
                self._wake_enabled = False

        sample_rate = self.config.audio_sample_rate
        frame_samples = 1280  # 80ms frame ideal for openWakeWord
        recording_frames: list[Any] = []
        recording = False
        last_voice_time = 0.0
        record_start_time = 0.0
        vad_threshold = 0.018

        if not self._muted:
            self.set_state(
                VoiceState.LISTENING_WAKE if self._wake_enabled else VoiceState.IDLE,
                "Listening for 'Hey Jarvis'" if self._wake_enabled else "Ready for push-to-talk",
            )

        try:
            with sd.InputStream(
                samplerate=sample_rate,
                channels=1,
                dtype="float32",
                blocksize=frame_samples,
                device=self.config.audio_device_index,
            ) as stream:
                while not self._stop_event.is_set():
                    if self._muted:
                        time.sleep(0.1)
                        continue

                    data, _overflow = stream.read(frame_samples)
                    mono = data[:, 0].copy()
                    rms = float(math.sqrt(float(np.mean(np.square(mono))))) if len(mono) else 0.0
                    if self.on_level and self.state != VoiceState.SPEAKING:
                        self.on_level(min(1.0, rms * 6.5))

                    if self._force_record_event.is_set() and not recording:
                        self._force_record_event.clear()
                        recording = True
                        recording_frames = []
                        record_start_time = time.monotonic()
                        last_voice_time = time.monotonic()
                        self.set_state(VoiceState.RECORDING, "Listening...")

                    if not recording and self._wake_enabled and self.wake_detector.available:
                        pcm_i16 = np.clip(mono * 32767.0, -32768, 32767).astype(np.int16)
                        detected, _score = self.wake_detector.process_chunk(pcm_i16)
                        if detected:
                            recording = True
                            recording_frames = []
                            record_start_time = time.monotonic()
                            last_voice_time = time.monotonic()
                            self.set_state(VoiceState.RECORDING, "Wake word heard — listening...")
                            continue

                    if recording:
                        recording_frames.append(mono)
                        now = time.monotonic()
                        if rms >= vad_threshold:
                            last_voice_time = now
                        silence_elapsed = now - last_voice_time
                        total_elapsed = now - record_start_time
                        if silence_elapsed >= self.config.silence_timeout_sec or total_elapsed >= self.config.max_record_sec:
                            recording = False
                            audio_buffer = np.concatenate(recording_frames, axis=0) if recording_frames else None
                            recording_frames = []
                            if audio_buffer is not None and len(audio_buffer) > int(sample_rate * 0.35):
                                self.set_state(VoiceState.TRANSCRIBING, "Transcribing...")
                                try:
                                    text = self.stt.transcribe_array(audio_buffer, sample_rate=sample_rate)
                                    if text and self.on_transcript:
                                        self.on_transcript(text)
                                except Exception as exc:
                                    self.set_state(VoiceState.ERROR, f"STT error: {exc}")
                                    time.sleep(0.5)
                            self.wake_detector.reset()
                            if not self._muted:
                                self.set_state(
                                    VoiceState.LISTENING_WAKE if self._wake_enabled else VoiceState.IDLE,
                                    "Listening for 'Hey Jarvis'" if self._wake_enabled else "Ready",
                                )
        except Exception as exc:
            logger.exception("Voice audio loop error")
            self.set_state(VoiceState.ERROR, f"Microphone error: {exc}")
