# ADR 0001: Modular Monolith, PostgreSQL + pgvector, and Provider-Independent AI Layer

- **Status**: Accepted
- **Date**: 2026-12-21

## Context

LIFE OS needs to capture multi-device personal data, store structured memories with relationships and vector embeddings, support conversational AI, and remain maintainable by a small engineering team without premature operational complexity.

## Decision

1. **Modular Monolith (FastAPI)**: Organize the backend as a single deployable FastAPI service with strict internal boundaries (`api` -> `services` -> `repositories` -> `models`) rather than microservices.
2. **PostgreSQL 16 + pgvector**: Use PostgreSQL as the single source of truth for relational data, typed memory relationships (`relationships`), and vector similarity (`memory_embeddings` via `pgvector`) instead of introducing a separate graph or vector database.
3. **Provider-Independent AI Layer (`app/agent/base.py`)**: Define `AIProvider` and `EmbeddingProvider` protocols so model vendors can be swapped or run in parallel without coupling domain services to a specific SDK. Also store embeddings in `memory_embeddings` independently of `memories` with a configurable `EMBEDDING_DIMENSION` (default `1536`).

## Consequences

- **Positive**: Transactional consistency across memories, relationships, tasks, and sync events; simpler local development and testing; zero distributed-system overhead in Phase 1; clean migration path if a component is ever extracted later.
- **Negative**: Requires discipline to maintain module boundaries and keep AI/embedding interfaces decoupled from vendor-specific payloads.
