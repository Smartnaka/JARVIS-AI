"""Local Piper TTS synthesis with instant speech interruption support."""

from __future__ import annotations

import logging
import shutil
import subprocess
import tempfile
import threading
import wave
from pathlib import Path
from typing import Callable

logger = logging.getLogger("jarvis.voice.tts")


class PiperTTS:
    """Offline neural text-to-speech using Piper TTS with thread-safe stop/interrupt."""

    def __init__(
        self,
        model_path: str = "",
        exe_path: str = "piper",
        speed: float = 1.0,
    ) -> None:
        self.model_path = model_path.strip()
        self.exe_path = exe_path.strip() or "piper"
        self.speed = max(0.6, min(1.6, float(speed)))
        self._stop_event = threading.Event()
        self._speaking_lock = threading.Lock()
        self._active_process: subprocess.Popen[bytes] | None = None

    def diagnose(self) -> tuple[bool, str]:
        if not self.model_path:
            return False, "No Piper voice .onnx model configured in Settings."
        model = Path(self.model_path).expanduser()
        if not model.exists():
            return False, f"Piper model file not found: {model}"
        config_json = Path(str(model) + ".json")
        if not config_json.exists():
            return False, f"Missing companion voice config: {config_json}"
        if shutil.which(self.exe_path) or Path(self.exe_path).exists():
            return True, f"Piper ready ({model.name})"
        try:
            import piper  # type: ignore  # noqa: F401

            return True, f"Piper Python package ready ({model.name})"
        except ImportError:
            return False, "Piper executable not found in PATH and piper-tts package not installed."

    def interrupt(self) -> None:
        """Immediately halt ongoing synthesis and audio playback."""
        self._stop_event.set()
        proc = self._active_process
        if proc and proc.poll() is None:
            try:
                proc.terminate()
            except OSError:
                pass
        try:
            import sounddevice as sd  # type: ignore

            sd.stop()
        except Exception:
            pass

    def speak(
        self,
        text: str,
        level_callback: Callable[[float], None] | None = None,
    ) -> tuple[bool, str]:
        """Synthesize and play text locally, returning (ok, message)."""
        cleaned = (text or "").strip()
        if not cleaned:
            return True, ""

        ok, diag = self.diagnose()
        if not ok:
            logger.info("Piper TTS unavailable: %s", diag)
            return False, diag

        with self._speaking_lock:
            self._stop_event.clear()
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                wav_path = Path(tmp.name)

            try:
                synthesized = self._synthesize_to_wav(cleaned, wav_path)
                if not synthesized or self._stop_event.is_set():
                    return False, "Speech synthesis canceled or failed."
                self._play_wav(wav_path, level_callback=level_callback)
                return True, "Spoken"
            except Exception as exc:
                logger.warning("TTS playback error: %s", exc)
                return False, f"TTS error: {exc}"
            finally:
                try:
                    wav_path.unlink(missing_ok=True)
                except OSError:
                    pass

    def _synthesize_to_wav(self, text: str, output_wav: Path) -> bool:
        model = str(Path(self.model_path).expanduser())
        length_scale = f"{1.0 / self.speed:.2f}"
        exe = shutil.which(self.exe_path) or self.exe_path

        if Path(exe).exists() or shutil.which(self.exe_path):
            cmd = [
                exe,
                "--model",
                model,
                "--output_file",
                str(output_wav),
                "--length_scale",
                length_scale,
            ]
            self._active_process = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            try:
                _out, err = self._active_process.communicate(input=text.encode("utf-8"), timeout=30)
            except subprocess.TimeoutExpired:
                self._active_process.kill()
                return False
            rc = self._active_process.returncode
            self._active_process = None
            if rc != 0:
                logger.warning("Piper exited with code %s: %s", rc, err.decode("utf-8", errors="ignore")[:240])
                return False
            return output_wav.exists() and output_wav.stat().st_size > 44

        # Fallback: piper-tts Python API
        try:
            from piper.voice import PiperVoice  # type: ignore

            voice = PiperVoice.load(model)
            with wave.open(str(output_wav), "wb") as wf:
                voice.synthesize(text, wf)
            return output_wav.exists() and output_wav.stat().st_size > 44
        except Exception as exc:
            logger.warning("Piper Python synthesis failed: %s", exc)
            return False

    def _play_wav(self, wav_path: Path, level_callback: Callable[[float], None] | None = None) -> None:
        import numpy as np  # type: ignore
        import sounddevice as sd  # type: ignore

        with wave.open(str(wav_path), "rb") as wf:
            sample_rate = wf.getframerate()
            frames = wf.readframes(wf.getnframes())
            channels = wf.getnchannels()

        audio = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
        if channels > 1:
            audio = audio.reshape(-1, channels)

        chunk_size = max(512, int(sample_rate * 0.05))
        with sd.OutputStream(samplerate=sample_rate, channels=1 if audio.ndim == 1 else audio.shape[1], dtype="float32") as stream:
            for start in range(0, len(audio), chunk_size):
                if self._stop_event.is_set():
                    break
                chunk = audio[start : start + chunk_size]
                stream.write(chunk)
                if level_callback:
                    rms = float(np.sqrt(np.mean(np.square(chunk))))
                    level_callback(min(1.0, rms * 3.8))
        if level_callback:
            level_callback(0.0)
