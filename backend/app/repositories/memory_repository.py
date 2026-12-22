import uuid
import re
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.memory import (
    Memory,
    MemoryEmbedding,
    MemorySource,
    Relationship,
)
from app.repositories.base import UserScopedRepository


class MemoryRepository(UserScopedRepository[Memory]):
    """User-scoped repository for Memories, Embeddings, Sources, and Relationships."""

    model = Memory

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def create_memory(
        self,
        *,
        user_id: uuid.UUID,
        title: str,
        content: str,
        memory_type: str = "note",
        origin: str = "ai_extracted",
        confidence: float | None = None,
        metadata_json: dict[str, Any] | None = None,
    ) -> Memory:
        memory = Memory(
            user_id=user_id,
            title=title,
            content=content,
            memory_type=memory_type,
            origin=origin,
            status="active",
            confidence=confidence,
            is_user_edited=False,
            metadata_json=metadata_json or {},
        )
        self._session.add(memory)
        await self._session.flush()
        return memory

    async def get_detail_for_user(
        self, *, user_id: uuid.UUID, memory_id: uuid.UUID
    ) -> Memory | None:
        stmt = (
            self._scoped_select(user_id)
            .where(Memory.id == memory_id)
            .options(
                selectinload(Memory.sources).selectinload(MemorySource.capture),
                selectinload(Memory.outgoing_relationships),
                selectinload(Memory.incoming_relationships),
            )
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_paginated(
        self,
        *,
        user_id: uuid.UUID,
        status: str = "active",
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Memory], int]:
        stmt = (
            self._scoped_select(user_id)
            .where(Memory.status == status)
            .order_by(Memory.updated_at.desc())
            .limit(limit)
            .offset(offset)
        )
        count_stmt = (
            select(func.count())
            .select_from(Memory)
            .where(Memory.user_id == user_id, Memory.status == status)
        )
        items_res = await self._session.execute(stmt)
        count_res = await self._session.execute(count_stmt)
        return list(items_res.scalars().all()), int(count_res.scalar_one())

    async def add_source(
        self,
        *,
        user_id: uuid.UUID,
        memory_id: uuid.UUID,
        capture_id: uuid.UUID,
        excerpt: str | None = None,
    ) -> MemorySource:
        existing_stmt = select(MemorySource).where(
            MemorySource.memory_id == memory_id,
            MemorySource.capture_id == capture_id,
        )
        existing = (await self._session.execute(existing_stmt)).scalar_one_or_none()
        if existing is not None:
            return existing

        source = MemorySource(
            user_id=user_id,
            memory_id=memory_id,
            capture_id=capture_id,
            excerpt=excerpt,
        )
        self._session.add(source)
        await self._session.flush()
        return source

    async def add_embedding(
        self,
        *,
        user_id: uuid.UUID,
        memory_id: uuid.UUID,
        model_name: str,
        dimension: int,
        vector: list[float],
    ) -> MemoryEmbedding:
        emb = MemoryEmbedding(
            user_id=user_id,
            memory_id=memory_id,
            model_name=model_name,
            dimension=dimension,
            embedding=vector,
            is_active=True,
        )
        self._session.add(emb)
        await self._session.flush()
        return emb

    async def add_relationship(
        self,
        *,
        user_id: uuid.UUID,
        source_memory_id: uuid.UUID,
        target_memory_id: uuid.UUID,
        relation_type: str,
        weight: float = 1.0,
        rationale: str | None = None,
        metadata_json: dict[str, Any] | None = None,
    ) -> Relationship:
        existing_stmt = select(Relationship).where(
            Relationship.source_memory_id == source_memory_id,
            Relationship.target_memory_id == target_memory_id,
            Relationship.relation_type == relation_type,
        )
        existing = (await self._session.execute(existing_stmt)).scalar_one_or_none()
        if existing is not None:
            return existing

        rel = Relationship(
            user_id=user_id,
            source_memory_id=source_memory_id,
            target_memory_id=target_memory_id,
            relation_type=relation_type,
            weight=weight,
            rationale=rationale,
            metadata_json=metadata_json or {},
        )
        self._session.add(rel)
        await self._session.flush()
        return rel

    async def keyword_search(
        self, *, user_id: uuid.UUID, query: str, limit: int = 10
    ) -> list[Memory]:
        stopwords = {"the", "and", "for", "are", "was", "were", "what", "where", "when", "which", "about", "with", "that", "this", "have", "know", "tell", "please", "your", "from"}
        terms = [term for term in dict.fromkeys(re.findall(r"[\w-]{3,}", query.lower())) if term not in stopwords][:8]
        if not terms:
            return []
        stmt = (
            self._scoped_select(user_id)
            .where(
                Memory.status == "active",
                or_(*(condition for term in terms for condition in (
                    Memory.title.ilike(f"%{term}%"),
                    Memory.content.ilike(f"%{term}%"),
                ))),
            )
            .order_by(Memory.updated_at.desc())
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def semantic_search(
        self,
        *,
        user_id: uuid.UUID,
        query_vector: list[float],
        limit: int = 10,
    ) -> list[tuple[Memory, float]]:
        distance_expr = MemoryEmbedding.embedding.cosine_distance(query_vector)
        stmt = (
            select(Memory, (1.0 - distance_expr).label("similarity"))
            .join(MemoryEmbedding, MemoryEmbedding.memory_id == Memory.id)
            .where(
                Memory.user_id == user_id,
                Memory.status == "active",
                MemoryEmbedding.user_id == user_id,
                MemoryEmbedding.is_active.is_(True),
            )
            .order_by(distance_expr.asc())
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return [(row[0], float(row[1])) for row in result.all()]
