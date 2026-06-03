import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class CommentCreate(BaseModel):
    content: str = Field(..., min_length=1)
    parent_id: Optional[uuid.UUID] = None
    mentioned_users: list[uuid.UUID] = []


class CommentUpdate(BaseModel):
    content: str = Field(..., min_length=1)


class CommentResponse(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    author_id: Optional[uuid.UUID] = None
    author_name: Optional[str] = None
    parent_id: Optional[uuid.UUID] = None
    content: str
    mentioned_users: list[uuid.UUID] = []
    is_resolved: bool
    created_at: datetime
    updated_at: datetime
    replies: list["CommentResponse"] = []

    class Config:
        from_attributes = True


class NotificationResponse(BaseModel):
    id: uuid.UUID
    type: str
    title: str
    content: Optional[str] = None
    reference_type: Optional[str] = None
    reference_id: Optional[uuid.UUID] = None
    is_read: bool
    created_at: datetime

    class Config:
        from_attributes = True


class FileResponse(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    document_id: Optional[uuid.UUID] = None
    original_name: str
    file_size: int
    mime_type: str
    file_extension: Optional[str] = None
    is_previewable: bool
    created_at: datetime

    class Config:
        from_attributes = True
