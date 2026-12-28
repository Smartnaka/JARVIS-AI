"""Background QObject workers keeping the PySide6 UI responsive."""

from __future__ import annotations

import threading
from typing import Any

from PySide6.QtCore import QObject, Signal

from jarvis.brain import AssistantOrchestrator, TurnEvent
from jarvis.security import ApprovalRequest


class AssistantWorker(QObject):
    """Runs orchestrator turns on a worker thread and streams events via Qt signals."""

    event_emitted = Signal(object)  # TurnEvent
    finished = Signal(str)

    def __init__(self, orchestrator: AssistantOrchestrator, conversation_id: int, text: str) -> None:
        super().__init__()
        self.orchestrator = orchestrator
        self.conversation_id = conversation_id
        self.text = text
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        reply = self.orchestrator.process_turn(
            conversation_id=self.conversation_id,
            user_text=self.text,
            emit=lambda evt: self.event_emitted.emit(evt),
            cancel_check=self._cancel.is_set,
        )
        self.finished.emit(reply)


class ApprovalBridge(QObject):
    """Safely marshals background-thread tool approval prompts onto the Qt GUI thread."""

    request_approval = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self._event = threading.Event()
        self._result = False

    def ask_blocking(self, request: ApprovalRequest) -> bool:
        self._event.clear()
        self._result = False
        self.request_approval.emit(request)
        self._event.wait(timeout=180.0)
        return self._result

    def resolve(self, approved: bool) -> None:
        self._result = bool(approved)
        self._event.set()


class SpeechWorker(QObject):
    """Runs local Piper TTS playback off the UI thread."""

    done = Signal()

    def __init__(self, voice_engine: Any, text: str) -> None:
        super().__init__()
        self.voice_engine = voice_engine
        self.text = text

    def run(self) -> None:
        try:
            self.voice_engine.speak(self.text)
        finally:
            self.done.emit()
