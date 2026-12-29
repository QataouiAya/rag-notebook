"""Recherche hybride : vecteurs (dense) + mots-cles BM25, fusion RRF."""
import logging
import math
import os
import re
import unicodedata
from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import graph, vectors
from .models import Chunk, Document

MODE = os.getenv("RETRIEVAL", "hybrid")  # "dense" ou "hybrid", pour comparer
# En dessous de ce score dense, la question est consideree hors sujet (a calibrer)
MIN_SCORE = float(os.getenv("MIN_SCORE", "0.35"))
STOP = set("a au aux ce ces comme dans de des du elle en est et il la le les l d ou par pas pour qu que qui "
           "quel quelle se si son sa sur un une the of to is in and what how".split())


def tokens(text: str) -> list[str]:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return [w for w in re.findall(r"\w+", text) if w not in STOP]


def bm25(query: str, texts: dict[int, str], k1=1.5, b=0.75) -> list[int]:
    docs = {i: Counter(tokens(t)) for i, t in texts.items()}
    if not docs:
        return []
    mean = sum(sum(c.values()) for c in docs.values()) / len(docs) or 1
    scores = Counter()
    for term in set(tokens(query)):
        df = sum(term in c for c in docs.values())
        if not df:
            continue
        idf = math.log(1 + (len(docs) - df + 0.5) / (df + 0.5))
        for i, c in docs.items():
            if c[term]:
                norm = k1 * (1 - b + b * sum(c.values()) / mean)
                scores[i] += idf * c[term] * (k1 + 1) / (c[term] + norm)
    return [i for i, _ in scores.most_common(20)]


def rrf(*rankings: list[int], k: int = 60) -> list[int]:
    fused = Counter()
    for ranking in rankings:
        for rank, item in enumerate(ranking, 1):
            fused[item] += 1 / (k + rank)
    return [i for i, _ in fused.most_common()]


def retrieve(notebook_id: int, question: str, db: Session, top_k: int, use_graph: bool = True, mode: str | None = None) -> list[dict]:
    dense = vectors.search(notebook_id, question, 20)
    if not dense or dense[0][1] < MIN_SCORE:
        return []
    ids = [i for i, _ in dense]
    if (mode or MODE) == "hybrid":
        rows = db.execute(select(Chunk.id, Chunk.text).join(Document, Chunk.document_id == Document.id)
                          .where(Document.notebook_id == notebook_id)).all()
        ids = rrf(ids, bm25(question, dict(rows)))
    facts = {}
    if use_graph and graph.enabled():
        try:
            graph_ids, facts = graph.search(notebook_id, question)
            if graph_ids:
                ids = rrf(ids, graph_ids)
        except Exception:
            logging.warning("Neo4j indisponible : recherche sans le graphe")
    scores = dict(dense)
    sources = []
    for chunk_id in ids:
        chunk = db.get(Chunk, chunk_id)
        d = db.get(Document, chunk.document_id) if chunk else None
        if d and d.notebook_id == notebook_id:
            score = scores.get(chunk_id)
            sources.append({"n": len(sources) + 1, "filename": d.filename, "page": chunk.page, "chunk_id": chunk.id,
                            "score": None if score is None else round(score, 3), "text": chunk.text,
                            "facts": facts.get(chunk_id, [])[:4]})
        if len(sources) == top_k:
            break
    return sources
