"""Main PySide6 desktop window tying all services, screens, tray icon, and voice signals together."""

from __future__ import annotations

import logging

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from jarvis.automation import SystemMonitor, VisionEngine, WindowsController
from jarvis.brain import AssistantOrchestrator, OllamaClient, TurnEvent
from jarvis.config import JarvisConfig
from jarvis.dev import DeveloperAssistant
from jarvis.files import FileManager
from jarvis.memory import JarvisDatabase, MemoryManager
from jarvis.security import ApprovalRequest, PermissionManager
from jarvis.tools import ToolRegistry
from jarvis.voice import VoiceEngine, VoiceState
from jarvis.web import BrowserIntegration

from .approval_dialog import ApprovalDialog
from .pages import (
    AutomationLogsPage,
    ConversationHistoryPage,
    DeveloperToolsPage,
    MainAssistantPage,
    MemoryManagementPage,
    SettingsPage,
    SystemMonitoringPage,
    VoiceInteractionPage,
)
from .theme import STYLESHEET
from .workers import ApprovalBridge, AssistantWorker, SpeechWorker

logger = logging.getLogger("jarvis.ui.main_window")


class JarvisMainWindow(QMainWindow):
    """Native Windows desktop shell separating UI presentation from JARVIS services."""

    _voice_state_sig = Signal(object, str)
    _voice_level_sig = Signal(float)
    _voice_transcript_sig = Signal(str)

    def __init__(self, config: JarvisConfig) -> None:
        super().__init__()
        self.config = config
        self.setWindowTitle("JARVIS AI — Local Personal Assistant")
        self.resize(1280, 820)
        self.setMinimumSize(1024, 680)
        self.setStyleSheet(STYLESHEET)

        # Initialize core services
        self.db = JarvisDatabase(config.db_path)
        self.memory = MemoryManager(self.db)
        self.approval_bridge = ApprovalBridge()
        self.approval_bridge.request_approval.connect(self._show_approval_dialog)

        self.permissions = PermissionManager(
            mode=config.permission_mode,
            allowed_roots=config.allowed_roots,
            allow_mouse_keyboard=config.allow_mouse_keyboard,
            allow_browser_automation=config.allow_browser_automation,
            approval_callback=self.approval_bridge.ask_blocking,
        )
        self.monitor = SystemMonitor()
        self.windows = WindowsController(config.screenshots_dir)
        self.vision = VisionEngine(config.snapshots_dir)
        self.files = FileManager(config.allowed_roots)
        self.browser = BrowserIntegration()
        self.dev = DeveloperAssistant()
        self.ollama = OllamaClient(
            host=config.ollama_host,
            model=config.ollama_model,
            fallback_model=config.ollama_fallback_model,
            timeout_sec=config.ollama_timeout_sec,
            temperature=config.ollama_temperature,
        )
        self.tools = ToolRegistry(
            config=config,
            db=self.db,
            memory=self.memory,
            permissions=self.permissions,
            windows=self.windows,
            files=self.files,
            monitor=self.monitor,
            vision=self.vision,
            browser=self.browser,
            dev=self.dev,
        )
        self.orchestrator = AssistantOrchestrator(
            config=config,
            db=self.db,
            memory=self.memory,
            ollama=self.ollama,
            tools=self.tools,
        )
        self.voice = VoiceEngine(
            config=config,
            on_state_change=lambda st, note: self._voice_state_sig.emit(st, note),
            on_level=lambda lvl: self._voice_level_sig.emit(lvl),
            on_transcript=lambda txt: self._voice_transcript_sig.emit(txt),
        )

        self._voice_state_sig.connect(self._on_voice_state)
        self._voice_level_sig.connect(self._on_voice_level)
        self._voice_transcript_sig.connect(self._on_voice_transcript)

        self._active_thread: QThread | None = None
        self._active_worker: AssistantWorker | None = None
        self._speech_thread: QThread | None = None
        self._speech_worker: SpeechWorker | None = None

        existing = self.db.list_conversations(limit=1)
        self._conversation_id = int(existing[0]["id"]) if existing else self.db.create_conversation("Session 1")

        self._build_ui()
        self.main_page.load_messages(self.db.get_messages(self._conversation_id))

        # Live system monitor refresh every 2 seconds
        self._sys_timer = QTimer(self)
        self._sys_timer.setInterval(2000)
        self._sys_timer.timeout.connect(self._poll_system_metrics)
        self._sys_timer.start()
        self._poll_system_metrics()

        if config.wake_word_enabled and not config.mic_muted and not config.privacy_mode:
            self.voice.start_loop(wake_enabled=True)

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("rootWindow")
        shell = QHBoxLayout(root)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)

        # Sidebar
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(228)
        sb = QVBoxLayout(sidebar)
        sb.setContentsMargins(14, 22, 14, 16)
        sb.setSpacing(6)

        brand = QLabel("JARVIS AI")
        brand.setObjectName("brandTitle")
        sb.addWidget(brand)
        sb.addSpacing(14)

        self.stack = QStackedWidget()
        self.main_page = MainAssistantPage(
            on_send=self._send_message,
            on_new_chat=self._new_conversation,
            on_ptt=self.voice.trigger_push_to_talk,
            on_interrupt=self.voice.interrupt_speech,
            on_quick_action=self._send_message,
        )
        self.voice_page = VoiceInteractionPage(self.voice, self.config)
        self.history_page = ConversationHistoryPage(self.db, self._open_conversation)
        self.memory_page = MemoryManagementPage(self.db, self.memory)
        self.system_page = SystemMonitoringPage(self.monitor, self.windows, self.vision)
        self.dev_page = DeveloperToolsPage(self.dev, self.windows)
        self.logs_page = AutomationLogsPage(self.db)
        self.settings_page = SettingsPage(self.config, self.ollama, self._apply_settings)

        pages = [
            ("Assistant", self.main_page),
            ("Voice", self.voice_page),
            ("History", self.history_page),
            ("Memory", self.memory_page),
            ("System", self.system_page),
            ("Developer", self.dev_page),
            ("Activity Logs", self.logs_page),
            ("Settings", self.settings_page),
        ]

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        for idx, (label, widget) in enumerate(pages):
            self.stack.addWidget(widget)
            btn = QPushButton(label)
            btn.setObjectName("navButton")
            btn.setCheckable(True)
            btn.clicked.connect(lambda _c=False, i=idx: self._switch_page(i))
            if idx == 0:
                btn.setChecked(True)
            self._nav_group.addButton(btn, idx)
            sb.addWidget(btn)

        sb.addStretch(1)

        self.mute_quick_btn = QPushButton("Mute Mic" if not self.config.mic_muted else "Unmute Mic")
        self.mute_quick_btn.setCheckable(True)
        self.mute_quick_btn.setChecked(self.config.mic_muted)
        self.mute_quick_btn.toggled.connect(self._toggle_quick_mute)
        sb.addWidget(self.mute_quick_btn)

        shell.addWidget(sidebar)
        shell.addWidget(self.stack, 1)
        self.setCentralWidget(root)

    def _switch_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        widget = self.stack.currentWidget()
        if widget is self.history_page:
            self.history_page.refresh()
        elif widget is self.memory_page:
            self.memory_page.refresh()
        elif widget is self.logs_page:
            self.logs_page.refresh()

    def _apply_settings(self) -> None:
        self.ollama.host = self.config.ollama_host
        self.ollama.model = self.config.ollama_model
        self.ollama.fallback_model = self.config.ollama_fallback_model
        self.permissions.mode = self.config.permission_mode
        self.permissions.allowed_roots = list(self.config.allowed_roots)
        self.permissions.allow_mouse_keyboard = self.config.allow_mouse_keyboard
        self.files.allowed_roots = list(self.config.allowed_roots)
        self.voice.tts.model_path = self.config.piper_model_path
        self.voice.wake_detector.threshold = self.config.wake_word_threshold
        self.voice.set_muted(self.config.mic_muted or self.config.privacy_mode)

    def _toggle_quick_mute(self, muted: bool) -> None:
        self.config.mic_muted = muted
        self.config.save()
        self.voice.set_muted(muted or self.config.privacy_mode)
        self.mute_quick_btn.setText("Unmute Mic" if muted else "Mute Mic")
        self.voice_page.mute_btn.setChecked(muted)

    def _new_conversation(self) -> None:
        self._conversation_id = self.db.create_conversation("New Conversation")
        self.main_page.load_messages([])
        self.history_page.refresh()

    def _open_conversation(self, conversation_id: int) -> None:
        self._conversation_id = conversation_id
        self.main_page.load_messages(self.db.get_messages(conversation_id))
        self._nav_group.button(0).setChecked(True)
        self._switch_page(0)

    def _send_message(self, text: str) -> None:
        if self._active_thread and self._active_thread.isRunning():
            return
        self.main_page.append_message("You", text)
        self.main_page.set_busy(True)
        self.main_page.visualizer.set_state(VoiceState.THINKING)

        thread = QThread(self)
        worker = AssistantWorker(self.orchestrator, self._conversation_id, text)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.event_emitted.connect(self.main_page.handle_turn_event)
        worker.finished.connect(self._on_turn_finished)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)

        self._active_thread = thread
        self._active_worker = worker
        thread.start()

    def _on_turn_finished(self, reply: str) -> None:
        self.main_page.set_busy(False)
        self.main_page.visualizer.set_state(
            VoiceState.MUTED if self.config.mic_muted else VoiceState.IDLE
        )
        self.logs_page.refresh()
        self.memory_page.refresh()
        self.history_page.refresh()
        if reply and self.config.tts_enabled and not self.config.privacy_mode and not reply.startswith("Local AI unavailable:"):
            self._speak_async(reply)

    def _speak_async(self, text: str) -> None:
        if self._speech_thread and self._speech_thread.isRunning():
            self.voice.interrupt_speech()
            return
        thread = QThread(self)
        worker = SpeechWorker(self.voice, text)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.done.connect(thread.quit)
        worker.done.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        self._speech_thread = thread
        self._speech_worker = worker
        thread.start()

    def _show_approval_dialog(self, request: ApprovalRequest) -> None:
        dlg = ApprovalDialog(request, parent=self)
        approved = dlg.exec() == ApprovalDialog.DialogCode.Accepted
        self.approval_bridge.resolve(approved)

    def _on_voice_state(self, state: VoiceState, note: str) -> None:
        self.main_page.visualizer.set_state(state)
        self.voice_page.set_voice_state(state, note)

    def _on_voice_level(self, level: float) -> None:
        self.main_page.visualizer.set_level(level)
        self.voice_page.set_level(level)

    def _on_voice_transcript(self, text: str) -> None:
        logger.info("Voice command received: %s", text)
        self._send_message(text)

    def _poll_system_metrics(self) -> None:
        snap = self.monitor.snapshot(include_processes=True, process_limit=8)
        self.system_page.update_snapshot(snap)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._sys_timer.stop()
        if self._active_worker:
            self._active_worker.cancel()
        self.voice.stop_loop()
        self.db.close()
        event.accept()
