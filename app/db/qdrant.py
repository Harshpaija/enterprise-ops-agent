import logging
import os
from typing import Any, Dict, List, Optional
from qdrant_client import QdrantClient
from qdrant_client.http import models
from fastembed import TextEmbedding

from app.config import settings

logger = logging.getLogger(__name__)

LOCAL_QDRANT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "qdrant_local_data")

_qdrant_client: Optional[QdrantClient] = None
_embedding_model: Optional[TextEmbedding] = None


def get_embedding_model() -> TextEmbedding:
    global _embedding_model
    if _embedding_model is None:
        _embedding_model = TextEmbedding(model_name=settings.EMBEDDING_MODEL)
    return _embedding_model


def get_qdrant_client() -> QdrantClient:
    global _qdrant_client
    if _qdrant_client is None:
        try:
            client = QdrantClient(url=settings.QDRANT_URL, timeout=2.0)
            client.get_collections()
            _qdrant_client = client
        except Exception as e:
            logger.warning(f"Could not connect to Qdrant at {settings.QDRANT_URL} ({e}), falling back to local persistent client at {LOCAL_QDRANT_PATH}.")
            _qdrant_client = QdrantClient(path=LOCAL_QDRANT_PATH)
    return _qdrant_client


def init_qdrant_collection(collection_name: Optional[str] = None, vector_size: int = 384) -> None:
    client = get_qdrant_client()
    target_coll = collection_name or settings.QDRANT_COLLECTION
    try:
        collections = client.get_collections().collections
        coll_names = [c.name for c in collections]
        if target_coll not in coll_names:
            client.create_collection(
                collection_name=target_coll,
                vectors_config=models.VectorParams(
                    size=vector_size,
                    distance=models.Distance.COSINE
                )
            )
            logger.info(f"Created Qdrant collection '{target_coll}' (size={vector_size}).")
    except Exception as e:
        logger.warning(f"Collection check or creation failed: {e}")


def upsert_documents(documents: List[Dict[str, Any]], collection_name: Optional[str] = None) -> int:
    if not documents:
        return 0

    client = get_qdrant_client()
    model = get_embedding_model()
    target_coll = collection_name or settings.QDRANT_COLLECTION

    init_qdrant_collection(target_coll)

    texts = [d["text"] for d in documents]
    embeddings = list(model.embed(texts))

    points = []
    for idx, (doc, vector) in enumerate(zip(documents, embeddings)):
        point_id = doc.get("id", idx + 1)
        points.append(
            models.PointStruct(
                id=point_id,
                vector=vector.tolist(),
                payload={
                    "text": doc["text"],
                    "source_doc": doc["source_doc"],
                    "vendor_name": doc["vendor_name"],
                    "page_number": doc["page_number"],
                    "chunk_index": doc.get("chunk_index", 0)
                }
            )
        )

    client.upsert(collection_name=target_coll, points=points)
    logger.info(f"Upserted {len(points)} documents into '{target_coll}'.")
    return len(points)


def search_contracts(
    query_text: str,
    top_k: int = 5,
    target_vendors: Optional[List[str]] = None,
    collection_name: Optional[str] = None
) -> List[Dict[str, Any]]:
    client = get_qdrant_client()
    model = get_embedding_model()
    target_coll = collection_name or settings.QDRANT_COLLECTION

    # Ensure collection exists
    init_qdrant_collection(target_coll)

    # Check if collection is empty, and auto-index if necessary
    try:
        count_res = client.count(collection_name=target_coll)
        if count_res.count == 0:
            from ingestion.index_docs import index_all_contracts
            index_all_contracts()
    except Exception:
        pass

    query_vector = list(model.embed([query_text]))[0].tolist()

    query_filter = None
    if target_vendors:
        conditions = [
            models.FieldCondition(
                key="vendor_name",
                match=models.MatchValue(value=vendor.strip())
            )
            for vendor in target_vendors if vendor.strip()
        ]
        if conditions:
            query_filter = models.Filter(should=conditions)

    try:
        response = client.query_points(
            collection_name=target_coll,
            query=query_vector,
            query_filter=query_filter,
            limit=top_k
        )
    except Exception as e:
        logger.warning(f"query_points failed ({e}), retrying without filter")
        response = client.query_points(
            collection_name=target_coll,
            query=query_vector,
            limit=top_k
        )

    results = []
    for point in response.points:
        payload = point.payload or {}
        results.append({
            "text": payload.get("text", ""),
            "source_doc": payload.get("source_doc", ""),
            "vendor_name": payload.get("vendor_name", ""),
            "page_number": payload.get("page_number", 1),
            "chunk_index": payload.get("chunk_index", 0),
            "score": round(float(point.score), 4) if point.score is not None else 0.0
        })

    return results


def check_qdrant_health() -> bool:
    try:
        client = get_qdrant_client()
        client.get_collections()
        return True
    except Exception as e:
        logger.warning(f"Qdrant health check failed: {e}")
        return False
