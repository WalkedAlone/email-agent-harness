"""Tokenizer used by BM25 retrieval.

ASCII words are lowercased and matched as before. CJK runs are converted to
character bigrams (single CJK characters stay as-is) to provide simple,
dependency-free Chinese keyword retrieval for the first phase.
"""

from __future__ import annotations

import re

_TOKEN = re.compile(r"[a-z0-9]+|[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+")
_CJK_ONLY = re.compile(r"^[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+$")


def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for match in _TOKEN.finditer(text.lower()):
        segment = match.group(0)
        if _CJK_ONLY.match(segment):
            if len(segment) == 1:
                tokens.append(segment)
            else:
                tokens.extend(segment[index : index + 2] for index in range(len(segment) - 1))
        else:
            tokens.append(segment)
    return tokens
