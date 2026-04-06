import os
import uuid
from typing import List, Optional, Tuple

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    VectorParams,
    PointStruct,
    Filter,
    FieldCondition,
    MatchValue,
    FilterSelector,
)
from sentence_transformers import SentenceTransformer, CrossEncoder
from langchain_text_splitters import RecursiveCharacterTextSplitter

import PyPDF2
import docx

from app.config import settings


class RAGService:
    """
    Lazy-initialised RAG service.

    Heavy resources (embedding model, reranker, Qdrant client) are loaded the
    first time they are accessed, so the server starts quickly.
    """

    def __init__(self):
        self._embedding_model: Optional[SentenceTransformer] = None
        self._reranker: Optional[CrossEncoder] = None
        self._qdrant: Optional[QdrantClient] = None

    # ------------------------------------------------------------------ #
    #  Lazy properties                                                     #
    # ------------------------------------------------------------------ #

    @property
    def embedding_model(self) -> SentenceTransformer:
        if self._embedding_model is None:
            self._embedding_model = SentenceTransformer(settings.EMBEDDING_MODEL)
        return self._embedding_model

    @property
    def reranker(self) -> CrossEncoder:
        if self._reranker is None:
            self._reranker = CrossEncoder(settings.RERANKER_MODEL)
        return self._reranker

    @property
    def qdrant(self) -> QdrantClient:
        if self._qdrant is None:
            os.makedirs(settings.QDRANT_STORAGE_PATH, exist_ok=True)
            self._qdrant = QdrantClient(path=settings.QDRANT_STORAGE_PATH)
            self._ensure_collection()
        return self._qdrant

    # ------------------------------------------------------------------ #
    #  Internal helpers                                                    #
    # ------------------------------------------------------------------ #

    def _ensure_collection(self) -> None:
        existing = [c.name for c in self._qdrant.get_collections().collections]
        if settings.COLLECTION_NAME not in existing:
            dim = self.embedding_model.get_sentence_embedding_dimension()
            self._qdrant.create_collection(
                collection_name=settings.COLLECTION_NAME,
                vectors_config=VectorParams(size=dim, distance=Distance.COSINE),
            )

    def _extract_text(self, file_path: str) -> str:
        ext = os.path.splitext(file_path)[1].lower()
        if ext == ".pdf":
            return self._extract_pdf(file_path)
        if ext in (".docx", ".doc"):
            return self._extract_docx(file_path)
        # Plain text / fallback
        with open(file_path, "r", encoding="utf-8", errors="ignore") as fh:
            return fh.read()

    @staticmethod
    def _extract_pdf(file_path: str) -> str:
        pages = []
        with open(file_path, "rb") as fh:
            reader = PyPDF2.PdfReader(fh)
            for page in reader.pages:
                pages.append(page.extract_text() or "")
        return "\n".join(pages)

    @staticmethod
    def _extract_docx(file_path: str) -> str:
        doc = docx.Document(file_path)
        return "\n".join(para.text for para in doc.paragraphs)

    def _chunk_text(self, text: str) -> List[str]:
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=500,
            chunk_overlap=50,
            separators=["\n\n", "\n", ". ", " ", ""],
        )
        return [c for c in splitter.split_text(text) if c.strip()]

    # ------------------------------------------------------------------ #
    #  Public API                                                          #
    # ------------------------------------------------------------------ #

    def index_document(self, document_id: int, file_path: str, metadata: dict) -> int:
        """
        Extract text → chunk → embed → store in Qdrant.
        Returns the number of chunks indexed.
        """
        text = self._extract_text(file_path)
        chunks = self._chunk_text(text)
        if not chunks:
            return 0

        embeddings = self.embedding_model.encode(chunks, show_progress_bar=False)

        points = [
            PointStruct(
                id=str(uuid.uuid4()),
                vector=emb.tolist(),
                payload={
                    "document_id": document_id,
                    "chunk_index": i,
                    "text": chunk,
                    **metadata,
                },
            )
            for i, (chunk, emb) in enumerate(zip(chunks, embeddings))
        ]

        self.qdrant.upsert(collection_name=settings.COLLECTION_NAME, points=points)
        return len(chunks)

    def remove_document(self, document_id: int) -> None:
        """Delete all Qdrant points belonging to this document."""
        self.qdrant.delete(
            collection_name=settings.COLLECTION_NAME,
            points_selector=FilterSelector(
                filter=Filter(
                    must=[
                        FieldCondition(
                            key="document_id",
                            match=MatchValue(value=document_id),
                        )
                    ]
                )
            ),
        )

    def search(
        self,
        query: str,
        top_k: int = None,
        final_k: int = None,
    ) -> List[dict]:
        """
        Full RAG retrieval pipeline:
          1. Embed query
          2. ANN search in Qdrant (top_k candidates)
          3. Cross-encoder reranking
          4. Return final_k most relevant chunks
        """
        top_k = top_k or settings.VECTOR_SEARCH_TOP_K
        final_k = final_k or settings.RERANK_TOP_N

        query_vec = self.embedding_model.encode(query, show_progress_bar=False)

        response = self.qdrant.query_points(
            collection_name=settings.COLLECTION_NAME,
            query=query_vec.tolist(),
            limit=top_k,
        )
        candidates = response.points
        if not candidates:
            return []

        # Rerank with cross-encoder
        texts = [r.payload["text"] for r in candidates]
        pairs = [[query, t] for t in texts]
        scores = self.reranker.predict(pairs)

        ranked = sorted(zip(scores, candidates), key=lambda x: x[0], reverse=True)
        top = ranked[:final_k]

        return [
            {
                "score": float(score),
                "text": result.payload["text"],
                "document_id": result.payload["document_id"],
                "chunk_index": result.payload.get("chunk_index"),
                "title": result.payload.get("title"),
                "company_name": result.payload.get("company_name"),
                "document_type": result.payload.get("document_type"),
            }
            for score, result in top
        ]

    def get_context(self, document_id: int) -> List[dict]:
        """Return all indexed chunks for a document, sorted by chunk index."""
        records, _ = self.qdrant.scroll(
            collection_name=settings.COLLECTION_NAME,
            scroll_filter=Filter(
                must=[
                    FieldCondition(
                        key="document_id",
                        match=MatchValue(value=document_id),
                    )
                ]
            ),
            limit=1000,
            with_payload=True,
            with_vectors=False,
        )
        sorted_records = sorted(records, key=lambda r: r.payload.get("chunk_index", 0))
        return [
            {
                "chunk_index": r.payload.get("chunk_index"),
                "text": r.payload.get("text"),
            }
            for r in sorted_records
        ]


# Module-level singleton — shared across all requests
rag_service = RAGService()
