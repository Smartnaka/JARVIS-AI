"""All PySide6 desktop screens for JARVIS AI."""

from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from jarvis.automation import SystemMonitor, SystemSnapshot, VisionEngine, WindowsController
from jarvis.brain import OllamaClient, TurnEvent
from jarvis.config import JarvisConfig
from jarvis.dev import DeveloperAssistant
from jarvis.memory import JarvisDatabase, MemoryManager
from jarvis.voice import VoiceEngine, VoiceState

from .theme import COLORS
from .visualizer import CircularAudioVisualizer


class SparklineChart(QWidget):
    """Lightweight real-time line chart for CPU/RAM history."""

    def __init__(self, label: str, color: str = "#3B82F6", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.label = label
        self.color = QColor(color)
        self._values: deque[float] = deque([0.0] * 40, maxlen=40)
        self.setMinimumHeight(92)

    def push(self, value: float) -> None:
        self._values.append(max(0.0, min(100.0, float(value))))
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor("#080D17"))
        p.setPen(QPen(QColor(COLORS["hairline"]), 1))
        p.drawRoundedRect(0, 0, w - 1, h - 1, 7, 7)

        # Header
        current = self._values[-1] if self._values else 0.0
        p.setPen(QColor(COLORS["text_muted"]))
        p.drawText(12, 20, f"{self.label}  ·  {current:.1f}%")

        # Plot area
        top, bottom, left, right = 30.0, h - 10.0, 10.0, w - 10.0
        span_x = max(1.0, right - left)
        span_y = max(1.0, bottom - top)
        n = len(self._values)
        if n < 2:
            return
        path = QPainterPath()
        for i, val in enumerate(self._values):
            x = left + (i / (n - 1)) * span_x
            y = bottom - (val / 100.0) * span_y
            if i == 0:
                path.moveTo(QPointF(x, y))
            else:
                path.lineTo(QPointF(x, y))
        p.setPen(QPen(self.color, 2.0))
        p.drawPath(path)


def _make_panel() -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("panel")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(16, 14, 16, 14)
    layout.setSpacing(10)
    return frame, layout


def _page_header(title: str, subtitle: str) -> QVBoxLayout:
    box = QVBoxLayout()
    box.setSpacing(3)
    t = QLabel(title)
    t.setObjectName("pageTitle")
    s = QLabel(subtitle)
    s.setObjectName("muted")
    box.addWidget(t)
    box.addWidget(s)
    return box


class MainAssistantPage(QWidget):
    """Primary conversation screen with live circular visualizer, composer, and task plan."""

    def __init__(
        self,
        on_send: Callable[[str], None],
        on_new_chat: Callable[[], None],
        on_ptt: Callable[[], None],
        on_interrupt: Callable[[], None],
        on_quick_action: Callable[[str], None],
    ) -> None:
        super().__init__()
        self._on_send = on_send
        self._on_quick_action = on_quick_action

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        top_bar = QHBoxLayout()
        top_bar.addLayout(_page_header("Assistant", "Local Ollama reasoning with memory recall and permission-gated tools."))
        top_bar.addStretch(1)
        new_btn = QPushButton("New Chat")
        new_btn.clicked.connect(on_new_chat)
        top_bar.addWidget(new_btn)
        root.addLayout(top_bar)

        body = QHBoxLayout()
        body.setSpacing(16)

        # Left column: conversation stream + composer
        left = QVBoxLayout()
        left.setSpacing(10)
        self.transcript = QPlainTextEdit()
        self.transcript.setReadOnly(True)
        self.transcript.setPlaceholderText("Ask JARVIS anything, or give a Windows, file, web, or developer instruction...")
        left.addWidget(self.transcript, 1)

        self.status_label = QLabel("Ready")
        self.status_label.setObjectName("muted")
        left.addWidget(self.status_label)

        composer = QHBoxLayout()
        composer.setSpacing(8)
        self.input_box = QLineEdit()
        self.input_box.setPlaceholderText("Type a message or command...")
        self.input_box.returnPressed.connect(self._submit)
        composer.addWidget(self.input_box, 1)

        self.send_btn = QPushButton("Send")
        self.send_btn.setObjectName("primaryButton")
        self.send_btn.clicked.connect(self._submit)
        composer.addWidget(self.send_btn)
        left.addLayout(composer)
        body.addLayout(left, 3)

        # Right column: compact visualizer + quick controls + task plan
        right = QVBoxLayout()
        right.setSpacing(12)

        viz_panel, viz_layout = _make_panel()
        self.visualizer = CircularAudioVisualizer(size=190)
        viz_layout.addWidget(self.visualizer, alignment=Qt.AlignmentFlag.AlignCenter)

        viz_actions = QHBoxLayout()
        ptt_btn = QPushButton("Listen Now")
        ptt_btn.clicked.connect(on_ptt)
        stop_btn = QPushButton("Stop Speech")
        stop_btn.clicked.connect(on_interrupt)
        viz_actions.addWidget(ptt_btn)
        viz_actions.addWidget(stop_btn)
        viz_layout.addLayout(viz_actions)
        right.addWidget(viz_panel)

        plan_panel, plan_layout = _make_panel()
        pl_title = QLabel("Active Task Plan")
        pl_title.setObjectName("sectionLabel")
        plan_layout.addWidget(pl_title)
        self.plan_list = QListWidget()
        self.plan_list.setMaximumHeight(140)
        plan_layout.addWidget(self.plan_list)
        right.addWidget(plan_panel)

        quick_panel, quick_layout = _make_panel()
        q_title = QLabel("Quick Actions")
        q_title.setObjectName("sectionLabel")
        quick_layout.addWidget(q_title)
        for label, prompt in [
            ("System Snapshot", "Check my CPU, RAM, and disk usage."),
            ("Take Screenshot", "Take a screenshot of my desktop."),
            ("Open VS Code", "Launch VS Code."),
        ]:
            btn = QPushButton(label)
            btn.clicked.connect(lambda _c=False, p=prompt: self._on_quick_action(p))
            quick_layout.addWidget(btn)
        right.addWidget(quick_panel)
        right.addStretch(1)

        body.addLayout(right, 1)
        root.addLayout(body, 1)

    def _submit(self) -> None:
        text = self.input_box.text().strip()
        if not text:
            return
        self.input_box.clear()
        self._on_send(text)

    def set_busy(self, busy: bool) -> None:
        self.send_btn.setEnabled(not busy)
        self.input_box.setEnabled(not busy)

    def load_messages(self, messages: list[dict[str, Any]]) -> None:
        self.transcript.clear()
        for msg in messages:
            speaker = "You" if msg["role"] == "user" else "JARVIS"
            self.append_message(speaker, msg["content"])

    def append_message(self, speaker: str, text: str) -> None:
        self.transcript.appendPlainText(f"{speaker}\n{text}\n")
        sb = self.transcript.verticalScrollBar()
        sb.setValue(sb.maximum())

    def handle_turn_event(self, event: TurnEvent) -> None:
        if event.kind == "status":
            self.status_label.setText(event.text)
        elif event.kind == "tool_start":
            self.transcript.appendPlainText(f"[Tool] {event.payload.get('tool')} requested...")
        elif event.kind == "tool_result":
            status = event.payload.get("status", "done")
            tool = event.payload.get("tool", "tool")
            self.transcript.appendPlainText(f"[Tool Result · {tool} · {status}]\n{event.text[:600]}\n")
        elif event.kind == "plan":
            self.plan_list.clear()
            for step in event.payload.get("steps", []):
                self.plan_list.addItem(f"{step.get('index', '?')}. {step.get('description', '')}")
        elif event.kind == "error":
            self.status_label.setText("Error")
            self.append_message("JARVIS (Notice)", event.text)
        elif event.kind == "token":
            self.append_message("JARVIS", event.text)
        elif event.kind == "done":
            self.status_label.setText("Ready")


class VoiceInteractionPage(QWidget):
    """Dedicated voice control center with wake-word toggle, diagnostics, and privacy controls."""

    def __init__(self, voice: VoiceEngine, config: JarvisConfig) -> None:
        super().__init__()
        self.voice = voice
        self.config = config

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(18)
        root.addLayout(_page_header("Voice Interaction", "Local Faster-Whisper STT, Piper TTS, and 'Hey Jarvis' wake-word control."))

        center_panel, center_layout = _make_panel()
        self.visualizer = CircularAudioVisualizer(size=290)
        center_layout.addWidget(self.visualizer, alignment=Qt.AlignmentFlag.AlignCenter)

        self.state_label = QLabel("Ready for push-to-talk")
        self.state_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.state_label.setStyleSheet("font-size: 14px; font-weight: 500;")
        center_layout.addWidget(self.state_label)

        self.level_bar = QProgressBar()
        self.level_bar.setRange(0, 100)
        self.level_bar.setValue(0)
        self.level_bar.setFormat("Audio level: %p%")
        center_layout.addWidget(self.level_bar)

        controls = QHBoxLayout()
        controls.setSpacing(10)
        self.ptt_btn = QPushButton("Start Listening")
        self.ptt_btn.setObjectName("primaryButton")
        self.ptt_btn.clicked.connect(self.voice.trigger_push_to_talk)

        self.wake_btn = QPushButton("Enable 'Hey Jarvis' Wake Word")
        self.wake_btn.setCheckable(True)
        self.wake_btn.setChecked(self.config.wake_word_enabled)
        self.wake_btn.toggled.connect(self._toggle_wake)

        self.mute_btn = QPushButton("Mute Microphone")
        self.mute_btn.setCheckable(True)
        self.mute_btn.setChecked(self.config.mic_muted)
        self.mute_btn.toggled.connect(self._toggle_mute)

        self.stop_btn = QPushButton("Interrupt Speech")
        self.stop_btn.clicked.connect(self.voice.interrupt_speech)

        controls.addWidget(self.ptt_btn)
        controls.addWidget(self.wake_btn)
        controls.addWidget(self.mute_btn)
        controls.addWidget(self.stop_btn)
        center_layout.addLayout(controls)
        root.addWidget(center_panel)

        diag_panel, diag_layout = _make_panel()
        d_hdr = QHBoxLayout()
        lbl = QLabel("Local Audio Diagnostics")
        lbl.setObjectName("sectionLabel")
        d_hdr.addWidget(lbl)
        d_hdr.addStretch(1)
        check_btn = QPushButton("Check Models")
        check_btn.clicked.connect(self.refresh_diagnostics)
        d_hdr.addWidget(check_btn)
        diag_layout.addLayout(d_hdr)

        self.diag_text = QLabel("Click 'Check Models' to inspect Piper TTS, Faster-Whisper, and openWakeWord.")
        self.diag_text.setWordWrap(True)
        self.diag_text.setObjectName("muted")
        diag_layout.addWidget(self.diag_text)
        root.addWidget(diag_panel)
        root.addStretch(1)

    def _toggle_wake(self, enabled: bool) -> None:
        self.config.wake_word_enabled = enabled
        self.config.save()
        if enabled:
            self.voice.start_loop(wake_enabled=True)
            self.wake_btn.setText("Disable 'Hey Jarvis' Wake Word")
        else:
            self.voice.stop_loop()
            self.wake_btn.setText("Enable 'Hey Jarvis' Wake Word")

    def _toggle_mute(self, muted: bool) -> None:
        self.config.mic_muted = muted
        self.config.save()
        self.voice.set_muted(muted)
        self.mute_btn.setText("Unmute Microphone" if muted else "Mute Microphone")

    def set_level(self, level: float) -> None:
        self.visualizer.set_level(level)
        self.level_bar.setValue(int(max(0.0, min(1.0, level)) * 100))

    def set_voice_state(self, state: VoiceState, note: str) -> None:
        self.visualizer.set_state(state)
        self.state_label.setText(note or state.value.replace("_", " ").title())

    def refresh_diagnostics(self) -> None:
        tts_ok, tts_msg = self.voice.tts.diagnose()
        lines = [
            f"Piper TTS: {'Ready' if tts_ok else 'Setup needed'} — {tts_msg}",
            f"Faster-Whisper: {self.voice.stt.model_size} ({self.voice.stt.status_message})",
            f"openWakeWord: {self.voice.wake_detector.wake_word} ({self.voice.wake_detector.status_message})",
        ]
        self.diag_text.setText("\n".join(lines))


class ConversationHistoryPage(QWidget):
    """Searchable SQLite conversation browser."""

    def __init__(self, db: JarvisDatabase, on_open_conversation: Callable[[int], None]) -> None:
        super().__init__()
        self.db = db
        self._on_open = on_open_conversation

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)
        root.addLayout(_page_header("Conversation History", "Browse, search, open, and manage persisted local conversations."))

        toolbar = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search titles or message text...")
        self.search_input.textChanged.connect(self.refresh)
        toolbar.addWidget(self.search_input, 1)

        open_btn = QPushButton("Open Selected")
        open_btn.setObjectName("primaryButton")
        open_btn.clicked.connect(self._open_selected)
        delete_btn = QPushButton("Delete Selected")
        delete_btn.setObjectName("dangerButton")
        delete_btn.clicked.connect(self._delete_selected)
        toolbar.addWidget(open_btn)
        toolbar.addWidget(delete_btn)
        root.addLayout(toolbar)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["ID", "Title", "Messages", "Updated"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.doubleClicked.connect(self._open_selected)
        root.addWidget(self.table, 1)
        self.refresh()

    def refresh(self) -> None:
        rows = self.db.list_conversations(search=self.search_input.text())
        self.table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            self.table.setItem(i, 0, QTableWidgetItem(str(row["id"])))
            self.table.setItem(i, 1, QTableWidgetItem(str(row["title"])))
            self.table.setItem(i, 2, QTableWidgetItem(str(row["message_count"])))
            self.table.setItem(i, 3, QTableWidgetItem(str(row["updated_at"]).replace("T", " ")))

    def _selected_id(self) -> int | None:
        selected = self.table.selectedItems()
        if not selected:
            return None
        return int(self.table.item(selected[0].row(), 0).text())

    def _open_selected(self) -> None:
        cid = self._selected_id()
        if cid is not None:
            self._on_open(cid)

    def _delete_selected(self) -> None:
        cid = self._selected_id()
        if cid is None:
            return
        self.db.delete_conversation(cid)
        self.refresh()


class MemoryManagementPage(QWidget):
    """CRUD screen for long-term memories and user preferences."""

    def __init__(self, db: JarvisDatabase, memory: MemoryManager) -> None:
        super().__init__()
        self.db = db
        self.memory = memory

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)
        root.addLayout(_page_header("Memory Management", "Review, pin, add, and remove facts and preferences stored locally in SQLite."))

        add_panel, add_layout = _make_panel()
        form_row = QHBoxLayout()
        self.content_input = QLineEdit()
        self.content_input.setPlaceholderText("Add a durable memory or preference (e.g. 'My main repo is in C:\\Dev\\app')...")
        self.cat_combo = QComboBox()
        self.cat_combo.addItems(["general", "user_fact", "preference", "project", "workflow"])
        self.pin_check = QCheckBox("Pin")
        add_btn = QPushButton("Save Memory")
        add_btn.setObjectName("primaryButton")
        add_btn.clicked.connect(self._add_memory)
        form_row.addWidget(self.content_input, 1)
        form_row.addWidget(self.cat_combo)
        form_row.addWidget(self.pin_check)
        form_row.addWidget(add_btn)
        add_layout.addLayout(form_row)
        root.addWidget(add_panel)

        toolbar = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Filter memories...")
        self.search_input.textChanged.connect(self.refresh)
        del_btn = QPushButton("Delete Selected")
        del_btn.setObjectName("dangerButton")
        del_btn.clicked.connect(self._delete_selected)
        toolbar.addWidget(self.search_input, 1)
        toolbar.addWidget(del_btn)
        root.addLayout(toolbar)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["ID", "Category", "Content", "Pinned", "Updated"])
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        root.addWidget(self.table, 1)
        self.refresh()

    def refresh(self) -> None:
        rows = self.db.list_memories(search=self.search_input.text())
        self.table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            self.table.setItem(i, 0, QTableWidgetItem(str(row["id"])))
            self.table.setItem(i, 1, QTableWidgetItem(str(row["category"])))
            self.table.setItem(i, 2, QTableWidgetItem(str(row["content"])))
            self.table.setItem(i, 3, QTableWidgetItem("Yes" if row["pinned"] else "No"))
            self.table.setItem(i, 4, QTableWidgetItem(str(row["updated_at"]).replace("T", " ")))

    def _add_memory(self) -> None:
        text = self.content_input.text().strip()
        if not text:
            return
        self.memory.remember(
            content=text,
            category=self.cat_combo.currentText(),
            pinned=self.pin_check.isChecked(),
            importance=4 if self.pin_check.isChecked() else 2,
        )
        self.content_input.clear()
        self.refresh()

    def _delete_selected(self) -> None:
        selected = self.table.selectedItems()
        if not selected:
            return
        mid = int(self.table.item(selected[0].row(), 0).text())
        self.db.delete_memory(mid)
        self.refresh()


class SystemMonitoringPage(QWidget):
    """Live hardware metrics, sparkline charts, top processes, screenshot, and OpenCV camera snapshot."""

    def __init__(self, monitor: SystemMonitor, windows: WindowsController, vision: VisionEngine) -> None:
        super().__init__()
        self.monitor = monitor
        self.windows = windows
        self.vision = vision

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        header = QHBoxLayout()
        header.addLayout(_page_header("System Monitoring", "Live CPU, memory, disk, process usage, screenshot, and camera tools."))
        header.addStretch(1)
        shot_btn = QPushButton("Take Screenshot")
        shot_btn.clicked.connect(self._take_screenshot)
        cam_btn = QPushButton("Camera Snapshot")
        cam_btn.clicked.connect(self._camera_snapshot)
        header.addWidget(shot_btn)
        header.addWidget(cam_btn)
        root.addLayout(header)

        charts = QHBoxLayout()
        charts.setSpacing(12)
        self.cpu_chart = SparklineChart("CPU Usage", "#3B82F6")
        self.ram_chart = SparklineChart("Memory Usage", "#60A5FA")
        self.disk_chart = SparklineChart("Disk Usage", "#38BDF8")
        charts.addWidget(self.cpu_chart)
        charts.addWidget(self.ram_chart)
        charts.addWidget(self.disk_chart)
        root.addLayout(charts)

        self.summary_label = QLabel("Sampling system metrics...")
        self.summary_label.setObjectName("muted")
        root.addWidget(self.summary_label)

        self.proc_table = QTableWidget(0, 4)
        self.proc_table.setHorizontalHeaderLabels(["PID", "Process", "CPU %", "Memory %"])
        self.proc_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.proc_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        root.addWidget(self.proc_table, 1)

        self.capture_status = QLabel("")
        self.capture_status.setObjectName("muted")
        root.addWidget(self.capture_status)

    def update_snapshot(self, snap: SystemSnapshot) -> None:
        if not snap.available:
            self.summary_label.setText(f"Metrics unavailable: {snap.error}")
            return
        self.cpu_chart.push(snap.cpu_percent)
        self.ram_chart.push(snap.ram_percent)
        self.disk_chart.push(snap.disk_percent)
        batt = f"  ·  Battery {snap.battery_percent:.0f}%" if snap.battery_percent is not None else ""
        self.summary_label.setText(
            f"{snap.os_label} ({snap.hostname})  ·  "
            f"RAM {snap.ram_used_gb:.1f}/{snap.ram_total_gb:.1f} GB  ·  "
            f"Disk {snap.disk_used_gb:.0f}/{snap.disk_total_gb:.0f} GB  ·  "
            f"Uptime {snap.uptime_hours:.1f}h{batt}"
        )
        self.proc_table.setRowCount(len(snap.top_processes))
        for i, p in enumerate(snap.top_processes):
            self.proc_table.setItem(i, 0, QTableWidgetItem(str(p["pid"])))
            self.proc_table.setItem(i, 1, QTableWidgetItem(str(p["name"])))
            self.proc_table.setItem(i, 2, QTableWidgetItem(f"{p['cpu']:.1f}%"))
            self.proc_table.setItem(i, 3, QTableWidgetItem(f"{p['mem']:.1f}%"))

    def _take_screenshot(self) -> None:
        ok, msg = self.windows.take_screenshot("desktop")
        self.capture_status.setText(msg)
        if not ok:
            QMessageBox.warning(self, "Screenshot", msg)

    def _camera_snapshot(self) -> None:
        ok, msg, _stats = self.vision.capture_camera_snapshot(0)
        self.capture_status.setText(msg)
        if not ok:
            QMessageBox.information(self, "Camera Snapshot", msg)


class DeveloperToolsPage(QWidget):
    """Project explorer, source inspector, Git panel, and error analyzer."""

    def __init__(self, dev: DeveloperAssistant, windows: WindowsController) -> None:
        super().__init__()
        self.dev = dev
        self.windows = windows
        self._current_root = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)
        root.addLayout(_page_header("Developer Tools", "Inspect repositories, read source files, run Git status/diff, and diagnose errors."))

        toolbar = QHBoxLayout()
        self.path_input = QLineEdit()
        self.path_input.setPlaceholderText("Select a project folder...")
        browse_btn = QPushButton("Browse Folder")
        browse_btn.clicked.connect(self._browse)
        git_btn = QPushButton("Git Status")
        git_btn.clicked.connect(self._git_status)
        vscode_btn = QPushButton("Open in VS Code")
        vscode_btn.clicked.connect(lambda: self.windows.launch_vscode(self.path_input.text().strip()))
        toolbar.addWidget(self.path_input, 1)
        toolbar.addWidget(browse_btn)
        toolbar.addWidget(git_btn)
        toolbar.addWidget(vscode_btn)
        root.addLayout(toolbar)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.tree_view = QPlainTextEdit()
        self.tree_view.setReadOnly(True)
        self.tree_view.setPlaceholderText("Project structure will appear here...")
        self.output_view = QPlainTextEdit()
        self.output_view.setReadOnly(True)
        self.output_view.setPlaceholderText("Git output, stack detection, and error explanations will appear here...")
        splitter.addWidget(self.tree_view)
        splitter.addWidget(self.output_view)
        splitter.setSizes([340, 560])
        root.addWidget(splitter, 1)

    def _browse(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Project Folder")
        if not folder:
            return
        self._current_root = folder
        self.path_input.setText(folder)
        stack = self.dev.detect_stack(folder)
        tree = self.dev.read_project_tree(folder)
        self.tree_view.setPlainText(tree)
        self.output_view.setPlainText(
            f"Detected stack: {', '.join(stack.get('languages', []))}\n"
            f"Hints: {', '.join(stack.get('hints', [])) or 'None'}"
        )

    def _git_status(self) -> None:
        folder = self.path_input.text().strip() or self._current_root
        if not folder:
            return
        ok, out = self.dev.run_git(folder, ["status", "-sb"])
        self.output_view.setPlainText(out if out else ("Clean repository." if ok else "Git command failed."))


class AutomationLogsPage(QWidget):
    """Filterable SQLite audit log of all executed, denied, and blocked tool actions."""

    def __init__(self, db: JarvisDatabase) -> None:
        super().__init__()
        self.db = db

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)
        root.addLayout(_page_header("Automation Activity Logs", "Complete local audit trail of tool invocations, approvals, blocks, and results."))

        toolbar = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search tool name, arguments, or output...")
        self.search_input.textChanged.connect(self.refresh)
        self.status_filter = QComboBox()
        self.status_filter.addItems(["all", "success", "denied", "blocked", "error"])
        self.status_filter.currentTextChanged.connect(self.refresh)
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh)
        toolbar.addWidget(self.search_input, 1)
        toolbar.addWidget(self.status_filter)
        toolbar.addWidget(refresh_btn)
        root.addLayout(toolbar)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Time", "Tool", "Risk", "Status", "Duration", "Output Preview"])
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        root.addWidget(self.table, 1)
        self.refresh()

    def refresh(self) -> None:
        rows = self.db.list_automation_logs(
            status=self.status_filter.currentText(),
            search=self.search_input.text(),
        )
        self.table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            self.table.setItem(i, 0, QTableWidgetItem(str(row["created_at"]).replace("T", " ")))
            self.table.setItem(i, 1, QTableWidgetItem(str(row["tool_name"])))
            self.table.setItem(i, 2, QTableWidgetItem(str(row["risk_level"])))
            self.table.setItem(i, 3, QTableWidgetItem(str(row["status"])))
            self.table.setItem(i, 4, QTableWidgetItem(f"{row['duration_ms']} ms"))
            preview = str(row["output_preview"]).replace("\n", " ")[:180]
            self.table.setItem(i, 5, QTableWidgetItem(preview))


class SettingsPage(QWidget):
    """Persistent configuration editor for Ollama, voice models, permissions, and privacy."""

    def __init__(self, config: JarvisConfig, ollama: OllamaClient, on_saved: Callable[[], None]) -> None:
        super().__init__()
        self.config = config
        self.ollama = ollama
        self._on_saved = on_saved

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 20)
        outer.setSpacing(14)
        outer.addLayout(_page_header("Settings", "Configure local AI models, speech engines, security mode, and privacy controls."))

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        container = QWidget()
        form_wrap = QVBoxLayout(container)
        form_wrap.setSpacing(14)

        # AI Brain
        ai_panel, ai_layout = _make_panel()
        ai_title = QLabel("Local AI (Ollama)")
        ai_title.setObjectName("sectionLabel")
        ai_layout.addWidget(ai_title)
        ai_form = QFormLayout()
        self.ollama_host = QLineEdit(config.ollama_host)
        self.ollama_model = QLineEdit(config.ollama_model)
        self.ollama_fallback = QLineEdit(config.ollama_fallback_model)
        probe_row = QHBoxLayout()
        probe_btn = QPushButton("Check Ollama Connection")
        probe_btn.clicked.connect(self._probe_ollama)
        self.ollama_status = QLabel("")
        self.ollama_status.setObjectName("muted")
        probe_row.addWidget(probe_btn)
        probe_row.addWidget(self.ollama_status, 1)
        ai_form.addRow("Ollama host URL:", self.ollama_host)
        ai_form.addRow("Primary model:", self.ollama_model)
        ai_form.addRow("Fallback model:", self.ollama_fallback)
        ai_form.addRow("", probe_row)
        ai_layout.addLayout(ai_form)
        form_wrap.addWidget(ai_panel)

        # Voice
        voice_panel, voice_layout = _make_panel()
        vt = QLabel("Voice & Speech Models")
        vt.setObjectName("sectionLabel")
        voice_layout.addWidget(vt)
        vf = QFormLayout()
        self.whisper_model = QLineEdit(config.whisper_model)
        self.whisper_device = QComboBox()
        self.whisper_device.addItems(["auto", "cpu", "cuda"])
        self.whisper_device.setCurrentText(config.whisper_device)
        self.piper_path = QLineEdit(config.piper_model_path)
        piper_row = QHBoxLayout()
        piper_row.addWidget(self.piper_path, 1)
        browse_piper = QPushButton("Browse .onnx")
        browse_piper.clicked.connect(self._browse_piper)
        piper_row.addWidget(browse_piper)
        self.wake_threshold = QDoubleSpinBox()
        self.wake_threshold.setRange(0.10, 0.95)
        self.wake_threshold.setSingleStep(0.05)
        self.wake_threshold.setValue(config.wake_word_threshold)
        self.tts_enabled = QCheckBox("Enable Piper TTS voice responses")
        self.tts_enabled.setChecked(config.tts_enabled)
        vf.addRow("Faster-Whisper model:", self.whisper_model)
        vf.addRow("Whisper compute device:", self.whisper_device)
        vf.addRow("Piper voice (.onnx):", piper_row)
        vf.addRow("Wake-word threshold:", self.wake_threshold)
        vf.addRow("", self.tts_enabled)
        voice_layout.addLayout(vf)
        form_wrap.addWidget(voice_panel)

        # Security & Privacy
        sec_panel, sec_layout = _make_panel()
        st = QLabel("Security, Permissions & Privacy")
        st.setObjectName("sectionLabel")
        sec_layout.addWidget(st)
        sf = QFormLayout()
        self.perm_mode = QComboBox()
        self.perm_mode.addItems(["strict", "balanced", "trusted_low"])
        self.perm_mode.setCurrentText(config.permission_mode)
        self.privacy_mode = QCheckBox("Privacy mode (disable mic listening and TTS playback)")
        self.privacy_mode.setChecked(config.privacy_mode)
        self.allow_input = QCheckBox("Allow PyAutoGUI mouse/keyboard actions (still prompts in strict mode)")
        self.allow_input.setChecked(config.allow_mouse_keyboard)
        self.allowed_roots = QPlainTextEdit("\n".join(config.allowed_roots))
        self.allowed_roots.setMaximumHeight(90)
        sf.addRow("Permission mode:", self.perm_mode)
        sf.addRow("", self.privacy_mode)
        sf.addRow("", self.allow_input)
        sf.addRow("Allowed folders (one per line):", self.allowed_roots)
        sec_layout.addLayout(sf)
        form_wrap.addWidget(sec_panel)
        form_wrap.addStretch(1)

        scroll.setWidget(container)
        outer.addWidget(scroll, 1)

        actions = QHBoxLayout()
        actions.addStretch(1)
        save_btn = QPushButton("Save Settings")
        save_btn.setObjectName("primaryButton")
        save_btn.clicked.connect(self._save)
        actions.addWidget(save_btn)
        outer.addLayout(actions)

    def _browse_piper(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Select Piper Voice Model", "", "ONNX Models (*.onnx)")
        if path:
            self.piper_path.setText(path)

    def _probe_ollama(self) -> None:
        probe = OllamaClient(
            host=self.ollama_host.text().strip() or "http://127.0.0.1:11434",
            model=self.ollama_model.text().strip(),
            fallback_model=self.ollama_fallback.text().strip(),
        )
        status = probe.check_status()
        if status.reachable:
            models_txt = ", ".join(status.models) if status.models else "none installed"
            self.ollama_status.setText(f"Connected — models: {models_txt}")
        else:
            self.ollama_status.setText(f"Unreachable — {status.error}")

    def _save(self) -> None:
        self.config.ollama_host = self.ollama_host.text().strip().rstrip("/") or "http://127.0.0.1:11434"
        self.config.ollama_model = self.ollama_model.text().strip() or "qwen2.5:7b"
        self.config.ollama_fallback_model = self.ollama_fallback.text().strip()
        self.config.whisper_model = self.whisper_model.text().strip() or "base.en"
        self.config.whisper_device = self.whisper_device.currentText()
        self.config.piper_model_path = self.piper_path.text().strip()
        self.config.wake_word_threshold = float(self.wake_threshold.value())
        self.config.tts_enabled = self.tts_enabled.isChecked()
        self.config.permission_mode = self.perm_mode.currentText()
        self.config.privacy_mode = self.privacy_mode.isChecked()
        self.config.allow_mouse_keyboard = self.allow_input.isChecked()
        self.config.allowed_roots = [
            line.strip() for line in self.allowed_roots.toPlainText().splitlines() if line.strip()
        ]
        self.config.save()
        self._on_saved()
        QMessageBox.information(self, "Settings Saved", f"Configuration written to {self.config.config_path}")
