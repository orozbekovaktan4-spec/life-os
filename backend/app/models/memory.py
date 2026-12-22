import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.config import get_settings
from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.user import Device, User
    from app.models.workflow import Suggestion, Task

DEFAULT_EMBEDDING_DIMENSION = get_settings().embedding_dimension


class Capture(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Immutable raw user capture preserved across devices and ingestion."""

    __tablename__ = "captures"
    __table_args__ = (
        Index("ix_captures_user_created", "user_id", "created_at"),
        Index("ix_captures_user_status", "user_id", "status"),
        UniqueConstraint(
            "user_id",
            "idempotency_key",
            name="uq_captures_user_idempotency_key",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    device_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("devices.id", ondelete="SET NULL"), nullable=True, index=True
    )
    source_type: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str | None] = mapped_column(
        String(128), nullable=True, index=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(
        String(128), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    processing_attempts: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, nullable=False
    )

    user: Mapped["User"] = relationship(back_populates="captures")
    device: Mapped["Device | None"] = relationship(back_populates="captures")
    memory_sources: Mapped[list["MemorySource"]] = relationship(
        back_populates="capture", cascade="all, delete-orphan"
    )


class Memory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Structured, editable, and reversible personal memory unit."""

    __tablename__ = "memories"
    __table_args__ = (
        Index("ix_memories_user_status", "user_id", "status"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    memory_type: Mapped[str] = mapped_column(String(64), default="note", nullable=False)
    origin: Mapped[str] = mapped_column(
        String(32), default="ai_extracted", nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_user_edited: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, nullable=False
    )

    user: Mapped["User"] = relationship(back_populates="memories")
    embeddings: Mapped[list["MemoryEmbedding"]] = relationship(
        back_populates="memory", cascade="all, delete-orphan"
    )
    sources: Mapped[list["MemorySource"]] = relationship(
        back_populates="memory", cascade="all, delete-orphan"
    )
    outgoing_relationships: Mapped[list["Relationship"]] = relationship(
        foreign_keys="Relationship.source_memory_id",
        back_populates="source_memory",
        cascade="all, delete-orphan",
    )
    incoming_relationships: Mapped[list["Relationship"]] = relationship(
        foreign_keys="Relationship.target_memory_id",
        back_populates="target_memory",
        cascade="all, delete-orphan",
    )
    tasks: Mapped[list["Task"]] = relationship(back_populates="memory")
    suggestions: Mapped[list["Suggestion"]] = relationship(back_populates="memory")


class MemoryEmbedding(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Vector embeddings stored independently from the core Memory model.

    Allows changing embedding models or dimensions without coupling to core memory rows.
    """

    __tablename__ = "memory_embeddings"
    __table_args__ = (
        Index("ix_memory_embeddings_user_model", "user_id", "model_name"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    memory_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("memories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    dimension: Mapped[int] = mapped_column(
        Integer, default=DEFAULT_EMBEDDING_DIMENSION, nullable=False
    )
    embedding: Mapped[list[float]] = mapped_column(
        Vector(DEFAULT_EMBEDDING_DIMENSION), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    memory: Mapped["Memory"] = relationship(back_populates="embeddings")


class MemorySource(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Provenance link connecting a Memory back to its original Capture."""

    __tablename__ = "memory_sources"
    __table_args__ = (
        Index("ix_memory_sources_memory_capture", "memory_id", "capture_id", unique=True),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    memory_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("memories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    capture_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("captures.id", ondelete="CASCADE"), nullable=False, index=True
    )
    excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)

    memory: Mapped["Memory"] = relationship(back_populates="sources")
    capture: Mapped["Capture"] = relationship(back_populates="memory_sources")


class Relationship(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Typed directed relationship between two Memories inside PostgreSQL."""

    __tablename__ = "relationships"
    __table_args__ = (
        Index(
            "ix_relationships_source_target_type",
            "source_memory_id",
            "target_memory_id",
            "relation_type",
            unique=True,
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_memory_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("memories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_memory_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("memories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    relation_type: Mapped[str] = mapped_column(String(64), nullable=False)
    weight: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, nullable=False
    )

    source_memory: Mapped["Memory"] = relationship(
        foreign_keys=[source_memory_id], back_populates="outgoing_relationships"
    )
    target_memory: Mapped["Memory"] = relationship(
        foreign_keys=[target_memory_id], back_populates="incoming_relationships"
    )
