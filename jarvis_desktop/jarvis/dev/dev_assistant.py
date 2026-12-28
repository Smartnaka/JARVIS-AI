"""Developer tools: project tree, stack detection, code inspection, error diagnosis, Git, and test runner."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

_IGNORED_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
    ".next",
    ".mypy_cache",
    ".pytest_cache",
}


class DeveloperAssistant:
    """Inspects local repositories and runs approved Git/test/dev commands safely."""

    def detect_stack(self, project_path: str) -> dict[str, Any]:
        root = Path(project_path).expanduser().resolve()
        if not root.exists():
            return {"error": f"Path not found: {root}", "languages": [], "frameworks": []}

        languages: list[str] = []
        hints: list[str] = []
        if (root / "pyproject.toml").exists() or (root / "requirements.txt").exists():
            languages.append("Python")
        if (root / "package.json").exists():
            languages.append("JavaScript / Node.js")
            hints.append("package.json detected")
        if (root / "tsconfig.json").exists():
            languages.append("TypeScript")
        if (root / ".git").exists():
            hints.append("Git repository")
        if (root / "pytest.ini").exists() or (root / "tests").exists():
            hints.append("Tests directory detected")

        return {
            "root": str(root),
            "languages": languages or ["Unknown"],
            "hints": hints,
        }

    def read_project_tree(self, project_path: str, max_depth: int = 3, max_entries: int = 200) -> str:
        root = Path(project_path).expanduser().resolve()
        if not root.exists() or not root.is_dir():
            return f"Directory does not exist: {root}"

        lines: list[str] = [f"{root.name}/"]
        count = 0

        def walk(current: Path, depth: int, prefix: str) -> None:
            nonlocal count
            if depth > max_depth or count >= max_entries:
                return
            try:
                children = sorted(
                    [c for c in current.iterdir() if c.name not in _IGNORED_DIRS],
                    key=lambda p: (not p.is_dir(), p.name.lower()),
                )
            except OSError:
                return
            for idx, child in enumerate(children):
                if count >= max_entries:
                    lines.append(f"{prefix}... (truncated)")
                    return
                connector = "└── " if idx == len(children) - 1 else "├── "
                lines.append(f"{prefix}{connector}{child.name}{'/' if child.is_dir() else ''}")
                count += 1
                if child.is_dir():
                    extension = "    " if idx == len(children) - 1 else "│   "
                    walk(child, depth + 1, prefix + extension)

        walk(root, 1, "")
        return "\n".join(lines)

    def inspect_source_file(
        self,
        file_path: str,
        start_line: int = 1,
        end_line: int = 200,
    ) -> str:
        target = Path(file_path).expanduser().resolve()
        if not target.exists() or not target.is_file():
            return f"File does not exist: {target}"
        try:
            all_lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as exc:
            return f"Could not read file: {exc}"

        s = max(1, start_line)
        e = min(len(all_lines), max(s, end_line))
        numbered = [f"{i:4d}: {all_lines[i - 1]}" for i in range(s, e + 1)]
        header = f"# {target} (lines {s}-{e} of {len(all_lines)})"
        return header + "\n" + "\n".join(numbered)

    def analyze_error_text(self, traceback_text: str) -> dict[str, Any]:
        """Extract key exception details, file paths, and line numbers from Python/JS/TS errors."""
        text = (traceback_text or "").strip()
        findings: list[str] = []
        file_refs: list[str] = []

        # Python traceback frames
        for match in re.finditer(r'File "([^"]+)", line (\d+), in (\S+)', text):
            file_refs.append(f"{match.group(1)}:{match.group(2)} ({match.group(3)})")

        # JS/TS stack frames
        for match in re.finditer(r"at\s+(?:\S+\s+\()?([^\s():]+):(\d+):(\d+)\)?", text):
            file_refs.append(f"{match.group(1)}:{match.group(2)}:{match.group(3)}")

        common_hints = [
            ("ModuleNotFoundError", "Missing Python package or wrong virtual environment. Check pip install and active .venv."),
            ("ImportError", "Imported symbol does not exist or circular import detected."),
            ("SyntaxError", "Invalid syntax near the reported line — check brackets, colons, or indentation."),
            ("TypeError", "Value type mismatch or unexpected argument passed to a function."),
            ("KeyError", "Dictionary key lookup failed; verify key exists or use .get()."),
            ("AttributeError", "Object does not define the referenced attribute or method (possibly None)."),
            ("Cannot find module", "Missing Node.js/npm package or incorrect relative import path."),
            ("TS2304", "TypeScript identifier not found — check imports or type declarations."),
            ("ENOENT", "File or directory path does not exist."),
            ("EADDRINUSE", "Network port is already in use by another process."),
        ]
        for marker, hint in common_hints:
            if marker in text:
                findings.append(f"{marker}: {hint}")

        return {
            "references": file_refs[-8:],
            "hints": findings or ["Review the final error line and innermost project stack frame."],
        }

    def run_git(self, project_path: str, subcommand: list[str], timeout_sec: int = 20) -> tuple[bool, str]:
        """Run explicit Git command list with shell=False."""
        if not shutil.which("git"):
            return False, "Git is not installed or not in PATH."
        root = Path(project_path).expanduser().resolve()
        if not root.exists():
            return False, f"Directory does not exist: {root}"
        try:
            proc = subprocess.run(
                ["git", *subcommand],
                cwd=str(root),
                capture_output=True,
                text=True,
                timeout=timeout_sec,
                shell=False,
            )
            out = (proc.stdout or "") + (("\n" + proc.stderr) if proc.stderr else "")
            return proc.returncode == 0, out.strip()[:6000]
        except subprocess.TimeoutExpired:
            return False, "Git command timed out."
        except OSError as exc:
            return False, f"Failed to run git: {exc}"

    def run_project_command(
        self,
        project_path: str,
        command_args: list[str],
        timeout_sec: int = 60,
    ) -> tuple[bool, str]:
        """Execute approved dev/test command list inside project directory without shell=True."""
        if not command_args:
            return False, "Command arguments cannot be empty."
        root = Path(project_path).expanduser().resolve()
        if not root.exists():
            return False, f"Directory does not exist: {root}"
        try:
            proc = subprocess.run(
                command_args,
                cwd=str(root),
                capture_output=True,
                text=True,
                timeout=max(1, min(180, timeout_sec)),
                shell=False,
            )
            out = (proc.stdout or "") + (("\n" + proc.stderr) if proc.stderr else "")
            return proc.returncode == 0, out.strip()[:8000]
        except FileNotFoundError:
            return False, f"Executable '{command_args[0]}' not found in PATH."
        except subprocess.TimeoutExpired:
            return False, f"Command timed out after {timeout_sec}s."
        except OSError as exc:
            return False, f"Command execution failed: {exc}"
