"""Entry point for the native Windows 10/11 JARVIS AI desktop assistant."""

from __future__ import annotations

import argparse
import importlib.util
import sys

from jarvis.config import JarvisConfig
from jarvis.logging_setup import setup_logging


def run_dependency_check(config: JarvisConfig) -> int:
    """Inspect optional and required runtime packages and local Ollama availability."""
    from jarvis.brain import OllamaClient

    checks = [
        ("PySide6", "PySide6", True),
        ("psutil", "psutil", False),
        ("numpy", "numpy", False),
        ("sounddevice", "sounddevice", False),
        ("faster_whisper", "faster-whisper", False),
        ("openwakeword", "openwakeword", False),
        ("piper", "piper-tts", False),
        ("pyautogui", "PyAutoGUI", False),
        ("cv2", "opencv-python", False),
        ("mss", "mss", False),
        ("bs4", "beautifulsoup4", False),
    ]

    print("JARVIS AI — Environment Check")
    print(f"Python: {sys.version.split()[0]} ({sys.platform})")
    print(f"Data directory: {config.data_dir}")
    print("-" * 48)
    missing_required = False
    for module_name, pkg_label, required in checks:
        found = importlib.util.find_spec(module_name) is not None
        status = "OK" if found else ("MISSING (required)" if required else "not installed (optional)")
        print(f"  {pkg_label:<20} {status}")
        if required and not found:
            missing_required = True

    ollama = OllamaClient(
        host=config.ollama_host,
        model=config.ollama_model,
        fallback_model=config.ollama_fallback_model,
    ).check_status()
    print("-" * 48)
    if ollama.reachable:
        print(f"  Ollama ({config.ollama_host}): REACHABLE")
        print(f"  Installed models: {', '.join(ollama.models) if ollama.models else '(none — run: ollama pull qwen2.5:7b)'}")
    else:
        print(f"  Ollama ({config.ollama_host}): UNREACHABLE — {ollama.error}")

    return 1 if missing_required else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="JARVIS AI — Native Windows Personal Assistant")
    parser.add_argument("--check", action="store_true", help="Check installed dependencies and Ollama status")
    args = parser.parse_args(argv)

    config = JarvisConfig.load()
    setup_logging(config.logs_dir, level=config.log_level)

    if args.check:
        return run_dependency_check(config)

    try:
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print("PySide6 is required to launch the desktop interface.")
        print("Install dependencies with: pip install -r requirements.txt")
        return 1

    from jarvis.ui import JarvisMainWindow

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName("JARVIS AI")
    app.setOrganizationName("JARVIS Local")

    window = JarvisMainWindow(config)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
