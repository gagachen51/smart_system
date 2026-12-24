"""Hybrid retrieval: BM25 + dense scores from Qdrant, RRF fusion, quality gate."""

from __future__ import annotations

import math
from typing import Any

from .text import tokenize


def bm25_scores(query_tokens: list[str], documents: list[list[str]]) -> list[float]:
    total = len(documents)
    if total == 0 or not query_tokens:
        return [0.0] * total
    avg_len = sum(len(doc) for doc in documents) / total or 1.0
    doc_freq: dict[str, int] = {}
    counters = []
    for tokens in documents:
        counter: dict[str, int] = {}
        for token in tokens:
            counter[token] = counter.get(token, 0) + 1
        counters.append(counter)
        for token in counter:
            doc_freq[token] = doc_freq.get(token, 0) + 1
    k1, b = 1.5, 0.75
    scores: list[float] = []
    for counter, tokens in zip(counters, documents):
        score = 0.0
        dl = len(tokens)
        for token in query_tokens:
            tf = counter.get(token, 0)
            if tf == 0:
                continue
            df = doc_freq.get(token, 0)
            idf = math.log(1.0 + (total - df + 0.5) / (df + 0.5))
            score += idf * tf * (k1 + 1.0) / (tf + k1 * (1.0 - b + b * dl / avg_len))
        scores.append(score)
    return scores


def lexical_overlap(query_tokens: list[str], doc_tokens: set[str]) -> float:
    if not query_tokens:
        return 0.0
    unique = set(query_tokens)
    return len(unique & doc_tokens) / len(unique)


def hybrid_retrieve(
    query: str,
    candidates: list[dict[str, Any]],
    *,
    dense_scores: dict[int, float] | None = None,
    top_k: int = 5,
    vector_weight: float = 0.6,
    bm25_weight: float = 0.4,
    threshold: float = 0.16,
    rrf_k: int = 60,
) -> list[dict[str, Any]]:
    """Fuse dense and BM25 rankings, then apply a relevance gate.

    ``dense_scores`` maps candidate index -> cosine similarity (0..1).  Hits
    below the gate threshold are dropped so the generator never sees unrelated
    context; an empty result means the pipeline should refuse to answer.
    """

    if not candidates:
        return []
    dense = dense_scores or {}
    query_tokens = tokenize(query)
    doc_tokens = [tokenize(item.get("text", "")) for item in candidates]
    docs_sets = [set(tokens) for tokens in doc_tokens]
    bm25 = bm25_scores(query_tokens, doc_tokens)
    cosines = [max(0.0, float(dense.get(index, 0.0))) for index in range(len(candidates))]
    overlaps = [lexical_overlap(query_tokens, tokens) for tokens in docs_sets]
    bm25_max = max(bm25) or 1.0
    bm25_norm = [value / bm25_max for value in bm25]

    ranked_by_bm25 = sorted(range(len(candidates)), key=lambda i: bm25[i], reverse=True)
    ranked_by_dense = sorted(range(len(candidates)), key=lambda i: cosines[i], reverse=True)
    rrf = [0.0] * len(candidates)
    for ranking in (ranked_by_bm25, ranked_by_dense):
        for rank, index in enumerate(ranking, start=1):
            rrf[index] += 1.0 / (rrf_k + rank)
    rrf_max = max(rrf) or 1.0

    hits: list[dict[str, Any]] = []
    for index, item in enumerate(candidates):
        relevance = vector_weight * cosines[index] + bm25_weight * (
            0.55 * bm25_norm[index] + 0.45 * overlaps[index]
        )
        hits.append(
            {
                **item,
                "score": round(relevance, 4),
                "rrf": round(rrf[index] / rrf_max, 4),
                "cosine": round(cosines[index], 4),
                "bm25": round(bm25[index], 4),
                "overlap": round(overlaps[index], 4),
            }
        )

    best = max(hits, key=lambda hit: hit["score"])
    if best["score"] < threshold:
        return []
    hits.sort(key=lambda hit: (hit["rrf"] * 0.5 + hit["score"] * 0.5, hit["score"]), reverse=True)
    gated = [hit for hit in hits if hit["score"] >= threshold * 0.65][:top_k]
    return gated or [best]


def apply_rerank(hits: list[dict[str, Any]], scores: list[float], *, top_k: int) -> list[dict[str, Any]]:
    if not hits or len(scores) != len(hits):
        return hits[:top_k]
    reranked = []
    for hit, score in zip(hits, scores):
        reranked.append({**hit, "rerank_score": round(float(score), 4), "score": round(float(score), 4)})
    reranked.sort(key=lambda hit: hit["rerank_score"], reverse=True)
    return reranked[:top_k]
