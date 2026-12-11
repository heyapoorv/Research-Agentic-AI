# Research Agentic AI

Autonomous Multi-Agent Research & Report Generation Platform.

---

## Architecture

```
Browser
  └── Nginx (port 80)
        ├── /api/*     → FastAPI (backend:8000)
        │     └── /.../events → SSE via Redis Pub/Sub
        └── /          → React Frontend (frontend:80)

FastAPI
  └── Research Job → Celery Task → Redis Broker → Worker
        └── LangGraph → Agents → MCP Tools
              ├── Tavily Search API
              ├── Gemini API (LLM)
              └── Qdrant (vector store) + PostgreSQL + MinIO
```

---

## Quick Start

### 1. Clone the repository

```bash
git clone <repo-url>
cd research_agent
```

### 2. Copy the environment template

```bash
cp .env.example .env
```

### 3. Add your API keys to `.env`

Open `.env` and fill in:

```
GEMINI_API_KEY=your-gemini-api-key-here
TAVILY_API_KEY=your-tavily-api-key-here
JWT_SECRET=generate-with-openssl-rand-hex-32
```

See the **Required Secrets** section below for details.

### 4. Start the full stack

```bash
docker compose up -d --build
```

Wait for all services to be healthy (~60 seconds on first run):

```bash
docker compose ps
```

### 5. Run database migrations

```bash
docker compose exec backend alembic upgrade head
```

### 6. Verify everything is running

```bash
# Liveness
curl http://localhost/health

# Readiness (checks all dependencies)
curl http://localhost/ready

# System status (shows which API keys are configured — no secrets exposed)
curl http://localhost/api/v1/system/status
```

### 7. Open the frontend

Visit: http://localhost

---

## Required Secrets

| Variable | How to get it |
|----------|---------------|
| `GEMINI_API_KEY` | https://aistudio.google.com/app/apikey |
| `TAVILY_API_KEY` | https://app.tavily.com |
| `JWT_SECRET` | `openssl rand -hex 32` |

**NEVER commit `.env` to version control.**

---

## Optional Secrets

| Variable | Purpose |
|----------|---------|
| `LANGCHAIN_API_KEY` | LangSmith tracing (set `LANGCHAIN_TRACING_V2=true`) |
| `GRAFANA_ADMIN_PASSWORD` | Grafana dashboard password (default: admin) |

---

## Service Ports

| Service | Port | Notes |
|---------|------|-------|
| Nginx (entry point) | 80 | Main access point |
| FastAPI | 8000 | Direct access (bypass Nginx in dev) |
| PostgreSQL | 5432 | |
| Redis | 6379 | |
| Qdrant | 6333 | |
| MinIO API | 9000 | S3-compatible storage |
| MinIO Console | 9001 | Browser UI |
| Prometheus | 9090 | Metrics |
| Grafana | 3001 | Dashboards (admin/admin) |

---

## Development (without Docker)

```bash
# Backend
cd backend
python -m venv .venv
.venv/Scripts/activate  # Windows
pip install -r requirements.txt

# Start local infra (DB, Redis, Qdrant, MinIO)
docker compose up -d postgres redis qdrant minio

# Run migrations
alembic upgrade head

# Start FastAPI (development mode)
uvicorn app.api.main:app --reload --host 0.0.0.0 --port 8000

# Start Celery worker (separate terminal)
celery -A app.celery_app:celery_app worker --loglevel=info

# Frontend
cd ../frontend
npm install
npm run dev
```

---

## Running Tests

```bash
cd backend
pytest tests/ -v
```

---

## Migrations

```bash
# Create a new migration
cd backend
alembic revision --autogenerate -m "describe your change"

# Apply migrations
alembic upgrade head

# Roll back
alembic downgrade -1
```

---

## Environment Variables Reference

See [`.env.example`](.env.example) for the full reference with descriptions.

---

## Known Limitations

- The ARQ worker (`app/worker/`) from earlier phases has been superseded by Celery (`app/workers/research_tasks.py`). The ARQ module is retained for reference but is no longer the active worker.
- LangSmith tracing requires `LANGCHAIN_TRACING_V2=true` and a valid `LANGCHAIN_API_KEY`.
- MinIO is used locally in place of AWS S3. For production, swap `S3_ENDPOINT` to your S3-compatible provider.
