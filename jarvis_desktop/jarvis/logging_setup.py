"""Structured rotating file logging with optional live UI listener."""

from __future__ import annotations

import logging
import threading
from collections import deque
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Callable


class MemoryLogHandler(logging.Handler):
    """Thread-safe ring buffer handler so the desktop UI can display recent logs."""

    def __init__(self, maxlen: int = 500) -> None:
        super().__init__()
        self._records: deque[str] = deque(maxlen=maxlen)
        self._lock = threading.Lock()
        self._listeners: list[Callable[[str], None]] = []

    def add_listener(self, callback: Callable[[str], None]) -> None:
        with self._lock:
            self._listeners.append(callback)

    def remove_listener(self, callback: Callable[[str], None]) -> None:
        with self._lock:
            self._listeners = [cb for cb in self._listeners if cb is not callback]

    def recent(self, limit: int = 200) -> list[str]:
        with self._lock:
            return list(self._records)[-limit:]

    def emit(self, record: logging.LogRecord) -> None:
        try:
            formatted = self.format(record)
        except Exception:
            formatted = f"{record.levelname}: {record.getMessage()}"
        with self._lock:
            self._records.append(formatted)
            listeners = list(self._listeners)
        for listener in listeners:
            try:
                listener(formatted)
            except Exception:
                pass


_MEMORY_HANDLER = MemoryLogHandler()
_CONFIGURED = False


def get_memory_log_handler() -> MemoryLogHandler:
    return _MEMORY_HANDLER


def setup_logging(logs_dir: Path, level: str = "INFO") -> logging.Logger:
    """Configure root JARVIS logger with rotating file, console, and memory handlers."""
    global _CONFIGURED
    logs_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("jarvis")
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logger.setLevel(numeric_level)

    if _CONFIGURED:
        for handler in logger.handlers:
            handler.setLevel(numeric_level)
        return logger

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        logs_dir / "jarvis.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=4,
        encoding="utf-8",
    )
    file_handler.setLevel(numeric_level)
    file_handler.setFormatter(formatter)

    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(numeric_level)
    stream_handler.setFormatter(formatter)

    _MEMORY_HANDLER.setLevel(numeric_level)
    _MEMORY_HANDLER.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    logger.addHandler(_MEMORY_HANDLER)
    logger.propagate = False
    _CONFIGURED = True
    logger.info("JARVIS logging initialized at level %s", level.upper())
    return logger
