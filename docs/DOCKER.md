# Docker Guide

## Quick Start

### Prerequisites
- Docker Desktop (Windows/macOS) or Docker Engine (Linux)
- 4GB RAM minimum
- 10GB disk space

### One-Command Start

```bash
# Windows PowerShell
.\docker.ps1 up

# Linux/macOS
make up
# or
docker-compose up -d
```

Access at: http://localhost:8501

## Docker Commands

### Windows (PowerShell)

```powershell
# Build and start
.\docker.ps1 build
.\docker.ps1 up

# View logs
.\docker.ps1 logs -Service app -Follow

# Stop services
.\docker.ps1 down

# Run migrations
.\docker.ps1 migrate

# Open shell in container
.\docker.ps1 exec -Service app
```

### Linux/macOS (Makefile)

```bash
# Build and start
make build
make up

# View logs
make logs SERVICE=app

# Stop services
make down

# Run migrations
make migrate

# Open shell
make shell
```

### Direct Docker Compose

```bash
# Development
docker-compose up -d
docker-compose logs -f app
docker-compose down

# Production
docker-compose -f docker-compose.prod.yml up -d
docker-compose -f docker-compose.prod.yml down
```

## Container Architecture

```
┌─────────────────────────────────────┐
│         Docker Network              │
│  ┌───────────────────────────────┐  │
│  │   contracts_chatbot_app      │  │
│  │   - Streamlit (8501)         │  │
│  │   - Python 3.11              │  │
│  │   - Tesseract OCR            │  │
│  └───────────────────────────────┘  │
│              ↓                      │
│  ┌───────────────────────────────┐  │
│  │   contracts_chatbot_db       │  │
│  │   - PostgreSQL 16            │  │
│  │   - pgvector extension       │  │
│  │   - Port 5432                │  │
│  └───────────────────────────────┘  │
└─────────────────────────────────────┘
```

## Volumes

| Volume | Purpose | Host Path |
|--------|---------|-----------|
| postgres_data | Database persistence | Docker managed |
| src/uploads | Uploaded documents | `./src/uploads/` |
| cache | Embedding/query cache | `./cache/` |
| logs | Application logs | `./logs/` |

## Environment Configuration

Required in `.env`:

```bash
OPENAI_API_KEY=sk-proj-...
DB_USER=postgres
DB_PASSWORD=postgres
DB_NAME=pgvector
```

## Production Deployment

### Build Production Image

```bash
docker build -t contracts-chatbot:latest .
docker tag contracts-chatbot:latest registry.example.com/contracts-chatbot:latest
docker push registry.example.com/contracts-chatbot:latest
```

### Production Compose

```bash
docker-compose -f docker-compose.prod.yml up -d
```

Production includes:
- Resource limits (2 CPU, 2GB RAM)
- Log rotation (10MB max, 3 files)
- Health checks (60s interval)
- Always restart policy

## Troubleshooting

### Container won't start

```bash
# Check logs
docker-compose logs app

# Check container status
docker-compose ps

# Rebuild without cache
docker-compose build --no-cache
```

### Database connection errors

```bash
# Check database is healthy
docker-compose exec postgres pg_isready

# Check network
docker network inspect contracts_chatbot_contracts_network

# Restart database
docker-compose restart postgres
```

### Clean restart

```bash
# Stop everything
docker-compose down -v

# Remove images
docker rmi contracts-chatbot:latest

# Rebuild and start
docker-compose build
docker-compose up -d
```

## Performance Tuning

### Memory Limits

Edit `docker-compose.yml`:

```yaml
services:
  app:
    deploy:
      resources:
        limits:
          memory: 4G
```

### Database Performance

```yaml
services:
  postgres:
    command: postgres -c shared_buffers=256MB -c max_connections=200
```

## Backup and Restore

### Backup Database

```bash
# Backup
docker-compose exec postgres pg_dump -U postgres pgvector > backup.sql

# Restore
docker-compose exec -T postgres psql -U postgres pgvector < backup.sql
```

### Backup Volumes

```bash
# Backup all volumes
docker run --rm \
  -v contracts_chatbot_postgres_data:/data \
  -v $(pwd)/backups:/backup \
  alpine tar czf /backup/postgres_backup.tar.gz /data
```

## Monitoring

### Container Stats

```bash
docker stats contracts_chatbot_app contracts_chatbot_db
```

### Logs

```bash
# All logs
docker-compose logs

# Specific service
docker-compose logs -f app

# Last 100 lines
docker-compose logs --tail=100 app
```

### Health Checks

```bash
# App health
curl http://localhost:8501/_stcore/health

# Database health
docker-compose exec postgres pg_isready
```

## Security Notes

1. **Never commit `.env`** - Use environment variables in production
2. **Use secrets manager** - AWS Secrets Manager, Azure Key Vault, etc.
3. **Enable SSL** - Use reverse proxy (nginx/traefik) for production
4. **Scan images** - `docker scan contracts-chatbot:latest`
5. **Update regularly** - `docker-compose pull` for base images
