import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.dependencies import get_current_user, get_memory_service
from app.models.user import User
from app.schemas.memory import (
    MemoryDetailResponse,
    MemoryListResponse,
    MemorySearchResponse,
    SearchMode,
)
from app.services.memory_service import MemoryEngineService

router = APIRouter(prefix="/memories", tags=["memories"])


@router.get("", response_model=MemoryListResponse)
async def list_memories(
    current_user: Annotated[User, Depends(get_current_user)],
    memory_service: Annotated[MemoryEngineService, Depends(get_memory_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> MemoryListResponse:
    """List paginated active memories owned by the authenticated user."""
    return await memory_service.list_memories(
        user_id=current_user.id, limit=limit, offset=offset
    )


@router.get("/search", response_model=MemorySearchResponse)
async def search_memories(
    current_user: Annotated[User, Depends(get_current_user)],
    memory_service: Annotated[MemoryEngineService, Depends(get_memory_service)],
    q: Annotated[str, Query(min_length=1, max_length=500)],
    mode: SearchMode = "hybrid",
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> MemorySearchResponse:
    """Search user memories using semantic, keyword, or hybrid retrieval."""
    return await memory_service.search_memories(
        user_id=current_user.id, query=q, mode=mode, limit=limit
    )


@router.get("/{memory_id}", response_model=MemoryDetailResponse)
async def get_memory_detail(
    memory_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    memory_service: Annotated[MemoryEngineService, Depends(get_memory_service)],
) -> MemoryDetailResponse:
    """Fetch a memory with its source provenance and relationships."""
    return await memory_service.get_memory_detail(
        user_id=current_user.id, memory_id=memory_id
    )
