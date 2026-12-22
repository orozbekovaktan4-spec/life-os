from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "LIFE OS"
    app_version: str = "0.1.0"
    environment: Literal["local", "test", "staging", "production"] = "local"
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # Server
    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    # Database (PostgreSQL + pgvector)
    database_url: str = (
        "postgresql+asyncpg://lifeos:lifeos_dev_password@localhost:5432/lifeos"
    )
    database_echo: bool = False
    database_pool_size: int = 10
    database_max_overflow: int = 20

    # Redis & ARQ
    redis_url: str = "redis://localhost:6379/0"

    # Embeddings (configured independently of core Memory model)
    # Initial default 1536 corresponds to OpenAI text-embedding-3-small.
    embedding_dimension: int = Field(default=1536, ge=1, le=16000)
    embedding_model_name: str = "text-embedding-3-small"

    # Cloud AI Provider
    ai_provider: Literal["openai", "mock"] = "mock"
    openai_api_key: str | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    openai_chat_model: str = "gpt-4o-mini"
    ai_timeout_seconds: float = Field(default=30.0, gt=0.0, le=300.0)
    ai_max_retries: int = Field(default=3, ge=0, le=10)
    ai_retry_base_delay_seconds: float = Field(default=1.0, ge=0.1, le=30.0)

    # Authentication (Supabase-compatible)
    supabase_url: str | None = None
    supabase_anon_key: str | None = None
    supabase_jwt_secret: str | None = None
    supabase_jwt_audience: str = "authenticated"

    # Development auth adapter (strictly disallowed in production)
    dev_auth_enabled: bool = False
    dev_auth_default_email: str = "dev@lifeos.local"

    @model_validator(mode="after")
    def validate_security_boundaries(self) -> "Settings":
        if self.environment == "production":
            if self.dev_auth_enabled:
                raise ValueError(
                    "DEV_AUTH_ENABLED cannot be true when ENVIRONMENT=production."
                )
            if not self.supabase_jwt_secret:
                raise ValueError(
                    "SUPABASE_JWT_SECRET must be configured when ENVIRONMENT=production."
                )
            if self.ai_provider == "openai" and not self.openai_api_key:
                raise ValueError(
                    "OPENAI_API_KEY must be configured when AI_PROVIDER=openai in production."
                )
        return self


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
