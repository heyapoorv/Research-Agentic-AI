"""
Retrieval Module.
Handles vector search and indexing.
"""
from .schemas import VectorMetadata, SearchResult
from .embeddings import EmbeddingProvider, SentenceTransformerProvider
from .qdrant import get_qdrant_client, ensure_collection
from .repository import VectorRepository
