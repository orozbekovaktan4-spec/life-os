import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ChatSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str | None
    status: str
    created_at: datetime
    updated_at: datetime


class ChatMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    role: Literal["user", "assistant"]
    content: str
    metadata_json: dict[str, Any]
    created_at: datetime


class ChatSessionDetailResponse(ChatSessionResponse):
    messages: list[ChatMessageResponse]


class ChatSessionListResponse(BaseModel):
    items: list[ChatSessionResponse]
    total: int
    limit: int
    offset: int


class ChatMessageCreateRequest(BaseModel):
    content: str = Field(min_length=1, max_length=5000)


class ChatCitation(BaseModel):
    memory_id: uuid.UUID
    capture_id: uuid.UUID
    title: str
    excerpt: str | None


class ChatAnswerResponse(BaseModel):
    user_message: ChatMessageResponse
    assistant_message: ChatMessageResponse
    citations: list[ChatCitation]
    provider: str
    model: str
