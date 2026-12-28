"""Main assistant orchestrator tying memory, Ollama, planning, and permission-gated tools."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Callable

from jarvis.config import JarvisConfig
from jarvis.memory import JarvisDatabase, MemoryManager
from jarvis.tools import ToolRegistry

from .ollama_client import OllamaClient, OllamaUnavailableError
from .planner import TaskPlan, extract_action_json, parse_plan_steps

logger = logging.getLogger("jarvis.brain.orchestrator")


@dataclass
class TurnEvent:
    """Event emitted to the UI while processing a user turn."""

    kind: str  # token | status | tool_start | tool_result | plan | error | done
    text: str = ""
    payload: dict[str, Any] = field(default_factory=dict)


EventCallback = Callable[[TurnEvent], None]


class AssistantOrchestrator:
    """Executes multi-step tool-calling loops with local SQLite persistence."""

    MAX_TOOL_STEPS = 5

    def __init__(
        self,
        config: JarvisConfig,
        db: JarvisDatabase,
        memory: MemoryManager,
        ollama: OllamaClient,
        tools: ToolRegistry,
    ) -> None:
        self.config = config
        self.db = db
        self.memory = memory
        self.ollama = ollama
        self.tools = tools

    def build_system_prompt(self, query: str, conversation_id: int | None = None) -> str:
        tool_catalog = self.tools.format_prompt_catalog()
        context_block = self.memory.build_context_block(query, current_conversation_id=conversation_id)

        parts = [
            self.config.system_prompt,
            (
                "Tool Calling Protocol:\n"
                "If you need to inspect the computer, control Windows, manage files, search the web, "
                "inspect a codebase, run approved commands, or save a memory, respond ONLY with a single "
                "JSON block formatted as:\n"
                '```json\n{"thought": "brief reason", "tool": "tool_name", "arguments": {...}}\n```\n'
                "After receiving a tool result, continue reasoning or provide your clear final answer in plain prose. "
                "Never call a tool if the user is just chatting."
            ),
            f"Available Tools:\n{tool_catalog}",
        ]
        if context_block:
            parts.append(context_block)
        return "\n\n".join(parts)

    def create_plan(self, goal: str, conversation_id: int | None = None) -> TaskPlan:
        """Ask the local model to decompose a complex goal into ordered steps."""
        prompt = [
            {
                "role": "system",
                "content": (
                    "Break the user's goal into 2 to 6 concrete, ordered steps for a Windows desktop assistant. "
                    'Return strict JSON: {"steps": [{"description": "...", "tool": "optional_tool_name"}]}'
                ),
            },
            {"role": "user", "content": goal},
        ]
        raw = self.ollama.chat(prompt, temperature=0.2, format_json=True)
        plan = parse_plan_steps(goal, raw)
        self.db.save_task_plan(
            goal=plan.goal,
            steps=[s.to_dict() for s in plan.steps],
            conversation_id=conversation_id,
            status="active",
        )
        return plan

    def process_turn(
        self,
        conversation_id: int,
        user_text: str,
        emit: EventCallback | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> str:
        """Run a complete user turn including memory capture, planning, tool execution, and reply storage."""
        def _emit(kind: str, text: str = "", payload: dict[str, Any] | None = None) -> None:
            if emit:
                emit(TurnEvent(kind=kind, text=text, payload=payload or {}))

        cleaned = user_text.strip()
        if not cleaned:
            return ""

        self.db.add_message(conversation_id, "user", cleaned)

        if self.config.auto_save_memory:
            saved_fact = self.memory.maybe_capture_preference(cleaned)
            if saved_fact:
                _emit("status", f"Saved to memory: {saved_fact}")

        # Auto-title first conversation message
        existing_msgs = self.db.get_messages(conversation_id, limit=3)
        if len(existing_msgs) == 1:
            self.db.rename_conversation(conversation_id, cleaned[:48])

        # Build conversation history window
        history = self.db.get_messages(conversation_id, limit=18)
        messages: list[dict[str, str]] = [
            {"role": "system", "content": self.build_system_prompt(cleaned, conversation_id=conversation_id)}
        ]
        for msg in history:
            role = msg["role"] if msg["role"] in {"user", "assistant", "system"} else "user"
            messages.append({"role": role, "content": msg["content"]})

        # Create visible lightweight task plan for multi-step phrasing
        if self._looks_multi_step(cleaned):
            try:
                plan = self.create_plan(cleaned, conversation_id=conversation_id)
                _emit("plan", plan.goal, {"steps": [s.to_dict() for s in plan.steps]})
            except OllamaUnavailableError:
                pass

        final_reply = ""
        executed_tools: list[dict[str, Any]] = []

        try:
            for step_idx in range(self.MAX_TOOL_STEPS):
                if cancel_check and cancel_check():
                    final_reply = "Request canceled."
                    break

                _emit("status", "Thinking..." if step_idx == 0 else "Evaluating tool result...")
                raw_response = self.ollama.chat(
                    messages,
                    stream_callback=None,
                    cancel_check=cancel_check,
                )

                action = extract_action_json(raw_response)
                if not action or action.tool_name not in self.tools.tool_names:
                    final_reply = raw_response
                    _emit("token", final_reply)
                    break

                _emit(
                    "tool_start",
                    f"Calling {action.tool_name}",
                    {"tool": action.tool_name, "arguments": action.arguments, "thought": action.thought},
                )
                result = self.tools.execute(action.tool_name, action.arguments)
                executed_tools.append(
                    {
                        "tool": action.tool_name,
                        "ok": result.ok,
                        "status": result.status,
                        "output": result.output[:600],
                    }
                )
                _emit(
                    "tool_result",
                    result.output,
                    {
                        "tool": action.tool_name,
                        "ok": result.ok,
                        "status": result.status,
                        "duration_ms": result.duration_ms,
                    },
                )

                messages.append({"role": "assistant", "content": raw_response})
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            f"Tool '{action.tool_name}' returned status='{result.status}' "
                            f"(ok={result.ok}). Output:\n{result.output[:4500]}\n\n"
                            "Now continue to the next step if needed, or provide a concise final answer to the user."
                        ),
                    }
                )
            else:
                final_reply = (
                    "I reached the maximum tool execution steps for this turn. "
                    "Review the automation logs or let me know how you'd like to continue."
                )
                _emit("token", final_reply)

        except OllamaUnavailableError as exc:
            final_reply = f"Local AI unavailable: {exc}"
            _emit("error", final_reply)
        except Exception as exc:
            logger.exception("Unexpected orchestrator failure")
            final_reply = f"An unexpected error occurred while processing your request: {exc}"
            _emit("error", final_reply)

        self.db.add_message(
            conversation_id,
            "assistant",
            final_reply,
            metadata={"tools": executed_tools} if executed_tools else None,
        )
        _emit("done", final_reply, {"tools": executed_tools})
        return final_reply

    @staticmethod
    def _looks_multi_step(text: str) -> bool:
        lowered = text.lower()
        markers = (" and then ", " then ", " after that ", " step by step ", " first ", " finally ")
        return len(text) > 70 and any(m in lowered for m in markers)
