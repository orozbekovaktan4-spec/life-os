from app.core.errors import AuthenticationError
from app.integrations.auth import AuthenticatedIdentity, AuthProvider
from app.models.user import User
from app.repositories.user_repository import UserRepository


class AuthService:
    """Resolves verified bearer tokens into active local User records."""

    def __init__(
        self, *, auth_provider: AuthProvider, user_repository: UserRepository
    ) -> None:
        self._auth_provider = auth_provider
        self._user_repository = user_repository

    async def authenticate_token(self, token: str) -> User:
        identity: AuthenticatedIdentity = await self._auth_provider.verify_token(token)
        user = await self._user_repository.get_by_external_auth_id(
            identity.external_auth_id
        )
        if user is None:
            fallback_email = (
                identity.email
                or f"{identity.external_auth_id}@users.lifeos.invalid"
            )
            user = await self._user_repository.create(
                external_auth_id=identity.external_auth_id,
                email=fallback_email,
            )

        if not user.is_active:
            raise AuthenticationError(
                "User account is inactive.",
                code="user_inactive",
            )
        return user
