# LIFE OS — Database Design

## 1. Engine & Extensions

- **Database**: PostgreSQL 16
- **Vector Search**: `pgvector` extension (`CREATE EXTENSION IF NOT EXISTS vector`)
- **Primary Keys**: UUIDv4 (`UUID(as_uuid=True)`) on all tables
- **Timestamps**: Timezone-aware `created_at` and `updated_at` (`DateTime(timezone=True)`)

## 2. Tables

| Table | Purpose | Key Ownership / Constraints |
|---|---|---|
| `users` | Core account mapped to external auth (`external_auth_id`) | Unique `external_auth_id`, unique `email` |
| `devices` | Registered user devices (iOS, macOS, Web, Telegram) | FK `user_id -> users.id` |
| `captures` | Immutable raw user input (`raw_content`), `idempotency_key`, `status`, `processing_attempts`, `error_message`, `processed_at` | FK `user_id`, nullable FK `device_id`, Unique `(user_id, idempotency_key)` |
| `memories` | Editable, reversible personal knowledge units (`origin`: `ai_extracted` \| `user_authored`) | FK `user_id`, `status`, `is_user_edited` |
| `memory_embeddings` | Independent vector storage (`Vector(dim)`) | FK `user_id`, FK `memory_id`, `model_name`, `dimension` |
| `memory_sources` | Provenance links from `memories` to `captures` | Unique `(memory_id, capture_id)` |
| `relationships` | Typed directed links between memories with `rationale` | Unique `(source_memory_id, target_memory_id, relation_type)` |
| `tasks` | Actionable user tasks | FK `user_id`, optional FK `memory_id` |
| `suggestions` | AI-proposed actions awaiting user approval | FK `user_id`, optional FKs `memory_id`, `task_id` |
| `chat_sessions` | Conversational threads | FK `user_id` |
| `chat_messages` | Messages within a chat session | FK `user_id`, FK `session_id` |
| `sync_events` | Idempotent multi-device sync log | Unique `idempotency_key` |
| `audit_logs` | Security and mutation audit trail | Nullable FK `user_id` (`SET NULL`) |

## 3. Embedding Independence

Embeddings live in `memory_embeddings` rather than directly on `memories`.
- `EMBEDDING_DIMENSION` defaults to `1536` (matching `text-embedding-3-small`) and is configurable via environment variables before running migrations.
- Multiple embedding models or versions can be tracked via `model_name`, `dimension`, and `is_active` without altering core memory records.
