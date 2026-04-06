from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from app.database import Base


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(500), nullable=False)
    company_name = Column(String(255), nullable=False)
    document_type = Column(String(50), nullable=False)     # invoice | report | contract
    file_path = Column(String(500), nullable=False)         # path on disk (UUID-named)
    original_filename = Column(String(500), nullable=False) # original user-supplied name
    uploaded_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    is_indexed = Column(Integer, default=0)                 # 0 = not indexed, 1 = indexed

    uploader = relationship("User", back_populates="documents")
