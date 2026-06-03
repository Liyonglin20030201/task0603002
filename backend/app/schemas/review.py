import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel


class ReviewSubmit(BaseModel):
    comment: Optional[str] = None


class ReviewAction(BaseModel):
    comment: Optional[str] = None


class ReviewResponse(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    workspace_id: uuid.UUID
    submitter_id: uuid.UUID
    reviewer_id: Optional[uuid.UUID] = None
    status: str
    comment: Optional[str] = None
    version_number: int
    created_at: datetime
    resolved_at: Optional[datetime] = None
    submitter_name: Optional[str] = None
    reviewer_name: Optional[str] = None
    document_title: Optional[str] = None

    class Config:
        from_attributes = True
