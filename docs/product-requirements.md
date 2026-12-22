# LIFE OS — Product Requirements (Foundation)

## 1. Vision

LIFE OS is a cloud-connected, local-first personal AI assistant that reduces cognitive load by capturing information across devices, organizing memories automatically, and suggesting useful next actions without taking unauthorized actions.

## 2. Core Principles

- **Conversational first**: Primary interaction is a focused, distraction-free chat interface.
- **Suggestions only**: AI proposes actions (`Suggestion`) for explicit user approval.
- **Editable & reversible memory**: Users can inspect, edit, archive, or trace any derived memory back to its original capture.
- **Multi-device**: Designed to support Web, iPhone, Mac, and Telegram via idempotent sync (`SyncEvent`).
- **Privacy & ownership**: Strict per-user data isolation enforced at the authentication and repository layers.

## 3. Implemented milestones

- Monorepo structure (`apps/web`, `backend`, `docs`, `infrastructure`).
- FastAPI backend with `/health`, `/api/v1/health`, `/api/v1/auth/me`, structured logging, centralized error handling, and Supabase-compatible auth abstraction.
- PostgreSQL + pgvector schema with 13 tables and reversible Alembic migrations.
- Redis + ARQ worker configuration for retryable background jobs.
- Minimalist Next.js web shell with Chat, Brain, Inbox, Tasks, and Settings navigation.
- Capture ingestion, provenance, embeddings, and memory search (Phase 2).
- User-scoped chat history and sourced answers over saved memories (Phase 3 conversational retrieval slice).

Suggestions, task execution, device integrations, and live Supabase authentication remain future work. AI never executes external actions from chat.
