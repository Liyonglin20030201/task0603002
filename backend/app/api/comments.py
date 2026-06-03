from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.database import get_db
from app.models.user import User
from app.models.document import Document
from app.models.comment import Comment
from app.models.notification import Notification
from app.schemas.comment import CommentCreate, CommentUpdate, CommentResponse
from app.dependencies import get_current_user, check_workspace_permission

router = APIRouter(tags=["评论"])


async def _get_document_workspace_id(db: AsyncSession, document_id: UUID) -> UUID:
    result = await db.execute(select(Document.workspace_id).where(Document.id == document_id))
    workspace_id = result.scalar_one_or_none()
    if not workspace_id:
        raise HTTPException(status_code=404, detail="文档不存在")
    return workspace_id


@router.get("/documents/{document_id}/comments", response_model=list[CommentResponse])
async def list_comments(document_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    workspace_id = await _get_document_workspace_id(db, document_id)
    await check_workspace_permission(db, user, workspace_id, "viewer")

    result = await db.execute(
        select(Comment).where(Comment.document_id == document_id, Comment.parent_id == None)
        .order_by(Comment.created_at)
    )
    comments = result.scalars().all()

    items = []
    for c in comments:
        author_name = None
        if c.author_id:
            ar = await db.execute(select(User.display_name).where(User.id == c.author_id))
            author_name = ar.scalar_one_or_none()

        replies_result = await db.execute(
            select(Comment).where(Comment.parent_id == c.id).order_by(Comment.created_at)
        )
        replies = []
        for r in replies_result.scalars().all():
            r_author = None
            if r.author_id:
                rar = await db.execute(select(User.display_name).where(User.id == r.author_id))
                r_author = rar.scalar_one_or_none()
            replies.append(CommentResponse(
                id=r.id, document_id=r.document_id, author_id=r.author_id,
                author_name=r_author, parent_id=r.parent_id, content=r.content,
                mentioned_users=r.mentioned_users or [], is_resolved=r.is_resolved,
                created_at=r.created_at, updated_at=r.updated_at, replies=[]
            ))

        items.append(CommentResponse(
            id=c.id, document_id=c.document_id, author_id=c.author_id,
            author_name=author_name, parent_id=c.parent_id, content=c.content,
            mentioned_users=c.mentioned_users or [], is_resolved=c.is_resolved,
            created_at=c.created_at, updated_at=c.updated_at, replies=replies
        ))
    return items


@router.post("/documents/{document_id}/comments", response_model=CommentResponse, status_code=201)
async def create_comment(
    document_id: UUID, data: CommentCreate,
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
):
    workspace_id = await _get_document_workspace_id(db, document_id)
    await check_workspace_permission(db, user, workspace_id, "viewer")

    comment = Comment(
        document_id=document_id,
        author_id=user.id,
        parent_id=data.parent_id,
        content=data.content,
        mentioned_users=data.mentioned_users,
    )
    db.add(comment)
    await db.flush()

    for mentioned_id in data.mentioned_users:
        notification = Notification(
            user_id=mentioned_id,
            type="mention",
            title=f"{user.display_name} 在评论中提到了你",
            content=data.content[:200],
            reference_type="document",
            reference_id=document_id,
        )
        db.add(notification)

    await db.flush()
    await db.refresh(comment)
    return CommentResponse(
        id=comment.id, document_id=comment.document_id, author_id=comment.author_id,
        author_name=user.display_name, parent_id=comment.parent_id, content=comment.content,
        mentioned_users=comment.mentioned_users or [], is_resolved=comment.is_resolved,
        created_at=comment.created_at, updated_at=comment.updated_at, replies=[]
    )


@router.put("/comments/{comment_id}", response_model=CommentResponse)
async def update_comment(
    comment_id: UUID, data: CommentUpdate,
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Comment).where(Comment.id == comment_id))
    comment = result.scalar_one_or_none()
    if not comment:
        raise HTTPException(status_code=404, detail="评论不存在")

    workspace_id = await _get_document_workspace_id(db, comment.document_id)
    await check_workspace_permission(db, user, workspace_id, "viewer")

    if comment.author_id != user.id:
        raise HTTPException(status_code=403, detail="只能编辑自己的评论")

    comment.content = data.content
    await db.flush()
    await db.refresh(comment)
    return CommentResponse(
        id=comment.id, document_id=comment.document_id, author_id=comment.author_id,
        author_name=user.display_name, parent_id=comment.parent_id, content=comment.content,
        mentioned_users=comment.mentioned_users or [], is_resolved=comment.is_resolved,
        created_at=comment.created_at, updated_at=comment.updated_at, replies=[]
    )


@router.delete("/comments/{comment_id}", status_code=204)
async def delete_comment(comment_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Comment).where(Comment.id == comment_id))
    comment = result.scalar_one_or_none()
    if not comment:
        raise HTTPException(status_code=404, detail="评论不存在")

    workspace_id = await _get_document_workspace_id(db, comment.document_id)
    await check_workspace_permission(db, user, workspace_id, "viewer")

    if comment.author_id != user.id and not user.is_superadmin:
        raise HTTPException(status_code=403, detail="无权删除此评论")
    await db.delete(comment)


@router.put("/comments/{comment_id}/resolve")
async def resolve_comment(comment_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Comment).where(Comment.id == comment_id))
    comment = result.scalar_one_or_none()
    if not comment:
        raise HTTPException(status_code=404, detail="评论不存在")

    workspace_id = await _get_document_workspace_id(db, comment.document_id)
    await check_workspace_permission(db, user, workspace_id, "editor")

    comment.is_resolved = not comment.is_resolved
    await db.flush()
    return {"is_resolved": comment.is_resolved}
