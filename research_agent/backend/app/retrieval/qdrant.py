"""
Qdrant connection and initialization logic.
"""
import structlog
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Distance, VectorParams

logger = structlog.get_logger(__name__)


async def get_qdrant_client(location: str = ":memory:") -> AsyncQdrantClient:
    """
    Get an async Qdrant client. 
    Defaults to in-memory for testing, but in production should point to the Qdrant container.
    """
    return AsyncQdrantClient(location=location)


async def ensure_collection(
    client: AsyncQdrantClient, 
    collection_name: str, 
    vector_size: int, 
    distance: str = "Cosine"
) -> None:
    """Ensure the Qdrant collection exists with the correct vector parameters."""
    
    # Map string to Qdrant Distance enum
    dist_map = {
        "Cosine": Distance.COSINE,
        "Dot": Distance.DOT,
        "Euclid": Distance.EUCLID
    }
    qdrant_dist = dist_map.get(distance, Distance.COSINE)

    exists = await client.collection_exists(collection_name)
    if not exists:
        logger.info("creating_qdrant_collection", collection=collection_name, size=vector_size)
        await client.create_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(size=vector_size, distance=qdrant_dist),
        )
