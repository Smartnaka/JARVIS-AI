"""Multi-step task planning and structured tool-call extraction for local LLMs."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ParsedAction:
    """Normalized tool invocation emitted by the language model."""

    tool_name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    thought: str = ""


@dataclass
class TaskStep:
    index: int
    description: str
    tool_hint: str = ""
    status: str = "pending"
    result_summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "description": self.description,
            "tool_hint": self.tool_hint,
            "status": self.status,
            "result_summary": self.result_summary,
        }


@dataclass
class TaskPlan:
    goal: str
    steps: list[TaskStep] = field(default_factory=list)
    status: str = "active"


_FENCED_JSON_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


def extract_action_json(text: str) -> ParsedAction | None:
    """Extract a single structured tool call JSON block from assistant output if present."""
    if not text:
        return None

    candidates: list[str] = []
    for match in _FENCED_JSON_RE.finditer(text):
        candidates.append(match.group(1).strip())

    stripped = text.strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        candidates.append(stripped)
    else:
        first_brace = text.find("{")
        last_brace = text.rfind("}")
        if first_brace != -1 and last_brace > first_brace:
            candidates.append(text[first_brace : last_brace + 1].strip())

    for raw in candidates:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict):
            continue
        tool_name = data.get("tool") or data.get("tool_name") or data.get("action")
        if isinstance(tool_name, str) and tool_name.strip():
            args = data.get("arguments") or data.get("args") or {}
            if not isinstance(args, dict):
                args = {}
            thought = str(data.get("thought") or data.get("reason") or "")
            return ParsedAction(tool_name=tool_name.strip(), arguments=args, thought=thought)
    return None


def parse_plan_steps(goal: str, raw_text: str) -> TaskPlan:
    """Parse JSON or numbered-list task plans produced by the model."""
    steps: list[TaskStep] = []

    try:
        data = json.loads(raw_text)
        raw_steps = data.get("steps", []) if isinstance(data, dict) else []
        for idx, item in enumerate(raw_steps, start=1):
            if isinstance(item, str):
                steps.append(TaskStep(index=idx, description=item.strip()))
            elif isinstance(item, dict) and item.get("description"):
                steps.append(
                    TaskStep(
                        index=idx,
                        description=str(item["description"]).strip(),
                        tool_hint=str(item.get("tool", "")).strip(),
                    )
                )
    except json.JSONDecodeError:
        pass

    if not steps:
        for line in raw_text.splitlines():
            match = re.match(r"^\s*(\d+)[.)]\s+(.+)$", line)
            if match:
                steps.append(TaskStep(index=int(match.group(1)), description=match.group(2).strip()))

    if not steps:
        steps.append(TaskStep(index=1, description=goal.strip()))

    return TaskPlan(goal=goal.strip(), steps=steps, status="active")
