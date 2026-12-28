"""Modal approval dialog for permission-gated tools and PowerShell commands."""

from __future__ import annotations

import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from jarvis.security import ApprovalRequest, RiskLevel
from .theme import COLORS


class ApprovalDialog(QDialog):
    """Presents exact command/tool details before any elevated action runs."""

    def __init__(self, request: ApprovalRequest, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Permission Required — JARVIS AI")
        self.setModal(True)
        self.setMinimumWidth(520)
        self.setStyleSheet(f"QDialog {{ background-color: {COLORS['canvas']}; }}")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)

        risk_color = {
            RiskLevel.LOW: COLORS["success"],
            RiskLevel.MEDIUM: COLORS["accent_soft"],
            RiskLevel.HIGH: COLORS["warning"],
            RiskLevel.CRITICAL: COLORS["danger"],
        }.get(request.risk, COLORS["warning"])

        header = QLabel(f"Approve action: {request.tool_name}")
        header.setStyleSheet("font-size: 16px; font-weight: 600;")
        layout.addWidget(header)

        meta = QLabel(f"Risk level: {request.risk.value.upper()}  ·  {request.summary}")
        meta.setWordWrap(True)
        meta.setStyleSheet(f"color: {risk_color}; font-size: 12px; font-weight: 600;")
        layout.addWidget(meta)

        if request.reason:
            reason_lbl = QLabel(request.reason)
            reason_lbl.setWordWrap(True)
            reason_lbl.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 12px;")
            layout.addWidget(reason_lbl)

        if request.working_dir:
            cwd_lbl = QLabel(f"Working directory: {request.working_dir}")
            cwd_lbl.setWordWrap(True)
            cwd_lbl.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 12px;")
            layout.addWidget(cwd_lbl)

        detail_label = QLabel("Exact command / arguments")
        detail_label.setObjectName("sectionLabel")
        layout.addWidget(detail_label)

        details = QPlainTextEdit()
        details.setReadOnly(True)
        details.setMaximumHeight(160)
        preview = request.command_preview or json.dumps(request.arguments, indent=2, ensure_ascii=False)
        details.setPlainText(preview)
        layout.addWidget(details)

        buttons = QHBoxLayout()
        buttons.addStretch(1)

        deny_btn = QPushButton("Deny")
        deny_btn.setObjectName("dangerButton")
        deny_btn.clicked.connect(self.reject)
        buttons.addWidget(deny_btn)

        approve_btn = QPushButton("Approve Once")
        approve_btn.setObjectName("primaryButton")
        approve_btn.setDefault(False)
        approve_btn.clicked.connect(self.accept)
        buttons.addWidget(approve_btn)

        layout.addLayout(buttons)

        # Keep focus on Deny by default for safety.
        deny_btn.setFocus(Qt.FocusReason.PopupFocusReason)
