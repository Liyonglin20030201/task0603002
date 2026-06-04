import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class FavoriteCreate(BaseModel):
    document_id: uuid.UUID
    folder_id: Optional[uuid.UUID] = None


class FavoriteMoveRequest(BaseModel):
    folder_id: Optional[uuid.UUID] = None


class FavoriteResponse(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    document_workspace_id: uuid.UUID
    folder_id: Optional[uuid.UUID] = None
    created_at: datetime

    class Config:
        from_attributes = True


class FavoriteCheckResponse(BaseModel):
    is_favorited: bool
    favorite_id: Optional[uuid.UUID] = None


class FavoriteFolderCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    parent_id: Optional[uuid.UUID] = None


class FavoriteFolderUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    parent_id: Optional[uuid.UUID] = None


class FavoriteFolderResponse(BaseModel):
    id: uuid.UUID
    name: str
    parent_id: Optional[uuid.UUID] = None
    sort_order: int
    item_count: int = 0
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class MyDocumentResponse(BaseModel):
    id: uuid.UUID
    title: str
    workspace_id: uuid.UUID
    status: str
    view_count: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
