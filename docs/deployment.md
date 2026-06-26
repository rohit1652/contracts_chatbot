# Deployment Guide

## Table of Contents
1. [Local Development](#local-development)
2. [Docker Deployment](#docker-deployment)
3. [Production Deployment](#production-deployment)
4. [Environment Variables](#environment-variables)
5. [Database Setup](#database-setup)
6. [Monitoring](#monitoring)

## Local Development

### Prerequisites
- Python 3.11+
- PostgreSQL 16+ with pgvector
- Tesseract OCR (optional, for image-based PDFs)
- OpenAI API key

### Setup Steps

1. **Clone the repository**
```bash
git clone <repository-url>
cd contracts_chatbot
```

2. **Create virtual environment**
```bash
python -m venv venv

# Windows
venv\Scripts\activate

# Linux/macOS
source venv/bin/activate
```

3. **Install dependencies**
```bash
pip install -r requirements.txt
```

4. **Configure environment**
```bash
cp .env.example .env
# Edit .env with your values
```

5. **Setup database**
```bash
# Create database
createdb pgvector

# Run migrations
python -m src.db.migrations migrate
```

6. **Run the application**
```bash
streamlit run main.py
```

Access at: http://localhost:8501

## Docker Deployment

### Quick Start

```bash
# Build and start all services
docker-compose up -d

# View logs
docker-compose logs -f app

# Stop services
docker-compose down

# Stop and remove volumes
docker-compose down -v
```

### Docker Compose Services

| Service | Description | Port |
|---------|-------------|------|
| postgres | PostgreSQL with pgvector | 5432 |
| app | Streamlit application | 8501 |

### Production Docker Build

```bash
# Build image
docker build -t contracts-chatbot:latest .

# Run with environment file
docker run -d \
  --name contracts-chatbot \
  -p 8501:8501 \
  --env-file .env \
  -v $(pwd)/data:/app/data \
  contracts-chatbot:latest
```

## Production Deployment

### Using Docker Compose (Recommended)

1. **Create production override file**
```yaml
# docker-compose.prod.yml
version: '3.8'

services:
  postgres:
    image: pgvector/pgvector:pg16
    environment:
      POSTGRES_USER: ${DB_USER}
      POSTGRES_PASSWORD: ${DB_PASSWORD}
      POSTGRES_DB: ${DB_NAME}
    volumes:
      - postgres_data:/var/lib/postgresql/data
    restart: always

  app:
    image: contracts-chatbot:latest
    environment:
      OPENAI_API_KEY: ${OPENAI_API_KEY}
      DB_HOST: postgres
      # ... other env vars
    ports:
      - "8501:8501"
    depends_on:
      - postgres
    restart: always

volumes:
  postgres_data:
```

2. **Deploy**
```bash
docker-compose -f docker-compose.prod.yml up -d
```

### Cloud Deployment Options

#### AWS (ECS/Fargate)
1. Push image to ECR
2. Create ECS task definition
3. Configure RDS PostgreSQL with pgvector
4. Set up ALB for SSL termination
5. Configure environment variables in Secrets Manager

#### Google Cloud (Cloud Run)
1. Push image to GCR
2. Create Cloud Run service
3. Configure Cloud SQL for PostgreSQL
4. Set up secrets in Secret Manager

#### Azure (Container Instances)
1. Push image to ACR
2. Create container instance
3. Configure Azure Database for PostgreSQL
4. Use Key Vault for secrets

## Environment Variables

### Required Variables

| Variable | Description | Example |
|----------|-------------|---------|
| OPENAI_API_KEY | OpenAI API key | sk-proj-... |
| DB_HOST | Database host | localhost |
| DB_PORT | Database port | 5432 |
| DB_NAME | Database name | pgvector |
| DB_USER | Database user | postgres |
| DB_PASSWORD | Database password | *** |

### Optional Variables

| Variable | Description | Default |
|----------|-------------|---------|
| TESSERACT_PATH | Tesseract executable path | Auto-detected |
| MAX_FILE_SIZE | Max upload size in bytes | 52428800 (50MB) |
| LOG_LEVEL | Logging level | INFO |

## Database Setup

### Option 1: Docker (Recommended)

```bash
docker-compose up -d postgres
```

### Option 2: Manual PostgreSQL Setup

```bash
# Install pgvector
# Ubuntu/Debian:
sudo apt-get install postgresql-16-pgvector

# macOS:
brew install pgvector

# Create database
createdb pgvector

# Run migrations
python -m src.db.migrations migrate
```

### Database Schema

```sql
-- Main embeddings table
CREATE TABLE personal_apps.contracts_clause_embeddings (
    id SERIAL PRIMARY KEY,
    content TEXT NOT NULL,
    embedding_value vector(1536),
    doc_name VARCHAR(255) NOT NULL,
    created_by VARCHAR(100),
    creation_date DATE,
    last_updated_by VARCHAR(100),
    last_update_date DATE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Index for similarity search
CREATE INDEX contracts_clause_embeddings_embedding_idx
ON personal_apps.contracts_clause_embeddings
USING ivfflat (embedding_value vector_cosine_ops);
```

## Monitoring

### Health Checks

```bash
# Application health
curl http://localhost:8501/_stcore/health

# Database health
docker exec postgres pg_isready -U postgres
```

### Logs

```bash
# Application logs
docker-compose logs -f app

# Database logs
docker-compose logs -f postgres
```

### Metrics

The application provides cache and rate limiter stats:

```python
# Access via Functionalities instance
stats = functionalities.get_cache_stats()
print(stats)
# {'cache_enabled': True, 'query_cache': {...}, ...}

rate_stats = functionalities.get_rate_limiter_stats()
print(rate_stats)
# {'rate_limiting_enabled': True, 'llm_limiter': {...}}
```

### Recommended Monitoring Tools

1. **Application Monitoring**
   - Sentry for error tracking
   - Prometheus for metrics

2. **Database Monitoring**
   - pgAdmin for administration
   - pg_stat_statements for query performance

3. **Infrastructure Monitoring**
   - Docker health checks
   - Container restart policies

## Troubleshooting

### Common Issues

**1. OCR not working**
```bash
# Check Tesseract installation
tesseract --version

# Windows: Install from GitHub releases
# Linux: apt-get install tesseract-ocr
# macOS: brew install tesseract
```

**2. Database connection errors**
```bash
# Check PostgreSQL is running
pg_isready -h localhost -p 5432

# Check connection string in .env
# Verify pgvector extension is installed
```

**3. OpenAI API errors**
```bash
# Verify API key is valid
# Check rate limits in dashboard
# Enable caching to reduce calls
```

**4. Docker container crashes**
```bash
# Check logs
docker-compose logs app

# Common issue: Missing .env file
# Ensure .env is in the same directory as docker-compose.yml
```

## Backup and Recovery

### Database Backup

```bash
# Backup
docker exec postgres pg_dump -U postgres pgvector > backup.sql

# Restore
docker exec -i postgres psql -U postgres pgvector < backup.sql
```

### Volume Backup

```bash
# Backup all volumes
docker run --rm \
  -v contracts_chatbot_postgres_data:/data \
  -v $(pwd)/backups:/backup \
  alpine tar czf /backup/postgres_backup.tar.gz /data
```

## Security Best Practices

1. **Never commit `.env` file**
2. **Use strong database passwords**
3. **Enable SSL for database connections in production**
4. **Regular security updates**: `pip install --upgrade -r requirements.txt`
5. **Rotate API keys regularly**
6. **Implement proper authentication** (future enhancement)
7. **Set up WAF** for production deployments
