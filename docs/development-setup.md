# LIFE OS — Development Setup

## 1. Prerequisites

- Docker & Docker Compose
- Python 3.12+
- Node.js 22+ and npm

## 2. Environment Configuration

Copy `.env.example` to `.env` at the repository root:

```bash
cp .env.example .env
```

Key variables:
- `DATABASE_URL`: PostgreSQL async URL (`postgresql+asyncpg://lifeos:lifeos_dev_password@localhost:5432/lifeos`)
- `REDIS_URL`: Redis URL (`redis://localhost:6379/0`)
- `EMBEDDING_DIMENSION`: Vector dimension (default `1536`)
- `DEV_AUTH_ENABLED`: `true` for local development without Supabase; forbidden when `ENVIRONMENT=production`
- `SUPABASE_JWT_SECRET`: Required in production for JWT verification

## 3. Start Backing Services

```bash
docker compose up -d postgres redis
```

## 4. Backend Setup & Migrations

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# In another terminal, start the ARQ background worker for capture ingestion:
.venv/bin/arq app.integrations.arq.WorkerSettings
```

Verify health:
- `GET http://localhost:8000/health`
- `GET http://localhost:8000/api/v1/health`

## 5. Frontend Setup

```bash
cd apps/web
cp .env.local.example .env.local
npm install
npm run dev
```

Open `http://localhost:3000`.

In Chat, choose **Capture** to save a thought, then **Ask** to query saved memories. The backend provides:

- `POST /api/v1/chat/sessions` to create a session.
- `GET /api/v1/chat/sessions` and `GET /api/v1/chat/sessions/{session_id}` for user-scoped history.
- `POST /api/v1/chat/sessions/{session_id}/messages` with `{ "content": "..." }` for a grounded answer and source citations.

All chat endpoints require the same bearer token as captures. Local mock responses are marked `[mock-ai]`; set `AI_PROVIDER=openai` and `OPENAI_API_KEY` in a private `.env` for live AI responses. Do not commit `.env`.

## 6. Running Tests

Backend (Pytest):
```bash
cd backend
.venv/bin/pytest -v
```

Frontend (Vitest):
```bash
cd apps/web
npm test
```

## 7. Full Stack via Docker Compose

```bash
docker compose up --build
```
