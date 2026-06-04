import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class QuestionCreate(BaseModel):
    workspace_id: uuid.UUID
    title: str = Field(..., min_length=5, max_length=500)
    content: str = Field(..., min_length=10)
    related_document_id: Optional[uuid.UUID] = None
    tags: Optional[str] = None


class QuestionUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=5, max_length=500)
    content: Optional[str] = Field(None, min_length=10)


class QuestionListItem(BaseModel):
    id: uuid.UUID
    title: str
    author_name: Optional[str] = None
    status: str
    view_count: int
    upvote_count: int
    answer_count: int
    tags: Optional[str] = None
    has_best_answer: bool
    created_at: datetime

    class Config:
        from_attributes = True


class AnswerResponse(BaseModel):
    id: uuid.UUID
    question_id: uuid.UUID
    author_id: Optional[uuid.UUID] = None
    author_name: Optional[str] = None
    content: str
    is_best: bool
    upvote_count: int
    is_upvoted: bool = False
    follow_ups: list[dict] = []
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class QuestionResponse(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    author_id: Optional[uuid.UUID] = None
    author_name: Optional[str] = None
    title: str
    content: str
    related_document_id: Optional[uuid.UUID] = None
    related_document_title: Optional[str] = None
    status: str
    view_count: int
    upvote_count: int
    answer_count: int
    best_answer_id: Optional[uuid.UUID] = None
    tags: Optional[str] = None
    is_upvoted: bool = False
    answers: list[AnswerResponse] = []
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class AnswerCreate(BaseModel):
    content: str = Field(..., min_length=5)


class VoteRequest(BaseModel):
    target_type: str = Field(..., pattern="^(question|answer)$")
    target_id: uuid.UUID


class FollowUpCreate(BaseModel):
    content: str = Field(..., min_length=5)
