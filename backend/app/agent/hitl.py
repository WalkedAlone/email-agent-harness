"""Human-in-the-loop approval and clarification abstractions."""

from __future__ import annotations

from collections.abc import Sequence

from app.core.types import Approval, ToolCall


class UserIO:
    def approve(self, call: ToolCall) -> Approval:
        raise NotImplementedError

    def ask(self, question: str) -> str:
        raise NotImplementedError

    def pending_message(self) -> str | None:
        return None


class ScriptedUser(UserIO):
    """Deterministic user for tests."""

    def __init__(
        self,
        approvals: Sequence[bool | Approval] = (),
        answers: Sequence[str] = (),
        steering: dict[int, str] | None = None,
    ) -> None:
        self._approvals = list(approvals)
        self._answers = list(answers)
        self._steering = dict(steering or {})
        self._polls = 0
        self.log: list[tuple] = []

    def approve(self, call: ToolCall) -> Approval:
        if not self._approvals:
            raise AssertionError(
                f"approve() was called for {call.name}({call.args}) but the script has no approvals left"
            )
        decision = self._approvals.pop(0)
        if not isinstance(decision, Approval):
            decision = Approval(
                bool(decision),
                "" if decision else "The user declined this action.",
            )
        self.log.append(("approve", call.name, dict(call.args), decision.approved))
        return decision

    def ask(self, question: str) -> str:
        if not self._answers:
            raise AssertionError(
                f"ask() was called with {question!r} but the script has no answers left"
            )
        answer = self._answers.pop(0)
        self.log.append(("ask", question, answer))
        return answer

    def pending_message(self) -> str | None:
        message = self._steering.pop(self._polls, None)
        self._polls += 1
        if message is not None:
            self.log.append(("steer", message))
        return message


class ConsoleUser(UserIO):
    def approve(self, call: ToolCall) -> Approval:
        print(f"\nThe agent wants to run {call.name} with {call.args}")
        reply = input("Allow? [y/N, or type a reason to deny] ").strip()
        if reply.lower() in ("y", "yes"):
            return Approval(True)
        return Approval(
            False,
            reply if reply.lower() not in ("", "n", "no") else "The user declined this action.",
        )

    def ask(self, question: str) -> str:
        print(f"\nThe agent asks: {question}")
        return input("> ").strip()
