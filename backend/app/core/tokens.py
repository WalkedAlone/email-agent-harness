"""Deterministic token counting helpers for budgets."""

from __future__ import annotations

import math
from collections.abc import Sequence

CHARS_PER_TOKEN = 4
MESSAGE_OVERHEAD = 4


def count_tokens(text: str) -> int:
    return math.ceil(len(text) / CHARS_PER_TOKEN)


def count_message_tokens(messages: Sequence[dict]) -> int:
    return sum(count_tokens(str(m["content"])) + MESSAGE_OVERHEAD for m in messages)
