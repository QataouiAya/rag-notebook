import uuid
import zipfile
from io import BytesIO
from pathlib import Path

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from . import graph, vectors
from .auth import current_user
from .db import get_db
from .models import Chunk, Document, Notebook, User
from .processing import process

router = APIRouter(prefix="/api")
STORAGE = Path(__file__).resolve().parent.parent / "storage"
MAX_SIZE = 20 * 1024 * 1024  # 20 Mo
ALLOWED = {".pdf", ".docx", ".txt", ".md"}


def owned(notebook_id: int, user: User, db: Session) -> Notebook:
    n = db.get(Notebook, notebook_id)
    if not n or n.user_id != user.id:
        raise HTTPException(404, "Notebook introuvable")
    return n


def owned_document(document_id: int, user: User, db: Session) -> Document:
    d = db.get(Document, document_id)
    if not d:
        raise HTTPException(404, "Document introuvable")
    owned(d.notebook_id, user, db)
    return d


def public(d: Document):
    return {"id": d.id, "notebook_id": d.notebook_id, "filename": d.filename,
            "size": d.size, "status": d.status, "created_at": d.created_at}


def valid_content(ext: str, data: bytes) -> bool:
    """Verifie que le contenu correspond a l'extension annoncee."""
    if ext == ".pdf":
        return data.startswith(b"%PDF-")
    if ext == ".docx":
        try:
            return "word/document.xml" in zipfile.ZipFile(BytesIO(data)).namelist()
        except zipfile.BadZipFile:
            return False
    try:
        data.decode("utf-8")
        return b"\x00" not in data
    except UnicodeDecodeError:
        return False


@router.post("/notebooks/{notebook_id}/documents", status_code=201)
def upload(notebook_id: int, file: UploadFile, tasks: BackgroundTasks, user: User = Depends(current_user), db: Session = Depends(get_db)):
    owned(notebook_id, user, db)
    name = Path(file.filename or "").name[-255:]
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED:
        raise HTTPException(415, "Formats acceptés : PDF, DOCX, TXT, MD")
    data = file.file.read(MAX_SIZE + 1)
    if len(data) > MAX_SIZE:
        raise HTTPException(413, "Fichier trop volumineux (20 Mo maximum)")
    if not data or not valid_content(ext, data):
        raise HTTPException(400, "Fichier vide ou contenu invalide (TXT/MD en UTF-8)")
    folder = STORAGE / str(user.id)
    folder.mkdir(parents=True, exist_ok=True)
    stored = f"{uuid.uuid4().hex}{ext}"  # jamais le nom fourni par le client
    (folder / stored).write_bytes(data)
    d = Document(notebook_id=notebook_id, filename=name, stored_name=stored,
                 size=len(data), status="en_attente")
    db.add(d)
    db.commit()
    tasks.add_task(process, d.id, folder / stored)
    return public(d)


@router.get("/notebooks/{notebook_id}/documents")
def list_documents(notebook_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    owned(notebook_id, user, db)
    rows = db.scalars(select(Document).where(Document.notebook_id == notebook_id))
    return [public(d) for d in rows]


@router.get("/documents/{document_id}/status")
def status(document_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"id": document_id, "status": owned_document(document_id, user, db).status}


def remove(d: Document, user_id: int, db: Session):
    (STORAGE / str(user_id) / d.stored_name).unlink(missing_ok=True)
    db.execute(delete(Chunk).where(Chunk.document_id == d.id))
    vectors.delete_document(d.id)
    graph.delete_document(d.id)
    db.delete(d)


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(document_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    remove(owned_document(document_id, user, db), user.id, db)
    db.commit()


@router.post("/documents/{document_id}/process", status_code=202)
def reprocess(document_id: int, tasks: BackgroundTasks, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = owned_document(document_id, user, db)
    tasks.add_task(process, d.id, STORAGE / str(user.id) / d.stored_name)
    return {"id": d.id, "message": "Traitement lancé"}


@router.get("/documents/{document_id}/chunks")
def list_chunks(document_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = owned_document(document_id, user, db)
    rows = db.scalars(select(Chunk).where(Chunk.document_id == d.id).order_by(Chunk.position))
    return [{"id": c.id, "position": c.position, "page": c.page, "text": c.text} for c in rows]


class SearchIn(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    k: int = Field(default=5, ge=1, le=20)


@router.post("/notebooks/{notebook_id}/search")
def semantic_search(notebook_id: int, data: SearchIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    owned(notebook_id, user, db)
    try:
        hits = vectors.search(notebook_id, data.query, data.k)
    except httpx.HTTPError:
        raise HTTPException(503, "Ollama est indisponible : démarrez-le puis réessayez")
    results = []
    for chunk_id, score in hits:
        chunk = db.get(Chunk, chunk_id)
        d = db.get(Document, chunk.document_id) if chunk else None
        if d and d.notebook_id == notebook_id:
            results.append({"score": round(score, 3), "document_id": d.id, "filename": d.filename,
                            "page": chunk.page, "chunk_id": chunk.id, "text": chunk.text})
    return results
