import uuid
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AuditLog,
    Capture,
    ChatMessage,
    ChatSession,
    Device,
    Memory,
    MemoryEmbedding,
    MemorySource,
    Relationship,
    Suggestion,
    SyncEvent,
    Task,
    User,
)


def test_alembic_migrations_initialized() -> None:
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    script = ScriptDirectory.from_config(alembic_cfg)
    heads = script.get_heads()
    assert heads == ["0002"]


async def test_core_database_models_and_relationships(
    db_session: AsyncSession,
) -> None:
    unique_suffix = uuid.uuid4().hex[:8]
    user = User(
        external_auth_id=f"test:{unique_suffix}",
        email=f"test-{unique_suffix}@lifeos.local",
        display_name="Test User",
    )
    db_session.add(user)
    await db_session.flush()

    device = Device(
        user_id=user.id,
        name="iPhone 16",
        platform="ios",
        device_identifier=f"ios-{unique_suffix}",
    )
    capture = Capture(
        user_id=user.id,
        device=device,
        source_type="note",
        raw_content="Remember to review Q1 architecture goals.",
        content_hash=f"hash-{unique_suffix}",
    )
    memory_a = Memory(
        user_id=user.id,
        title="Q1 Architecture Goals",
        content="Review Q1 architecture goals.",
        memory_type="note",
    )
    memory_b = Memory(
        user_id=user.id,
        title="Engineering Roadmap",
        content="Align Q1 goals with engineering roadmap.",
        memory_type="note",
    )
    db_session.add_all([device, capture, memory_a, memory_b])
    await db_session.flush()

    embedding = MemoryEmbedding(
        user_id=user.id,
        memory_id=memory_a.id,
        model_name="text-embedding-3-small",
        dimension=1536,
        embedding=[0.01] * 1536,
    )
    source = MemorySource(
        user_id=user.id,
        memory_id=memory_a.id,
        capture_id=capture.id,
        excerpt="review Q1 architecture goals",
    )
    rel = Relationship(
        user_id=user.id,
        source_memory_id=memory_a.id,
        target_memory_id=memory_b.id,
        relation_type="relates_to",
        weight=0.9,
    )
    task = Task(
        user_id=user.id,
        memory_id=memory_a.id,
        title="Review Q1 goals",
        priority="high",
    )
    db_session.add_all([embedding, source, rel, task])
    await db_session.flush()

    suggestion = Suggestion(
        user_id=user.id,
        memory_id=memory_a.id,
        task_id=task.id,
        suggestion_type="create_reminder",
        title="Schedule Q1 review",
        rationale="Derived from captured note.",
    )
    chat_session = ChatSession(user_id=user.id, title="Planning")
    db_session.add_all([suggestion, chat_session])
    await db_session.flush()

    chat_message = ChatMessage(
        user_id=user.id,
        session_id=chat_session.id,
        role="user",
        content="What are my Q1 goals?",
    )
    sync_event = SyncEvent(
        user_id=user.id,
        device_id=device.id,
        entity_type="memory",
        entity_id=memory_a.id,
        operation="create",
        idempotency_key=f"sync-{unique_suffix}",
    )
    audit_log = AuditLog(
        user_id=user.id,
        actor_type="user",
        action="memory.created",
        resource_type="memory",
        resource_id=str(memory_a.id),
    )
    db_session.add_all([chat_message, sync_event, audit_log])
    await db_session.flush()

    assert embedding.dimension == 1536
    assert source.capture_id == capture.id
    assert rel.source_memory_id == memory_a.id
    assert rel.target_memory_id == memory_b.id
    assert suggestion.status == "pending"
    assert chat_message.session_id == chat_session.id
