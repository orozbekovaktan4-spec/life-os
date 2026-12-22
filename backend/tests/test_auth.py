from datetime import UTC, datetime, timedelta

import jwt
import pytest
from httpx import AsyncClient

from app.core.errors import AuthenticationError
from app.integrations.auth import DevAuthProvider, SupabaseJWTAuthProvider


async def test_auth_me_requires_bearer_token(client: AsyncClient) -> None:
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 401
    payload = response.json()
    assert payload["error"]["code"] == "authentication_failed"


async def test_auth_me_rejects_invalid_dev_token(client: AsyncClient) -> None:
    response = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer invalid-token"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_failed"


async def test_auth_me_accepts_dev_token_and_ignores_spoofed_user_id(
    client: AsyncClient,
) -> None:
    response = await client.get(
        "/api/v1/auth/me?user_id=00000000-0000-0000-0000-000000000000",
        headers={"Authorization": "Bearer dev:alice@lifeos.local"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["email"] == "alice@lifeos.local"
    assert payload["external_auth_id"] == "dev:alice@lifeos.local"
    assert payload["id"] != "00000000-0000-0000-0000-000000000000"


async def test_supabase_jwt_provider_verifies_valid_token() -> None:
    secret = "test-supabase-jwt-secret-at-least-32-bytes"
    provider = SupabaseJWTAuthProvider(jwt_secret=secret, audience="authenticated")
    token = jwt.encode(
        {
            "sub": "user-uuid-123",
            "email": "bob@example.com",
            "aud": "authenticated",
            "exp": datetime.now(UTC) + timedelta(minutes=10),
        },
        secret,
        algorithm="HS256",
    )

    identity = await provider.verify_token(token)
    assert identity.external_auth_id == "user-uuid-123"
    assert identity.email == "bob@example.com"
    assert identity.provider == "supabase"


async def test_supabase_jwt_provider_rejects_expired_token() -> None:
    secret = "test-supabase-jwt-secret-at-least-32-bytes"
    provider = SupabaseJWTAuthProvider(jwt_secret=secret, audience="authenticated")
    token = jwt.encode(
        {
            "sub": "user-uuid-123",
            "aud": "authenticated",
            "exp": datetime.now(UTC) - timedelta(minutes=5),
        },
        secret,
        algorithm="HS256",
    )

    with pytest.raises(AuthenticationError):
        await provider.verify_token(token)


def test_dev_auth_provider_cannot_run_in_production() -> None:
    with pytest.raises(RuntimeError, match="production"):
        DevAuthProvider(environment="production", default_email="dev@lifeos.local")
