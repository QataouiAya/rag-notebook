import logging
import threading

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import graph
from .auth import current_user
from .db import SessionLocal, get_db
from .documents import owned, owned_document
from .models import Chunk, User

router = APIRouter(prefix="/api")
progress: dict[int, dict] = {}
_one_at_a_time = threading.Lock()


def build(document_id: int, notebook_id: int, limit: int):
    state = progress[document_id]
    with _one_at_a_time:
        try:
            with SessionLocal() as db:
                rows = db.execute(select(Chunk.id, Chunk.page, Chunk.text)
                                  .where(Chunk.document_id == document_id).order_by(Chunk.position)).all()
            done = graph.done_chunks(document_id)
            todo = [r for r in rows if r.id not in done]
            todo = todo[:limit] if limit else todo
            state.update(state="en_cours", total=len(todo))
            for r in todo:
                entities, relations = graph.extract(r.text)
                graph.save(notebook_id, document_id, r.id, r.page, entities, relations)
                state["done"] += 1
                state["entities"] += len(entities)
                state["relations"] += len(relations)
                logging.warning("Graphe %s : %s/%s", document_id, state["done"], state["total"])
            state["state"] = "termine"
        except Exception as e:
            logging.exception("Construction du graphe impossible")
            state.update(state="erreur", message=type(e).__name__)


@router.post("/documents/{document_id}/graph", status_code=202)
def start(document_id: int, tasks: BackgroundTasks, limit: int = Query(0, ge=0),
          user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = owned_document(document_id, user, db)
    if d.status != "pret":
        raise HTTPException(409, "Le document doit d'abord être indexé")
    if not graph.enabled():
        raise HTTPException(503, "NEO4J_PASSWORD manquant dans .env")
    if progress.get(document_id, {}).get("state") in ("en_attente", "en_cours"):
        raise HTTPException(409, "Construction déjà en cours")
    progress[document_id] = {"state": "en_attente", "done": 0, "total": 0, "entities": 0, "relations": 0}
    tasks.add_task(build, d.id, d.notebook_id, limit)
    return {"message": "Construction du graphe lancée"}


@router.get("/documents/{document_id}/graph/status")
def status(document_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    owned_document(document_id, user, db)
    return progress.get(document_id, {"state": "non_lance"})


@router.get("/notebooks/{notebook_id}/graph")
def show(notebook_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    owned(notebook_id, user, db)
    try:
        return graph.notebook_graph(notebook_id)
    except Exception:
        raise HTTPException(503, "Neo4j indisponible : démarrez l'instance rag-graph")


@router.get("/chunks/{chunk_id}")
def chunk(chunk_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = db.get(Chunk, chunk_id)
    if not c:
        raise HTTPException(404, "Passage introuvable")
    d = owned_document(c.document_id, user, db)
    return {"filename": d.filename, "page": c.page, "text": c.text}
