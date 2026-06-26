# Architecture Documentation

## System Overview

The Contracts Chatbot is a RAG (Retrieval Augmented Generation) system for analyzing legal contracts. It combines vector search with LLM-powered synthesis to provide accurate answers and risk assessments.

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────┐
│                         Streamlit UI                                │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐     │
│  │   Upload     │  │    Query     │  │   Risk Analysis      │     │
│  │   Documents  │  │  Documents   │  │   - LLM Analysis     │     │
│  │              │  │  - Chat      │  │   - Pattern Matching │     │
│  └──────────────┘  └──────────────┘  └──────────────────────┘     │
└─────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────────┐
│                        Application Layer                             │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐     │
│  │   Data       │  │ Functional-  │  │   Risk               │     │
│  │  Indexing    │  │   ities      │  │   Analyzer           │     │
│  │              │  │              │  │                      │     │
│  │ - PDF/DocX   │  │ - Query      │  │ - Pattern Match      │     │
│  │ - OCR        │  │ - LLM Call   │  │ - LLM Analysis       │     │
│  │ - Chunking   │  │ - Context    │  │ - Scoring            │     │
│  └──────────────┘  └──────────────┘  └──────────────────────┘     │
│         │                  │                    │                  │
└─────────┼──────────────────┼────────────────────┼──────────────────┘
          │                  │                    │
          ▼                  ▼                    ▼
┌─────────────────────────────────────────────────────────────────────┐
│                          Services Layer                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐     │
│  │    Cache     │  │Rate Limiter  │  │  Validation          │     │
│  │              │  │              │  │                      │     │
│  │ - Embeddings │  │ - Token      │  │ - File Type Check    │     │
│  │ - Queries    │  │   Bucket     │  │ - Size Limits        │     │
│  │              │  │ - Retry      │  │ - Malicious Content  │     │
│  └──────────────┘  └──────────────┘  └──────────────────────┘     │
└─────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────────┐
│                       External Services                              │
│  ┌──────────────┐  ┌──────────────┐                                │
│  │   OpenAI     │  │  PostgreSQL  │                                │
│  │              │  │   + pgvector │                                │
│  │ - GPT-4o     │  │              │                                │
│  │ - Embeddings │  │ - Vector     │                                │
│  │              │  │   Search     │                                │
│  └──────────────┘  └──────────────┘                                │
└─────────────────────────────────────────────────────────────────────┘
```

## Component Details

### 1. Document Processing Pipeline

```
Upload → Validate → Parse → OCR (if needed) → Chunk → Embed → Store
         ↓            ↓       ↓               ↓        ↓        ↓
      Security    PDF/    Tesseract    Recursive  OpenAI   pgvector
                 DocX    Fallbacks   Splitter   API     (cosine)
```

**Key Design Decisions:**
- **Multiple OCR Configs**: Falls back through different Tesseract configs
- **Graceful Degradation**: Continues even if some pages fail
- **Content-Aware Chunking**: Preserves page metadata for source tracing

### 2. Query Flow

```
User Query → Embed Query → Vector Search → Retrieve Chunks → LLM Synthesis
              (Cached)     (pgvector)      (Top-K)        (GPT-4o)
```

**Caching Strategy:**
- Embeddings: 24-hour TTL
- Query Results: 1-hour TTL
- LLM Answers: 30-minute TTL

### 3. Risk Analysis Flow

```
Document → Pattern Match → LLM Analysis → Merge Risks → Score
            (Regex)        (Deep Semantic) (Dedup)     (Weighted)
```

**Risk Scoring:**
- Critical: +25 points each
- High: +15 points each
- Medium: +8 points each
- Low: +3 points each

### 4. Security Layers

```
Upload Request → File Type Check → Size Limit → Magic Bytes → Malicious Scan
                      (extension)     (50MB)        (actual type)   (patterns)
```

## Data Flow

### Document Upload Flow

1. User selects file via Streamlit file uploader
2. FileValidator validates:
   - File extension allowed
   - File size under limit
   - Magic bytes match extension
   - No malicious patterns detected
3. File saved to `src/uploads/`
4. DataIndexing processes:
   - PDF: PyPDFLoader + PyMuPDF + Tesseract OCR
   - DocX: python-docx (including tables)
5. Content chunked (500 chars, 50 overlap)
6. OpenAI generates embeddings (1536-dim vectors)
7. Stored in PostgreSQL with pgvector

### Query Flow

1. User enters question via chat input
2. Check query cache
3. If miss, generate query embedding (check embedding cache)
4. PostgreSQL vector similarity search (cosine distance)
5. Retrieve top-K results (default 5)
6. Build context from retrieved chunks
7. Send query + context to GPT-4o-mini
8. Cache result
9. Display answer

### Risk Analysis Flow

1. User selects document(s)
2. Retrieve all document chunks from database
3. Pattern matching finds known risk indicators
4. LLM performs deep semantic analysis
5. Results merged and deduplicated
6. Risk score calculated
7. Report generated with:
   - Overall score
   - Risk summary
   - Categorized risks
   - Recommendations

## Technology Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| UI | Streamlit | Web interface |
| PDF Processing | PyMuPDF, PyPDF | PDF parsing |
| OCR | Tesseract | Image-to-text |
| Embeddings | OpenAI (text-embedding-3-small) | Vector generation |
| LLM | OpenAI (gpt-4o-mini) | Answer synthesis |
| Vector DB | PostgreSQL + pgvector | Similarity search |
| Caching | Disk-backed in-memory | Performance |
| Rate Limiting | Token bucket algorithm | API protection |
| Security | Magic bytes + pattern matching | Upload safety |

## Scalability Considerations

### Current Limitations
- Single PostgreSQL instance
- In-memory caching (single server)
- Synchronous LLM calls

### Scaling Options
1. **Database**: Use connection pooling (implemented), add read replicas
2. **Caching**: Redis for distributed caching
3. **LLM**: Batch requests, async calls (planned)
4. **Document Processing**: Background job queue (Celery/RQ)
