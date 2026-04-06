from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite:///./financial_docs.db"
    SECRET_KEY: str = "CHANGE_THIS_IN_PRODUCTION_USE_AT_LEAST_32_CHARS_SECRET_KEY"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    UPLOAD_DIR: str = "uploads"
    QDRANT_STORAGE_PATH: str = "./qdrant_storage"
    COLLECTION_NAME: str = "financial_documents"

    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
    RERANKER_MODEL: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    VECTOR_SEARCH_TOP_K: int = 20
    RERANK_TOP_N: int = 5

    class Config:
        env_file = ".env"


settings = Settings()
