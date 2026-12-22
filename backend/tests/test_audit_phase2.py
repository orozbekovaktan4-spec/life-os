import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from pydantic import ValidationError
from sqlalchemy import func, select

from app.agent.factory import build_ai_provider, build_embedding_provider
from app.core.config import Settings
from app.core.errors import ExternalServiceError
from app.database.session import create_engine, create_session_factory
from app.integrations.arq import recover_stuck_captures
from app.models.memory import Capture, Memory, MemorySource, Relationship
from app.models.user import Device, User
from app.services.capture_pipeline import CaptureProcessingPipeline


class _ContentEchoFailingAI:
    async def complete_chat(self, request):  # type: ignore[no-untyped-def]
        raise RuntimeError("secret-user-content-should-not-leak")

    async def extract_capture(self, *, text: str, source_type: str):  # type: ignore[no-untyped-def]
        raise RuntimeError(f"Failed while reading: {text}")


async def test_concurrent_duplicate_jobs_do_not_create_duplicate_memories(
    client: AsyncClient, test_settings: Settings
) -> None:
    headers = {"Authorization": f"Bearer dev:race-{uuid.uuid4().hex[:8]}@lifeos.local"}
    resp = await client.post(
        "/api/v1/captures",
        headers=headers,
        json={"source_type": "text", "raw_content": "Concurrent race safety check."},
    )
    assert resp.status_code == 201
    capture_id = uuid.UUID(resp.json()["id"])
    user_id = uuid.UUID(resp.json()["user_id"])

    engine = create_engine(test_settings)
    session_factory = create_session_factory(engine)
    pipeline = CaptureProcessingPipeline(
        session_factory=session_factory,
        ai_provider=build_ai_provider(test_settings),
        embedding_provider=build_embedding_provider(test_settings),
    )

    await asyncio.gather(
        pipeline.process_capture(capture_id=capture_id, user_id=user_id),
        pipeline.process_capture(capture_id=capture_id, user_id=user_id),
    )

    async with session_factory() as session:
        mem_count = (
            await session.execute(
                select(func.count()).select_from(Memory).where(Memory.user_id == user_id)
            )
        ).scalar_one()
        assert mem_count == 1
    await engine.dispose()


async def test_stuck_pending_capture_recovery_cron(
    client: AsyncClient, test_settings: Settings
) -> None:
    headers = {"Authorization": f"Bearer dev:stuck-{uuid.uuid4().hex[:8]}@lifeos.local"}
    resp = await client.post(
        "/api/v1/captures",
        headers=headers,
        json={"source_type": "text", "raw_content": "Stuck pending capture recovery."},
    )
    assert resp.status_code == 201
    capture_id = uuid.UUID(resp.json()["id"])

    engine = create_engine(test_settings)
    session_factory = create_session_factory(engine)

    # Backdate updated_at to simulate a capture that missed Redis enqueue >60s ago
    async with session_factory() as session:
        cap = (
            await session.execute(select(Capture).where(Capture.id == capture_id))
        ).scalar_one()
        cap.updated_at = datetime.now(UTC) - timedelta(minutes=2)
        await session.commit()

    enqueued: list[tuple[str, str]] = []

    class _FakePool:
        async def enqueue_job(self, fn_name: str, cap_id: str, usr_id: str, **_kwargs):  # type: ignore[no-untyped-def]
            enqueued.append((cap_id, usr_id))

    count = await recover_stuck_captures(
        {"session_factory": session_factory, "redis": _FakePool()}
    )
    assert count >= 1
    assert any(c_id == str(capture_id) for c_id, _ in enqueued)
    await engine.dispose()


async def test_cross_user_device_id_rejected_and_error_sanitized(
    client: AsyncClient, test_settings: Settings
) -> None:
    user_a_headers = {"Authorization": f"Bearer dev:deva-{uuid.uuid4().hex[:8]}@lifeos.local"}
    user_b_headers = {"Authorization": f"Bearer dev:devb-{uuid.uuid4().hex[:8]}@lifeos.local"}

    me_a = (await client.get("/api/v1/auth/me", headers=user_a_headers)).json()
    user_a_id = uuid.UUID(me_a["id"])

    engine = create_engine(test_settings)
    session_factory = create_session_factory(engine)
    async with session_factory() as session:
        device = Device(
            user_id=user_a_id,
            name="Alice Mac",
            platform="macos",
            device_identifier=f"mac-{uuid.uuid4().hex[:8]}",
        )
        session.add(device)
        await session.commit()
        device_id = device.id

    # User B cannot attach User A's device_id to a capture
    bad_resp = await client.post(
        "/api/v1/captures",
        headers=user_b_headers,
        json={
            "source_type": "text",
            "raw_content": "Trying to spoof device_id",
            "device_id": str(device_id),
        },
    )
    assert bad_resp.status_code == 404

    # Sensitive content in unexpected exception is NOT written to capture.error_message
    cap_resp = await client.post(
        "/api/v1/captures",
        headers=user_a_headers,
        json={"source_type": "text", "raw_content": "TOP_SECRET_USER_PHRASE"},
    )
    cap_id = uuid.UUID(cap_resp.json()["id"])

    failing_pipeline = CaptureProcessingPipeline(
        session_factory=session_factory,
        ai_provider=_ContentEchoFailingAI(),
        embedding_provider=build_embedding_provider(test_settings),
    )
    with pytest.raises(RuntimeError):
        await failing_pipeline.process_capture(capture_id=cap_id, user_id=user_a_id)

    failed = (await client.get(f"/api/v1/captures/{cap_id}", headers=user_a_headers)).json()
    assert "TOP_SECRET_USER_PHRASE" not in (failed["error_message"] or "")
    await engine.dispose()


def test_production_requires_openai_key_when_openai_selected() -> None:
    with pytest.raises(ValidationError, match="OPENAI_API_KEY"):
        Settings(
            environment="production",
            dev_auth_enabled=False,
            supabase_jwt_secret="secret",
            ai_provider="openai",
            openai_api_key=None,
        )


async def test_memory_quality_six_scenarios(
    client: AsyncClient, test_settings: Settings
) -> None:
    headers = {"Authorization": f"Bearer dev:qual-{uuid.uuid4().hex[:8]}@lifeos.local"}
    engine = create_engine(test_settings)
    session_factory = create_session_factory(engine)
    pipeline = CaptureProcessingPipeline(
        session_factory=session_factory,
        ai_provider=build_ai_provider(test_settings),
        embedding_provider=build_embedding_provider(test_settings),
    )

    scenarios = [
        ("new_thought", "LIFE OS uses PostgreSQL and pgvector for local-first memory."),
        ("related_project", "Project milestone: tune PostgreSQL pgvector index for LIFE OS."),
        ("repeated_reworded", "LIFE OS relies on PostgreSQL with pgvector for memory storage."),
        ("contradictory", "Actually, the architecture review moved from Thursday to Friday at 3pm."),
        ("commitment_deadline", "I promised Sarah I will send the Q1 budget by Friday at 5pm."),
        ("ambiguous", "Maybe I should move to Berlin next spring? Not sure yet."),
    ]

    capture_ids: dict[str, uuid.UUID] = {}
    user_id: uuid.UUID | None = None
    for label, text in scenarios:
        resp = await client.post(
            "/api/v1/captures",
            headers=headers,
            json={"source_type": "text", "raw_content": text},
        )
        assert resp.status_code == 201
        data = resp.json()
        user_id = uuid.UUID(data["user_id"])
        capture_ids[label] = uuid.UUID(data["id"])
        processed = await pipeline.process_capture(
            capture_id=capture_ids[label], user_id=user_id
        )
        assert processed.status == "processed"

    assert user_id is not None

    # Verify memories, provenance, relationships, commitments, and ambiguous confidence
    memories_resp = await client.get("/api/v1/memories", headers=headers, params={"limit": 50})
    assert memories_resp.status_code == 200
    memories = memories_resp.json()["items"]

    # Ambiguous statement must not be stored as a high-confidence fact
    ambiguous_mem = next(m for m in memories if "Berlin" in m["content"])
    assert ambiguous_mem["memory_type"] != "fact"
    assert ambiguous_mem["confidence"] <= 0.6

    # Commitment with deadline must retain possible_commitments and provenance
    commit_mem = next(m for m in memories if "Sarah" in m["content"])
    assert len(commit_mem["metadata_json"]["possible_commitments"]) >= 1
    detail = (await client.get(f"/api/v1/memories/{commit_mem['id']}", headers=headers)).json()
    assert len(detail["sources"]) == 1
    assert "Sarah" in detail["sources"][0]["capture_raw_content"]

    # Related project thought should create at least one explainable relationship
    async with session_factory() as session:
        rels = (
            await session.execute(
                select(Relationship).where(Relationship.user_id == user_id)
            )
        ).scalars().all()
        assert len(rels) >= 1
        assert all(r.rationale for r in rels)

    await engine.dispose()
