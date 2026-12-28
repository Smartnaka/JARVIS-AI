"""Local Faster-Whisper speech-to-text module with lazy initialization and VAD."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger("jarvis.voice.stt")


class FasterWhisperSTT:
    """Offline speech recognition backed by CTranslate2 Faster-Whisper."""

    def __init__(
        self,
        model_size: str = "base.en",
        device: str = "auto",
        compute_type: str = "int8",
    ) -> None:
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self._model: Any = None
        self.available = False
        self.status_message = "Not loaded (lazy initialization)"

    def load(self) -> tuple[bool, str]:
        try:
            from faster_whisper import WhisperModel  # type: ignore

            self._model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type=self.compute_type,
            )
            self.available = True
            self.status_message = f"Loaded Faster-Whisper '{self.model_size}' on {self.device}"
            logger.info(self.status_message)
            return True, self.status_message
        except ImportError:
            self.available = False
            self.status_message = "faster-whisper is not installed (pip install faster-whisper)."
            return False, self.status_message
        except Exception as exc:
            self.available = False
            self.status_message = f"Failed to load Faster-Whisper '{self.model_size}': {exc}"
            logger.warning(self.status_message)
            return False, self.status_message

    def transcribe_array(self, audio_float32: Any, sample_rate: int = 16000) -> str:
        """Transcribe mono float32 audio array in range [-1.0, 1.0]."""
        if not self.available or self._model is None:
            ok, msg = self.load()
            if not ok:
                raise RuntimeError(msg)

        if audio_float32 is None or len(audio_float32) == 0:
            return ""

        segments, _info = self._model.transcribe(
            audio_float32,
            beam_size=5,
            vad_filter=True,
            language="en" if self.model_size.endswith(".en") else None,
        )
        text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
        logger.info("Transcribed utterance (%d chars)", len(text))
        return text
