"""Deterministic local text embeddings for the email vector store.

The embedding combines lexical features, bilingual domain synonym groups and
character trigrams via signed feature hashing. It is dependency-free, works
offline in tests and demo deployments, and gives the vector index semantic-ish
recall for common email concepts while keeping the system deterministic.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Iterable

from app.core.tokenizer import tokenize

EMBEDDING_MODEL = "local-hash-v1"
EMBEDDING_DIMENSIONS = 384

_SYNONYM_GROUPS: tuple[tuple[str, ...], ...] = (
    ("travel", "trip", "flight", "hotel", "差旅", "出差", "旅行", "酒店", "机票"),
    (
        "expense",
        "reimbursement",
        "reimburse",
        "invoice",
        "receipt",
        "费用",
        "报销",
        "发票",
        "收据",
        "账单",
    ),
    ("leave", "vacation", "pto", "holiday", "休假", "年假", "请假", "假期"),
    ("carryover", "carry", "结转", "顺延", "保留"),
    ("contract", "agreement", "renewal", "合同", "协议", "续约", "续签"),
    ("payment", "pay", "approval", "approve", "付款", "支付", "审批", "批准"),
    ("deadline", "due", "截止", "到期", "期限"),
    ("meeting", "calendar", "schedule", "会议", "日程", "安排", "预约"),
    ("oncall", "incident", "escalation", "值班", "故障", "应急", "升级"),
    ("security", "policy", "compliance", "安全", "政策", "制度", "合规"),
    ("benefit", "insurance", "福利", "保险"),
    ("project", "项目", "工程"),
    ("delivery", "shipment", "交付", "发货", "物流"),
    ("salary", "payroll", "工资", "薪资", "薪酬"),
    ("performance", "review", "绩效", "考核", "评估"),
    ("budget", "预算", "费用"),
)

_SYNONYM_INDEX: dict[str, int] = {}
for _group_index, _group_terms in enumerate(_SYNONYM_GROUPS):
    for _term in _group_terms:
        _SYNONYM_INDEX[_term.lower()] = _group_index


def embedding_features(text: str) -> list[str]:
    """Return weighted lexical/semantic features used for vector hashing."""
    tokens = tokenize(text or "")
    features: list[str] = []
    for token in tokens:
        features.append(token)
        group = _SYNONYM_INDEX.get(token)
        if group is not None:
            features.append(f"syn:{group}")
        if len(token) >= 4 and token.isascii():
            for index in range(len(token) - 2):
                features.append(f"tri:{token[index : index + 3]}")
    return features


def embed_text(text: str, *, dimensions: int = EMBEDDING_DIMENSIONS) -> list[float]:
    """Create an L2-normalized deterministic feature-hashing embedding."""
    if dimensions <= 0:
        raise ValueError("Embedding dimensions must be positive.")
    vector = [0.0] * dimensions
    for feature in embedding_features(text):
        digest = hashlib.blake2b(feature.encode(), digest_size=8).digest()
        value = int.from_bytes(digest, "big")
        index = value % dimensions
        sign = 1.0 if (value >> 63) & 1 else -1.0
        vector[index] += sign
    norm = math.sqrt(sum(value * value for value in vector))
    if norm <= 0:
        return vector
    return [value / norm for value in vector]


def cosine_similarity(left: Iterable[float], right: Iterable[float]) -> float:
    left_values = list(left)
    right_values = list(right)
    if not left_values or len(left_values) != len(right_values):
        return 0.0
    dot = sum(a * b for a, b in zip(left_values, right_values, strict=False))
    left_norm = math.sqrt(sum(value * value for value in left_values))
    right_norm = math.sqrt(sum(value * value for value in right_values))
    if left_norm <= 0 or right_norm <= 0:
        return 0.0
    return max(0.0, min(1.0, dot / (left_norm * right_norm)))
