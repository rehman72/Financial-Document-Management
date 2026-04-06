from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from enum import Enum


class DocumentType(str, Enum):
    invoice = "invoice"
    report = "report"
    contract = "contract"


class DocumentResponse(BaseModel):
    id: int
    title: str
    company_name: str
    document_type: str
    original_filename: str
    uploaded_by: Optional[int]
    created_at: datetime
    is_indexed: int

    model_config = {"from_attributes": True}
