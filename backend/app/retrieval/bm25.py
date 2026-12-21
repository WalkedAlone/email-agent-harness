"""BM25 index and search (migrated from assignment harness)."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Sequence
from typing import Any

from app.core.tokenizer import tokenize


def build_index(docs: list[str]) -> Any:
    postings: dict[str, dict[int, int]] = defaultdict(dict)
    lengths: list[int] = []
    total_tokens = 0
    for doc_id, doc in enumerate(docs):
        tokens = tokenize(doc)
        length = len(tokens)
        lengths.append(length)
        total_tokens += length
        if tokens:
            counts: dict[str, int] = {}
            for term in tokens:
                counts[term] = counts.get(term, 0) + 1
            for term, tf in counts.items():
                postings[term][doc_id] = tf
    n = len(docs)
    avgdl = total_tokens / n if n else 0.0
    idf = {
        term: math.log(1.0 + (n - len(term_postings) + 0.5) / (len(term_postings) + 0.5))
        for term, term_postings in postings.items()
    }
    return {
        "n": n,
        "avgdl": avgdl,
        "lengths": lengths,
        "postings": postings,
        "idf": idf,
    }


def search_index_terms(
    index: Any, query_terms: Sequence[str], k: int
) -> list[tuple[int, float]]:
    """Rank documents for an explicit list of query terms."""
    if not index or k <= 0:
        return []
    terms = {term for term in query_terms if term}
    if not terms:
        return []
    postings = index["postings"]
    idf = index["idf"]
    lengths = index["lengths"]
    avgdl = index["avgdl"]
    k1, b = 1.5, 0.75
    scores: dict[int, float] = {}
    for term in terms:
        term_postings = postings.get(term)
        if not term_postings:
            continue
        term_idf = idf[term]
        for doc_id, tf in term_postings.items():
            length = lengths[doc_id]
            normalized = b * (length / avgdl) if avgdl else 0.0
            denominator = tf + k1 * (1.0 - b + normalized)
            contribution = term_idf * tf * (k1 + 1.0) / denominator
            scores[doc_id] = scores.get(doc_id, 0.0) + contribution
    ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    return [(doc_id, float(score)) for doc_id, score in ranked[:k]]


def search_index(index: Any, query: str, k: int) -> list[tuple[int, float]]:
    if not index or k <= 0:
        return []
    return search_index_terms(index, tokenize(query), k)
