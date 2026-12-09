"""Embedding 适配与本地确定性回退。

一期目标：无 `LLM_API_KEY`、无外网时，TASK-01 上传流水线与 pytest 仍可跑通。
默认输出 64 维确定性伪向量，与 `backend/scripts/seed.py` 使用的 Chroma 维度一致。
若配置了真实 Key 且 `LLM_EMBEDDING_MODEL` 可用，则尝试 OpenAI-compatible
`POST {LLM_BASE_URL}/embeddings`；失败或维度不一致时自动回退本地向量。
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
from urllib import request as urllib_request
from urllib.error import HTTPError, URLError

logger = logging.getLogger(__name__)

EMBEDDING_DIM = 64
_PLACEHOLDER_KEYS = {
    "",
    "your_api_key_here",
    "replace_me",
    "changeme",
    "change_me",
    "none",
    "null",
    "sk-placeholder",
}


def has_real_llm_key() -> bool:
    """判断 LLM_API_KEY 是否为空/占位符。"""
    key = (os.getenv("LLM_API_KEY") or "").strip()
    return key.lower() not in _PLACEHOLDER_KEYS


def deterministic_embedding(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
    """确定性伪向量：同一文本始终得到同一 64 维向量。"""
    raw = hashlib.sha256(text.encode("utf-8")).digest()
    values: list[float] = []
    while len(values) < dim:
        for b in raw:
            values.append((b / 255.0) * 2.0 - 1.0)
            if len(values) >= dim:
                break
        raw = hashlib.sha256(raw).digest()
    norm = math.sqrt(sum(v * v for v in values)) or 1.0
    return [round(v / norm, 6) for v in values]


def _embed_via_api(text: str) -> list[float] | None:
    key = (os.getenv("LLM_API_KEY") or "").strip()
    base_url = (os.getenv("LLM_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    model = (os.getenv("LLM_EMBEDDING_MODEL") or "text-embedding-3-small").strip()
    payload = json.dumps({"model": model, "input": text}).encode("utf-8")
    req = urllib_request.Request(
        f"{base_url}/embeddings",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
        },
        method="POST",
    )
    try:
        with urllib_request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        vector = [float(x) for x in data["data"][0]["embedding"]]
        if len(vector) != EMBEDDING_DIM:
            logger.warning(
                "embedding dimension mismatch: got %s, expected %s; fallback to local",
                len(vector),
                EMBEDDING_DIM,
            )
            return None
        return vector
    except (HTTPError, URLError, TimeoutError, KeyError, ValueError, TypeError) as exc:
        logger.warning("embedding api failed, fallback to local: %s", exc)
        return None


def get_embedding_vector(text: str, force_local: bool = False) -> list[float]:
    """获取文本向量。

    - `force_local=True` 或 Key 缺失/占位符：直接本地确定性向量；
    - 有真实 Key：尝试 API；失败/维度不一致时回退本地向量。
    """
    if force_local or not has_real_llm_key():
        return deterministic_embedding(text)
    vector = _embed_via_api(text)
    return vector if vector is not None else deterministic_embedding(text)


__all__ = [
    "EMBEDDING_DIM",
    "has_real_llm_key",
    "deterministic_embedding",
    "get_embedding_vector",
]
