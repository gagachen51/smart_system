"""Qdrant vector store adapter (local persistent mode or remote server)."""

from __future__ import annotations

import hashlib
import uuid
from pathlib import Path
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels


def collection_name(signature: str, dim: int) -> str:
    digest = hashlib.sha1(f"{signature}:{dim}".encode("utf-8")).hexdigest()[:16]
    return f"ws_{digest}"


class QdrantVectorStore:
    """Thin lazy wrapper so CLI/doctor/backup never lock the vector directory."""

    def __init__(self, *, path: Path, url: str = "", api_key: str = "") -> None:
        self._path = Path(path)
        self._url = url
        self._api_key = api_key
        self._client: QdrantClient | None = None
        self._ensured: dict[str, int] = {}

    @property
    def client(self) -> QdrantClient:
        if self._client is None:
            if self._url:
                self._client = QdrantClient(url=self._url, api_key=self._api_key or None)
            else:
                self._path.mkdir(parents=True, exist_ok=True)
                self._client = QdrantClient(path=str(self._path))
        return self._client

    def close(self) -> None:
        if self._client is not None:
            try:
                self._client.close()
            except Exception:  # pragma: no cover - best effort on shutdown
                pass
            self._client = None
            self._ensured.clear()

    def ensure_collection(self, name: str, dim: int) -> None:
        if self._ensured.get(name) == dim:
            return
        exists = False
        try:
            self.client.get_collection(name)
            exists = True
        except Exception:
            exists = False
        if not exists:
            self.client.create_collection(
                collection_name=name,
                vectors_config=qmodels.VectorParams(size=int(dim), distance=qmodels.Distance.COSINE),
            )
        self._ensured[name] = int(dim)

    def upsert(self, name: str, dim: int, points: list[dict[str, Any]]) -> None:
        if not points:
            return
        self.ensure_collection(name, dim)
        structs = [
            qmodels.PointStruct(id=point["id"], vector=point["vector"], payload=point["payload"])
            for point in points
        ]
        self.client.upsert(collection_name=name, points=structs, wait=True)

    def search(
        self,
        name: str,
        vector: list[float],
        *,
        limit: int,
        filter_: qmodels.Filter | None = None,
    ) -> list[dict[str, Any]]:
        try:
            response = self.client.query_points(
                collection_name=name,
                query=vector,
                query_filter=filter_,
                limit=limit,
                with_payload=True,
            )
            points = response.points
        except Exception:
            return []
        return [
            {"id": str(point.id), "score": float(point.score), "payload": dict(point.payload or {})}
            for point in points
        ]

    def count(self, name: str) -> int:
        try:
            result = self.client.count(collection_name=name, exact=True)
            return int(result.count)
        except Exception:
            return 0

    @staticmethod
    def point_id(source_type: str, source_id: int) -> str:
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"smart-system:{source_type}:{source_id}"))
