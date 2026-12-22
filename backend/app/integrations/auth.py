from dataclasses import dataclass
from typing import Protocol

import jwt
from jwt import InvalidTokenError

from app.core.config import Settings
from app.core.errors import AuthenticationError


@dataclass(frozen=True, slots=True)
class AuthenticatedIdentity:
    """Verified identity extracted from an authentication token."""

    external_auth_id: str
    email: str | None = None
    provider: str = "supabase"


class AuthProvider(Protocol):
    """Interface for verifying bearer tokens into an AuthenticatedIdentity."""

    async def verify_token(self, token: str) -> AuthenticatedIdentity:
        """Verify a bearer token and return the authenticated identity."""
        ...


class SupabaseJWTAuthProvider:
    """Verifies Supabase-issued JWTs using the configured JWT secret."""

    def __init__(
        self,
        *,
        jwt_secret: str,
        audience: str = "authenticated",
        algorithms: tuple[str, ...] = ("HS256",),
    ) -> None:
        if not jwt_secret:
            raise ValueError("Supabase JWT secret must not be empty.")
        self._jwt_secret = jwt_secret
        self._audience = audience
        self._algorithms = list(algorithms)

    async def verify_token(self, token: str) -> AuthenticatedIdentity:
        if not token:
            raise AuthenticationError("Missing bearer token.")
        try:
            payload = jwt.decode(
                token,
                self._jwt_secret,
                algorithms=self._algorithms,
                audience=self._audience,
            )
        except InvalidTokenError as exc:
            raise AuthenticationError("Invalid or expired authentication token.") from exc

        subject = payload.get("sub")
        if not isinstance(subject, str) or not subject.strip():
            raise AuthenticationError("Token is missing a valid subject claim.")

        email = payload.get("email")
        return AuthenticatedIdentity(
            external_auth_id=subject,
            email=email if isinstance(email, str) else None,
            provider="supabase",
        )


class DevAuthProvider:
    """Isolated development authentication adapter for local/test environments only.

    Accepts tokens in the format ``dev:<identifier>`` (e.g. ``dev:dev@lifeos.local``).
    Never permitted when ``ENVIRONMENT=production``.
    """

    def __init__(self, *, environment: str, default_email: str) -> None:
        if environment == "production":
            raise RuntimeError("DevAuthProvider cannot be instantiated in production.")
        self._default_email = default_email

    async def verify_token(self, token: str) -> AuthenticatedIdentity:
        if not token or not token.startswith("dev:"):
            raise AuthenticationError(
                "Invalid development token. Expected 'dev:<email-or-id>'."
            )
        identifier = token.removeprefix("dev:").strip()
        if not identifier:
            raise AuthenticationError("Development token identifier cannot be empty.")

        email = identifier if "@" in identifier else self._default_email
        return AuthenticatedIdentity(
            external_auth_id=f"dev:{identifier}",
            email=email,
            provider="dev",
        )


def build_auth_provider(settings: Settings) -> AuthProvider:
    """Construct the appropriate AuthProvider from settings.

    Production always requires Supabase JWT verification.
    Development adapter is only used when explicitly enabled in non-production
    environments and Supabase JWT secret is not configured.
    """
    if settings.supabase_jwt_secret:
        return SupabaseJWTAuthProvider(
            jwt_secret=settings.supabase_jwt_secret,
            audience=settings.supabase_jwt_audience,
        )

    if settings.environment != "production" and settings.dev_auth_enabled:
        return DevAuthProvider(
            environment=settings.environment,
            default_email=settings.dev_auth_default_email,
        )

    raise RuntimeError(
        "No authentication provider is configured. Set SUPABASE_JWT_SECRET "
        "or enable DEV_AUTH_ENABLED=true in a non-production environment."
    )
