# API Documentation

## Overview

The Contracts Chatbot provides a Python API for programmatic access to document analysis, querying, and risk assessment capabilities.

## Core Modules

### Functionalities Module

```python
from src.functionalities import Functionalities

# Initialize
func = Functionalities(enable_cache=True, enable_rate_limit=True)
```

#### Methods

##### `query_documents(query: str, doc_name: str = None) -> pd.DataFrame`

Query the database for relevant document chunks.

**Parameters:**
- `query` (str): User's question/search query
- `doc_name` (str, optional): Filter to specific document

**Returns:**
- `pd.DataFrame`: Columns: [content, embedding_value, doc_name]

**Example:**
```python
results = func.query_documents("payment terms", "contract.pdf")
for content, embedding, doc in results.itertuples(index=False):
    print(f"Found in {doc}: {content[:100]}...")
```

##### `answer_question(query: str, llm_context: str) -> str`

Generate an answer using the provided context.

**Parameters:**
- `query` (str): User's question
- `llm_context` (str): Retrieved document context

**Returns:**
- `str`: Generated answer

**Example:**
```python
context = func.build_llm_context_from_embedding_df(results)
answer = func.answer_question("What is the termination notice period?", context)
```

##### `get_available_documents() -> List[str]`

Get list of all indexed documents.

**Returns:**
- `List[str]`: Document names

##### `summarize_contract(contract_document: str) -> str`

Generate a summary of a contract document.

**Parameters:**
- `contract_document` (str): Name of the document file

**Returns:**
- `str`: Document summary

### Risk Analyzer Module

```python
from src.risk_analysis import RiskAnalyzer, RiskLevel, RiskCategory

analyzer = RiskAnalyzer()
```

#### Methods

##### `analyze_document(document_name: str) -> RiskReport`

Perform comprehensive risk analysis on a document.

**Parameters:**
- `document_name` (str): Name of the document

**Returns:**
- `RiskReport`: Complete risk analysis report

**RiskReport Attributes:**
```python
@dataclass
class RiskReport:
    document_name: str
    analysis_date: datetime
    overall_risk_score: float  # 0-100
    risks: List[RiskIdentified]
    summary: str
```

**Example:**
```python
report = analyzer.analyze_document("vendor_contract.pdf")
print(f"Risk Score: {report.overall_risk_score}")
for risk in report.risks:
    if risk.level == RiskLevel.CRITICAL:
        print(f"CRITICAL: {risk.title}")
        print(f"  {risk.description}")
        print(f"  Recommendation: {risk.recommendation}")
```

##### `compare_documents(document_names: List[str]) -> Dict`

Compare risk profiles across multiple documents.

**Parameters:**
- `document_names` (List[str]): Documents to compare

**Returns:**
- `Dict`: Comparison results

**Example:**
```python
comparison = analyzer.compare_documents(["doc1.pdf", "doc2.pdf"])
print(f"Highest risk: {comparison['highest_risk_document']}")
```

### Data Indexing Module

```python
from src.data_indexing import DataIndexing

# For PDFs
indexer = DataIndexing("contract.pdf")
indexer.load_into_db()

# For Word documents
indexer = DataIndexing("contract.docx")
indexer.load_word_document_into_db()
```

#### Methods

##### `get_extraction_summary() -> Dict[str, int]`

Get summary of extraction methods used.

**Returns:**
- `Dict[str, int]`: Counts by extraction method

**Example:**
```python
summary = indexer.get_extraction_summary()
print(summary)
# {'direct': 15, 'ocr': 3, 'failed': 0}
```

### File Validation Module

```python
from src.validation import FileValidator, ValidationResult

# Validate file
with open("document.pdf", "rb") as f:
    content = f.read()

result: ValidationResult = FileValidator.validate("document.pdf", content)

if result.is_valid:
    print(f"Valid {result.detected_type}")
else:
    print(f"Invalid: {result.error_message}")
```

#### Methods

##### `validate(file_name: str, file_content: bytes) -> ValidationResult`

Validate uploaded file.

**Parameters:**
- `file_name` (str): Name of the file
- `file_content` (bytes): Raw file content

**Returns:**
- `ValidationResult`: Validation result with details

##### `sanitize_filename(filename: str) -> str`

Sanitize filename to prevent security issues.

**Parameters:**
- `filename` (str): Original filename

**Returns:**
- `str`: Sanitized filename

### Cache Module

```python
from src.cache import get_embedding_cache, get_query_cache

# Get cache instances
embedding_cache = get_embedding_cache()
query_cache = get_query_cache()

# Cache embeddings
embedding_cache.set_embedding("text to embed", "text-embedding-3-small", [0.1, 0.2, ...])
cached = embedding_cache.get_embedding("text to embed", "text-embedding-3-small")

# Cache query results
query_cache.set_query_result("query", results_df, "doc.pdf")
cached_results = query_cache.get_query_result("query", "doc.pdf")

# Get stats
stats = embedding_cache.get_stats()
print(stats)
# {'total_entries': 150, 'expired_entries': 5, ...}

# Clear cache
embedding_cache.clear()
```

### Rate Limiter Module

```python
from src.rate_limiter import get_rate_limiter, with_rate_limit

# Use rate limiter
limiter = get_rate_limiter("gpt-4o-mini")

# Wait if needed
wait_time = limiter.wait_if_needed()

# Get stats
stats = limiter.get_stats()
print(stats)
# {'model': 'gpt-4o-mini', 'requests_made': 45, ...}

# Decorator for functions
@with_rate_limit("gpt-4o-mini")
def make_api_call():
    return client.chat.completions.create(...)
```

## Configuration

```python
from src.config import Config

# Access configuration values
model = Config.OPENAI_LLM_MODEL  # "gpt-4o-mini"
chunk_size = Config.CHUNK_SIZE    # 500

# Get database connection params
db_params = Config.get_db_connection_params()

# Validate required config
try:
    Config.validate()
except ValueError as e:
    print(f"Missing config: {e}")
```

## Database Operations

```python
from src.db.utils import PostgresDBUtils

# Context manager usage
with PostgresDBUtils() as db:
    # Insert embeddings
    df = pd.DataFrame({
        "content": ["text1", "text2"],
        "embedding_value": [[0.1]*1536, [0.2]*1536],
        "file_name": ["doc.pdf", "doc.pdf"]
    })
    db.insert_embeddings(df)

    # Query embeddings
    results = db.get_embeddings(query_vector, doc_name="doc.pdf")

    # Get all documents
    docs = db.get_all_documents()
```

## Error Handling

All modules use Python's built-in exception handling. Common exceptions:

```python
from src.functionalities import Functionalities

func = Functionalities()

try:
    results = func.query_documents("test query")
except FileNotFoundError as e:
    print(f"Document not found: {e}")
except ValueError as e:
    print(f"Invalid input: {e}")
except Exception as e:
    print(f"Unexpected error: {e}")
```

## Type Hints

All modules include type hints for IDE support:

```python
from src.functionalities import Functionalities
from typing import List

func: Functionalities = Functionalities()
docs: List[str] = func.get_available_documents()
```

## Rate Limits

Default rate limits by model:

| Model | Requests/Minute | Requests/Hour |
|-------|-----------------|---------------|
| gpt-4o-mini | 80 | 3000 |
| gpt-4o | 40 | 1500 |
| text-embedding-3-small | 200 | 3000 |

## Caching TTL

| Cache Type | Default TTL |
|------------|-------------|
| Embeddings | 24 hours |
| Query Results | 1 hour |
| LLM Answers | 30 minutes |
