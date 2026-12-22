import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.core.dependencies import get_chat_service, get_current_user
from app.models.user import User
from app.schemas.chat import (
    ChatAnswerResponse,
    ChatMessageCreateRequest,
    ChatSessionDetailResponse,
    ChatSessionListResponse,
    ChatSessionResponse,
)
from app.services.chat_service import ChatService

router = APIRouter(prefix="/chat/sessions", tags=["chat"])


@router.post("", response_model=ChatSessionResponse, status_code=status.HTTP_201_CREATED)
async def create_session(
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ChatService, Depends(get_chat_service)],
) -> ChatSessionResponse:
    return await service.create_session(user_id=current_user.id)


@router.get("", response_model=ChatSessionListResponse)
async def list_sessions(
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ChatService, Depends(get_chat_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ChatSessionListResponse:
    return await service.list_sessions(user_id=current_user.id, limit=limit, offset=offset)


@router.get("/{session_id}", response_model=ChatSessionDetailResponse)
async def get_session(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ChatService, Depends(get_chat_service)],
) -> ChatSessionDetailResponse:
    return await service.get_session(user_id=current_user.id, session_id=session_id)


@router.post("/{session_id}/messages", response_model=ChatAnswerResponse)
async def send_message(
    session_id: uuid.UUID,
    body: ChatMessageCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ChatService, Depends(get_chat_service)],
) -> ChatAnswerResponse:
    return await service.answer(user_id=current_user.id, session_id=session_id, request=body)
