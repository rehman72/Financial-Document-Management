from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.models.document import Document
from app.core.permissions import require_permission
from app.services.rag_service import rag_service

router = APIRouter(prefix="/rag", tags=["RAG"])


# ------------------------------------------------------------------ #
#  Request / Response schemas (RAG-specific, kept local)              #
# ------------------------------------------------------------------ #

class IndexRequest(BaseModel):
    document_id: int


class SearchRequest(BaseModel):
    query: str
    top_k: Optional[int] = None    # defaults to RERANK_TOP_N in settings


class ChunkResult(BaseModel):
    score: float
    text: str
    document_id: int
    chunk_index: Optional[int]
    title: Optional[str]
    company_name: Optional[str]
    document_type: Optional[str]


# ------------------------------------------------------------------ #
#  Endpoints                                                           #
# ------------------------------------------------------------------ #

@router.post("/index-document", status_code=status.HTTP_200_OK)
async def index_document(
    request: IndexRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("index_documents")),
):
    """
    Extract text from an uploaded document, generate embeddings, and store
    them in the vector database. Requires 'index_documents' permission.
    """
    document = db.query(Document).filter(Document.id == request.document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    metadata = {
        "title": document.title,
        "company_name": document.company_name,
        "document_type": document.document_type,
    }

    try:
        chunks_count = rag_service.index_document(
            document_id=document.id,
            file_path=document.file_path,
            metadata=metadata,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Indexing failed: {exc}")

    document.is_indexed = 1
    db.commit()

    return {
        "message": "Document indexed successfully",
        "document_id": document.id,
        "chunks_indexed": chunks_count,
    }


@router.delete("/remove-document/{document_id}", status_code=status.HTTP_200_OK)
async def remove_document_embeddings(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("delete")),
):
    """Remove all vector embeddings for a document. Requires 'delete' permission."""
    document = db.query(Document).filter(Document.id == document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    try:
        rag_service.remove_document(document_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Removal failed: {exc}")

    document.is_indexed = 0
    db.commit()

    return {"message": f"Embeddings for document {document_id} removed successfully"}


@router.post("/search")
async def semantic_search(
    request: SearchRequest,
    current_user: User = Depends(require_permission("read")),
):
    """
    Semantic search pipeline:
      query → embedding → vector search (top 20) → reranking → top 5 results.
    Requires 'read' permission.
    """
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    try:
        results = rag_service.search(query=request.query, final_k=request.top_k)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Search failed: {exc}")

    return {"query": request.query, "total_results": len(results), "results": results}


@router.get("/context/{document_id}")
async def get_document_context(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("read")),
):
    """
    Retrieve all indexed text chunks for a specific document.
    Useful for inspecting what was stored in the vector DB.
    """
    document = db.query(Document).filter(Document.id == document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    if not document.is_indexed:
        raise HTTPException(
            status_code=400,
            detail="Document has not been indexed yet. Call POST /rag/index-document first.",
        )

    try:
        chunks = rag_service.get_context(document_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to retrieve context: {exc}")

    return {
        "document_id": document_id,
        "title": document.title,
        "company_name": document.company_name,
        "total_chunks": len(chunks),
        "chunks": chunks,
    }
