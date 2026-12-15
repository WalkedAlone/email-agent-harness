"""Shared domain types for the agent runtime.

Migrated and extended from the assignment's core types. Course-specific
Cardinal/domain types were removed.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, TypedDict

Message = dict
LMCallable = Callable[[list[Message]], str]

Status = Literal["ok", "unknown_tool", "invalid_args", "tool_error", "denied"]
StopReason = Literal["done", "max_turns", "token_budget", "malformed"]


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict
    fn: Callable[..., Any]
    read_only: bool = False
    risk: Literal["low", "medium", "high"] = "low"


@dataclass
class ToolCall:
    name: str
    args: dict = field(default_factory=dict)


@dataclass
class ToolResult:
    status: Status
    content: str


@dataclass
class ParsedResponse:
    text: str
    tool_call: ToolCall | None = None
    error: str | None = None


@dataclass
class Approval:
    approved: bool
    reason: str = ""


@dataclass
class AgentResult:
    text: str
    status: StopReason
    transcript: list[dict]


@dataclass
class AgentConfig:
    max_turns: int = 20
    token_budget: int = 400_000
    context_budget: int = 16_000
    memory_dir: Path | None = None
    mode: Literal["confirm", "auto"] = "auto"
    user: Any = None
    deny_rules: tuple[str, ...] = ()
    aux_lm: Any = None
    workspace: Path | None = None
    terminal_timeout: float = 10.0


class SearchResult(TypedDict):
    doc_id: str
    title: str
    snippet: str


class DocWindow(TypedDict):
    doc_id: str
    start_line: int
    end_line: int
    total_lines: int
    text: str
