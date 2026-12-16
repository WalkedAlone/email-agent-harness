"""PII detection and masking for external model calls."""

from __future__ import annotations

import re

_EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
    re.IGNORECASE,
)
_MOBILE_RE = re.compile(r"(?<!\d)(?:\+?86[\s-]?)?1[3-9]\d{9}(?!\d)")
_ID_CARD_RE = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")
_BANK_CARD_RE = re.compile(r"(?<!\d)\d{16,19}(?!\d)")

_PATTERNS = [
    ("[EMAIL]", _EMAIL_RE),
    ("[PHONE]", _MOBILE_RE),
    ("[ID_CARD]", _ID_CARD_RE),
    ("[BANK_CARD]", _BANK_CARD_RE),
]


def count_pii(text: str | None) -> int:
    if not text:
        return 0
    count = 0
    for _replacement, pattern in _PATTERNS:
        count += len(pattern.findall(str(text)))
    return count


def mask_text(text: str | None) -> str:
    """Replace emails, phone numbers, ID cards and bank cards with placeholders."""
    if not text:
        return ""
    result = str(text)
    for replacement, pattern in _PATTERNS:
        result = pattern.sub(replacement, result)
    return result


def mask_messages(messages: list[dict]) -> tuple[list[dict], int]:
    """Return a copy of chat messages with PII masked and total hits count."""
    masked: list[dict] = []
    hits = 0
    for message in messages:
        item = dict(message)
        content = item.get("content")
        if isinstance(content, str):
            hits += count_pii(content)
            item["content"] = mask_text(content)
        masked.append(item)
    return masked, hits
