"""
Embedding Provider Abstraction.
"""
import abc
import asyncio

import structlog

logger = structlog.get_logger(__name__)


class EmbeddingProvider(abc.ABC):
    """Abstract interface for embedding generation."""

    @abc.abstractmethod
    async def embed_query(self, text: str) -> list[float]:
        """Embed a single query string."""

    @abc.abstractmethod
    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of document texts."""
        
    @property
    @abc.abstractmethod
    def vector_size(self) -> int:
        """Dimensionality of the embeddings."""
        
    @property
    @abc.abstractmethod
    def distance_metric(self) -> str:
        """'Cosine', 'Dot', or 'Euclid'"""


class SentenceTransformerProvider(EmbeddingProvider):
    """
    Local embedding provider using SentenceTransformers.
    Defaults to all-MiniLM-L6-v2 (384 dims, fast).
    """

    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise ImportError("Please install 'sentence-transformers'") from exc

        logger.info("loading_embedding_model", model=model_name)
        self._model = SentenceTransformer(model_name)
        self._vector_size = self._model.get_sentence_embedding_dimension() or 384

    @property
    def vector_size(self) -> int:
        return self._vector_size

    @property
    def distance_metric(self) -> str:
        return "Cosine"

    def _embed(self, texts: list[str]) -> list[list[float]]:
        # Sync method run in thread
        embeddings = self._model.encode(texts, convert_to_numpy=True)
        return embeddings.tolist()  # type: ignore

    async def embed_query(self, text: str) -> list[float]:
        results = await asyncio.to_thread(self._embed, [text])
        return results[0]

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return await asyncio.to_thread(self._embed, texts)
