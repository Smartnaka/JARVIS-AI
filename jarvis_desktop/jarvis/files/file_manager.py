"""Local file search, inspection, folder creation, move, copy, and guarded deletion."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

from jarvis.security import is_path_allowed

_SKIP_DIRS = {".git", "node_modules", ".venv", "__pycache__", "dist", "build", ".next"}


class FileManager:
    """Enforces allowed root boundaries for file operations."""

    def __init__(self, allowed_roots: list[str] | None = None) -> None:
        self.allowed_roots = list(allowed_roots or [str(Path.home())])

    def _validate(self, path: str | Path) -> tuple[bool, Path, str]:
        try:
            resolved = Path(path).expanduser().resolve()
        except (OSError, ValueError) as exc:
            return False, Path(), f"Invalid path: {exc}"
        if self.allowed_roots and not is_path_allowed(resolved, self.allowed_roots):
            return False, resolved, f"Path '{resolved}' is outside allowed folders in Settings."
        return True, resolved, ""

    def list_directory(self, path: str, max_entries: int = 120) -> tuple[bool, list[dict[str, Any]], str]:
        ok, resolved, err = self._validate(path)
        if not ok:
            return False, [], err
        if not resolved.exists() or not resolved.is_dir():
            return False, [], f"Directory does not exist: {resolved}"

        entries: list[dict[str, Any]] = []
        try:
            for item in sorted(resolved.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
                if len(entries) >= max_entries:
                    break
                try:
                    stat = item.stat()
                    entries.append(
                        {
                            "name": item.name,
                            "path": str(item),
                            "is_dir": item.is_dir(),
                            "size_bytes": 0 if item.is_dir() else stat.st_size,
                        }
                    )
                except OSError:
                    continue
            return True, entries, f"Listed {len(entries)} entries in {resolved}"
        except OSError as exc:
            return False, [], f"Cannot list directory: {exc}"

    def search_files(self, query: str, root: str = "", limit: int = 40) -> tuple[bool, list[str], str]:
        needle = (query or "").strip().lower()
        if not needle:
            return False, [], "Provide a filename or search term."

        search_roots = [root] if root else self.allowed_roots
        matches: list[str] = []

        for base in search_roots:
            ok, resolved_base, _err = self._validate(base)
            if not ok or not resolved_base.exists():
                continue
            for dirpath, dirnames, filenames in os.walk(resolved_base):
                dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
                for fname in filenames:
                    if needle in fname.lower():
                        matches.append(str(Path(dirpath) / fname))
                        if len(matches) >= limit:
                            return True, matches, f"Found {len(matches)} matches (limit reached)."
        return True, matches, f"Found {len(matches)} matches."

    def read_text_file(self, path: str, max_chars: int = 12000) -> tuple[bool, str, str]:
        ok, resolved, err = self._validate(path)
        if not ok:
            return False, "", err
        if not resolved.exists() or not resolved.is_file():
            return False, "", f"File does not exist: {resolved}"
        try:
            content = resolved.read_text(encoding="utf-8", errors="replace")
            truncated = len(content) > max_chars
            snippet = content[:max_chars]
            msg = f"Read {len(snippet)} chars from {resolved.name}" + (" (truncated)" if truncated else "")
            return True, snippet, msg
        except OSError as exc:
            return False, "", f"Failed to read file: {exc}"

    def write_text_file(self, path: str, content: str, overwrite: bool = True) -> tuple[bool, str]:
        ok, resolved, err = self._validate(path)
        if not ok:
            return False, err
        if resolved.exists() and not overwrite:
            return False, f"File already exists: {resolved}"
        try:
            resolved.parent.mkdir(parents=True, exist_ok=True)
            resolved.write_text(content, encoding="utf-8")
            return True, f"Wrote {len(content)} chars to {resolved}"
        except OSError as exc:
            return False, f"Failed to write file: {exc}"

    def create_folder(self, path: str) -> tuple[bool, str]:
        ok, resolved, err = self._validate(path)
        if not ok:
            return False, err
        try:
            resolved.mkdir(parents=True, exist_ok=True)
            return True, f"Created folder {resolved}"
        except OSError as exc:
            return False, f"Failed to create folder: {exc}"

    def move_path(self, src: str, dst: str) -> tuple[bool, str]:
        ok1, rsrc, err1 = self._validate(src)
        ok2, rdst, err2 = self._validate(dst)
        if not ok1:
            return False, err1
        if not ok2:
            return False, err2
        if not rsrc.exists():
            return False, f"Source does not exist: {rsrc}"
        try:
            rdst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(rsrc), str(rdst))
            return True, f"Moved {rsrc} -> {rdst}"
        except OSError as exc:
            return False, f"Move failed: {exc}"

    def delete_path(self, path: str) -> tuple[bool, str]:
        ok, resolved, err = self._validate(path)
        if not ok:
            return False, err
        if not resolved.exists():
            return False, f"Path does not exist: {resolved}"
        try:
            if resolved.is_dir():
                shutil.rmtree(resolved)
            else:
                resolved.unlink()
            return True, f"Deleted {resolved}"
        except OSError as exc:
            return False, f"Delete failed: {exc}"
