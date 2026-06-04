import uuid
from datetime import date, datetime, timedelta, timezone
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.database import get_db
from app.dependencies import get_current_user, check_workspace_permission
from app.models.user import User
from app.models.document import Document
from app.models.popularity import DocumentStats, PopularitySnapshot, DocumentViewLog
from app.schemas.popularity import DocumentStatsResponse, RankingItem, RankingResponse

router = APIRouter(prefix="/popularity", tags=["热度统计"])


@router.get("/rankings", response_model=RankingResponse)
async def get_rankings(
    workspace_id: uuid.UUID = Query(...),
    period: str = Query("weekly", regex="^(daily|weekly|monthly)$"),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await check_workspace_permission(db, current_user, workspace_id)

    today = date.today()
    if period == "daily":
        start_date = today
    elif period == "weekly":
        start_date = today - timedelta(days=7)
    else:
        start_date = today - timedelta(days=30)

    query = (
        select(
            PopularitySnapshot.document_id,
            func.sum(PopularitySnapshot.view_count).label("total_views"),
            func.sum(PopularitySnapshot.download_count).label("total_downloads"),
            func.sum(PopularitySnapshot.comment_count).label("total_comments"),
            func.sum(PopularitySnapshot.favorite_count).label("total_favorites"),
            func.sum(PopularitySnapshot.score).label("total_score"),
        )
        .where(
            PopularitySnapshot.workspace_id == workspace_id,
            PopularitySnapshot.date >= start_date,
        )
        .group_by(PopularitySnapshot.document_id)
        .order_by(func.sum(PopularitySnapshot.score).desc())
        .limit(limit)
    )
    result = await db.execute(query)
    rows = result.all()

    items = []
    for rank, row in enumerate(rows, 1):
        doc_result = await db.execute(
            select(Document).where(Document.id == row.document_id)
        )
        doc = doc_result.scalar_one_or_none()
        if not doc:
            continue

        author_name = None
        if doc.author_id:
            from app.models.user import User as UserModel
            author_result = await db.execute(select(UserModel).where(UserModel.id == doc.author_id))
            author = author_result.scalar_one_or_none()
            author_name = author.display_name if author else None

        items.append(RankingItem(
            rank=rank,
            document_id=row.document_id,
            title=doc.title,
            author_name=author_name,
            view_count=int(row.total_views or 0),
            download_count=int(row.total_downloads or 0),
            comment_count=int(row.total_comments or 0),
            favorite_count=int(row.total_favorites or 0),
            score=float(row.total_score or 0),
        ))

    return RankingResponse(
        period=period,
        start_date=start_date,
        end_date=today,
        items=items,
    )


@router.get("/documents/{document_id}/stats", response_model=DocumentStatsResponse)
async def get_document_stats(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    doc_result = await db.execute(select(Document).where(Document.id == document_id))
    doc = doc_result.scalar_one_or_none()
    if not doc:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="文档不存在")

    await check_workspace_permission(db, current_user, doc.workspace_id)

    stats_result = await db.execute(
        select(DocumentStats).where(DocumentStats.document_id == document_id)
    )
    stats = stats_result.scalar_one_or_none()

    if stats:
        return DocumentStatsResponse(
            document_id=document_id,
            view_count=stats.view_count,
            download_count=stats.download_count,
            comment_count=stats.comment_count,
            favorite_count=stats.favorite_count,
            popularity_score=stats.popularity_score,
        )

    return DocumentStatsResponse(
        document_id=document_id,
        view_count=doc.view_count,
        download_count=0,
        comment_count=0,
        favorite_count=0,
        popularity_score=0.0,
    )


@router.get("/trending", response_model=list[RankingItem])
async def get_trending(
    workspace_id: uuid.UUID = Query(...),
    limit: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await check_workspace_permission(db, current_user, workspace_id)

    today = date.today()
    recent_start = today - timedelta(days=3)
    prev_start = today - timedelta(days=7)

    recent_query = (
        select(
            PopularitySnapshot.document_id,
            func.sum(PopularitySnapshot.score).label("recent_score"),
        )
        .where(
            PopularitySnapshot.workspace_id == workspace_id,
            PopularitySnapshot.date >= recent_start,
        )
        .group_by(PopularitySnapshot.document_id)
    )
    recent_result = await db.execute(recent_query)
    recent_scores = {row.document_id: float(row.recent_score or 0) for row in recent_result.all()}

    prev_query = (
        select(
            PopularitySnapshot.document_id,
            func.sum(PopularitySnapshot.score).label("prev_score"),
        )
        .where(
            PopularitySnapshot.workspace_id == workspace_id,
            PopularitySnapshot.date >= prev_start,
            PopularitySnapshot.date < recent_start,
        )
        .group_by(PopularitySnapshot.document_id)
    )
    prev_result = await db.execute(prev_query)
    prev_scores = {row.document_id: float(row.prev_score or 0) for row in prev_result.all()}

    growth = []
    for doc_id, recent in recent_scores.items():
        prev = prev_scores.get(doc_id, 0)
        if prev > 0:
            growth_rate = (recent - prev) / prev
        else:
            growth_rate = recent
        growth.append((doc_id, growth_rate, recent))

    growth.sort(key=lambda x: x[1], reverse=True)

    items = []
    for rank, (doc_id, _, score) in enumerate(growth[:limit], 1):
        doc_result = await db.execute(select(Document).where(Document.id == doc_id))
        doc = doc_result.scalar_one_or_none()
        if not doc:
            continue
        items.append(RankingItem(
            rank=rank,
            document_id=doc_id,
            title=doc.title,
            score=score,
        ))

    return items
