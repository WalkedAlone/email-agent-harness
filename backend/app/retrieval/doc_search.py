"""Document/chunk indexing with bounded reads (migrated from assignment harness)."""

from __future__ import annotations

import re
from typing import Any

from app.core.tokenizer import tokenize
from app.core.types import DocWindow, SearchResult
from app.retrieval.bm25 import build_index
from app.retrieval.hybrid import hybrid_search


def build_doc_index(docs: list[dict]) -> Any:
    documents: list[dict] = []
    by_id: dict[str, dict] = {}
    lines_by_id: dict[str, list[str]] = {}
    chunks: list[dict] = []
    for doc in docs:
        doc_id = str(doc.get("doc_id", ""))
        title = str(doc.get("title", ""))
        text = str(doc.get("text", ""))
        record = {"doc_id": doc_id, "title": title, "text": text}
        documents.append(record)
        by_id[doc_id] = record
        lines = text.splitlines()
        lines_by_id[doc_id] = lines
        start_line: int | None = None
        for line_number, line in enumerate(lines, start=1):
            if line.strip():
                if start_line is None:
                    start_line = line_number
            elif start_line is not None:
                chunks.append(
                    {
                        "doc_id": doc_id,
                        "title": title,
                        "text": "\n".join(lines[start_line - 1 : line_number - 1]),
                        "start_line": start_line,
                        "end_line": line_number - 1,
                    }
                )
                start_line = None
        if start_line is not None:
            chunks.append(
                {
                    "doc_id": doc_id,
                    "title": title,
                    "text": "\n".join(lines[start_line - 1 :]),
                    "start_line": start_line,
                    "end_line": len(lines),
                }
            )
    chunk_bm25 = build_index([chunk["text"] for chunk in chunks])
    doc_bm25 = build_index([doc["text"] for doc in documents])
    return {
        "docs": documents,
        "by_id": by_id,
        "lines": lines_by_id,
        "chunks": chunks,
        "chunk_bm25": chunk_bm25,
        "doc_bm25": doc_bm25,
    }


def search_docs(index: Any, query: str, k: int = 5) -> list[SearchResult]:
    if not index or k <= 0:
        return []
    query_terms = set(tokenize(query))
    if not query_terms:
        return []
    chunks = index.get("chunks", [])
    chunk_bm25 = index.get("chunk_bm25")
    if not chunks or chunk_bm25 is None:
        return []
    hybrid_hits = hybrid_search(
        [
            {
                "title": str(chunk.get("title", "")),
                "text": str(chunk.get("text", "")),
            }
            for chunk in chunks
        ],
        query,
        len(chunks),
    )
    hits = [(hit.doc_id, hit.score) for hit in hybrid_hits]
    if not hits:
        return []
    idf = chunk_bm25.get("idf", {})
    max_snippet_chars = 560

    def make_snippet(doc_text: str, chunk: dict) -> str:
        spans = [
            (match.group(0).lower(), match.start(), match.end())
            for match in re.finditer(r"[a-z0-9]+", doc_text, flags=re.IGNORECASE)
        ]
        if not spans:
            return doc_text[:max_snippet_chars].strip()
        matching_indices = {
            i for i, (term, _start, _end) in enumerate(spans) if term in query_terms
        }
        if matching_indices:
            lines = index.get("lines", {}).get(str(chunk.get("doc_id", "")))
            if isinstance(lines, list):
                first_line = max(1, int(chunk.get("start_line", 1)))
                last_line = max(first_line, int(chunk.get("end_line", first_line)))
                chunk_start = sum(len(line) + 1 for line in lines[: first_line - 1])
                chunk_end = chunk_start + len("\n".join(lines[first_line - 1 : last_line]))
                in_chunk = {
                    i for i in matching_indices if chunk_start <= spans[i][1] <= chunk_end
                }
                if in_chunk:
                    matching_indices = in_chunk
        if matching_indices:
            target_index = min(
                matching_indices,
                key=lambda i: (-float(idf.get(spans[i][0], 0.0)), i),
            )
        else:
            target_index = 0
        target_start, target_end = spans[target_index][1], spans[target_index][2]
        width = max(1, target_end - target_start)
        window_start = max(0, target_start - (max_snippet_chars - width) // 2)
        window_end = min(len(doc_text), window_start + max_snippet_chars)
        if window_end - window_start < max_snippet_chars:
            window_start = max(0, window_end - max_snippet_chars)
        inside = [
            i
            for i, (_term, start, end) in enumerate(spans)
            if start >= window_start and end <= window_end
        ]
        if target_index not in inside:
            inside.append(target_index)
            inside.sort()
        if inside:
            lo, hi = inside[0], inside[-1]
            snippet = doc_text[spans[lo][1] : spans[hi][2]].strip()
            if snippet and len(snippet) <= max_snippet_chars and hi - lo + 1 >= 4:
                return snippet
        if len(spans) >= 4:
            start_index = max(0, min(target_index - 1, len(spans) - 4))
            start_index = max(0, min(start_index, len(spans) - 4))
            return " ".join(spans[i][0] for i in range(start_index, start_index + 4))
        return doc_text[:max_snippet_chars].strip()

    results: list[SearchResult] = []
    seen_docs: set[str] = set()
    by_id = index.get("by_id", {})
    for chunk_id, _score in hits:
        if chunk_id < 0 or chunk_id >= len(chunks):
            continue
        chunk = chunks[chunk_id]
        doc_id = str(chunk.get("doc_id", ""))
        if doc_id in seen_docs:
            continue
        seen_docs.add(doc_id)
        doc = by_id.get(doc_id) if isinstance(by_id, dict) else None
        doc_text = (
            str(doc.get("text", "")) if isinstance(doc, dict) else str(chunk.get("text", ""))
        )
        title = (
            str(doc.get("title", "")) if isinstance(doc, dict) else str(chunk.get("title", ""))
        )
        results.append(
            {
                "doc_id": doc_id,
                "title": title,
                "snippet": make_snippet(doc_text, chunk),
            }
        )
        if len(results) >= k:
            break
    return results


def read_doc(index: Any, doc_id: str, start_line: int = 1) -> DocWindow:
    by_id = index.get("by_id", {}) if isinstance(index, dict) else {}
    if doc_id not in by_id:
        raise ValueError(f"Unknown document id: {doc_id!r}")
    lines_map = index.get("lines", {}) if isinstance(index, dict) else {}
    lines = lines_map.get(doc_id)
    if lines is None:
        text = str(by_id[doc_id].get("text", ""))
        lines = text.splitlines()
    total_lines = len(lines)
    if not isinstance(start_line, int) or isinstance(start_line, bool):
        raise ValueError(f"start_line must be an integer, got {start_line!r}")
    if start_line < 1 or start_line > total_lines:
        raise ValueError(
            f"start_line {start_line} is outside the document's lines 1..{total_lines}"
        )
    max_window_chars = 1024 * 4
    current_chars = len(lines[start_line - 1])
    end_line = start_line
    while end_line < total_lines:
        next_length = len(lines[end_line])
        if current_chars + 1 + next_length > max_window_chars:
            break
        current_chars += 1 + next_length
        end_line += 1
    return {
        "doc_id": doc_id,
        "start_line": start_line,
        "end_line": end_line,
        "total_lines": total_lines,
        "text": "\n".join(lines[start_line - 1 : end_line]),
    }
