"""Typed configuration management with local JSON persistence and .env overrides."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


def _load_dotenv_if_present() -> None:
    """Load .env values without requiring python-dotenv to be installed."""
    env_path = Path.cwd() / ".env"
    if not env_path.exists():
        env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.exists():
        return
    try:
        from dotenv import load_dotenv

        load_dotenv(env_path, override=False)
        return
    except ImportError:
        pass

    for raw_line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def default_data_dir() -> Path:
    """Return platform-appropriate local data folder for JARVIS AI."""
    override = os.environ.get("JARVIS_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / "JARVIS_AI"
    return Path.home() / ".jarvis_ai"


def _default_allowed_roots() -> list[str]:
    home = Path.home()
    candidates = [
        home / "Desktop",
        home / "Documents",
        home / "Downloads",
        home / "Projects",
        home / "source",
    ]
    roots = [str(p) for p in candidates if p.exists()]
    if not roots:
        roots.append(str(home))
    return roots


@dataclass
class JarvisConfig:
    """Persistent application configuration stored locally."""

    # AI Brain (Ollama)
    ollama_host: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:7b"
    ollama_fallback_model: str = "llama3.2:3b"
    ollama_temperature: float = 0.3
    ollama_timeout_sec: int = 90
    system_prompt: str = (
        "You are JARVIS AI, a calm, precise, helpful personal assistant running natively "
        "on the user's Windows computer. Answer clearly and concisely. Never invent tool "
        "outputs or claim an action succeeded unless a tool returned confirmation. When a "
        "request requires a computer action, file access, web lookup, or developer command, "
        "select the appropriate tool carefully and respect user approval."
    )

    # Voice Engine
    wake_word_enabled: bool = False
    wake_word_name: str = "hey_jarvis"
    wake_word_threshold: float = 0.50
    continuous_listening: bool = False
    mic_muted: bool = False
    privacy_mode: bool = False
    audio_sample_rate: int = 16000
    audio_device_index: int | None = None
    silence_timeout_sec: float = 1.4
    max_record_sec: float = 18.0

    # Speech-to-Text (Faster-Whisper)
    whisper_model: str = "base.en"
    whisper_device: str = "auto"
    whisper_compute_type: str = "int8"

    # Text-to-Speech (Piper TTS)
    tts_enabled: bool = True
    piper_model_path: str = ""
    piper_exe_path: str = "piper"
    tts_speed: float = 1.0

    # Security & Permissions
    permission_mode: str = "strict"  # strict | balanced | trusted_low
    allow_browser_automation: bool = False
    allow_mouse_keyboard: bool = False
    allowed_roots: list[str] = field(default_factory=_default_allowed_roots)

    # UI & System
    minimize_to_tray: bool = True
    auto_save_memory: bool = True
    log_level: str = "INFO"
    theme_variant: str = "obsidian_blue"

    @property
    def data_dir(self) -> Path:
        return default_data_dir()

    @property
    def db_path(self) -> Path:
        return self.data_dir / "jarvis_memory.sqlite3"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def screenshots_dir(self) -> Path:
        return self.data_dir / "screenshots"

    @property
    def snapshots_dir(self) -> Path:
        return self.data_dir / "snapshots"

    @property
    def config_path(self) -> Path:
        return self.data_dir / "config.json"

    def ensure_directories(self) -> None:
        for path in (
            self.data_dir,
            self.logs_dir,
            self.screenshots_dir,
            self.snapshots_dir,
            self.data_dir / "models" / "piper",
        ):
            path.mkdir(parents=True, exist_ok=True)

    def apply_env_overrides(self) -> None:
        if val := os.environ.get("OLLAMA_HOST"):
            self.ollama_host = val.rstrip("/")
        if val := os.environ.get("OLLAMA_MODEL"):
            self.ollama_model = val
        if val := os.environ.get("OLLAMA_FALLBACK_MODEL"):
            self.ollama_fallback_model = val
        if val := os.environ.get("WHISPER_MODEL"):
            self.whisper_model = val
        if val := os.environ.get("WHISPER_DEVICE"):
            self.whisper_device = val
        if val := os.environ.get("WHISPER_COMPUTE_TYPE"):
            self.whisper_compute_type = val
        if val := os.environ.get("PIPER_MODEL_PATH"):
            self.piper_model_path = val
        if val := os.environ.get("PIPER_EXE_PATH"):
            self.piper_exe_path = val
        if val := os.environ.get("WAKE_WORD_NAME"):
            self.wake_word_name = val
        if val := os.environ.get("WAKE_WORD_THRESHOLD"):
            try:
                self.wake_word_threshold = max(0.1, min(0.95, float(val)))
            except ValueError:
                pass
        if val := os.environ.get("JARVIS_PERMISSION_MODE"):
            if val in {"strict", "balanced", "trusted_low"}:
                self.permission_mode = val
        if val := os.environ.get("JARVIS_LOG_LEVEL"):
            self.log_level = val.upper()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def save(self, path: Path | None = None) -> Path:
        self.ensure_directories()
        target = path or self.config_path
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        tmp.replace(target)
        return target

    @classmethod
    def load(cls, path: Path | None = None) -> JarvisConfig:
        _load_dotenv_if_present()
        cfg = cls()
        target = path or cfg.config_path
        if target.exists():
            try:
                raw = json.loads(target.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    valid_keys = set(cfg.to_dict().keys())
                    for key, value in raw.items():
                        if key in valid_keys:
                            setattr(cfg, key, value)
            except (OSError, json.JSONDecodeError):
                # Fall back to defaults while preserving the corrupted file
                backup = target.with_suffix(".corrupt.json")
                try:
                    target.replace(backup)
                except OSError:
                    pass
        cfg.apply_env_overrides()
        cfg.ensure_directories()
        return cfg
