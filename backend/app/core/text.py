"""Text normalization helpers for email bodies, snippets and model prompts."""

from __future__ import annotations

import html
import re

_WHITESPACE_RE = re.compile(r"[ \t\f\v]+")
_BLANK_LINES_RE = re.compile(r"\n{3,}")


def clean_text(value: str | None) -> str:
    """Decode HTML entities and normalize whitespace in email text.

    Email HTML frequently contains non-breaking spaces (``&nbsp;``). Some
    providers also leak entities into plain-text bodies or snippets. Cleaning
    on parse and again on read keeps old synced messages readable and avoids
    sending noisy text to the model.
    """
    if not value:
        return ""
    text = str(value)
    # Handle a single or double escaped entity (e.g. &amp;nbsp;).
    for _ in range(2):
        unescaped = html.unescape(text)
        if unescaped == text:
            break
        text = unescaped
    text = text.replace("\xa0", " ").replace("\u200b", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _WHITESPACE_RE.sub(" ", text)
    lines = [line.strip() for line in text.split("\n")]
    normalized = "\n".join(lines)
    normalized = _BLANK_LINES_RE.sub("\n\n", normalized)
    return normalized.strip()


def clean_snippet(value: str | None, limit: int = 240) -> str:
    """Return a single-line, entity-free snippet truncated to ``limit``."""
    text = " ".join(clean_text(value).split())
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "..."
