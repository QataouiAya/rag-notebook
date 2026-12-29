"""Embeddings (BGE-M3 via Ollama) et index Qdrant en mode local."""
import os
import threading
from pathlib import Path

from langchain_ollama import OllamaEmbeddings
from qdrant_client import QdrantClient, models

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
EMBED_MODEL = os.getenv("EMBED_MODEL", "bge-m3")
QDRANT_PATH = os.getenv("QDRANT_PATH", str(Path(__file__).resolve().parent.parent / "qdrant_data"))
COLLECTION, DIM, BATCH = "chunks", 1024, 8

_client = None
_lock = threading.RLock()  # le mode local n'est pas concu pour les acces simultanes


def embed(texts: list[str]) -> list[list[float]]:
    embeddings = OllamaEmbeddings(model=EMBED_MODEL, base_url=OLLAMA_URL, client_kwargs={"timeout": 900})
    vectors = []
    for i in range(0, len(texts), BATCH):
        vectors += embeddings.embed_documents(texts[i:i + BATCH])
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
