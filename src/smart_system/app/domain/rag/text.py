"""Tokenisation and deterministic feature-hashing embeddings (zero dependencies).

The default embedder is intentionally lightweight so local development and tests
work without model downloads or external services.  The ``Embedder`` protocol
keeps the retrieval pipeline unchanged when a real embedding provider
(OpenAI-compatible or local sentence-transformers) is plugged in later.
"""

from __future__ import annotations

import hashlib
import math
import re
import struct
from collections import Counter

_CJK = re.compile(r"[\u4e00-\u9fff]+")
_WORD = re.compile(r"[a-z0-9_]+")


def tokenize(text: str) -> list[str]:
    """Mixed Chinese/English tokens: CJK bigrams + lowercase words."""

    lowered = (text or "").lower()
    tokens: list[str] = []
    for run in _CJK.findall(lowered):
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[i : i + 2] for i in range(len(run) - 1))
    tokens.extend(_WORD.findall(lowered))
    return tokens


def char_ngrams(text: str, min_n: int = 2, max_n: int = 3) -> list[str]:
    cleaned = re.sub(r"\s+", "", (text or "").lower())
    grams: list[str] = []
    for n in range(min_n, max_n + 1):
        grams.extend(cleaned[i : i + n] for i in range(max(0, len(cleaned) - n + 1)))
    return grams


class HashEmbedder:
    """Feature-hashing bag-of-ngrams embedder with L2 normalisation."""

    def __init__(self, dim: int = 256) -> None:
        self.dim = int(dim)
        self.model = f"hash-v1-{self.dim}"

    def embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dim
        counts = Counter(char_ngrams(text) + tokenize(text))
        for token, count in counts.items():
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            value = int.from_bytes(digest, "big")
            index = value % self.dim
            sign = 1.0 if (value >> 63) & 1 else -1.0
            vector[index] += sign * (1.0 + math.log(count))
        norm = math.sqrt(sum(item * item for item in vector))
        if norm > 0:
            vector = [item / norm for item in vector]
        return vector

    def pack(self, vector: list[float]) -> bytes:
        return struct.pack(f"<{self.dim}f", *vector)

    def unpack(self, blob: bytes) -> list[float]:
        if len(blob) != self.dim * 4:
            return [0.0] * self.dim
        return list(struct.unpack(f"<{self.dim}f", blob))


def cosine(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    return float(sum(a * b for a, b in zip(left, right)))
