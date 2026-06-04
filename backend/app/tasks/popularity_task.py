import asyncio
import logging
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.document import Document
from app.models.popularity import DocumentStats, DocumentViewLog, PopularitySnapshot
from app.models.comment import Comment
from app.models.favorite import Favorite

logger = logging.getLogger(__name__)

VIEW_WEIGHT = 1.0
DOWNLOAD_WEIGHT = 3.0
COMMENT_WEIGHT = 5.0
FAVORITE_WEIGHT = 4.0


async def compute_daily_snapshot(session_factory: async_sessionmaker):
    async with session_factory() as db:
        today = date.today()
        yesterday = today - timedelta(days=1)
        start_time = datetime.combine(yesterday, datetime.min.time()).replace(tzinfo=timezone.utc)
        end_time = datetime.combine(today, datetime.min.time()).replace(tzinfo=timezone.utc)

        docs_result = await db.execute(select(Document))
        documents = docs_result.scalars().all()

        for doc in documents:
            view_count_result = await db.execute(
                select(func.count()).select_from(DocumentViewLog).where(
                    DocumentViewLog.document_id == doc.id,
                    DocumentViewLog.viewed_at >= start_time,
                    DocumentViewLog.viewed_at < end_time,
                )
            )
            daily_views = view_count_result.scalar() or 0

            comment_count_result = await db.execute(
                select(func.count()).select_from(Comment).where(
                    Comment.document_id == doc.id,
                    Comment.created_at >= start_time,
                    Comment.created_at < end_time,
                )
            )
            daily_comments = comment_count_result.scalar() or 0

            fav_count_result = await db.execute(
                select(func.count()).select_from(Favorite).where(
                    Favorite.document_id == doc.id,
                    Favorite.created_at >= start_time,
                    Favorite.created_at < end_time,
                )
            )
            daily_favorites = fav_count_result.scalar() or 0

            score = (
                daily_views * VIEW_WEIGHT
                + daily_comments * COMMENT_WEIGHT
                + daily_favorites * FAVORITE_WEIGHT
            )

            existing = await db.execute(
                select(PopularitySnapshot).where(
                    PopularitySnapshot.document_id == doc.id,
                    PopularitySnapshot.date == yesterday,
                )
            )
            if existing.scalar_one_or_none():
                await db.execute(
                    update(PopularitySnapshot)
                    .where(
                        PopularitySnapshot.document_id == doc.id,
                        PopularitySnapshot.date == yesterday,
                    )
                    .values(
                        view_count=daily_views,
                        comment_count=daily_comments,
                        favorite_count=daily_favorites,
                        score=score,
                    )
                )
            else:
                snapshot = PopularitySnapshot(
                    document_id=doc.id,
                    workspace_id=doc.workspace_id,
                    date=yesterday,
                    view_count=daily_views,
                    download_count=0,
                    comment_count=daily_comments,
                    favorite_count=daily_favorites,
                    score=score,
                )
                db.add(snapshot)

            stats_result = await db.execute(
                select(DocumentStats).where(DocumentStats.document_id == doc.id)
            )
            stats = stats_result.scalar_one_or_none()
            total_views = doc.view_count
            total_comments_result = await db.execute(
                select(func.count()).select_from(Comment).where(Comment.document_id == doc.id)
            )
            total_comments = total_comments_result.scalar() or 0
            total_favs_result = await db.execute(
                select(func.count()).select_from(Favorite).where(Favorite.document_id == doc.id)
            )
            total_favs = total_favs_result.scalar() or 0

            total_score = (
                total_views * VIEW_WEIGHT
                + total_comments * COMMENT_WEIGHT
                + total_favs * FAVORITE_WEIGHT
            )

            if stats:
                stats.view_count = total_views
                stats.comment_count = total_comments
                stats.favorite_count = total_favs
                stats.popularity_score = total_score
            else:
                stats = DocumentStats(
                    document_id=doc.id,
                    view_count=total_views,
                    download_count=0,
                    comment_count=total_comments,
                    favorite_count=total_favs,
                    popularity_score=total_score,
                )
                db.add(stats)

        await db.commit()
        logger.info(f"Daily popularity snapshot computed for {len(documents)} documents")


async def popularity_scheduler(session_factory: async_sessionmaker):
    while True:
        now = datetime.now(timezone.utc)
        tomorrow = (now + timedelta(days=1)).replace(hour=2, minute=0, second=0, microsecond=0)
        wait_seconds = (tomorrow - now).total_seconds()
        await asyncio.sleep(wait_seconds)
        try:
            await compute_daily_snapshot(session_factory)
        except Exception as e:
            logger.error(f"Popularity snapshot computation failed: {e}")
