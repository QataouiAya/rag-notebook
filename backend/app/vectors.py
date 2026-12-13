"""Embeddings (BGE-M3 via Ollama) et index Qdrant en mode local."""
import os
import threading
from pathlib import Path

import httpx
from qdrant_client import QdrantClient, models

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
EMBED_MODEL = os.getenv("EMBED_MODEL", "bge-m3")
QDRANT_PATH = os.getenv("QDRANT_PATH", str(Path(__file__).resolve().parent.parent / "qdrant_data"))
COLLECTION, DIM, BATCH = "chunks", 1024, 8

_client = None
_lock = threading.RLock()  # le mode local n'est pas concu pour les acces simultanes


def embed(texts: list[str]) -> list[list[float]]:
    vectors = []
    for i in range(0, len(texts), BATCH):
        r = httpx.post(f"{OLLAMA_URL}/api/embed",
                       json={"model": EMBED_MODEL, "input": texts[i:i + BATCH]}, timeout=900)
        r.raise_for_status()
        vectors += r.json()["embeddings"]
    return vectors


def client() -> QdrantClient:
    global _client
    with _lock:
        if _client is None:
            if QDRANT_PATH == ":memory:":
                _client = QdrantClient(":memory:")
            else:
                _client = QdrantClient(path=QDRANT_PATH, force_disable_check_same_thread=True)
            if not _client.collection_exists(COLLECTION):
                _client.create_collection(
                    COLLECTION,
                    vectors_config=models.VectorParams(size=DIM, distance=models.Distance.COSINE))
        return _client


def _match(key: str, value: int) -> models.Filter:
    return models.Filter(must=[models.FieldCondition(key=key, match=models.MatchValue(value=value))])


def upsert(ids: list[int], vectors: list[list[float]], notebook_id: int, document_id: int):
    payload = {"notebook_id": notebook_id, "document_id": document_id}
    points = [models.PointStruct(id=i, vector=v, payload=payload) for i, v in zip(ids, vectors)]
    with _lock:
        client().upsert(COLLECTION, points=points)


def delete_document(document_id: int):
    with _lock:
        client().delete(COLLECTION, points_selector=_match("document_id", document_id))


def search(notebook_id: int, query: str, k: int) -> list[tuple[int, float]]:
    vector = embed([query])[0]
    with _lock:
        hits = client().query_points(COLLECTION, query=vector, limit=k,
                                     query_filter=_match("notebook_id", notebook_id)).points
    return [(h.id, h.score) for h in hits]
