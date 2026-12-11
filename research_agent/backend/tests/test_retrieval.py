"""
Tests for Qdrant Retrieval Pipeline.
"""
import pytest
from app.retrieval.qdrant import get_qdrant_client, ensure_collection
from app.retrieval.repository import VectorRepository
from app.retrieval.eval import calculate_recall_at_k, calculate_mrr, calculate_ndcg

# Dummy embedding provider for fast testing without loading heavy ML models
class DummyEmbeddingProvider:
    @property
    def vector_size(self): return 4
    
    @property
    def distance_metric(self): return "Cosine"
    
    async def embed_query(self, text: str) -> list[float]:
        # Return deterministic mock vector based on length for easy assertions
        return [float(len(text)), 0.1, 0.2, 0.3]
        
    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[float(len(t)), 0.1, 0.2, 0.3] for t in texts]


@pytest.fixture
async def vector_repo():
    client = await get_qdrant_client(":memory:")
    provider = DummyEmbeddingProvider()
    collection = "test_collection"
    await ensure_collection(client, collection, provider.vector_size, provider.distance_metric)
    return VectorRepository(client, collection, provider)


@pytest.mark.asyncio
async def test_qdrant_index_and_search(vector_repo: VectorRepository):
    chunks = [
        {
            "text": "Artificial Intelligence is fascinating.",
            "research_id": "r1",
            "document_id": "d1",
            "source_id": "url1",
            "chunk_id": "c1",
            "source_type": "web"
        },
        {
            "text": "Agentic AI performs autonomous tasks.",
            "research_id": "r1",
            "document_id": "d1",
            "source_id": "url1",
            "chunk_id": "c2",
            "source_type": "web"
        },
        {
            "text": "Another unrelated document.",
            "research_id": "r2",  # Different research ID
            "document_id": "d2",
            "source_id": "url2",
            "chunk_id": "c3",
            "source_type": "pdf"
        }
    ]
    
    await vector_repo.index_document(chunks)
    
    # 1. Search without filters
    results = await vector_repo.search_similar("AI", top_k=5)
    assert len(results) == 3
    
    # 2. Search with exact metadata filter
    filtered_results = await vector_repo.search_similar("AI", top_k=5, filters={"research_id": "r1"})
    assert len(filtered_results) == 2
    for r in filtered_results:
        assert r.metadata.research_id == "r1"
        assert r.text in ["Artificial Intelligence is fascinating.", "Agentic AI performs autonomous tasks."]


@pytest.mark.asyncio
async def test_delete_research_vectors(vector_repo: VectorRepository):
    chunks = [
        {"text": "A", "research_id": "r1", "document_id": "d1", "source_id": "s1", "chunk_id": "c1"},
        {"text": "B", "research_id": "r2", "document_id": "d2", "source_id": "s2", "chunk_id": "c2"}
    ]
    await vector_repo.index_document(chunks)
    
    await vector_repo.delete_research_vectors("r1")
    
    r1_results = await vector_repo.search_similar("A", filters={"research_id": "r1"})
    assert len(r1_results) == 0
    
    r2_results = await vector_repo.search_similar("B", filters={"research_id": "r2"})
    assert len(r2_results) == 1


def test_eval_metrics():
    retrieved = ["docA", "docB", "docC", "docD"]
    relevant = {"docB", "docC"}
    
    # Recall@2: top 2 are docA, docB. docB is relevant (1/2 relevant found)
    assert calculate_recall_at_k(retrieved, relevant, 2) == 0.5
    
    # MRR: first relevant is at rank 2 (docB) -> 1/2 = 0.5
    assert calculate_mrr(retrieved, relevant) == 0.5
    
    # nDCG@2: 
    # retrieved @2: [docA, docB]
    # dcg = 1/log2(2+1) = 1/1.58 = 0.6309
    # idcg (ideal is 2 relevant) = 1/log2(1+1) + 1/log2(2+1) = 1 + 0.6309 = 1.6309
    # ndcg = 0.6309 / 1.6309 = 0.3868
    ndcg = calculate_ndcg(retrieved, relevant, 2)
    assert round(ndcg, 4) == 0.3869  # Using accurate math.log2 math
