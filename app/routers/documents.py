import os
import uuid
import shutil
from typing import List, Optional

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
    UploadFile,
    File,
    Form,
    Query,
)
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.models.document import Document
from app.schemas.document import DocumentResponse, DocumentType
from app.core.security import get_current_user
from app.core.permissions import require_permission, get_user_permissions
from app.config import settings
from app.services.rag_service import rag_service

router = APIRouter(prefix="/documents", tags=["Documents"])

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".doc", ".txt"}


def _check_document_access(user: User, document: Document) -> bool:
    """
    Returns True if the user is allowed to read this document.
    - 'read'             → access to all documents
    - 'read_own_company' → access only to documents matching the user's company
    """
    perms = get_user_permissions(user)
    if "read" in perms:
        return True
    if (
        "read_own_company" in perms
        and user.company_name
        and user.company_name == document.company_name
    ):
        return True
    return False


# NOTE: /search must be declared BEFORE /{document_id} to avoid route shadowing.

@router.get("/search", response_model=List[DocumentResponse])
async def search_documents(
    title: Optional[str] = Query(None, description="Filter by title (partial match)"),
    company_name: Optional[str] = Query(None, description="Filter by company name"),
    document_type: Optional[str] = Query(None, description="Filter by type: invoice|report|contract"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("read")),
):
    """Search documents by metadata fields."""
    query = db.query(Document)
    if title:
        query = query.filter(Document.title.ilike(f"%{title}%"))
    if company_name:
        query = query.filter(Document.company_name.ilike(f"%{company_name}%"))
    if document_type:
        query = query.filter(Document.document_type == document_type)
    return query.all()


@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    title: str = Form(...),
    company_name: str = Form(...),
    document_type: DocumentType = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("write")),
):
    """Upload a new financial document (PDF, DOCX, or TXT)."""
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"File type '{ext}' not allowed. Supported: {', '.join(ALLOWED_EXTENSIONS)}",
        )

    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

    # Use UUID filename to prevent collisions and path-traversal
    safe_name = f"{uuid.uuid4()}{ext}"
    file_path = os.path.join(settings.UPLOAD_DIR, safe_name)

    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    # Sanitise original filename (strip any directory components)
    original_filename = os.path.basename(file.filename or "unknown")

    document = Document(
        title=title,
        company_name=company_name,
        document_type=document_type.value,
        file_path=file_path,
        original_filename=original_filename,
        uploaded_by=current_user.id,
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


@router.get("", response_model=List[DocumentResponse])
async def get_documents(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Retrieve all accessible documents.
    Clients with only 'read_own_company' see their own company's documents only.
    """
    perms = get_user_permissions(current_user)
    if "read" not in perms and "read_own_company" not in perms:
        raise HTTPException(status_code=403, detail="Read permission required")

    query = db.query(Document)
    if "read" not in perms and "read_own_company" in perms:
        query = query.filter(Document.company_name == current_user.company_name)

    return query.offset(skip).limit(limit).all()


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve details of a single document."""
    document = db.query(Document).filter(Document.id == document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    if not _check_document_access(current_user, document):
        raise HTTPException(status_code=403, detail="Access denied")
    return document


@router.delete("/{document_id}", status_code=status.HTTP_200_OK)
async def delete_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("delete")),
):
    """Delete a document, its file on disk, and its vector embeddings."""
    document = db.query(Document).filter(Document.id == document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    # Remove embeddings if indexed
    if document.is_indexed:
        try:
            rag_service.remove_document(document_id)
        except Exception:
            pass  # Best-effort — don't block deletion

    # Remove file from disk
    if os.path.exists(document.file_path):
        os.remove(document.file_path)

    db.delete(document)
    db.commit()
    return {"message": f"Document {document_id} deleted successfully"}
