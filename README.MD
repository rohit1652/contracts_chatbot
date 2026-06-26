# Contracts Chatbot

An AI-powered contract analysis platform that helps you understand, query, and assess risks in your legal documents.

## Features

✅ **Document Upload & Indexing**
- Support for PDF and Word documents
- OCR for scanned/image-based PDFs
- Automatic content chunking and embedding

✅ **Intelligent Query Interface**
- Natural language questions over your contracts
- Context-aware answers using RAG (Retrieval Augmented Generation)
- Chat-based conversation history

✅ **AI-Powered Risk Analysis**
- Identify potential risks in contracts
- Categorized by type (Liability, Termination, Payment, etc.)
- Severity scoring (Critical, High, Medium, Low)
- AI-generated recommendations

✅ **Enterprise-Grade Security**
- File type validation (magic bytes)
- Upload size limits
- Malicious content detection
- Filename sanitization

✅ **Performance Optimizations**
- Query result caching
- Embedding caching
- Rate limiting for API calls
- Connection pooling

## Quick Start

### Option 1: Docker (Recommended)

```bash
docker-compose up -d
```

Access at: http://localhost:8501

### Option 2: Local Development

```bash
# Install dependencies
pip install -r requirements.txt

# Set up environment
cp .env.example .env
# Edit .env with your OpenAI API key

# Run the application
streamlit run main.py
```

## Requirements

- Python 3.11+
- OpenAI API key
- PostgreSQL 16+ with pgvector extension
- Tesseract OCR (for image-based PDFs)

## Usage

1. **Upload Documents**: Go to the "Upload Documents" tab and upload your contracts
2. **Process & Index**: Click "Process & Upload" to analyze and index
3. **Query Documents**: Switch to "Query Documents" tab to ask questions
4. **Risk Analysis**: Use the "Risk Analysis" tab to identify potential risks

## Example Queries

- "What are the payment terms?"
- "Summarize the contract"
- "What is the termination clause?"
- "What are the liability limitations?"
- "Who are the parties in this agreement?"

## Documentation

- [Architecture](docs/architecture.md) - System architecture and design
- [API Documentation](docs/api.md) - Python API reference
- [Deployment Guide](docs/deployment.md) - Deployment instructions
- [Contributing](docs/contributing.md) - Development guide

## Project Status

| Feature | Status |
|---------|--------|
| Contract Summarization | ✅ Complete |
| Chat Sessions | ✅ Complete |
| Content Search | ✅ Complete |
| Risk Identification | ✅ Complete |

## License

MIT License - see LICENSE file for details
