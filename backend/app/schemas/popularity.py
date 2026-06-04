import uuid
from datetime import datetime, date
from typing import Optional
from pydantic import BaseModel


class DocumentStatsResponse(BaseModel):
    document_id: uuid.UUID
    view_count: int
    download_count: int
    comment_count: int
    favorite_count: int
    popularity_score: float

    class Config:
        from_attributes = True


class RankingItem(BaseModel):
    rank: int
    document_id: uuid.UUID
    title: str
    author_name: Optional[str] = None
    view_count: int = 0
    download_count: int = 0
    comment_count: int = 0
    favorite_count: int = 0
    score: float = 0.0


class RankingResponse(BaseModel):
    period: str
    start_date: date
    end_date: date
    items: list[RankingItem]
