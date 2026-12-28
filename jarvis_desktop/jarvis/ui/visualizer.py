"""Animated circular audio visualizer built with PySide6 QPainter."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from jarvis.voice import VoiceState


class CircularAudioVisualizer(QWidget):
    """Smooth orbital ring visualizer reacting to real microphone and TTS RMS levels."""

    def __init__(self, size: int = 240, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(size, size)
        self._target_level = 0.0
        self._level = 0.0
        self._phase = 0.0
        self._state = VoiceState.IDLE
        self._bars = 64

        self._timer = QTimer(self)
        self._timer.setInterval(33)  # ~30 FPS, gentle on CPU
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def set_level(self, level: float) -> None:
        self._target_level = max(0.0, min(1.0, float(level)))

    def set_state(self, state: VoiceState) -> None:
        self._state = state
        self.update()

    def _tick(self) -> None:
        # Smooth attack / decay
        if self._target_level > self._level:
            self._level += (self._target_level - self._level) * 0.42
        else:
            self._level += (self._target_level - self._level) * 0.14

        speed = {
            VoiceState.RECORDING: 0.065,
            VoiceState.SPEAKING: 0.055,
            VoiceState.THINKING: 0.048,
            VoiceState.TRANSCRIBING: 0.042,
            VoiceState.LISTENING_WAKE: 0.020,
            VoiceState.MUTED: 0.0,
            VoiceState.ERROR: 0.012,
        }.get(self._state, 0.014)
        self._phase = (self._phase + speed) % (math.tau)
        self.update()

    def _accent_color(self) -> QColor:
        return {
            VoiceState.MUTED: QColor("#475569"),
            VoiceState.ERROR: QColor("#EF4444"),
            VoiceState.RECORDING: QColor("#60A5FA"),
            VoiceState.SPEAKING: QColor("#3B82F6"),
            VoiceState.THINKING: QColor("#93C5FD"),
            VoiceState.TRANSCRIBING: QColor("#38BDF8"),
            VoiceState.LISTENING_WAKE: QColor("#3B82F6"),
        }.get(self._state, QColor("#2563EB"))

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        cx, cy = w / 2.0, h / 2.0
        base_r = min(w, h) * 0.28
        accent = self._accent_color()

        # Subtle radial core halo
        halo_r = base_r * (1.75 + self._level * 0.55)
        grad = QRadialGradient(QPointF(cx, cy), halo_r)
        core_alpha = 70 if self._state != VoiceState.MUTED else 18
        grad.setColorAt(0.0, QColor(accent.red(), accent.green(), accent.blue(), core_alpha))
        grad.setColorAt(0.55, QColor(accent.red(), accent.green(), accent.blue(), core_alpha // 3))
        grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setBrush(grad)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(cx, cy), halo_r, halo_r)

        # Outer hairline ring
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#1E2C45"), 1.2))
        painter.drawEllipse(QPointF(cx, cy), base_r * 1.38, base_r * 1.38)

        # Rotating precision arcs
        arc_rect = QRectF(cx - base_r * 1.24, cy - base_r * 1.24, base_r * 2.48, base_r * 2.48)
        arc_pen = QPen(QColor(accent.red(), accent.green(), accent.blue(), 175), 2.0)
        arc_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(arc_pen)
        deg = math.degrees(self._phase)
        painter.drawArc(arc_rect, int(deg * 16), int(78 * 16))
        painter.drawArc(arc_rect, int((deg + 180) * 16), int(58 * 16))

        # Reactive radial audio bars
        inner_r = base_r * 0.96
        bar_pen = QPen(accent, 1.8)
        bar_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(bar_pen)

        ambient_amp = 0.06 if self._state in {VoiceState.LISTENING_WAKE, VoiceState.THINKING} else 0.02
        if self._state == VoiceState.MUTED:
            ambient_amp = 0.0

        for i in range(self._bars):
            angle = (i / self._bars) * math.tau
            wave = (
                0.55 * math.sin(angle * 4.0 + self._phase * 2.2)
                + 0.45 * math.cos(angle * 7.0 - self._phase * 1.6)
            )
            magnitude = ambient_amp + self._level * (0.28 + 0.16 * abs(wave))
            if self._state == VoiceState.THINKING:
                magnitude += 0.08 * (0.5 + 0.5 * math.sin(angle * 2.0 - self._phase * 3.0))
            bar_len = base_r * (0.10 + magnitude)
            x1 = cx + math.cos(angle) * inner_r
            y1 = cy + math.sin(angle) * inner_r
            x2 = cx + math.cos(angle) * (inner_r + bar_len)
            y2 = cy + math.sin(angle) * (inner_r + bar_len)
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

        # Inner obsidian disc
        painter.setBrush(QColor("#070B14"))
        painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 120), 1.4))
        painter.drawEllipse(QPointF(cx, cy), base_r * 0.78, base_r * 0.78)

        # Center state label
        label = {
            VoiceState.IDLE: "READY",
            VoiceState.MUTED: "MUTED",
            VoiceState.LISTENING_WAKE: "STANDBY",
            VoiceState.RECORDING: "LISTENING",
            VoiceState.TRANSCRIBING: "DECODING",
            VoiceState.THINKING: "THINKING",
            VoiceState.SPEAKING: "SPEAKING",
            VoiceState.ERROR: "ERROR",
        }.get(self._state, "READY")

        painter.setPen(QColor("#E6EDF7"))
        font = painter.font()
        font.setPointSize(9)
        font.setBold(True)
        font.setLetterSpacing(font.SpacingType.AbsoluteSpacing, 1.4)
        painter.setFont(font)
        painter.drawText(
            QRectF(cx - base_r * 0.75, cy - 12, base_r * 1.5, 24),
            Qt.AlignmentFlag.AlignCenter,
            label,
        )
