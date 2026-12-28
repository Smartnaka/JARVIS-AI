"""Local openWakeWord detector for 'Hey Jarvis' with graceful fallback."""

from __future__ import annotations

import logging
import time
from typing import Any

logger = logging.getLogger("jarvis.voice.wake_word")


class WakeWordDetector:
    """Wraps openWakeWord so missing packages/models degrade cleanly without crashing the app."""

    def __init__(self, wake_word: str = "hey_jarvis", threshold: float = 0.50, cooldown_sec: float = 2.0) -> None:
        self.wake_word = wake_word
        self.threshold = max(0.1, min(0.95, float(threshold)))
        self.cooldown_sec = cooldown_sec
        self._model: Any = None
        self._last_trigger = 0.0
        self.available = False
        self.status_message = "Not initialized"

    def load(self) -> tuple[bool, str]:
        try:
            from openwakeword.model import Model  # type: ignore

            self._model = Model(wakeword_models=[self.wake_word], inference_framework="onnx")
            self.available = True
            self.status_message = f"Loaded openWakeWord model '{self.wake_word}'"
            logger.info(self.status_message)
            return True, self.status_message
        except ImportError:
            self.available = False
            self.status_message = "openWakeWord is not installed (pip install openwakeword)."
            return False, self.status_message
        except Exception as exc:
            self.available = False
            self.status_message = f"Failed to load wake-word model '{self.wake_word}': {exc}"
            logger.warning(self.status_message)
            return False, self.status_message

    def process_chunk(self, pcm_int16: Any) -> tuple[bool, float]:
        """Evaluate one 16kHz int16 mono audio frame (typically 1280 samples)."""
        if not self.available or self._model is None:
            return False, 0.0
        try:
            predictions = self._model.predict(pcm_int16)
            score = 0.0
            if isinstance(predictions, dict):
                score = float(max(predictions.values(), default=0.0))
            now = time.monotonic()
            if score >= self.threshold and (now - self._last_trigger) >= self.cooldown_sec:
                self._last_trigger = now
                logger.info("Wake word '%s' detected (score=%.2f)", self.wake_word, score)
                return True, score
            return False, score
        except Exception as exc:
            logger.debug("Wake-word frame error: %s", exc)
            return False, 0.0

    def reset(self) -> None:
        if self._model is not None and hasattr(self._model, "reset"):
            try:
                self._model.reset()
            except Exception:
                pass
