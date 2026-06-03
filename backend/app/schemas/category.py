import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class CategoryCreate(BaseModel):
    workspace_id: uuid.UUID
    parent_id: Optional[uuid.UUID] = None
    name: str = Field(..., min_length=1, max_length=200)
    sort_order: int = 0


class CategoryUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    sort_order: Optional[int] = None


class CategoryMove(BaseModel):
    parent_id: Optional[uuid.UUID] = None
    sort_order: Optional[int] = None


class CategoryResponse(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    parent_id: Optional[uuid.UUID] = None
    name: str
    path: str
    sort_order: int
    created_at: datetime
    children: list["CategoryResponse"] = []

    class Config:
        from_attributes = True


class TagCreate(BaseModel):
    workspace_id: uuid.UUID
    name: str = Field(..., min_length=1, max_length=100)
    color: str = "#1890ff"


class TagUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    color: Optional[str] = None


class TagResponse(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    name: str
    color: str
    created_at: datetime

    class Config:
        from_attributes = True
