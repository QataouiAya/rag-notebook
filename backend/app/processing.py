"""Extraction du texte et decoupage en chunks."""
import logging
import re
from collections import Counter
from pathlib import Path

from docx import Document as Docx
from pypdf import PdfReader
from sqlalchemy import delete

from . import graph, vectors
from .db import SessionLocal
from .models import Chunk, Document

SIZE, OVERLAP = 1000, 150  # en caracteres


def clean(text: str) -> str:
    text = text.replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def extract(path: Path) -> list[tuple[int | None, str]]:
    """Retourne des couples (page, texte). Seuls les PDF ont des pages."""
    ext = path.suffix.lower()
    if ext == ".pdf":
        pages = [page.extract_text() or "" for page in PdfReader(path).pages]
        return list(enumerate(strip_repeated(pages), 1))
    if ext == ".docx":
        doc = Docx(path)
        parts = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            parts += [" | ".join(c.text for c in row.cells) for row in table.rows]
        return [(None, "\n".join(parts))]
    return [(None, path.read_text(encoding="utf-8-sig"))]


def strip_repeated(pages: list[str]) -> list[str]:
    """Retire les en-tetes et pieds de page repetes (les numeros sont ignores)."""
    lines = [[x for x in p.splitlines() if x.strip()] for p in pages]
    key = lambda x: re.sub(r"\d+", "#", " ".join(x.split()))
    seen = Counter(k for ls in lines for k in {key(x) for x in ls[:2] + ls[-2:]})
    limit = max(3, len(pages) // 2 + 1)
    return ["\n".join(x for i, x in enumerate(ls)
                      if not ((i < 2 or i >= len(ls) - 2) and seen[key(x)] >= limit)) for ls in lines]


def split(text: str) -> list[str]:
    """Coupe de preference sur un paragraphe, une ligne, une phrase ou un mot."""
    chunks, start = [], 0
    while start < len(text):
        end = min(start + SIZE, len(text))
        if end < len(text):
            for sep in ("\n\n", "\n", ". ", "؟ ", " "):
                cut = text.rfind(sep, start + SIZE // 2, end)
                if cut != -1:
                    end = cut + len(sep)
                    break
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end == len(text):
            break
        start = end - OVERLAP
        space = text.find(" ", start, end)  # ne pas commencer au milieu d'un mot
        if space != -1:
            start = space + 1
    return chunks


def process(document_id: int, path: Path):
    with SessionLocal() as db:
        d = db.get(Document, document_id)
        if not d:
            return
        d.status = "traitement"
        db.commit()
        try:
            pieces = [(page, c) for page, text in extract(path) for c in split(clean(text))]
            if not pieces:
                raise ValueError("Aucun texte (PDF scanné ?)")
            # Calcul long : fait avant toute ecriture pour ne pas verrouiller la base
            embeddings = vectors.embed([c for _, c in pieces])
            db.refresh(d)
            db.execute(delete(Chunk).where(Chunk.document_id == d.id))
            rows = [Chunk(document_id=d.id, position=i, page=page, text=c)
                    for i, (page, c) in enumerate(pieces)]
            db.add_all(rows)
            db.flush()
            vectors.delete_document(d.id)
            graph.delete_document(d.id)  # les chunks changent
            vectors.upsert([r.id for r in rows], embeddings, d.notebook_id, d.id)
            d.status = "pret"
            db.commit()
        except Exception:
            logging.exception("Echec du traitement du document %s", document_id)
            db.rollback()
            d = db.get(Document, document_id)
            if d:
                d.status = "erreur"
                db.commit()
