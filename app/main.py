import json
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import engine, Base

# Import models so SQLAlchemy registers them with Base before create_all
from app.models.user import User, Role  # noqa: F401
from app.models.document import Document  # noqa: F401

from app.routers import auth, documents, roles, users, rag


# ------------------------------------------------------------------ #
#  Default roles and their permissions                                #
# ------------------------------------------------------------------ #
DEFAULT_ROLES: dict[str, list[str]] = {
    "admin": ["read", "write", "delete", "manage_roles", "manage_users", "index_documents"],
    "financial_analyst": ["read", "write", "index_documents"],
    "auditor": ["read"],
    "client": ["read", "read_own_company"],
}


def _seed_database() -> None:
    """Create default roles and an admin user on first run."""
    from app.database import SessionLocal
    from app.core.security import get_password_hash

    db = SessionLocal()
    try:
        # Seed default roles
        for role_name, perms in DEFAULT_ROLES.items():
            if not db.query(Role).filter(Role.name == role_name).first():
                db.add(Role(name=role_name, permissions=json.dumps(perms)))
        db.commit()

        # Create default admin user if the users table is empty
        if db.query(User).count() == 0:
            admin_role = db.query(Role).filter(Role.name == "admin").first()
            admin_user = User(
                username="admin",
                email="admin@example.com",
                hashed_password=get_password_hash("admin123"),
                company_name="System",
            )
            if admin_role:
                admin_user.roles.append(admin_role)
            db.add(admin_user)
            db.commit()
            print("=" * 55)
            print("  Default admin created:")
            print("    username : admin")
            print("    password : admin123")
            print("  Change the password in production!")
            print("=" * 55)
    finally:
        db.close()


# ------------------------------------------------------------------ #
#  Application lifespan                                               #
# ------------------------------------------------------------------ #

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    Base.metadata.create_all(bind=engine)
    _seed_database()
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    yield
    # Shutdown (nothing to clean up)


# ------------------------------------------------------------------ #
#  FastAPI application                                                #
# ------------------------------------------------------------------ #

app = FastAPI(
    title="Financial Document Management API",
    description=(
        "AI-powered system for storing, managing, and semantically searching "
        "financial documents (reports, invoices, contracts). "
        "Uses JWT authentication, RBAC, and a RAG pipeline backed by Qdrant."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register all routers
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(roles.router)
app.include_router(users.router)
app.include_router(rag.router)


@app.get("/", tags=["Health"])
async def root():
    return {
        "service": "Financial Document Management API",
        "version": "1.0.0",
        "docs": "/docs",
        "redoc": "/redoc",
    }


@app.get("/health", tags=["Health"])
async def health():
    return {"status": "healthy"}
