"""Permission-based tool execution gate and PowerShell/filesystem safety validation."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger("jarvis.security")


class RiskLevel(str, Enum):
    """Risk classification governing user approval prompts."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class ApprovalRequest:
    """Structured prompt sent to the UI or CLI when user permission is required."""

    tool_name: str
    summary: str
    risk: RiskLevel
    arguments: dict[str, Any] = field(default_factory=dict)
    command_preview: str = ""
    working_dir: str = ""
    reason: str = ""


@dataclass
class PermissionDecision:
    """Result of evaluating whether a tool call may proceed."""

    allowed: bool
    requires_approval: bool
    risk: RiskLevel
    reason: str
    blocked: bool = False


# Commands that are unconditionally blocked regardless of mode.
_BLOCKED_PS_PATTERNS: list[tuple[str, str]] = [
    (r"\bformat-volume\b|\bformat\s+[a-z]:", "Formatting disks or volumes is blocked."),
    (r"\bclear-disk\b|\bremove-partition\b", "Disk partitioning commands are blocked."),
    (r"\bremove-item\b.*(-recurse|-r)\s+[\"']?(c:\\|\\|/|\$env:systemroot)", "Recursive deletion of system roots is blocked."),
    (r"\brm\s+(-rf|-fr)\s+(/|c:\\|\*)", "Destructive recursive root deletion is blocked."),
    (r"\breg\s+delete\s+hklm\\system\b", "Deleting critical Windows SYSTEM registry keys is blocked."),
    (r"\binvoke-expression\b|\biex\s*\(", "Dynamic Invoke-Expression execution is blocked."),
    (r"-encodedcommand\b|-enc\s+[a-z0-9+/=]{16,}", "Encoded PowerShell commands are blocked."),
    (r"\b(curl|wget|iwr|invoke-webrequest)\b.*\|\s*(iex|invoke-expression|powershell|pwsh)", "Download-and-execute pipelines are blocked."),
    (r"\bstop-computer\b|\brestart-computer\b|\bshutdown\b", "System shutdown/restart commands are blocked from autonomous execution."),
    (r"\bdisable-windowsdefender\b|\bset-mppreference\s+-disablerealtimemonitoring", "Disabling Windows security protections is blocked."),
]

# Read-only inspection commands classified as MEDIUM (still require approval in strict mode).
_READ_ONLY_PS_PREFIXES = (
    "get-date",
    "get-location",
    "get-childitem",
    "get-content",
    "get-process",
    "get-service",
    "get-computerinfo",
    "get-volume",
    "get-netipaddress",
    "test-path",
    "whoami",
    "hostname",
    "systeminfo",
)

# Commands that elevate risk to HIGH.
_HIGH_RISK_PS_PATTERNS: list[tuple[str, str]] = [
    (r"\bremove-item\b|\bdel\b|\brm\b|\berase\b|\brmdir\b", "File or directory deletion."),
    (r"\bstop-process\b|\btaskkill\b", "Terminating running processes."),
    (r"\bset-executionpolicy\b", "Changing PowerShell execution policy."),
    (r"\bnew-service\b|\bset-service\b|\bstop-service\b|\bstart-service\b", "Modifying Windows services."),
    (r"\breg\s+(add|import|copy)\b|\bset-itemproperty\b.*hk", "Modifying Windows registry."),
    (r"\bwinget\s+(install|uninstall|upgrade)\b|\bchoco\s+(install|uninstall)\b", "Installing or uninstalling software."),
    (r"\bpip\s+(install|uninstall)\b|\bnpm\s+(install|uninstall)\b", "Modifying project packages."),
]


def analyze_powershell_command(command: str) -> tuple[RiskLevel, bool, str]:
    """Inspect a PowerShell command and return (risk_level, is_blocked, reason)."""
    normalized = (command or "").strip()
    if not normalized:
        return RiskLevel.CRITICAL, True, "Empty command rejected."

    lowered = normalized.lower()
    for pattern, reason in _BLOCKED_PS_PATTERNS:
        if re.search(pattern, lowered, re.IGNORECASE):
            return RiskLevel.CRITICAL, True, reason

    for pattern, reason in _HIGH_RISK_PS_PATTERNS:
        if re.search(pattern, lowered, re.IGNORECASE):
            return RiskLevel.HIGH, False, reason

    # Chained commands require elevated scrutiny
    if any(sep in normalized for sep in (";", "&&", "||", "|")):
        return RiskLevel.HIGH, False, "Chained or piped PowerShell command requires review."

    first_token = lowered.split()[0]
    if first_token in _READ_ONLY_PS_PREFIXES:
        return RiskLevel.MEDIUM, False, "Read-only PowerShell command."

    return RiskLevel.HIGH, False, "Unclassified PowerShell command requires explicit approval."


def is_path_allowed(target_path: str | Path, allowed_roots: list[str]) -> bool:
    """Validate that target_path resolves strictly inside one of allowed_roots."""
    if not allowed_roots:
        return False
    try:
        resolved = Path(target_path).expanduser().resolve()
    except (OSError, ValueError):
        return False

    for root in allowed_roots:
        try:
            root_resolved = Path(root).expanduser().resolve()
            if resolved == root_resolved or resolved.is_relative_to(root_resolved):
                return True
        except (OSError, ValueError):
            continue
    return False


ApprovalCallback = Callable[[ApprovalRequest], bool]


class PermissionManager:
    """Central authority enforcing mode-based approval before any tool executes."""

    def __init__(
        self,
        mode: str = "strict",
        allowed_roots: list[str] | None = None,
        allow_mouse_keyboard: bool = False,
        allow_browser_automation: bool = False,
        approval_callback: ApprovalCallback | None = None,
    ) -> None:
        self.mode = mode if mode in {"strict", "balanced", "trusted_low"} else "strict"
        self.allowed_roots = list(allowed_roots or [])
        self.allow_mouse_keyboard = allow_mouse_keyboard
        self.allow_browser_automation = allow_browser_automation
        self._approval_callback = approval_callback

    def set_approval_callback(self, callback: ApprovalCallback | None) -> None:
        self._approval_callback = callback

    def evaluate(self, request: ApprovalRequest) -> PermissionDecision:
        """Return whether a request is allowed, blocked, or needs interactive approval."""
        risk = request.risk

        if request.tool_name in {"run_powershell", "run_dev_command"}:
            cmd_risk, blocked, reason = analyze_powershell_command(request.command_preview)
            if blocked:
                return PermissionDecision(
                    allowed=False,
                    requires_approval=False,
                    risk=RiskLevel.CRITICAL,
                    reason=reason,
                    blocked=True,
                )
            if _risk_order(cmd_risk) > _risk_order(risk):
                risk = cmd_risk
            if not request.reason:
                request.reason = reason

        if request.tool_name == "mouse_keyboard_action" and not self.allow_mouse_keyboard:
            return PermissionDecision(
                allowed=False,
                requires_approval=True,
                risk=RiskLevel.HIGH,
                reason="Mouse and keyboard automation is disabled in Settings. Approve once or enable it in Settings.",
            )

        if request.tool_name == "browser_session_action" and not self.allow_browser_automation:
            return PermissionDecision(
                allowed=False,
                requires_approval=True,
                risk=RiskLevel.HIGH,
                reason="Interactive browser session control is disabled in Settings.",
            )

        if risk == RiskLevel.CRITICAL:
            return PermissionDecision(
                allowed=False,
                requires_approval=False,
                risk=risk,
                reason=request.reason or "Critical-risk operation is blocked by security policy.",
                blocked=True,
            )

        if self.mode == "strict":
            # In strict mode, only truly passive LOW tools run automatically.
            if risk == RiskLevel.LOW:
                return PermissionDecision(True, False, risk, "Low-risk read-only action allowed.")
            return PermissionDecision(
                allowed=False,
                requires_approval=True,
                risk=risk,
                reason=request.reason or f"{risk.value.title()}-risk action requires approval in strict mode.",
            )

        if self.mode == "balanced":
            if risk in {RiskLevel.LOW, RiskLevel.MEDIUM}:
                return PermissionDecision(True, False, risk, "Allowed under balanced permission mode.")
            return PermissionDecision(
                allowed=False,
                requires_approval=True,
                risk=risk,
                reason=request.reason or "High-risk action requires explicit user approval.",
            )

        # trusted_low mode still prompts for HIGH risk operations (commands, deletes, writes).
        if risk == RiskLevel.HIGH:
            return PermissionDecision(
                allowed=False,
                requires_approval=True,
                risk=risk,
                reason=request.reason or "High-risk action always requires explicit approval.",
            )
        return PermissionDecision(True, False, risk, "Allowed under trusted_low permission mode.")

    def check_and_confirm(self, request: ApprovalRequest) -> tuple[bool, str]:
        """Evaluate policy and invoke approval callback when needed."""
        decision = self.evaluate(request)
        if decision.blocked:
            logger.warning("Blocked tool '%s': %s", request.tool_name, decision.reason)
            return False, f"Blocked by security policy: {decision.reason}"

        if decision.allowed:
            return True, decision.reason

        if not self._approval_callback:
            logger.warning("Denied tool '%s': no approval handler available.", request.tool_name)
            return False, "Action requires user approval, but no interactive approval handler is active."

        try:
            approved = bool(self._approval_callback(request))
        except Exception as exc:
            logger.error("Approval callback error for '%s': %s", request.tool_name, exc)
            return False, f"Approval prompt failed: {exc}"

        if approved:
            logger.info("User approved tool '%s' (risk=%s)", request.tool_name, decision.risk.value)
            return True, "Approved by user."
        logger.info("User denied tool '%s' (risk=%s)", request.tool_name, decision.risk.value)
        return False, "Action denied by user."


def _risk_order(level: RiskLevel) -> int:
    return {
        RiskLevel.LOW: 0,
        RiskLevel.MEDIUM: 1,
        RiskLevel.HIGH: 2,
        RiskLevel.CRITICAL: 3,
    }[level]
