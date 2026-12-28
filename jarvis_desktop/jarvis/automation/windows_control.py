"""Native Windows application launcher, screen capture, active window, and PyAutoGUI control."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger("jarvis.automation.windows")

# Friendly Windows application aliases mapped to executables.
APP_ALIASES: dict[str, str] = {
    "vscode": "code",
    "vs code": "code",
    "visual studio code": "code",
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "explorer": "explorer.exe",
    "file explorer": "explorer.exe",
    "terminal": "wt.exe",
    "windows terminal": "wt.exe",
    "powershell": "powershell.exe",
    "cmd": "cmd.exe",
    "paint": "mspaint.exe",
    "task manager": "taskmgr.exe",
    "settings": "ms-settings:",
    "chrome": "chrome",
    "edge": "msedge",
    "firefox": "firefox",
}


class WindowsController:
    """Controls Windows apps, folders, VS Code, screenshots, and PyAutoGUI input."""

    def __init__(self, screenshots_dir: Path) -> None:
        self.screenshots_dir = Path(screenshots_dir)
        self.screenshots_dir.mkdir(parents=True, exist_ok=True)

    def open_application(self, name_or_path: str, argument: str = "") -> tuple[bool, str]:
        raw = (name_or_path or "").strip()
        if not raw:
            return False, "No application name or path provided."

        target = APP_ALIASES.get(raw.lower(), raw)

        try:
            if sys.platform == "win32":
                if target.startswith("ms-"):
                    os.startfile(target)  # type: ignore[attr-defined]
                    return True, f"Opened Windows URI: {target}"
                resolved = shutil.which(target) or target
                args = [resolved] + ([argument] if argument else [])
                subprocess.Popen(args, shell=False)
                return True, f"Launched {raw}"
            # Non-Windows fallback check
            resolved = shutil.which(target)
            if not resolved:
                return False, f"Application '{raw}' is not installed on this OS ({sys.platform})."
            subprocess.Popen([resolved] + ([argument] if argument else []), shell=False)
            return True, f"Launched {resolved}"
        except OSError as exc:
            return False, f"Failed to open '{raw}': {exc}"

    def close_application(self, process_name: str) -> tuple[bool, str]:
        """Close matching process cleanly via psutil (no arbitrary shell commands)."""
        target = (process_name or "").strip().lower()
        if not target:
            return False, "No process name provided."
        try:
            import psutil  # type: ignore
        except ImportError:
            return False, "psutil is required to close applications cleanly."

        terminated = 0
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                pname = str(proc.info.get("name") or "").lower()
                if pname == target or pname == f"{target}.exe" or target in pname:
                    proc.terminate()
                    terminated += 1
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        if terminated == 0:
            return False, f"No running process matched '{process_name}'."
        return True, f"Sent terminate signal to {terminated} process(es) matching '{process_name}'."

    def launch_vscode(self, folder_or_file: str = "") -> tuple[bool, str]:
        target = str(Path(folder_or_file).expanduser().resolve()) if folder_or_file else ""
        code_exe = shutil.which("code") or ("code.cmd" if sys.platform == "win32" else "code")
        try:
            cmd = [code_exe] + ([target] if target else [])
            subprocess.Popen(cmd, shell=False)
            return True, f"Launched VS Code{' with ' + target if target else ''}."
        except OSError as exc:
            return False, f"Could not launch VS Code ('code' CLI not found): {exc}"

    def open_path(self, path: str) -> tuple[bool, str]:
        resolved = Path(path).expanduser().resolve()
        if not resolved.exists():
            return False, f"Path does not exist: {resolved}"
        try:
            if sys.platform == "win32":
                os.startfile(str(resolved))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(resolved)], shell=False)
            else:
                subprocess.Popen(["xdg-open", str(resolved)], shell=False)
            return True, f"Opened {resolved}"
        except OSError as exc:
            return False, f"Failed to open {resolved}: {exc}"

    def take_screenshot(self, label: str = "screen") -> tuple[bool, str]:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_label = "".join(ch for ch in label if ch.isalnum() or ch in ("_", "-")) or "screen"
        out_path = self.screenshots_dir / f"{safe_label}_{timestamp}.png"

        try:
            import mss  # type: ignore
            import mss.tools  # type: ignore

            with mss.mss() as sct:
                monitor = sct.monitors[0]
                shot = sct.grab(monitor)
                mss.tools.to_png(shot.rgb, shot.size, output=str(out_path))
            return True, f"Screenshot saved to {out_path}"
        except Exception as mss_exc:
            logger.debug("mss screenshot fallback: %s", mss_exc)

        try:
            import pyautogui  # type: ignore

            img = pyautogui.screenshot()
            img.save(str(out_path))
            return True, f"Screenshot saved to {out_path}"
        except Exception as exc:
            return False, f"Screenshot unavailable: {exc}"

    def get_active_window_info(self) -> dict[str, Any]:
        """Return active window title and screen resolution using Windows ctypes when available."""
        info: dict[str, Any] = {"title": "", "platform": sys.platform, "screen_size": None}
        try:
            import pyautogui  # type: ignore

            w, h = pyautogui.size()
            info["screen_size"] = {"width": int(w), "height": int(h)}
        except Exception:
            pass

        if sys.platform == "win32":
            try:
                import ctypes

                user32 = ctypes.windll.user32
                hwnd = user32.GetForegroundWindow()
                length = user32.GetWindowTextLengthW(hwnd)
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                info["title"] = buf.value
            except Exception as exc:
                info["error"] = str(exc)
        else:
            info["title"] = "(Active window title API requires Windows 10/11)"
        return info

    def mouse_keyboard_action(self, action: str, params: dict[str, Any]) -> tuple[bool, str]:
        """Execute explicit PyAutoGUI action with FAILSAFE enabled."""
        try:
            import pyautogui  # type: ignore
        except ImportError:
            return False, "PyAutoGUI is not installed (pip install PyAutoGUI)."

        pyautogui.FAILSAFE = True
        pyautogui.PAUSE = 0.08
        act = action.lower().strip()

        try:
            if act == "move":
                x, y = int(params["x"]), int(params["y"])
                pyautogui.moveTo(x, y, duration=0.25)
                return True, f"Moved cursor to ({x}, {y})."
            if act == "click":
                x = params.get("x")
                y = params.get("y")
                button = str(params.get("button", "left"))
                if x is not None and y is not None:
                    pyautogui.click(int(x), int(y), button=button)
                    return True, f"Clicked {button} at ({x}, {y})."
                pyautogui.click(button=button)
                return True, f"Clicked {button} at current position."
            if act == "type":
                text = str(params.get("text", ""))
                pyautogui.write(text, interval=0.02)
                return True, f"Typed {len(text)} characters."
            if act == "hotkey":
                keys = params.get("keys", [])
                if not isinstance(keys, list) or not keys:
                    return False, "Provide 'keys' as a non-empty list."
                pyautogui.hotkey(*[str(k) for k in keys])
                return True, f"Pressed hotkey {'+'.join(str(k) for k in keys)}."
            if act == "scroll":
                amount = int(params.get("amount", 0))
                pyautogui.scroll(amount)
                return True, f"Scrolled by {amount}."
            return False, f"Unsupported input action: {action}"
        except Exception as exc:
            return False, f"PyAutoGUI action failed: {exc}"
