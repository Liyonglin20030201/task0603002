import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class RelationCreate(BaseModel):
    target_id: uuid.UUID
    relation_type: str = Field(..., pattern="^(reference|related|depends_on)$")


class RelationResponse(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    source_id: uuid.UUID
    target_id: uuid.UUID
    relation_type: str
    created_by: Optional[uuid.UUID] = None
    created_at: datetime
    source_title: Optional[str] = None
    target_title: Optional[str] = None

    class Config:
        from_attributes = True


class GraphNode(BaseModel):
    id: str
    title: str
    status: str
    category_id: Optional[str] = None
    category_name: Optional[str] = None
    author_id: Optional[str] = None
    author_name: Optional[str] = None
    tags: list[str] = []


class GraphEdge(BaseModel):
    source: str
    target: str
    type: str
    label: Optional[str] = None


class GraphResponse(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]
