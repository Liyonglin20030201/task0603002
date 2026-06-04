import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel


class CollaborationSessionResponse(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    user_id: uuid.UUID
    user_name: Optional[str] = None
    cursor_color: str
    connected_at: datetime
    last_active_at: datetime
    is_active: bool

    class Config:
        from_attributes = True


class ActiveEditorsResponse(BaseModel):
    document_id: uuid.UUID
    editors: list[CollaborationSessionResponse]
    count: int
