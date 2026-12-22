import uuid

from app.agent.base import EmbeddingProvider, ExtractedMemoryCandidate
from app.core.errors import NotFoundError
from app.models.memory import Capture, Memory
from app.repositories.memory_repository import MemoryRepository
from app.schemas.memory import (
    MemoryDetailResponse,
    MemoryListResponse,
    MemoryResponse,
    MemorySearchHit,
    MemorySearchResponse,
    MemorySourceResponse,
    RelationshipResponse,
    SearchMode,
)

# Cosine similarity threshold above which an incoming candidate is treated as a duplicate
DUPLICATE_SIMILARITY_THRESHOLD = 0.94
# Cosine similarity threshold for creating an explainable relationship between memories
RELATED_SIMILARITY_THRESHOLD = 0.35


class MemoryEngineService:
    """Domain service for memory creation, deduplication, provenance, relationships, and search."""

    def __init__(
        self,
        *,
        memory_repository: MemoryRepository,
        embedding_provider: EmbeddingProvider,
    ) -> None:
        self._repo = memory_repository
        self._embedding_provider = embedding_provider

    async def list_memories(
        self, *, user_id: uuid.UUID, limit: int = 20, offset: int = 0
    ) -> MemoryListResponse:
        items, total = await self._repo.list_paginated(
            user_id=user_id, limit=limit, offset=offset
        )
        return MemoryListResponse(
            items=[MemoryResponse.model_validate(item) for item in items],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def get_memory_detail(
        self, *, user_id: uuid.UUID, memory_id: uuid.UUID
    ) -> MemoryDetailResponse:
        memory = await self._repo.get_detail_for_user(
            user_id=user_id, memory_id=memory_id
        )
        if memory is None:
            raise NotFoundError("Memory not found.")

        sources = [
            MemorySourceResponse(
                id=src.id,
                capture_id=src.capture_id,
                excerpt=src.excerpt,
                capture_raw_content=src.capture.raw_content if src.capture else None,
                capture_source_type=src.capture.source_type if src.capture else None,
                created_at=src.created_at,
            )
            for src in memory.sources
        ]

        return MemoryDetailResponse(
            id=memory.id,
            user_id=memory.user_id,
            title=memory.title,
            content=memory.content,
            memory_type=memory.memory_type,
            origin=memory.origin,
            status=memory.status,
            confidence=memory.confidence,
            is_user_edited=memory.is_user_edited,
            metadata_json=memory.metadata_json,
            created_at=memory.created_at,
            updated_at=memory.updated_at,
            sources=sources,
            outgoing_relationships=[
                RelationshipResponse.model_validate(r)
                for r in memory.outgoing_relationships
            ],
            incoming_relationships=[
                RelationshipResponse.model_validate(r)
                for r in memory.incoming_relationships
            ],
        )

    async def search_memories(
        self,
        *,
        user_id: uuid.UUID,
        query: str,
        mode: SearchMode = "hybrid",
        limit: int = 10,
    ) -> MemorySearchResponse:
        hits_by_id: dict[uuid.UUID, MemorySearchHit] = {}

        if mode in ("semantic", "hybrid"):
            query_vector = await self._embedding_provider.embed_text(query)
            semantic_rows = await self._repo.semantic_search(
                user_id=user_id, query_vector=query_vector, limit=limit
            )
            for memory, similarity in semantic_rows:
                hits_by_id[memory.id] = MemorySearchHit(
                    memory=MemoryResponse.model_validate(memory),
                    score=round(max(0.0, min(1.0, similarity)), 4),
                    match_type="semantic",
                )

        if mode in ("keyword", "hybrid"):
            keyword_rows = await self._repo.keyword_search(
                user_id=user_id, query=query, limit=limit
            )
            for rank, memory in enumerate(keyword_rows):
                keyword_score = round(max(0.1, 1.0 - rank * 0.05), 4)
                if memory.id in hits_by_id:
                    existing = hits_by_id[memory.id]
                    hits_by_id[memory.id] = MemorySearchHit(
                        memory=existing.memory,
                        score=round(max(existing.score, keyword_score), 4),
                        match_type="hybrid",
                    )
                else:
                    hits_by_id[memory.id] = MemorySearchHit(
                        memory=MemoryResponse.model_validate(memory),
                        score=keyword_score,
                        match_type="keyword",
                    )

        sorted_hits = sorted(
            hits_by_id.values(), key=lambda h: h.score, reverse=True
        )[:limit]
        return MemorySearchResponse(query=query, mode=mode, results=sorted_hits)

    async def ingest_candidate(
        self,
        *,
        user_id: uuid.UUID,
        capture: Capture,
        candidate: ExtractedMemoryCandidate,
        extraction_metadata: dict[str, object],
    ) -> Memory:
        """Create or update a Memory with provenance, embedding, and relationships."""
        embedding_text = f"{candidate.title}\n{candidate.content}"
        vector = await self._embedding_provider.embed_text(embedding_text)

        similar_memories = await self._repo.semantic_search(
            user_id=user_id, query_vector=vector, limit=5
        )

        # Duplicate detection: if a highly similar memory exists, update/link rather than duplicate
        duplicate_target: Memory | None = None
        if similar_memories:
            top_memory, top_score = similar_memories[0]
            if (
                top_score >= DUPLICATE_SIMILARITY_THRESHOLD
                and not top_memory.is_user_edited
            ):
                duplicate_target = top_memory

        if duplicate_target is not None:
            memory = duplicate_target
            if candidate.content not in memory.content:
                memory.content = f"{memory.content}\n\n{candidate.content}"
            if candidate.confidence > (memory.confidence or 0.0):
                memory.confidence = candidate.confidence
            memory.metadata_json = {
                **memory.metadata_json,
                **extraction_metadata,
                "last_merged_capture_id": str(capture.id),
            }
        else:
            memory = await self._repo.create_memory(
                user_id=user_id,
                title=candidate.title,
                content=candidate.content,
                memory_type=candidate.memory_type,
                origin="ai_extracted",
                confidence=candidate.confidence,
                metadata_json={
                    **extraction_metadata,
                    "entities": candidate.entities,
                    "concepts": candidate.concepts,
                },
            )
            await self._repo.add_embedding(
                user_id=user_id,
                memory_id=memory.id,
                model_name=self._embedding_provider.model_name,
                dimension=self._embedding_provider.dimension,
                vector=vector,
            )

        # Always retain source provenance linking Memory -> Capture
        await self._repo.add_source(
            user_id=user_id,
            memory_id=memory.id,
            capture_id=capture.id,
            excerpt=candidate.source_excerpt or capture.raw_content[:240],
        )

        # Create explainable relationships to related existing memories
        for related_memory, similarity in similar_memories:
            if related_memory.id == memory.id:
                continue
            if similarity >= RELATED_SIMILARITY_THRESHOLD:
                await self._repo.add_relationship(
                    user_id=user_id,
                    source_memory_id=memory.id,
                    target_memory_id=related_memory.id,
                    relation_type="relates_to",
                    weight=round(similarity, 4),
                    rationale=(
                        f"Semantic similarity {round(similarity, 2)} between "
                        f"'{memory.title}' and '{related_memory.title}'."
                    ),
                )

        return memory
