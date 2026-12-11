"""
Vector Repository for CRUD operations in Qdrant.
"""
from typing import Any
import uuid

import structlog
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    PointStruct,
    Filter,
    FieldCondition,
    MatchValue,
    UpdateStatus,
)

from .embeddings import EmbeddingProvider
from .schemas import SearchResult, VectorMetadata

logger = structlog.get_logger(__name__)


class VectorRepository:
    """Manages document chunks in Qdrant."""

    def __init__(
        self,
        client: AsyncQdrantClient,
        collection_name: str,
        embedding_provider: EmbeddingProvider,
    ):
        self.client = client
        self.collection_name = collection_name
        self.embedder = embedding_provider

    async def index_document(self, chunks: list[dict[str, Any]]) -> None:
        """
        Embed and insert document chunks into Qdrant.
        Expected keys in chunk dict: 'text', 'research_id', 'document_id', 'source_id', 'chunk_id', etc.
        """
        if not chunks:
            return

        texts = [c["text"] for c in chunks]
        embeddings = await self.embedder.embed_documents(texts)

        points = []
        for i, chunk in enumerate(chunks):
            point_id = str(uuid.uuid4())
            # Ensure text is included in the payload
            payload = chunk.copy()
            points.append(
                PointStruct(id=point_id, vector=embeddings[i], payload=payload)
            )

        resp = await self.client.upsert(
            collection_name=self.collection_name, points=points
        )
        if resp.status != UpdateStatus.COMPLETED:
            logger.error("qdrant_upsert_failed", status=resp.status)

    async def search_similar(
        self, query: str, top_k: int = 5, filters: dict[str, Any] | None = None
    ) -> list[SearchResult]:
        """
        Dense semantic vector search.
        Optional strict metadata filters (e.g., {"research_id": "123"}).
        """
        query_vector = await self.embedder.embed_query(query)

        qdrant_filter = None
        if filters:
            must_conditions = [
                FieldCondition(key=k, match=MatchValue(value=v))
                for k, v in filters.items()
            ]
            qdrant_filter = Filter(must=must_conditions)

        response = await self.client.query_points(
            collection_name=self.collection_name,
            query=query_vector,
            query_filter=qdrant_filter,
            limit=top_k,
        )
        hits = response.points

        results = []
        for hit in hits:
            payload = hit.payload or {}
            metadata = VectorMetadata(
                research_id=payload.get("research_id", ""),
                document_id=payload.get("document_id", ""),
                source_id=payload.get("source_id", ""),
                chunk_id=payload.get("chunk_id", ""),
                page_number=payload.get("page_number"),
                source_type=payload.get("source_type", "web"),
                published_at=payload.get("published_at"),
                text=payload.get("text", ""),
            )
            results.append(
                SearchResult(
                    chunk_id=metadata.chunk_id,
                    text=metadata.text,
                    score=hit.score,
                    metadata=metadata,
                )
            )
        return results

    async def delete_research_vectors(self, research_id: str) -> None:
        """Cleanup all vectors associated with a given research run."""
        qdrant_filter = Filter(
            must=[FieldCondition(key="research_id", match=MatchValue(value=research_id))]
        )
        await self.client.delete(
            collection_name=self.collection_name,
            points_selector=qdrant_filter,
        )
        logger.info("deleted_research_vectors", research_id=research_id)
