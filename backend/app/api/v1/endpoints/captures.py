import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.core.dependencies import get_capture_service, get_current_user
from app.models.user import User
from app.schemas.capture import (
    CaptureCreateRequest,
    CaptureListResponse,
    CaptureResponse,
)
from app.services.capture_service import CaptureService

router = APIRouter(prefix="/captures", tags=["captures"])


@router.post("", response_model=CaptureResponse, status_code=status.HTTP_201_CREATED)
async def create_capture(
    payload: CaptureCreateRequest,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    capture_service: Annotated[CaptureService, Depends(get_capture_service)],
) -> CaptureResponse:
    """Persist a user capture idempotently and enqueue asynchronous processing."""
    capture, created_new = await capture_service.create_capture(
        user_id=current_user.id, payload=payload
    )
    if not created_new:
        response.status_code = status.HTTP_200_OK
    return capture


@router.get("", response_model=CaptureListResponse)
async def list_captures(
    current_user: Annotated[User, Depends(get_current_user)],
    capture_service: Annotated[CaptureService, Depends(get_capture_service)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> CaptureListResponse:
    """List paginated captures owned by the authenticated user."""
    return await capture_service.list_captures(
        user_id=current_user.id,
        status=status_filter,
        limit=limit,
        offset=offset,
    )


@router.get("/{capture_id}", response_model=CaptureResponse)
async def get_capture(
    capture_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    capture_service: Annotated[CaptureService, Depends(get_capture_service)],
) -> CaptureResponse:
    """Fetch a single capture owned by the authenticated user."""
    return await capture_service.get_capture(
        user_id=current_user.id, capture_id=capture_id
    )


@router.post("/{capture_id}/retry", response_model=CaptureResponse)
async def retry_capture(
    capture_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    capture_service: Annotated[CaptureService, Depends(get_capture_service)],
) -> CaptureResponse:
    """Reset a failed or pending capture and re-enqueue processing."""
    return await capture_service.retry_capture(
        user_id=current_user.id, capture_id=capture_id
    )
