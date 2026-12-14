from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .db import Base, engine, get_db
from .auth import current_user, hasher, make_token, verify
from .chat import router as chat_router
from .documents import owned, remove, router as documents_router
from .graph_api import router as graph_router
from .studio import router as studio_router
from .models import Document, Message, Notebook, User

Base.metadata.create_all(engine)
app = FastAPI(title="RAG & GraphRAG")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000"],
                   allow_methods=["*"], allow_headers=["Authorization", "Content-Type"])
app.include_router(documents_router)
app.include_router(chat_router)
app.include_router(graph_router)
app.include_router(studio_router)


class Register(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class NotebookIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)


def public(n: Notebook):
    return {"id": n.id, "title": n.title, "created_at": n.created_at}


@app.post("/api/auth/register", status_code=201)
def register(data: Register, db: Session = Depends(get_db)):
    email = data.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "Email déjà utilisé")
    user = User(email=email, password_hash=hasher.hash(data.password))
    db.add(user)
    db.commit()
    return {"id": user.id, "email": user.email}


@app.post("/api/auth/login")
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == form.username.lower()))
    if not user or not verify(form.password, user.password_hash):
        raise HTTPException(401, "Identifiants incorrects")
    return {"access_token": make_token(user.id), "token_type": "bearer"}


@app.get("/api/notebooks")
def list_notebooks(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Notebook).where(Notebook.user_id == user.id))
    return [public(n) for n in rows]


@app.post("/api/notebooks", status_code=201)
def create_notebook(data: NotebookIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    n = Notebook(user_id=user.id, title=data.title)
    db.add(n)
    db.commit()
    return public(n)


@app.patch("/api/notebooks/{notebook_id}")
def rename_notebook(notebook_id: int, data: NotebookIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    n = owned(notebook_id, user, db)
    n.title = data.title
    db.commit()
    return public(n)


@app.delete("/api/notebooks/{notebook_id}", status_code=204)
def delete_notebook(notebook_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    n = owned(notebook_id, user, db)
    for d in db.scalars(select(Document).where(Document.notebook_id == n.id)):
        remove(d, user.id, db)
    db.execute(delete(Message).where(Message.notebook_id == n.id))
    db.flush()
    db.delete(n)
    db.commit()
