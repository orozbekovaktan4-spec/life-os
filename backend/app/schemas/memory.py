import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

SearchMode = Literal["semantic", "keyword", "hybrid"]


class MemorySourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    capture_id: uuid.UUID
    excerpt: str | None
    capture_raw_content: str | None = None
    capture_source_type: str | None = None
    created_at: datetime


class RelationshipResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_memory_id: uuid.UUID
    target_memory_id: uuid.UUID
    relation_type: str
    weight: float
    rationale: str | None
    created_at: datetime


class MemoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    title: str
    content: str
    memory_type: str
    origin: str
    status: str
    confidence: float | None
    is_user_edited: bool
    metadata_json: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class MemoryDetailResponse(MemoryResponse):
    sources: list[MemorySourceResponse] = []
    outgoing_relationships: list[RelationshipResponse] = []
    incoming_relationships: list[RelationshipResponse] = []


class MemoryListResponse(BaseModel):
    items: list[MemoryResponse]
    total: int
    limit: int
    offset: int


class MemorySearchHit(BaseModel):
    memory: MemoryResponse
    score: float
    match_type: str


class MemorySearchResponse(BaseModel):
    query: str
    mode: SearchMode
    results: list[MemorySearchHit]
