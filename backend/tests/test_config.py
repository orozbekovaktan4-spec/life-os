import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_default_settings_values() -> None:
    settings = Settings(environment="local", dev_auth_enabled=True)
    assert settings.app_name == "LIFE OS"
    assert settings.embedding_dimension == 1536
    assert settings.embedding_model_name == "text-embedding-3-small"


def test_custom_embedding_dimension() -> None:
    settings = Settings(
        environment="test",
        embedding_dimension=768,
        embedding_model_name="nomic-embed-text",
    )
    assert settings.embedding_dimension == 768
    assert settings.embedding_model_name == "nomic-embed-text"


def test_production_forbids_dev_auth() -> None:
    with pytest.raises(ValidationError, match="DEV_AUTH_ENABLED"):
        Settings(
            environment="production",
            dev_auth_enabled=True,
            supabase_jwt_secret="super-secret-jwt-key",
        )


def test_production_requires_supabase_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="SUPABASE_JWT_SECRET"):
        Settings(
            environment="production",
            dev_auth_enabled=False,
            supabase_jwt_secret=None,
        )
