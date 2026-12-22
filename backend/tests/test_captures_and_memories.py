import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.agent.base import CaptureExtractionResult, ChatCompletionRequest, ChatCompletionResponse
from app.agent.factory import build_ai_provider, build_embedding_provider
from app.core.config import Settings
from app.core.errors import ExternalServiceError
from app.database.session import create_engine, create_session_factory
from app.models.memory import Capture, MemoryEmbedding, MemorySource, Relationship
from app.services.capture_pipeline import CaptureProcessingPipeline


class _FailingAIProvider:
    async def complete_chat(
        self, request: ChatCompletionRequest
    ) -> ChatCompletionResponse:
        raise ExternalServiceError("Simulated AI failure")

    async def extract_capture(
        self, *, text: str, source_type: str
    ) -> CaptureExtractionResult:
        raise ExternalServiceError("Simulated AI failure")


async def test_capture_endpoints_require_auth(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/captures",
        json={"source_type": "text", "raw_content": "Unauthenticated thought"},
    )
    assert resp.status_code == 401


async def test_create_capture_idempotency_and_inbox_listing(
    client: AsyncClient,
) -> None:
    headers = {"Authorization": f"Bearer dev:user-{uuid.uuid4().hex[:8]}@lifeos.local"}
    idem_key = f"idem-{uuid.uuid4().hex}"

    r1 = await client.post(
        "/api/v1/captures",
        headers=headers,
        json={
            "source_type": "text",
            "raw_content": "Architecture note: keep pgvector embeddings separate.",
            "idempotency_key": idem_key,
        },
    )
    assert r1.status_code == 201
    c1 = r1.json()
    assert c1["status"] == "pending"

    # Submitting the exact same request with the same idempotency_key returns existing capture
    r2 = await client.post(
        "/api/v1/captures",
        headers=headers,
        json={
            "source_type": "text",
            "raw_content": "Architecture note: keep pgvector embeddings separate.",
            "idempotency_key": idem_key,
        },
    )
    assert r2.status_code == 200
    assert r2.json()["id"] == c1["id"]

    # Inbox listing returns the capture
    listing = await client.get("/api/v1/captures", headers=headers)
    assert listing.status_code == 200
    assert listing.json()["total"] >= 1
    assert any(item["id"] == c1["id"] for item in listing.json()["items"])


async def test_cross_user_isolation_for_captures_and_memories(
    client: AsyncClient, test_settings: Settings
) -> None:
    user_a_headers = {
        "Authorization": f"Bearer dev:alice-{uuid.uuid4().hex[:8]}@lifeos.local"
    }
    user_b_headers = {
        "Authorization": f"Bearer dev:bob-{uuid.uuid4().hex[:8]}@lifeos.local"
    }

    create_resp = await client.post(
        "/api/v1/captures",
        headers=user_a_headers,
        json={
            "source_type": "voice_transcript",
            "raw_content": "Private personal reflection about career goals.",
        },
    )
    assert create_resp.status_code == 201
    capture_id = create_resp.json()["id"]
    user_a_id = create_resp.json()["user_id"]

    # User B cannot read or retry User A's capture
    assert (
        await client.get(f"/api/v1/captures/{capture_id}", headers=user_b_headers)
    ).status_code == 404
    assert (
        await client.post(f"/api/v1/captures/{capture_id}/retry", headers=user_b_headers)
    ).status_code == 404

    # Process User A's capture
    engine = create_engine(test_settings)
    session_factory = create_session_factory(engine)
    pipeline = CaptureProcessingPipeline(
        session_factory=session_factory,
        ai_provider=build_ai_provider(test_settings),
        embedding_provider=build_embedding_provider(test_settings),
    )
    await pipeline.process_capture(
        capture_id=uuid.UUID(capture_id), user_id=uuid.UUID(user_a_id)
    )
    await engine.dispose()

    # User A sees the memory; User B does not
    mem_a = await client.get("/api/v1/memories", headers=user_a_headers)
    assert mem_a.status_code == 200
    assert mem_a.json()["total"] == 1
    memory_id = mem_a.json()["items"][0]["id"]

    assert (
        await client.get(f"/api/v1/memories/{memory_id}", headers=user_b_headers)
    ).status_code == 404


async def test_full_pipeline_memory_provenance_relationships_and_search(
    client: AsyncClient, test_settings: Settings
) -> None:
    headers = {"Authorization": f"Bearer dev:pipe-{uuid.uuid4().hex[:8]}@lifeos.local"}

    c1_resp = await client.post(
        "/api/v1/captures",
        headers=headers,
        json={
            "source_type": "text",
            "raw_content": "Kubernetes cluster migration checklist for Q1 infrastructure.",
        },
    )
    c2_resp = await client.post(
        "/api/v1/captures",
        headers=headers,
        json={
            "source_type": "link",
            "raw_content": "https://kubernetes.io/docs/concepts/cluster-administration/",
            "metadata_json": {"notes": "Kubernetes cluster administration reference"},
        },
    )
    assert c1_resp.status_code == 201
    assert c2_resp.status_code == 201
    c1 = c1_resp.json()
    c2 = c2_resp.json()
    user_id = uuid.UUID(c1["user_id"])

    engine = create_engine(test_settings)
    session_factory = create_session_factory(engine)
    pipeline = CaptureProcessingPipeline(
        session_factory=session_factory,
        ai_provider=build_ai_provider(test_settings),
        embedding_provider=build_embedding_provider(test_settings),
    )

    processed_1 = await pipeline.process_capture(
        capture_id=uuid.UUID(c1["id"]), user_id=user_id
    )
    assert processed_1.status == "processed"

    # Re-running already processed capture is an idempotent no-op
    processed_again = await pipeline.process_capture(
        capture_id=uuid.UUID(c1["id"]), user_id=user_id
    )
    assert processed_again.status == "processed"

    processed_2 = await pipeline.process_capture(
        capture_id=uuid.UUID(c2["id"]), user_id=user_id
    )
    assert processed_2.status == "processed"

    # Verify MemorySource, MemoryEmbedding, and Relationship persisted in DB
    async with session_factory() as session:
        sources = (
            await session.execute(
                select(MemorySource).where(MemorySource.user_id == user_id)
            )
        ).scalars().all()
        embeddings = (
            await session.execute(
                select(MemoryEmbedding).where(MemoryEmbedding.user_id == user_id)
            )
        ).scalars().all()
        relationships = (
            await session.execute(
                select(Relationship).where(Relationship.user_id == user_id)
            )
        ).scalars().all()
        assert len(sources) >= 2
        assert len(embeddings) >= 2
        assert len(relationships) >= 1

    await engine.dispose()

    # Keyword search
    kw_resp = await client.get(
        "/api/v1/memories/search",
        headers=headers,
        params={"q": "Kubernetes", "mode": "keyword"},
    )
    assert kw_resp.status_code == 200
    assert len(kw_resp.json()["results"]) >= 1

    # Semantic search
    sem_resp = await client.get(
        "/api/v1/memories/search",
        headers=headers,
        params={"q": "cluster infrastructure migration", "mode": "semantic"},
    )
    assert sem_resp.status_code == 200
    assert len(sem_resp.json()["results"]) >= 1

    # Memory detail includes original source provenance
    memory_id = sem_resp.json()["results"][0]["memory"]["id"]
    detail_resp = await client.get(f"/api/v1/memories/{memory_id}", headers=headers)
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["origin"] == "ai_extracted"
    assert len(detail["sources"]) >= 1
    assert detail["sources"][0]["capture_raw_content"] is not None


async def test_failed_ai_provider_and_retry_flow(
    client: AsyncClient, test_settings: Settings
) -> None:
    headers = {"Authorization": f"Bearer dev:retry-{uuid.uuid4().hex[:8]}@lifeos.local"}
    resp = await client.post(
        "/api/v1/captures",
        headers=headers,
        json={"source_type": "text", "raw_content": "Retryable capture thought."},
    )
    assert resp.status_code == 201
    capture_id = uuid.UUID(resp.json()["id"])
    user_id = uuid.UUID(resp.json()["user_id"])

    engine = create_engine(test_settings)
    session_factory = create_session_factory(engine)
    failing_pipeline = CaptureProcessingPipeline(
        session_factory=session_factory,
        ai_provider=_FailingAIProvider(),
        embedding_provider=build_embedding_provider(test_settings),
    )

    with pytest.raises(ExternalServiceError):
        await failing_pipeline.process_capture(capture_id=capture_id, user_id=user_id)

    # Capture is marked failed and no memories were committed
    failed_resp = await client.get(f"/api/v1/captures/{capture_id}", headers=headers)
    assert failed_resp.status_code == 200
    assert failed_resp.json()["status"] == "failed"
    assert "ExternalServiceError" in (failed_resp.json()["error_message"] or "")

    # Retry endpoint resets capture to pending
    retry_resp = await client.post(
        f"/api/v1/captures/{capture_id}/retry", headers=headers
    )
    assert retry_resp.status_code == 200
    assert retry_resp.json()["status"] == "pending"

    # Succeeds on retry with healthy provider
    healthy_pipeline = CaptureProcessingPipeline(
        session_factory=session_factory,
        ai_provider=build_ai_provider(test_settings),
        embedding_provider=build_embedding_provider(test_settings),
    )
    recovered = await healthy_pipeline.process_capture(
        capture_id=capture_id, user_id=user_id
    )
    assert recovered.status == "processed"
    await engine.dispose()
