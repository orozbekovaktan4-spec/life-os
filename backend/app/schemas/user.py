import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class UserProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    external_auth_id: str
    email: str
    display_name: str | None
    is_active: bool
    created_at: datetime
