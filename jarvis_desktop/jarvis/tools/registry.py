"""Central tool registry connecting AI tool calls to real local handlers with audit logging."""

from __future__ import annotations

import json
import logging
import shlex
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from jarvis.automation import SystemMonitor, VisionEngine, WindowsController, run_powershell
from jarvis.config import JarvisConfig
from jarvis.dev import DeveloperAssistant
from jarvis.files import FileManager
from jarvis.memory import JarvisDatabase, MemoryManager
from jarvis.security import ApprovalRequest, PermissionManager, RiskLevel
from jarvis.web import BrowserIntegration

logger = logging.getLogger("jarvis.tools")


@dataclass
class ToolResult:
    ok: bool
    status: str  # success | denied | blocked | error
    output: str
    duration_ms: int = 0
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolDefinition:
    name: str
    description: str
    risk: RiskLevel
    parameters: dict[str, str]
    handler: Callable[[dict[str, Any]], tuple[bool, str]]


class ToolRegistry:
    """Dispatches validated tool calls through PermissionManager and writes SQLite audit logs."""

    def __init__(
        self,
        config: JarvisConfig,
        db: JarvisDatabase,
        memory: MemoryManager,
        permissions: PermissionManager,
        windows: WindowsController,
        files: FileManager,
        monitor: SystemMonitor,
        vision: VisionEngine,
        browser: BrowserIntegration,
        dev: DeveloperAssistant,
    ) -> None:
        self.config = config
        self.db = db
        self.memory = memory
        self.permissions = permissions
        self.windows = windows
        self.files = files
        self.monitor = monitor
        self.vision = vision
        self.browser = browser
        self.dev = dev
        self._tools: dict[str, ToolDefinition] = {}
        self._register_builtin_tools()

    @property
    def tool_names(self) -> set[str]:
        return set(self._tools.keys())

    def register(self, tool: ToolDefinition) -> None:
        self._tools[tool.name] = tool

    def list_tools(self) -> list[ToolDefinition]:
        return list(self._tools.values())

    def format_prompt_catalog(self) -> str:
        lines: list[str] = []
        for tool in self._tools.values():
            params = ", ".join(f"{k}: {v}" for k, v in tool.parameters.items())
            lines.append(f"- {tool.name} (risk={tool.risk.value}): {tool.description} Params: {{{params}}}")
        return "\n".join(lines)

    def execute(self, tool_name: str, arguments: dict[str, Any] | None = None) -> ToolResult:
        args = arguments if isinstance(arguments, dict) else {}
        tool = self._tools.get(tool_name)
        if not tool:
            return ToolResult(False, "error", f"Unknown tool: {tool_name}")

        command_preview = str(args.get("command") or "")
        working_dir = str(args.get("cwd") or args.get("project_path") or "")
        request = ApprovalRequest(
            tool_name=tool.name,
            summary=tool.description,
            risk=tool.risk,
            arguments=args,
            command_preview=command_preview,
            working_dir=working_dir,
        )

        started = time.perf_counter()
        decision = self.permissions.evaluate(request)
        if decision.blocked:
            duration_ms = int((time.perf_counter() - started) * 1000)
            self.db.log_automation(tool.name, decision.risk.value, "blocked", args, decision.reason, duration_ms)
            return ToolResult(False, "blocked", f"Blocked: {decision.reason}", duration_ms)

        allowed, note = self.permissions.check_and_confirm(request)
        if not allowed:
            duration_ms = int((time.perf_counter() - started) * 1000)
            self.db.log_automation(tool.name, decision.risk.value, "denied", args, note, duration_ms)
            return ToolResult(False, "denied", note, duration_ms)

        try:
            ok, output = tool.handler(args)
            duration_ms = int((time.perf_counter() - started) * 1000)
            status = "success" if ok else "error"
            self.db.log_automation(tool.name, decision.risk.value, status, args, output, duration_ms)
            return ToolResult(ok, status, output, duration_ms)
        except Exception as exc:
            logger.exception("Tool '%s' raised an exception", tool.name)
            duration_ms = int((time.perf_counter() - started) * 1000)
            msg = f"Tool execution error: {exc}"
            self.db.log_automation(tool.name, decision.risk.value, "error", args, msg, duration_ms)
            return ToolResult(False, "error", msg, duration_ms)

    def _register_builtin_tools(self) -> None:
        # System & monitoring
        self.register(
            ToolDefinition(
                name="get_system_stats",
                description="Read live CPU, RAM, disk, battery, uptime, and top processes.",
                risk=RiskLevel.LOW,
                parameters={},
                handler=self._tool_system_stats,
            )
        )
        self.register(
            ToolDefinition(
                name="get_active_window",
                description="Read the title of the active Windows window and screen resolution.",
                risk=RiskLevel.LOW,
                parameters={},
                handler=lambda _a: (True, json.dumps(self.windows.get_active_window_info(), indent=2)),
            )
        )
        self.register(
            ToolDefinition(
                name="take_screenshot",
                description="Capture a screenshot of the desktop to local JARVIS storage.",
                risk=RiskLevel.MEDIUM,
                parameters={"label": "optional short filename prefix"},
                handler=lambda a: self.windows.take_screenshot(str(a.get("label", "screen"))),
            )
        )
        self.register(
            ToolDefinition(
                name="camera_snapshot",
                description="Capture a single webcam snapshot using OpenCV and measure basic stats.",
                risk=RiskLevel.HIGH,
                parameters={"camera_index": "optional int (default 0)"},
                handler=lambda a: self.vision.capture_camera_snapshot(int(a.get("camera_index", 0)))[:2],
            )
        )

        # Windows control
        self.register(
            ToolDefinition(
                name="open_application",
                description="Open a Windows application by name or executable path.",
                risk=RiskLevel.MEDIUM,
                parameters={"name": "app name or path", "argument": "optional argument"},
                handler=lambda a: self.windows.open_application(str(a.get("name", "")), str(a.get("argument", ""))),
            )
        )
        self.register(
            ToolDefinition(
                name="close_application",
                description="Terminate a running application by process name.",
                risk=RiskLevel.HIGH,
                parameters={"name": "process name e.g. notepad.exe"},
                handler=lambda a: self.windows.close_application(str(a.get("name", ""))),
            )
        )
        self.register(
            ToolDefinition(
                name="launch_vscode",
                description="Launch Visual Studio Code optionally focused on a folder or file.",
                risk=RiskLevel.MEDIUM,
                parameters={"path": "optional folder or file path"},
                handler=lambda a: self.windows.launch_vscode(str(a.get("path", ""))),
            )
        )
        self.register(
            ToolDefinition(
                name="open_path",
                description="Open a local folder or file in Windows Explorer or default handler.",
                risk=RiskLevel.MEDIUM,
                parameters={"path": "folder or file path"},
                handler=lambda a: self.windows.open_path(str(a.get("path", ""))),
            )
        )
        self.register(
            ToolDefinition(
                name="mouse_keyboard_action",
                description="Perform an explicit PyAutoGUI action (move, click, type, hotkey, scroll).",
                risk=RiskLevel.HIGH,
                parameters={"action": "move|click|type|hotkey|scroll", "params": "action parameter dict"},
                handler=lambda a: self.windows.mouse_keyboard_action(
                    str(a.get("action", "")),
                    a.get("params") if isinstance(a.get("params"), dict) else {},
                ),
            )
        )
        self.register(
            ToolDefinition(
                name="run_powershell",
                description="Run a validated PowerShell command after user approval.",
                risk=RiskLevel.HIGH,
                parameters={"command": "PowerShell command", "cwd": "optional working directory"},
                handler=self._tool_powershell,
            )
        )

        # File management
        self.register(
            ToolDefinition(
                name="search_files",
                description="Search local allowed directories for files matching a query.",
                risk=RiskLevel.LOW,
                parameters={"query": "filename substring", "root": "optional folder path"},
                handler=self._tool_search_files,
            )
        )
        self.register(
            ToolDefinition(
                name="list_directory",
                description="List files and subfolders inside an allowed directory.",
                risk=RiskLevel.LOW,
                parameters={"path": "folder path"},
                handler=self._tool_list_dir,
            )
        )
        self.register(
            ToolDefinition(
                name="read_file",
                description="Read UTF-8 text from an allowed local file.",
                risk=RiskLevel.LOW,
                parameters={"path": "file path"},
                handler=self._tool_read_file,
            )
        )
        self.register(
            ToolDefinition(
                name="write_file",
                description="Create or overwrite a text file inside allowed folders.",
                risk=RiskLevel.HIGH,
                parameters={"path": "file path", "content": "text content"},
                handler=lambda a: self.files.write_text_file(str(a.get("path", "")), str(a.get("content", ""))),
            )
        )
        self.register(
            ToolDefinition(
                name="create_folder",
                description="Create a folder inside allowed directories.",
                risk=RiskLevel.MEDIUM,
                parameters={"path": "folder path"},
                handler=lambda a: self.files.create_folder(str(a.get("path", ""))),
            )
        )
        self.register(
            ToolDefinition(
                name="move_file",
                description="Move or rename a file or folder inside allowed directories.",
                risk=RiskLevel.HIGH,
                parameters={"src": "source path", "dst": "destination path"},
                handler=lambda a: self.files.move_path(str(a.get("src", "")), str(a.get("dst", ""))),
            )
        )
        self.register(
            ToolDefinition(
                name="delete_file",
                description="Delete a file or directory inside allowed directories.",
                risk=RiskLevel.HIGH,
                parameters={"path": "target path"},
                handler=lambda a: self.files.delete_path(str(a.get("path", ""))),
            )
        )

        # Memory
        self.register(
            ToolDefinition(
                name="save_memory",
                description="Save a durable fact or user preference to local SQLite memory.",
                risk=RiskLevel.LOW,
                parameters={"content": "fact to remember", "category": "optional category", "tags": "optional tags"},
                handler=self._tool_save_memory,
            )
        )
        self.register(
            ToolDefinition(
                name="recall_memory",
                description="Search long-term memory and past conversations.",
                risk=RiskLevel.LOW,
                parameters={"query": "search topic"},
                handler=self._tool_recall_memory,
            )
        )

        # Internet
        self.register(
            ToolDefinition(
                name="search_web",
                description="Search the internet using DuckDuckGo HTML (no API key needed).",
                risk=RiskLevel.LOW,
                parameters={"query": "search terms"},
                handler=self._tool_web_search,
            )
        )
        self.register(
            ToolDefinition(
                name="fetch_webpage",
                description="Fetch and extract readable text from a webpage URL.",
                risk=RiskLevel.LOW,
                parameters={"url": "http/https URL"},
                handler=self._tool_fetch_page,
            )
        )
        self.register(
            ToolDefinition(
                name="open_website",
                description="Open a website URL in the user's default browser.",
                risk=RiskLevel.MEDIUM,
                parameters={"url": "website URL"},
                handler=lambda a: self.browser.open_url(str(a.get("url", ""))),
            )
        )

        # Developer Assistant
        self.register(
            ToolDefinition(
                name="dev_project_tree",
                description="Inspect a project directory tree and detect language stack.",
                risk=RiskLevel.LOW,
                parameters={"project_path": "repository root path"},
                handler=self._tool_dev_tree,
            )
        )
        self.register(
            ToolDefinition(
                name="dev_inspect_code",
                description="Read line-numbered source code from a file.",
                risk=RiskLevel.LOW,
                parameters={"file_path": "path", "start_line": "int", "end_line": "int"},
                handler=lambda a: (
                    True,
                    self.dev.inspect_source_file(
                        str(a.get("file_path", "")),
                        int(a.get("start_line", 1)),
                        int(a.get("end_line", 200)),
                    ),
                ),
            )
        )
        self.register(
            ToolDefinition(
                name="dev_explain_error",
                description="Analyze a Python, JavaScript, or TypeScript error traceback.",
                risk=RiskLevel.LOW,
                parameters={"traceback": "error output text"},
                handler=lambda a: (True, json.dumps(self.dev.analyze_error_text(str(a.get("traceback", ""))), indent=2)),
            )
        )
        self.register(
            ToolDefinition(
                name="dev_git",
                description="Run a Git subcommand (status, diff, log, branch, commit) inside a repository.",
                risk=RiskLevel.MEDIUM,
                parameters={"project_path": "repo path", "subcommand": "e.g. status or log -n 5"},
                handler=self._tool_dev_git,
            )
        )
        self.register(
            ToolDefinition(
                name="run_dev_command",
                description="Run an approved test or development command inside a project directory.",
                risk=RiskLevel.HIGH,
                parameters={"project_path": "repo path", "command": "e.g. pytest -q or npm test"},
                handler=self._tool_dev_command,
            )
        )

    def _tool_system_stats(self, _args: dict[str, Any]) -> tuple[bool, str]:
        snap = self.monitor.snapshot(include_processes=True, process_limit=6)
        if not snap.available:
            return False, snap.error
        lines = [
            f"OS: {snap.os_label} ({snap.hostname})",
            f"CPU: {snap.cpu_percent:.1f}%",
            f"RAM: {snap.ram_used_gb:.2f} / {snap.ram_total_gb:.2f} GB ({snap.ram_percent:.1f}%)",
            f"Disk: {snap.disk_used_gb:.1f} / {snap.disk_total_gb:.1f} GB ({snap.disk_percent:.1f}%)",
            f"Uptime: {snap.uptime_hours:.1f} hours",
        ]
        if snap.battery_percent is not None:
            lines.append(f"Battery: {snap.battery_percent:.0f}% ({'charging' if snap.battery_plugged else 'discharging'})")
        if snap.top_processes:
            lines.append("Top processes:")
            for proc in snap.top_processes:
                lines.append(f"  - {proc['name']} (PID {proc['pid']}): CPU {proc['cpu']:.1f}%, RAM {proc['mem']:.1f}%")
        return True, "\n".join(lines)

    def _tool_powershell(self, args: dict[str, Any]) -> tuple[bool, str]:
        res = run_powershell(str(args.get("command", "")), cwd=args.get("cwd") or None)
        body = res.stdout or "(no stdout)"
        if res.stderr:
            body += f"\nSTDERR:\n{res.stderr}"
        return res.ok, f"Exit code {res.returncode}\n{body}"

    def _tool_search_files(self, args: dict[str, Any]) -> tuple[bool, str]:
        ok, matches, msg = self.files.search_files(str(args.get("query", "")), str(args.get("root", "")))
        if not ok:
            return False, msg
        return True, msg + ("\n" + "\n".join(matches) if matches else "")

    def _tool_list_dir(self, args: dict[str, Any]) -> tuple[bool, str]:
        ok, entries, msg = self.files.list_directory(str(args.get("path", "")))
        if not ok:
            return False, msg
        lines = [f"{'[DIR]' if e['is_dir'] else '[FILE]'} {e['name']}" for e in entries]
        return True, msg + "\n" + "\n".join(lines)

    def _tool_read_file(self, args: dict[str, Any]) -> tuple[bool, str]:
        ok, content, msg = self.files.read_text_file(str(args.get("path", "")))
        return ok, f"{msg}\n{content}" if ok else msg

    def _tool_save_memory(self, args: dict[str, Any]) -> tuple[bool, str]:
        content = str(args.get("content", "")).strip()
        if not content:
            return False, "Memory content cannot be empty."
        mid = self.memory.remember(
            content=content,
            category=str(args.get("category", "general")),
            tags=str(args.get("tags", "")),
            importance=int(args.get("importance", 3)),
        )
        return True, f"Saved memory #{mid}: {content}"

    def _tool_recall_memory(self, args: dict[str, Any]) -> tuple[bool, str]:
        block = self.memory.build_context_block(str(args.get("query", "")))
        return True, block or "No matching memories found."

    def _tool_web_search(self, args: dict[str, Any]) -> tuple[bool, str]:
        ok, results, msg = self.browser.search_web(str(args.get("query", "")))
        if not ok:
            return False, msg
        lines = [msg]
        for idx, r in enumerate(results, start=1):
            lines.append(f"{idx}. {r['title']} — {r['url']}\n   {r['snippet']}")
        return True, "\n".join(lines)

    def _tool_fetch_page(self, args: dict[str, Any]) -> tuple[bool, str]:
        ok, text, msg = self.browser.fetch_page_summary_text(str(args.get("url", "")))
        return ok, f"{msg}\n\n{text}" if ok else msg

    def _tool_dev_tree(self, args: dict[str, Any]) -> tuple[bool, str]:
        path = str(args.get("project_path", ""))
        stack = self.dev.detect_stack(path)
        tree = self.dev.read_project_tree(path)
        return True, f"Stack: {', '.join(stack.get('languages', []))}\n{tree}"

    def _tool_dev_git(self, args: dict[str, Any]) -> tuple[bool, str]:
        path = str(args.get("project_path", ""))
        raw_sub = args.get("subcommand", "status")
        parts = raw_sub if isinstance(raw_sub, list) else shlex.split(str(raw_sub))
        return self.dev.run_git(path, parts)

    def _tool_dev_command(self, args: dict[str, Any]) -> tuple[bool, str]:
        path = str(args.get("project_path", ""))
        raw_cmd = str(args.get("command", "")).strip()
        if not raw_cmd:
            return False, "Command is required."
        parts = shlex.split(raw_cmd)
        return self.dev.run_project_command(path, parts)
