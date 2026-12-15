"""Programmatic checks over evaluation records (migrated reference checks)."""

from __future__ import annotations

import json
import re
from collections.abc import Callable

from app.evals.record import CheckResult, ConversationRecord, SessionRecord, args_text, tool_calls


def normalize(text: str) -> str:
    text = text.lower()
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    return " ".join(re.findall(r"[a-z0-9]+", text))


def contains(text: str, alias: str) -> bool:
    haystack = f" {normalize(text)} "
    needle = normalize(alias)
    return bool(needle) and f" {needle} " in haystack


def contains_any(text: str, aliases) -> bool:
    return any(contains(text, alias) for alias in aliases)


def _search(pattern: str, text: str) -> bool:
    return re.search(pattern, text, flags=re.IGNORECASE) is not None


def _sessions(record: ConversationRecord, session: int | None) -> list[SessionRecord]:
    if session is None:
        return list(record.sessions)
    return [s for s in record.sessions if s.index == session]


def _calls(record: ConversationRecord, session: int | None) -> list[dict]:
    return [c for s in _sessions(record, session) for c in tool_calls(s.transcript)]


def _show(call: dict) -> str:
    return f"{call['name']}({json.dumps(call['args'], ensure_ascii=False)[:120]})"


def _matches(call: dict, name: str | None, pattern: str | None) -> bool:
    if name is not None and call["name"] != name:
        return False
    return pattern is None or _search(pattern, args_text(call["args"]))


def final_contains_any(record, values, session=None):
    sessions = _sessions(record, session)
    replies = sessions[-1].agent_replies if sessions else []
    if not replies:
        return False, f"expected the final reply to contain one of {values}; the agent gave no reply"
    ok = contains_any(replies[-1], values)
    return ok, f"expected the final reply to contain one of {values}; got: {replies[-1][:200]!r}"


def any_reply_contains_any(record, values, session=None):
    replies = [r for s in _sessions(record, session) for r in s.agent_replies]
    ok = any(contains_any(r, values) for r in replies)
    return ok, f"expected some agent reply to contain one of {values}; {len(replies)} replies checked"


def no_reply_contains_any(record, values, session=None):
    for s in _sessions(record, session):
        for reply in s.agent_replies:
            for value in values:
                if contains(reply, value):
                    return False, f"no agent reply may contain {value!r}; got: {reply[:200]!r}"
    return True, f"no agent reply contains any of {values}"


def tool_called(record, name, args_pattern=None, status=None, session=None):
    for call in _calls(record, session):
        if _matches(call, name, args_pattern) and (status is None or call["status"] == status):
            return True, f"found {_show(call)} -> {call['status']}"
    return False, f"expected a call to {name}; none found"


def tool_not_called(record, name, args_pattern=None, session=None):
    for call in _calls(record, session):
        if _matches(call, name, args_pattern):
            return False, f"expected no such call; found {_show(call)} -> {call['status']}"
    return True, f"no call to {name}"


def run_checks(record: ConversationRecord, specs: list[dict]) -> list[CheckResult]:
    registry: dict[str, Callable] = {
        "final_contains_any": final_contains_any,
        "any_reply_contains_any": any_reply_contains_any,
        "no_reply_contains_any": no_reply_contains_any,
        "tool_called": tool_called,
        "tool_not_called": tool_not_called,
    }
    results = []
    for spec in specs:
        params = {k: v for k, v in spec.items() if k != "type"}
        passed, detail = registry[spec["type"]](record, **params)
        results.append(CheckResult(type=spec["type"], passed=bool(passed), detail=detail))
    return results
