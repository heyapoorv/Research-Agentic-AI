"""
Evaluation hooks for offline retrieval benchmarking.
"""
from typing import Sequence

import structlog

logger = structlog.get_logger(__name__)


def calculate_recall_at_k(retrieved_ids: Sequence[str], relevant_ids: set[str], k: int) -> float:
    """Calculate Recall@K."""
    if not relevant_ids:
        return 0.0
    top_k = retrieved_ids[:k]
    hits = sum(1 for doc_id in top_k if doc_id in relevant_ids)
    return hits / len(relevant_ids)


def calculate_mrr(retrieved_ids: Sequence[str], relevant_ids: set[str]) -> float:
    """Calculate Mean Reciprocal Rank (MRR)."""
    for rank, doc_id in enumerate(retrieved_ids, 1):
        if doc_id in relevant_ids:
            return 1.0 / rank
    return 0.0


def calculate_ndcg(retrieved_ids: Sequence[str], relevant_ids: set[str], k: int) -> float:
    """Calculate Normalized Discounted Cumulative Gain (nDCG) at K (binary relevance)."""
    import math

    if not relevant_ids:
        return 0.0

    dcg = 0.0
    for rank, doc_id in enumerate(retrieved_ids[:k], 1):
        if doc_id in relevant_ids:
            dcg += 1.0 / math.log2(rank + 1)

    # Ideal DCG for binary relevance: 1s up to min(k, len(relevant_ids))
    idcg = 0.0
    ideal_hits = min(k, len(relevant_ids))
    for rank in range(1, ideal_hits + 1):
        idcg += 1.0 / math.log2(rank + 1)

    return dcg / idcg if idcg > 0 else 0.0
