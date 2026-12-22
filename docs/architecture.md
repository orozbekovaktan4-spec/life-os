# LIFE OS — Architecture Overview

## 1. System Overview

LIFE OS is a cloud-connected, local-first personal AI operating system designed as a **modular monolith** backed by PostgreSQL + pgvector and Redis + ARQ.

```
Clients (Web, iPhone, Mac, Telegram)
        │
        ▼
FastAPI Modular Monolith (/api/v1)
  ├── API Layer (Routes, Schemas, Auth Dependency)
  ├── Service Layer (Domain Logic, AuthService, HealthService)
  ├── Repository Layer (User-Scoped Data Access)
  ├── Agent / AI Layer (AIProvider & EmbeddingProvider Interfaces)
  └── Integrations (Supabase Auth, Redis, ARQ Workers)
        │
        ├──► PostgreSQL 16 + pgvector (Relational + Graph + Vectors)
        └──► Redis 7 + ARQ (Background Jobs, Retries, Caching)
```

## 2. Layered Backend Design

1. **API Layer (`app/api/v1/`)**: HTTP routing, request/response serialization, and dependency injection only. No business logic resides in routes.
2. **Schemas (`app/schemas/`)**: Pydantic v2 contracts for external input/output validation.
3. **Services (`app/services/`)**: Domain workflows, ownership enforcement, and orchestration.
4. **Repositories (`app/repositories/`)**: SQLAlchemy 2.0 async data access, with `UserScopedRepository` enforcing explicit `user_id` filtering on user-owned records.
5. **Models (`app/models/`)**: Normalized relational schema with UUID primary keys and timezone-aware timestamps.
6. **Agent (`app/agent/`)**: Provider-independent `AIProvider` and `EmbeddingProvider` protocols.
7. **Integrations (`app/integrations/`)**: Concrete adapters for Supabase JWT auth, local dev auth, Redis, and ARQ background workers.

## 3. Security & Privacy Boundaries

- **No unverified user IDs**: `get_current_user` always resolves the user from a verified bearer token (`SupabaseJWTAuthProvider` in production; isolated `DevAuthProvider` only in `local`/`test`).
- **Suggestions-only AI**: AI outputs propose `Suggestion` records requiring explicit user approval before any state-changing execution.
- **Original content preservation**: Raw user captures are stored immutably in `captures.raw_content` and linked to derived `memories` via `memory_sources`.
- **Production guardrails**: `Settings` rejects `DEV_AUTH_ENABLED=true` or missing `SUPABASE_JWT_SECRET` when `ENVIRONMENT=production`.

## 4. Conversational retrieval

- A chat session and its messages are scoped to the authenticated user. Chat routes never accept a user ID from the request.
- Each question searches active memories using semantic and keyword retrieval. The answer prompt receives a bounded set of memory excerpts with original capture provenance. The API returns source IDs separately from the generated answer.
- Without a relevant sourced memory, the server returns a fixed insufficient-evidence response and does not call the AI provider.
- Retrieved text is treated as untrusted context in the prompt. This reduces prompt-injection risk but does not guarantee that a cloud model will never generate an unsupported claim.
- The development mock is visibly labeled `mock` in the response and UI. It is not a real cloud AI test.
