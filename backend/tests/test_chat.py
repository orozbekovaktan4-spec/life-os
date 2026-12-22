import uuid

from httpx import AsyncClient

from app.agent.factory import build_ai_provider, build_embedding_provider
from app.core.config import Settings
from app.database.session import create_engine, create_session_factory
from app.services.capture_pipeline import CaptureProcessingPipeline


async def test_chat_auth_validation_and_ownership(client: AsyncClient) -> None:
    assert (await client.post("/api/v1/chat/sessions")).status_code == 401
    alice = {"Authorization": f"Bearer dev:chat-alice-{uuid.uuid4()}@lifeos.local"}
    bob = {"Authorization": f"Bearer dev:chat-bob-{uuid.uuid4()}@lifeos.local"}
    created = await client.post("/api/v1/chat/sessions", headers=alice)
    assert created.status_code == 201
    session_id = created.json()["id"]
    assert (await client.get(f"/api/v1/chat/sessions/{session_id}", headers=bob)).status_code == 404
    assert (await client.post(f"/api/v1/chat/sessions/{session_id}/messages", headers=bob, json={"content": "private?"})).status_code == 404
    assert (await client.post(f"/api/v1/chat/sessions/{session_id}/messages", headers=alice, json={"content": ""})).status_code == 422
    listing = await client.get("/api/v1/chat/sessions", headers=bob)
    assert listing.status_code == 200
    assert listing.json()["total"] == 0


async def test_chat_no_evidence_and_persisted_history(client: AsyncClient) -> None:
    headers = {"Authorization": f"Bearer dev:chat-empty-{uuid.uuid4()}@lifeos.local"}
    created = await client.post("/api/v1/chat/sessions", headers=headers)
    session_id = created.json()["id"]
    answer = await client.post(
        f"/api/v1/chat/sessions/{session_id}/messages",
        headers=headers,
        json={"content": "What do I know about zebras?"},
    )
    assert answer.status_code == 200
    assert answer.json()["citations"] == []
    assert answer.json()["provider"] == "none"
    assert "couldn't find" in answer.json()["assistant_message"]["content"]
    detail = await client.get(f"/api/v1/chat/sessions/{session_id}", headers=headers)
    assert detail.status_code == 200
    assert [m["role"] for m in detail.json()["messages"]] == ["user", "assistant"]


async def test_chat_retrieves_own_memory_and_source(
    client: AsyncClient, test_settings: Settings
) -> None:
    headers = {"Authorization": f"Bearer dev:chat-source-{uuid.uuid4()}@lifeos.local"}
    capture = await client.post(
        "/api/v1/captures", headers=headers,
        json={"source_type": "text", "raw_content": "Kubernetes cluster migration is planned for March."},
    )
    assert capture.status_code == 201
    engine = create_engine(test_settings)
    pipeline = CaptureProcessingPipeline(
        session_factory=create_session_factory(engine),
        ai_provider=build_ai_provider(test_settings),
        embedding_provider=build_embedding_provider(test_settings),
    )
    await pipeline.process_capture(
        capture_id=uuid.UUID(capture.json()["id"]),
        user_id=uuid.UUID(capture.json()["user_id"]),
    )
    await engine.dispose()
    created = await client.post("/api/v1/chat/sessions", headers=headers)
    answer = await client.post(
        f"/api/v1/chat/sessions/{created.json()['id']}/messages",
        headers=headers,
        json={"content": "What is the Kubernetes cluster migration plan?"},
    )
    assert answer.status_code == 200
    assert answer.json()["provider"] == "mock"
    assert answer.json()["citations"][0]["capture_id"] == capture.json()["id"]
    assert "Kubernetes cluster migration is planned for March" in answer.json()["assistant_message"]["content"]
    assert answer.json()["assistant_message"]["metadata_json"]["citations"]
