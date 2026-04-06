# Financial Document Management API

A **FastAPI** application for managing financial documents with AI-powered semantic search. Built with:

- **FastAPI** — REST API framework  
- **SQLAlchemy + SQLite** — relational database for metadata  
- **JWT** — stateless authentication  
- **RBAC** — role-based access control  
- **Qdrant** (local file mode) — vector database for embeddings  
- **sentence-transformers** — `all-MiniLM-L6-v2` for embeddings, `cross-encoder/ms-marco-MiniLM-L-6-v2` for reranking  
- **LangChain text splitters** — semantic document chunking  
- **PyPDF2 / python-docx** — text extraction from PDF and DOCX files  

---

## Project Structure

```
app/
├── main.py              # FastAPI app + startup seeding
├── config.py            # Settings (Pydantic BaseSettings)
├── database.py          # SQLAlchemy engine + session
├── models/
│   ├── user.py          # User, Role models
│   └── document.py      # Document model
├── schemas/
│   ├── auth.py          # Register / token schemas
│   ├── document.py      # Document schemas + DocumentType enum
│   └── role.py          # Role create / response schemas
├── core/
│   ├── security.py      # JWT helpers, password hashing, get_current_user
│   └── permissions.py   # get_user_permissions, require_permission
├── services/
│   └── rag_service.py   # RAGService: index, search, rerank, context
└── routers/
    ├── auth.py          # POST /auth/register, /auth/login
    ├── documents.py     # CRUD + metadata search
    ├── roles.py         # Create role, assign role to user
    ├── users.py         # Get user roles/permissions
    └── rag.py           # Index, remove, search, context
```

---

## Quick Start

### 1. Create and activate a virtual environment

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# macOS / Linux
source venv/bin/activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

> **Note:** `sentence-transformers` downloads model weights (~90 MB) on first use.

### 3. Configure environment (optional)

```bash
cp .env.example .env
# Edit .env and set a strong SECRET_KEY for production
```

### 4. Run the server

```bash
uvicorn app.main:app --reload
```

The API is now at **http://127.0.0.1:8000**  
Interactive docs: **http://127.0.0.1:8000/docs**

---

## Default Admin Account

On first startup, a default admin user is created:

| Field    | Value          |
|----------|----------------|
| username | `admin`        |
| password | `admin123`     |
| role     | `admin`        |

> **Change the password in production.**

---

## Roles & Permissions

| Role               | Permissions                                                         |
|--------------------|---------------------------------------------------------------------|
| `admin`            | read, write, delete, manage_roles, manage_users, index_documents    |
| `financial_analyst`| read, write, index_documents                                        |
| `auditor`          | read                                                                |
| `client`           | read, read_own_company                                              |

New users registered via `/auth/register` receive the `client` role by default. An admin can upgrade them via `POST /users/assign-role`.

---

## API Reference

### Authentication

| Method | Endpoint         | Description          | Auth |
|--------|------------------|----------------------|------|
| POST   | `/auth/register` | Register a new user  | —    |
| POST   | `/auth/login`    | Login (OAuth2 form)  | —    |

### Documents

| Method | Endpoint                   | Description                   | Permission        |
|--------|----------------------------|-------------------------------|-------------------|
| POST   | `/documents/upload`        | Upload a document              | `write`           |
| GET    | `/documents`               | List all accessible documents  | `read` / `read_own_company` |
| GET    | `/documents/{id}`          | Get document details           | `read` / `read_own_company` |
| DELETE | `/documents/{id}`          | Delete document + file + embeddings | `delete`     |
| GET    | `/documents/search`        | Metadata search (query params) | `read`            |

**Upload form fields:** `title`, `company_name`, `document_type` (invoice/report/contract), `file`

**Search query params:** `title`, `company_name`, `document_type`

### Roles & Users

| Method | Endpoint                    | Description              | Permission      |
|--------|-----------------------------|--------------------------|-----------------|
| POST   | `/roles/create`             | Create a new role        | `manage_roles`  |
| POST   | `/users/assign-role`        | Assign role to user      | `manage_roles`  |
| GET    | `/users/{id}/roles`         | Get user's roles         | authenticated   |
| GET    | `/users/{id}/permissions`   | Get user's permissions   | authenticated   |

### RAG (Semantic Search)

| Method | Endpoint                         | Description                         | Permission          |
|--------|----------------------------------|-------------------------------------|---------------------|
| POST   | `/rag/index-document`            | Generate embeddings & store in Qdrant | `index_documents` |
| DELETE | `/rag/remove-document/{id}`      | Remove document embeddings          | `delete`            |
| POST   | `/rag/search`                    | Semantic search with reranking      | `read`              |
| GET    | `/rag/context/{id}`              | Retrieve all stored chunks          | `read`              |

---

## Example Workflow

```bash
# 1. Login as admin
curl -X POST http://127.0.0.1:8000/auth/login \
  -d "username=admin&password=admin123"

# 2. Use the returned access_token in subsequent requests
TOKEN="<access_token>"

# 3. Upload a document
curl -X POST http://127.0.0.1:8000/documents/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F "title=Q4 Annual Report" \
  -F "company_name=Acme Corp" \
  -F "document_type=report" \
  -F "file=@report.pdf"

# 4. Index it for semantic search (returns document_id, e.g. 1)
curl -X POST http://127.0.0.1:8000/rag/index-document \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"document_id": 1}'

# 5. Semantic search with reranking
curl -X POST http://127.0.0.1:8000/rag/search \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"query": "financial risk related to high debt ratio"}'

# 6. Create a new role
curl -X POST http://127.0.0.1:8000/roles/create \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name": "reviewer", "permissions": ["read"]}'

# 7. Assign role to user
curl -X POST http://127.0.0.1:8000/users/assign-role \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"user_id": 2, "role_name": "financial_analyst"}'
```

---

## RAG Pipeline

```
Document Upload
      │
      ▼
Text Extraction (PDF / DOCX / TXT)
      │
      ▼
Semantic Chunking  (RecursiveCharacterTextSplitter, 500 chars, 50 overlap)
      │
      ▼
Embeddings  (all-MiniLM-L6-v2, 384-dim)
      │
      ▼
Qdrant Vector Store  (local file storage, cosine similarity)


Search Query
      │
      ▼
Query Embedding
      │
      ▼
ANN Vector Search  (top 20 candidates)
      │
      ▼
Cross-Encoder Reranking  (ms-marco-MiniLM-L-6-v2)
      │
      ▼
Top 5 Most Relevant Chunks
```

---

## Security Notes

- Passwords are hashed with **bcrypt** (passlib).
- JWTs use **HS256**. Set `SECRET_KEY` to a strong random value in production.
- File uploads are stored with **UUID-based filenames** to prevent path traversal.
- CORS is open (`*`) for development. Restrict `allow_origins` in production.
