"""Hybrid lexical retrieval for email Q&A, chat, and search.

The retriever fuses three complementary signals:

* BM25 over the full message (term frequency/length normalized lexical recall).
* Field-aware keyword matching: content terms, exact phrases, term coverage,
  and field weights (subject/sender/body/attachment text).
* Character n-gram similarity for typos and CJK/partial keyword robustness.

The component scores are normalized independently and combined so exact
keyword/phrase evidence can rescue documents that BM25 ranks poorly for
natural-language questions (for example questions dominated by stop words).
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.core.tokenizer import tokenize
from app.retrieval.bm25 import build_index, search_index_terms

DEFAULT_BM25_WEIGHT = 0.5
DEFAULT_KEYWORD_WEIGHT = 0.4
DEFAULT_NGRAM_WEIGHT = 0.1
DEFAULT_VECTOR_WEIGHT = 0.35

DEFAULT_FIELD_WEIGHTS: dict[str, float] = {
    "subject": 3.2,
    "title": 3.2,
    "from": 1.8,
    "sender": 1.8,
    "to": 1.2,
    "recipients": 1.2,
    "labels": 1.2,
    "snippet": 1.2,
    "attachments": 1.3,
    "body": 1.0,
    "text": 1.0,
}

_FIELD_ORDER = (
    "subject",
    "title",
    "from",
    "sender",
    "to",
    "recipients",
    "labels",
    "snippet",
    "attachments",
    "body",
    "text",
)

_EN_STOPWORDS = frozenset(
    {
        "a",
        "about",
        "after",
        "all",
        "also",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "be",
        "been",
        "before",
        "being",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "email",
        "emails",
        "find",
        "for",
        "from",
        "get",
        "give",
        "has",
        "have",
        "help",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "list",
        "locate",
        "mail",
        "mails",
        "me",
        "my",
        "of",
        "on",
        "or",
        "our",
        "please",
        "regarding",
        "related",
        "search",
        "show",
        "some",
        "tell",
        "than",
        "that",
        "the",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "to",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "whom",
        "why",
        "will",
        "with",
        "would",
        "you",
        "your",
    }
)

_ZH_STOPWORDS = frozenset(
    {
        "什么",
        "哪些",
        "哪个",
        "哪里",
        "怎么",
        "如何",
        "是否",
        "请问",
        "帮我",
        "一下",
        "有没",
        "没有",
        "关于",
        "这个",
        "那个",
        "多少",
        "可以",
        "能否",
        "告诉",
        "查找",
        "搜索",
        "总结",
        "列出",
        "邮件",
        "邮箱",
    }
)
_STOPWORDS = _EN_STOPWORDS | _ZH_STOPWORDS

_CJK_FILLERS = (
    "有哪些",
    "是什么",
    "什么时候",
    "有没有",
    "搜索一下",
    "查一下",
    "找一下",
    "看一下",
    "相关的",
    "相关",
    "关于",
    "有关",
    "告诉我",
    "所有",
    "全部",
    "请问",
    "帮我",
    "一下",
    "什么",
    "哪些",
    "哪个",
    "哪里",
    "怎么",
    "如何",
    "是否",
    "邮件里",
    "邮件中",
)
_CJK_SPLIT_RE = re.compile(r"[的了吗呢吧啊]")
_CJK_EDGE_PARTICLES = "的了吗呢吧啊呀是在有和与及或请帮我你他她它们"
_CJK_RUN_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+")
_ASCII_WORD_RE = re.compile(r"^[a-z0-9]+$")
_QUOTED_PHRASE_RE = re.compile(r'"([^"]+)"|“([^”]+)”')
_COMPACT_RE = re.compile(r"[^0-9a-z\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+")
_PUNCT_EDGE = " \t\r\n?？!！。.,，;；:：\"'“”‘’()（）[]【】"


@dataclass(frozen=True)
class QueryPlan:
    raw: str
    terms: tuple[str, ...]
    patterns: tuple[tuple[str, re.Pattern[str] | None], ...]
    phrases: tuple[tuple[str, str], ...]
    ngrams: frozenset[str]


@dataclass(frozen=True)
class HybridHit:
    doc_id: int
    score: float
    bm25: float
    keyword: float
    ngram: float
    vector: float = 0.0


def _dedupe(values: Sequence[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    ordered: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            ordered.append(value)
    return tuple(ordered)


def _normalize_space(text: str) -> str:
    return " ".join((text or "").lower().split())


def _compact(text: str) -> str:
    return _COMPACT_RE.sub("", (text or "").lower())


def _char_ngrams(text: str) -> frozenset[str]:
    compact = _compact(text)
    if not compact:
        return frozenset()
    grams: set[str] = set()
    for n in (2, 3):
        if len(compact) < n:
            continue
        for index in range(len(compact) - n + 1):
            grams.add(f"{n}:{compact[index : index + n]}")
    if not grams:
        grams.add(f"2:{compact}")
    return frozenset(grams)


def _word_pattern(term: str) -> re.Pattern[str] | None:
    if not _ASCII_WORD_RE.fullmatch(term):
        return None
    return re.compile(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])")


def _extract_cjk_phrases(query: str) -> list[str]:
    phrases: list[str] = []
    for run in _CJK_RUN_RE.findall(query.lower()):
        cleaned = run
        for filler in sorted(_CJK_FILLERS, key=len, reverse=True):
            if filler in cleaned:
                cleaned = cleaned.replace(filler, " ")
        for part in cleaned.split():
            for sub in _CJK_SPLIT_RE.split(part):
                sub = sub.strip(_CJK_EDGE_PARTICLES)
                if len(sub) >= 2:
                    phrases.append(sub)
    return phrases


def build_query_plan(query: str) -> QueryPlan:
    raw = _normalize_space(query)
    if not raw:
        return QueryPlan(
            raw="",
            terms=(),
            patterns=(),
            phrases=(),
            ngrams=frozenset(),
        )

    phrase_candidates: list[str] = []
    for match in _QUOTED_PHRASE_RE.finditer(query):
        value = next((group for group in match.groups() if group), "")
        value = _normalize_space(value).strip(_PUNCT_EDGE)
        if value:
            phrase_candidates.append(value)

    raw_clean = raw.strip(_PUNCT_EDGE)
    if len(raw_clean) >= 2:
        phrase_candidates.append(raw_clean)
    phrase_candidates.extend(_extract_cjk_phrases(query))

    raw_tokens = tokenize(query)
    filtered_terms = [token for token in raw_tokens if token not in _STOPWORDS]
    terms = _dedupe(filtered_terms or raw_tokens)
    if not terms and phrase_candidates:
        # Queries containing only punctuation/symbols still use phrases below.

        for phrase in phrase_candidates:
            terms = _dedupe([*terms, *tokenize(phrase)])
            if terms:
                break

    ascii_terms = [term for term in terms if _ASCII_WORD_RE.fullmatch(term)]
    for left, right in zip(ascii_terms, ascii_terms[1:], strict=False):
        phrase_candidates.append(f"{left} {right}")

    phrases: list[tuple[str, str]] = []
    seen_phrases: set[str] = set()
    for candidate in phrase_candidates:
        normalized = _normalize_space(candidate)
        compact = _compact(normalized)
        if len(normalized) < 2 or len(compact) < 2 or normalized in seen_phrases:
            continue
        seen_phrases.add(normalized)
        phrases.append((normalized, compact))

    ngram_source = " ".join(
        [*(normalized for normalized, _compact_value in phrases), *terms]
    )
    ngrams = _char_ngrams(ngram_source) if ngram_source.strip() else frozenset()
    patterns = tuple((term, _word_pattern(term)) for term in terms)
    return QueryPlan(
        raw=raw,
        terms=terms,
        patterns=patterns,
        phrases=tuple(phrases),
        ngrams=ngrams,
    )


def _as_fields(document: Mapping[str, Any] | str) -> dict[str, str]:
    if isinstance(document, str):
        fields = {"text": document}
    else:
        fields = {}
        for key, value in document.items():
            if value is None:
                continue
            text = str(value)
            if text:
                fields[str(key)] = text
    return fields


def _combined_text(fields: Mapping[str, str]) -> str:
    ordered = [fields[key] for key in _FIELD_ORDER if fields.get(key)]
    ordered.extend(
        value
        for key, value in fields.items()
        if key not in _FIELD_ORDER and value
    )
    return "\n".join(ordered)


def _keyword_score(fields: Mapping[str, str], plan: QueryPlan) -> float:
    matched_terms: set[str] = set()
    total = 0.0
    for field_name, text in fields.items():
        weight = DEFAULT_FIELD_WEIGHTS.get(field_name, 1.0)
        normalized = _normalize_space(text)
        if not normalized:
            continue
        compact = _compact(text)
        local_matches = 0
        for term, pattern in plan.patterns:
            if pattern is None:
                frequency = normalized.count(term)
            else:
                frequency = len(pattern.findall(normalized))
            if frequency <= 0:
                continue
            matched_terms.add(term)
            local_matches += 1
            total += weight * (1.0 + math.log1p(frequency))
        phrase_hits = 0
        for phrase, compact_phrase in plan.phrases:
            compact_match = len(compact_phrase) >= 4 and compact_phrase in compact
            if phrase in normalized or compact_match:
                phrase_hits += 1
                total += weight * (2.0 + min(1.5, 0.25 * len(phrase)))
        if plan.terms and local_matches == len(plan.terms):
            total += weight * (0.75 + 0.15 * min(phrase_hits, 3))
    if plan.terms:
        coverage = len(matched_terms) / len(plan.terms)
        total *= 0.4 + 0.6 * coverage
    return total


def _ngram_score(fields: Mapping[str, str], query_ngrams: frozenset[str]) -> float:
    if not query_ngrams:
        return 0.0
    best = 0.0
    for text in fields.values():
        document_ngrams = _char_ngrams(text[:8000])
        if not document_ngrams:
            continue
        overlap = len(query_ngrams & document_ngrams)
        if overlap <= 0:
            continue
        score = (2.0 * overlap) / (len(query_ngrams) + len(document_ngrams))
        if score > best:
            best = score
    return best


def _normalized_scores(scores: Mapping[int, float]) -> dict[int, float]:
    highest = max(scores.values(), default=0.0)
    if highest <= 0:
        return {}
    return {doc_id: value / highest for doc_id, value in scores.items() if value > 0}


def hybrid_search(
    documents: Sequence[Mapping[str, Any] | str],
    query: str,
    limit: int = 20,
    *,
    bm25_weight: float = DEFAULT_BM25_WEIGHT,
    keyword_weight: float = DEFAULT_KEYWORD_WEIGHT,
    ngram_weight: float = DEFAULT_NGRAM_WEIGHT,
    vector_scores: Mapping[int, float] | None = None,
    vector_weight: float = DEFAULT_VECTOR_WEIGHT,
) -> list[HybridHit]:
    if not documents or limit <= 0:
        return []
    plan = build_query_plan(query)
    if not plan.terms and not plan.phrases:
        return []
    has_vector = vector_scores is not None
    total_weight = bm25_weight + keyword_weight + ngram_weight
    if has_vector:
        total_weight += max(0.0, vector_weight)
    if total_weight <= 0:
        raise ValueError("Hybrid retrieval weights must sum to a positive value.")

    fields_list = [_as_fields(document) for document in documents]
    combined_texts = [_combined_text(fields) for fields in fields_list]
    bm25_index = build_index(combined_texts)
    bm25_terms = list(plan.terms)
    if not bm25_terms:
        bm25_terms = list(tokenize(query))
    bm25_scores: dict[int, float] = {}
    if bm25_terms:
        bm25_scores = dict(search_index_terms(bm25_index, bm25_terms, len(documents)))

    keyword_scores: dict[int, float] = {}
    ngram_scores: dict[int, float] = {}
    for doc_id, fields in enumerate(fields_list):
        keyword = _keyword_score(fields, plan)
        if keyword > 0:
            keyword_scores[doc_id] = keyword
        ngram = _ngram_score(fields, plan.ngrams)
        if ngram > 0:
            ngram_scores[doc_id] = ngram

    bm25_normalized = _normalized_scores(bm25_scores)
    keyword_normalized = _normalized_scores(keyword_scores)
    ngram_normalized = _normalized_scores(ngram_scores)
    vector_map = {
        doc_id: max(0.0, float(score))
        for doc_id, score in (vector_scores or {}).items()
        if score > 0
    }
    vector_normalized = _normalized_scores(vector_map)

    candidate_ids = set(bm25_normalized) | set(keyword_normalized)
    for doc_id, score in ngram_scores.items():
        if score >= 0.2:
            candidate_ids.add(doc_id)
    for doc_id, score in vector_map.items():
        if score >= 0.08:
            candidate_ids.add(doc_id)
    if not candidate_ids:
        return []

    hits: list[HybridHit] = []
    for doc_id in candidate_ids:
        score = bm25_weight * bm25_normalized.get(doc_id, 0.0)
        score += keyword_weight * keyword_normalized.get(doc_id, 0.0)
        score += ngram_weight * ngram_normalized.get(doc_id, 0.0)
        if has_vector:
            score += max(0.0, vector_weight) * vector_normalized.get(doc_id, 0.0)
        score = score / total_weight
        if score <= 0:
            continue
        hits.append(
            HybridHit(
                doc_id=doc_id,
                score=score,
                bm25=bm25_scores.get(doc_id, 0.0),
                keyword=keyword_scores.get(doc_id, 0.0),
                ngram=ngram_scores.get(doc_id, 0.0),
                vector=vector_map.get(doc_id, 0.0),
            )
        )
    hits.sort(
        key=lambda hit: (
            -hit.score,
            -hit.bm25,
            -hit.keyword,
            -hit.ngram,
            -hit.vector,
            hit.doc_id,
        )
    )
    return hits[:limit]
