import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

CaptureSourceType = Literal["text", "voice_transcript", "link", "image_metadata"]


class CaptureCreateRequest(BaseModel):
    source_type: CaptureSourceType = "text"
    raw_content: str = Field(min_length=1, max_length=50000)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)
    device_id: uuid.UUID | None = None
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class CaptureResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    device_id: uuid.UUID | None
    source_type: str
    raw_content: str
    content_hash: str | None
    idempotency_key: str | None
    status: str
    processing_attempts: int
    error_message: str | None
    processed_at: datetime | None
    metadata_json: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class CaptureListResponse(BaseModel):
    items: list[CaptureResponse]
    total: int
    limit: int
    offset: int
