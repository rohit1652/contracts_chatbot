# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

This is a Streamlit-based contract analysis chatbot that allows users to upload PDF/Word contracts, index them using OpenAI embeddings, and query them using RAG (Retrieval Augmented Generation) with GPT-4o-mini. It includes AI-powered risk analysis, caching, rate limiting, and comprehensive security features.

### Features Implemented
- Contract document summarization
- Chat sessions for Q&A over documents
- Content search across all contract documents
- **Risk identification and analysis** with AI-powered recommendations
- **File upload validation** (magic bytes, size limits, malicious content detection)
- **OCR resilience** with multiple fallback strategies
- **Caching layer** for embeddings and query results
- **Rate limiting** for OpenAI API calls
- **Docker support** for containerized deployment

## Architecture

```
main.py                     # Streamlit UI with 3 tabs (Upload, Query, Risk Analysis)
├── src/
│   ├── config.py               # Centralized configuration (models, chunk sizes, paths)
│   ├── validation.py           # File upload validation and security
│   ├── embedder.py             # Wrapper for OpenAI embeddings
│   ├── data_indexing.py        # Document processing, OCR, chunking, embeddings
│   ├── functionalities.py      # Query handling, LLM interaction, caching, rate limiting
│   ├── risk_analysis.py        # AI-powered contract risk identification
│   ├── cache.py                # Caching layer for embeddings and queries
│   ├── rate_limiter.py         # Token bucket rate limiting with exponential backoff
│   └── db/
│       ├── utils.py            # PostgreSQL operations with connection pooling
│       └── migrations.py       # Database schema versioning and migrations
│           └── migrations/     # Migration SQL files
├── tests/                      # Pytest test suite
├── docs/                       # Technical documentation
├── db/
│   └── init.sql                # Database initialization script
├── cache/                      # Persistent cache storage
├── chroma_db/                  # ChromaDB (legacy, not actively used)
└── src/uploads/                # Uploaded document storage
```

## How It Fits Together (read this first)

The **vector store is PostgreSQL + pgvector**, not ChromaDB. `chromadb` is listed in
`requirements.txt` and `Config.CHROMA_PERSIST_DIR` exists, but nothing imports or uses it —
all embeddings live in the Postgres table `personal_apps.contracts_clause_embeddings`
(`embedding_value vector(1536)`). The `vector(1536)` dimension must match
`OPENAI_EMBEDDING_MODEL` (text-embedding-3-small = 1536); changing the embedding model requires
changing the column type and re-indexing.

### Indexing flow (Upload tab)
`main.py` → `DataIndexing(filename)` → `load_into_db()` (PDF) or
`load_word_document_into_db()` (Word) → extract text → `RecursiveCharacterTextSplitter`
(chunk 500 / overlap 50) → `OpenAIEmbeddings.embed_documents` → `PostgresDBUtils.insert_embeddings`.
PDFs route per-page through OCR fallbacks (`extract_pdf_content`); Word docs are parsed flat
(paragraphs + tables). The `doc_name` column is the saved (sanitized) filename and is the key
used everywhere to identify a document.

### Query flow (Query tab — the RAG path spans 3 files)
`main.py` → `Functionalities.query_documents(query, doc_name)` → `_get_embedding` (cached) →
`PostgresDBUtils.get_embeddings` (cosine similarity `ORDER BY embedding_value <=> %s::vector`,
`LIMIT TOP_K_RESULTS=5`, optional `WHERE doc_name = %s`) → `build_llm_context_from_embedding_df`
→ `answer_question` (GPT-4o-mini, temperature 0, context-only prompt). `"All Documents"` is a
sentinel meaning "no doc_name filter."

### Database access
All DB code goes through **`PostgresDBUtils`**, backed by a process-wide `SimpleConnectionPool`
(min 1 / max 5) held as a classmethod singleton on `PostgresDB`. Use it as a context manager
(`with PostgresDBUtils() as db: db.cursor...`); `__exit__` commits on success, rolls back on
exception, and returns the connection to the pool. Indexing, query, risk analysis, and the
migration runner all use this single pattern.

## Key Components

### Configuration (`src/config.py`)
All magic numbers, model names, and configuration values are centralized here:
- `CHUNK_SIZE = 500`, `CHUNK_OVERLAP = 50`, `TOP_K_RESULTS = 5`
- `OPENAI_EMBEDDING_MODEL = "text-embedding-3-small"`
- `OPENAI_LLM_MODEL = "gpt-4o-mini"`
- Database credentials from environment variables
- Platform-specific Tesseract path detection

### DataIndexing (`src/data_indexing.py`)
Enhanced document processing with resilience features:
- **OCR Resilience**: Multiple Tesseract configs, fallback strategies
- **Extraction Tracking**: `PageExtractionResult` tracks method used (direct/OCR/failed)
- **Table Extraction**: Word document tables are now extracted
- **Graceful Degradation**: Continues processing even if some pages fail

### Risk Analysis (`src/risk_analysis.py`)
AI-powered contract risk identification:
- **Pattern Matching**: Regex-based detection of common contract clauses
- **LLM Analysis**: Deep semantic analysis for complex risk patterns
- **Risk Categories**: Liability, Termination, Payment, Indemnification, etc.
- **Risk Scoring**: 0-100 score based on severity and count
- **Comparison**: Compare risk profiles across multiple documents

### Functionalities (`src/functionalities.py`)
Enhanced with caching and rate limiting:
- **Query Cache**: 1-hour TTL for query results
- **Embedding Cache**: 24-hour TTL for embeddings
- **Automatic Retry**: Tenacity-based retry with exponential backoff
- **Rate Limiting**: Token bucket algorithm (80 req/min for gpt-4o-mini)

### Security (`src/validation.py`)
Comprehensive file upload security:
- **Magic Byte Detection**: Validates actual file type, not just extension
- **Size Limits**: Configurable max file size (default 50MB)
- **Malicious Pattern Detection**: Scans for suspicious content
- **Filename Sanitization**: Prevents path traversal attacks

## Running the Application

### Local Development

```bash
# Install dependencies
pip install -r requirements.txt

# Activate virtual environment (Windows)
venv\Scripts\activate

# Run Streamlit app
streamlit run main.py
```

### Docker Deployment

```bash
# Build and start all services
docker-compose up -d

# View logs
docker-compose logs -f app

# Stop services
docker-compose down
```

## Environment Setup

Required environment variables in `.env` (see `.env.example`):

```bash
# OpenAI
OPENAI_API_KEY=sk-...

# Database (for local development; Docker uses defaults)
DB_HOST=localhost
DB_PORT=5432
DB_NAME=pgvector
DB_USER=postgres
DB_PASSWORD=postgres

# Optional: Tesseract path (auto-detected by platform)
# TESSERACT_PATH=/usr/bin/tesseract
```

## Database Setup

### Option 1: Docker (Recommended)
```bash
docker-compose up -d postgres
```

### Option 2: Manual Setup
```sql
-- Enable pgvector extension
CREATE EXTENSION vector;

-- Create schema and table (see db/init.sql for full schema)
CREATE SCHEMA personal_apps;
```

### Schema setup — pick ONE path
The initial schema (table, ivfflat index, update trigger) is defined in **two equivalent
places**: `db/init.sql` and the `V001__initial_schema.sql` migration. They create the same
objects (all `IF NOT EXISTS`), so use one path, not both:

- **`db/init.sql`** — applied automatically by Docker via `docker-compose`; also the simplest
  manual `psql` bootstrap.
- **Migration runner** — preferred when you want version tracking and incremental changes:

```bash
python -m src.db.migrations status     # show applied/pending migrations
python -m src.db.migrations migrate    # apply all pending migrations
```

Migration files live in `src/db/migrations/` named `V<NNN>__<description>.sql` (optional matching
`*.rollback.sql`). The runner tracks applied versions in `personal_apps.schema_migrations` and
applies each migration atomically through `PostgresDBUtils`. `_split_sql` understands
dollar-quoted blocks (`$$ ... $$`), so PL/pgSQL function bodies are kept intact. Note: the runner
constructs `PostgresDBUtils`, which calls `Config.validate()` — so `OPENAI_API_KEY` must be set in
the environment even for a DB-only migration run.

## Testing

The test/dev tooling (`pytest`, `pytest-mock`, `pytest-asyncio`, etc.) lives in
`requirements.txt` but is **not** in the committed `venv/`. Install it into the venv once, then
always invoke pytest **through the venv interpreter** — the system Python has `pytest` but lacks
the app's runtime deps (langchain, psycopg2, …), so a bare `pytest` will fail on import.

```bash
# One-time: install dev/test deps into the venv
venv\Scripts\python.exe -m pip install pytest pytest-mock pytest-asyncio pytest-cov

# Run all tests (Windows — use the venv interpreter)
venv\Scripts\python.exe -m pytest

# Run with coverage
venv\Scripts\python.exe -m pytest --cov=src tests/

# Run a specific test file / single test
venv\Scripts\python.exe -m pytest tests/test_validation.py -v
venv\Scripts\python.exe -m pytest tests/test_migrations.py::TestSplitSql -v
```

(On Linux/macOS the interpreter is `venv/bin/python`. With the venv activated, plain `pytest`
works.)

## Code Quality

```bash
# Format code
black src/ tests/

# Lint
ruff check src/ tests/

# Type check
mypy src/
```

## Troubleshooting

### OCR Issues
- **Windows**: Install Tesseract from `github.com/UB-Mannheim/tesseract/wiki`
- **Linux**: `apt-get install tesseract-ocr`
- **macOS**: `brew install tesseract`

### Database Connection
- Ensure pgvector extension is installed
- Check `DB_HOST`, `DB_PORT`, `DB_NAME` in `.env`
- Verify PostgreSQL is running: `psql -h localhost -U postgres`

### OpenAI Rate Limits
- Check rate limiter stats in the application
- Adjust limits in `src/rate_limiter.py` if needed
- Enable caching to reduce API calls

## File Structure Reference

```
contracts_chatbot/
├── .env                    # Environment variables (not in git)
├── .env.example            # Environment template
├── .gitignore              # Git ignore patterns
├── requirements.txt        # Python dependencies
├── Dockerfile              # Container image
├── docker-compose.yml      # Multi-container setup
├── main.py                 # Application entry point
├── CLAUDE.md               # This file
├── README.md               # User documentation
└── src/                    # Source code
```
