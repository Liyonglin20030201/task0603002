from uuid import UUID
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, text

from app.database import get_db
from app.models.user import User
from app.models.document import Document, document_tags
from app.models.tag import Tag
from app.models.workspace import WorkspaceMember
from app.dependencies import get_current_user, check_workspace_permission

router = APIRouter(prefix="/search", tags=["搜索"])


@router.get("")
async def search_documents(
    q: str = Query(..., min_length=1),
    workspace_id: UUID | None = None,
    category_id: UUID | None = None,
    tag_ids: str | None = None,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(
        Document,
        func.ts_rank(Document.search_vector, func.plainto_tsquery("chinese", q)).label("rank")
    ).where(
        Document.search_vector.op("@@")(func.plainto_tsquery("chinese", q))
    )

    if workspace_id:
        await check_workspace_permission(db, user, workspace_id, "viewer")
        query = query.where(Document.workspace_id == workspace_id)
    else:
        user_workspaces = select(WorkspaceMember.workspace_id).where(WorkspaceMember.user_id == user.id)
        query = query.where(Document.workspace_id.in_(user_workspaces))

    if category_id:
        query = query.where(Document.category_id == category_id)
    if tag_ids:
        tag_id_list = [UUID(tid.strip()) for tid in tag_ids.split(",")]
        query = query.join(document_tags).where(document_tags.c.tag_id.in_(tag_id_list))

    query = query.order_by(text("rank DESC")).offset((page - 1) * size).limit(size)

    result = await db.execute(query)
    rows = result.all()

    items = []
    for doc, rank in rows:
        headline_result = await db.execute(
            select(func.ts_headline("chinese", Document.content, func.plainto_tsquery("chinese", q)))
            .where(Document.id == doc.id)
        )
        highlight = headline_result.scalar_one_or_none() or ""

        author_name = None
        if doc.author_id:
            ar = await db.execute(select(User.display_name).where(User.id == doc.author_id))
            author_name = ar.scalar_one_or_none()

        items.append({
            "id": str(doc.id),
            "title": doc.title,
            "highlight": highlight[:300],
            "author_name": author_name,
            "status": doc.status,
            "updated_at": doc.updated_at.isoformat(),
            "relevance": float(rank),
        })

    return {"items": items, "page": page, "size": size}


@router.get("/suggest")
async def search_suggest(
    q: str = Query(..., min_length=1),
    workspace_id: UUID | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(Document.title).where(Document.title.ilike(f"%{q}%"))
    if workspace_id:
        await check_workspace_permission(db, user, workspace_id, "viewer")
        query = query.where(Document.workspace_id == workspace_id)
    else:
        user_workspaces = select(WorkspaceMember.workspace_id).where(WorkspaceMember.user_id == user.id)
        query = query.where(Document.workspace_id.in_(user_workspaces))
    query = query.limit(10)

    result = await db.execute(query)
    titles = result.scalars().all()
    return {"suggestions": titles}
