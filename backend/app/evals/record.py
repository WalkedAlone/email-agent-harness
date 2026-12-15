"""Evaluation conversation records (migrated from the course simulation package)."""

from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass, field

ENDINGS = ("goal_met", "gave_up", "max_turns", "agent_error")


@dataclass
class SessionRecord:
    index: int
    mode: str
    dialogue: list[dict] = field(default_factory=list)
    transcript: list[dict] = field(default_factory=list)
    ending: str = "max_turns"

    def events(self, kind: str) -> list[dict]:
        return [e for e in self.dialogue if e.get("kind") == kind]

    @property
    def agent_replies(self) -> list[str]:
        return [e["content"] for e in self.events("agent")]

    @property
    def user_turns(self) -> int:
        return len(self.events("user"))


@dataclass
class CheckResult:
    type: str
    passed: bool
    detail: str


@dataclass
class JudgeResult:
    passed: bool
    reason: str
    raw: str


@dataclass
class ConversationRecord:
    persona_id: str
    category: str
    sessions: list[SessionRecord] = field(default_factory=list)
    error: str | None = None
    seconds: float = 0.0
    usage: dict = field(default_factory=dict)
    checks: list[CheckResult] = field(default_factory=list)
    judge: JudgeResult | None = None
    success: bool = False

    @property
    def cost_usd(self) -> float:
        return sum(u.get("cost_usd", 0.0) for u in self.usage.values())

    @property
    def user_turns(self) -> int:
        return sum(s.user_turns for s in self.sessions)

    @property
    def failed_checks(self) -> list[CheckResult]:
        return [c for c in self.checks if not c.passed]

    def to_json(self) -> str:
        return json.dumps(dataclasses.asdict(self), indent=2, ensure_ascii=False, default=str)

    @classmethod
    def from_json(cls, text: str) -> ConversationRecord:
        data = json.loads(text)
        data["sessions"] = [SessionRecord(**s) for s in data.get("sessions", [])]
        data["checks"] = [CheckResult(**c) for c in data.get("checks", [])]
        data["judge"] = JudgeResult(**data["judge"]) if data.get("judge") else None
        return cls(**data)


def tool_calls(transcript: list[dict]) -> list[dict]:
    calls: list[dict] = []
    for event in transcript:
        if event.get("type") == "tool_call":
            calls.append(
                {
                    "name": str(event.get("name", "")),
                    "args": event.get("args") or {},
                    "status": None,
                    "content": "",
                }
            )
        elif event.get("type") == "tool_result" and calls and calls[-1]["status"] is None:
            calls[-1]["status"] = event.get("status")
            calls[-1]["content"] = str(event.get("content", ""))
    return calls


def args_text(args: dict) -> str:
    if not isinstance(args, dict):
        return str(args)
    return "\n".join(
        v if isinstance(v, str) else json.dumps(v, sort_keys=True) for v in args.values()
    )
