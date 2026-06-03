import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class DocumentCreate(BaseModel):
    workspace_id: uuid.UUID
    category_id: Optional[uuid.UUID] = None
    title: str = Field(..., min_length=1, max_length=500)
    content: Optional[str] = None
    content_type: str = "markdown"
    status: str = "draft"
    tag_ids: Optional[list[uuid.UUID]] = None


class DocumentUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=500)
    content: Optional[str] = None
    category_id: Optional[uuid.UUID] = None
    status: Optional[str] = None
    change_summary: Optional[str] = None


class DocumentResponse(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    category_id: Optional[uuid.UUID] = None
    title: str
    content: Optional[str] = None
    content_type: str
    author_id: Optional[uuid.UUID] = None
    last_editor_id: Optional[uuid.UUID] = None
    status: str
    is_pinned: bool
    view_count: int
    current_version: int
    created_at: datetime
    updated_at: datetime
    tags: list[dict] = []
    lock_info: Optional[dict] = None

    class Config:
        from_attributes = True


class DocumentListItem(BaseModel):
    id: uuid.UUID
    title: str
    status: str
    author_name: Optional[str] = None
    category_name: Optional[str] = None
    is_pinned: bool
    view_count: int
    updated_at: datetime
    tags: list[dict] = []


class VersionResponse(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    version_number: int
    title: str
    content: Optional[str] = None
    change_summary: Optional[str] = None
    author_id: Optional[uuid.UUID] = None
    author_name: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class LockResponse(BaseModel):
    document_id: uuid.UUID
    user_id: uuid.UUID
    username: str
    acquired_at: datetime
    expires_at: datetime
