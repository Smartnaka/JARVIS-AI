"""Safe PowerShell execution wrapper with command validation and timeout enforcement."""

from __future__ import annotations

import logging
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from jarvis.security import analyze_powershell_command

logger = logging.getLogger("jarvis.automation.powershell")


@dataclass
class CommandResult:
    ok: bool
    returncode: int
    stdout: str
    stderr: str
    command: str


def resolve_powershell_exe() -> str | None:
    if sys.platform == "win32":
        for name in ("pwsh", "powershell"):
            if found := shutil.which(name):
                return found
        return "powershell.exe"
    return shutil.which("pwsh")


def run_powershell(
    command: str,
    cwd: str | Path | None = None,
    timeout_sec: int = 30,
    max_output_chars: int = 6000,
) -> CommandResult:
    """Execute a pre-approved PowerShell command safely without shell=True."""
    cmd = (command or "").strip()
    _risk, blocked, reason = analyze_powershell_command(cmd)
    if blocked:
        return CommandResult(
            ok=False,
            returncode=-1,
            stdout="",
            stderr=f"Blocked by security policy: {reason}",
            command=cmd,
        )

    ps_exe = resolve_powershell_exe()
    if not ps_exe:
        return CommandResult(
            ok=False,
            returncode=-1,
            stdout="",
            stderr="PowerShell is not available on this operating system.",
            command=cmd,
        )

    work_dir = str(Path(cwd).expanduser().resolve()) if cwd else None
    try:
        completed = subprocess.run(
            [ps_exe, "-NoProfile", "-NonInteractive", "-Command", cmd],
            cwd=work_dir,
            capture_output=True,
            text=True,
            timeout=max(1, min(120, timeout_sec)),
            shell=False,
        )
        stdout = (completed.stdout or "").strip()[:max_output_chars]
        stderr = (completed.stderr or "").strip()[:max_output_chars]
        return CommandResult(
            ok=completed.returncode == 0,
            returncode=completed.returncode,
            stdout=stdout,
            stderr=stderr,
            command=cmd,
        )
    except subprocess.TimeoutExpired:
        return CommandResult(
            ok=False,
            returncode=-2,
            stdout="",
            stderr=f"PowerShell command timed out after {timeout_sec} seconds.",
            command=cmd,
        )
    except OSError as exc:
        return CommandResult(
            ok=False,
            returncode=-3,
            stdout="",
            stderr=f"Failed to start PowerShell: {exc}",
            command=cmd,
        )
