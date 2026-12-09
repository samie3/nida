"""Knowledge documents: upload, extract text, chunk (embeddings come with step 1.5)."""

import os
import re
import uuid
from datetime import datetime

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.audit import audit
from app.config import get_settings
from app.deps import CanAdmin, CanView, TenantContext
from app.models import KnowledgeChunk, KnowledgeDoc
from app.schemas import ORM, clean
from app.services.extract import SUPPORTED, chunk_text, extract_text

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


class DocOut(ORM):
    id: uuid.UUID
    title: str
    filename: str
    content_type: str
    size_bytes: int
    status: str
    text_chars: int
    error: str | None
    created_at: datetime
    chunks: int = 0


class ChunkOut(ORM):
    idx: int
    content: str


class NoteIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    text: str = Field(min_length=1, max_length=200_000)


def _safe_name(name: str) -> str:
    base = os.path.basename(name or "file")
    return re.sub(r"[^\w.\-]+", "_", base)[:120] or "file"


def _store_chunks(ctx: TenantContext, doc: KnowledgeDoc, text: str) -> None:
    text = text.strip()
    doc.text_chars = len(text)
    if not text:
        doc.status, doc.error = "failed", "no_text_found"
        return
    for i, chunk in enumerate(chunk_text(text)):
        ctx.db.add(KnowledgeChunk(doc_id=doc.id, idx=i, content=chunk))
    doc.status = "extracted"


def _with_counts(ctx: TenantContext, docs: list[KnowledgeDoc]) -> list[DocOut]:
    from sqlalchemy import func

    counts = dict(
        ctx.db.execute(select(KnowledgeChunk.doc_id, func.count()).group_by(KnowledgeChunk.doc_id)).all()
    )
    return [
        DocOut(**DocOut.model_validate(d).model_dump(exclude={"chunks"}), chunks=counts.get(d.id, 0))
        for d in docs
    ]


@router.get("", response_model=list[DocOut])
def list_docs(ctx: TenantContext = CanView):
    docs = ctx.db.execute(select(KnowledgeDoc).order_by(KnowledgeDoc.created_at.desc())).scalars().all()
    return _with_counts(ctx, list(docs))


@router.post("", response_model=DocOut, status_code=201)
async def upload_doc(file: UploadFile = File(...), title: str = Form(""), ctx: TenantContext = CanAdmin):
    s = get_settings()
    data = await file.read(s.max_upload_mb * 1024 * 1024 + 1)
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "file_too_large")
    if not data:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "empty_file")
    filename = _safe_name(file.filename or "file")
    doc = KnowledgeDoc(
        id=uuid.uuid4(),
        title=clean(title) or os.path.splitext(filename)[0],
        filename=filename,
        content_type=(file.content_type or "")[:120],
        size_bytes=len(data),
    )
    # Files are stored per org; the name on disk never comes from the user.
    folder = os.path.join(s.upload_dir, str(ctx.org_id), "knowledge")
    os.makedirs(folder, exist_ok=True)
    doc.storage_path = os.path.join(folder, f"{doc.id}{os.path.splitext(filename)[1].lower()[:10]}")
    with open(doc.storage_path, "wb") as fh:
        fh.write(data)
    ctx.db.add(doc)
    ctx.db.flush()
    ext = os.path.splitext(filename)[1].lower()
    if ext not in SUPPORTED:
        doc.status = "unsupported"  # kept, but not searchable yet
    else:
        try:
            _store_chunks(ctx, doc, extract_text(filename, data))
        except Exception as exc:  # noqa: BLE001 - a bad file must not break the upload
            doc.status, doc.error = "failed", type(exc).__name__
    audit(ctx.db, ctx, "knowledge.uploaded", "knowledge_doc", doc.id, status=doc.status)
    ctx.db.commit()
    return _with_counts(ctx, [doc])[0]


@router.post("/note", response_model=DocOut, status_code=201)
def add_note(body: NoteIn, ctx: TenantContext = CanAdmin):
    """Paste text directly (FAQ, policy, script notes)."""
    doc = KnowledgeDoc(
        title=clean(body.title) or "Note",
        filename="",
        content_type="text/plain",
        size_bytes=len(body.text.encode()),
    )
    ctx.db.add(doc)
    ctx.db.flush()
    _store_chunks(ctx, doc, body.text)
    audit(ctx.db, ctx, "knowledge.note_added", "knowledge_doc", doc.id)
    ctx.db.commit()
    return _with_counts(ctx, [doc])[0]


@router.get("/{doc_id}/chunks", response_model=list[ChunkOut])
def doc_chunks(doc_id: uuid.UUID, ctx: TenantContext = CanView):
    if ctx.db.get(KnowledgeDoc, doc_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
    return (
        ctx.db.execute(
            select(KnowledgeChunk).where(KnowledgeChunk.doc_id == doc_id).order_by(KnowledgeChunk.idx)
        )
        .scalars()
        .all()
    )


@router.delete("/{doc_id}", status_code=204)
def delete_doc(doc_id: uuid.UUID, ctx: TenantContext = CanAdmin):
    doc = ctx.db.get(KnowledgeDoc, doc_id)
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
    ctx.db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.doc_id == doc_id))
    path = doc.storage_path
    ctx.db.delete(doc)
    audit(ctx.db, ctx, "knowledge.deleted", "knowledge_doc", doc_id)
    ctx.db.commit()
    if path and os.path.isfile(path):
        os.remove(path)
    return Response(status_code=204)
