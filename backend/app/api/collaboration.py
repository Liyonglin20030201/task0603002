import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update

from app.database import get_db
from app.dependencies import get_current_user, check_workspace_permission
from app.models.user import User
from app.models.document import Document
from app.models.collaboration import CollaborationSession, YDocState
from app.schemas.collaboration import ActiveEditorsResponse, CollaborationSessionResponse

CURSOR_COLORS = [
    "#1890ff", "#52c41a", "#fa8c16", "#eb2f96",
    "#722ed1", "#13c2c2", "#f5222d", "#faad14",
    "#2f54eb", "#a0d911", "#fa541c", "#597ef7",
]

router = APIRouter(prefix="/collab", tags=["协同编辑"])


def get_color_for_user(user_id: uuid.UUID) -> str:
    return CURSOR_COLORS[hash(str(user_id)) % len(CURSOR_COLORS)]


@router.get("/documents/{document_id}/sessions", response_model=ActiveEditorsResponse)
async def get_active_sessions(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    doc_result = await db.execute(select(Document).where(Document.id == document_id))
    doc = doc_result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")

    await check_workspace_permission(db, current_user, doc.workspace_id)

    result = await db.execute(
        select(CollaborationSession)
        .where(CollaborationSession.document_id == document_id, CollaborationSession.is_active == True)
        .order_by(CollaborationSession.connected_at)
    )
    sessions = result.scalars().all()

    editors = []
    for session in sessions:
        user_result = await db.execute(select(User).where(User.id == session.user_id))
        user = user_result.scalar_one_or_none()
        editors.append(CollaborationSessionResponse(
            id=session.id,
            document_id=session.document_id,
            user_id=session.user_id,
            user_name=user.display_name if user else None,
            cursor_color=session.cursor_color,
            connected_at=session.connected_at,
            last_active_at=session.last_active_at,
            is_active=session.is_active,
        ))

    return ActiveEditorsResponse(
        document_id=document_id,
        editors=editors,
        count=len(editors),
    )


@router.post("/documents/{document_id}/join")
async def join_session(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    doc_result = await db.execute(select(Document).where(Document.id == document_id))
    doc = doc_result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")

    await check_workspace_permission(db, current_user, doc.workspace_id, "editor")

    existing = await db.execute(
        select(CollaborationSession).where(
            CollaborationSession.document_id == document_id,
            CollaborationSession.user_id == current_user.id,
            CollaborationSession.is_active == True,
        )
    )
    session = existing.scalar_one_or_none()

    if session:
        session.last_active_at = datetime.now(timezone.utc)
    else:
        session = CollaborationSession(
            document_id=document_id,
            user_id=current_user.id,
            cursor_color=get_color_for_user(current_user.id),
        )
        db.add(session)

    await db.flush()

    return {
        "session_id": str(session.id),
        "cursor_color": session.cursor_color,
        "message": "已加入协同编辑",
    }


@router.post("/documents/{document_id}/leave")
async def leave_session(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await db.execute(
        update(CollaborationSession)
        .where(
            CollaborationSession.document_id == document_id,
            CollaborationSession.user_id == current_user.id,
            CollaborationSession.is_active == True,
        )
        .values(is_active=False)
    )
    await db.flush()
    return {"message": "已离开协同编辑"}


@router.post("/documents/{document_id}/save")
async def save_document(
    document_id: uuid.UUID,
    data: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    doc_result = await db.execute(select(Document).where(Document.id == document_id))
    doc = doc_result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")

    await check_workspace_permission(db, current_user, doc.workspace_id, "editor")

    content = data.get("content")
    if content is not None:
        doc.content = content
        doc.last_editor_id = current_user.id
        doc.current_version += 1

        from app.models.document import DocumentVersion
        version = DocumentVersion(
            document_id=doc.id,
            version_number=doc.current_version,
            title=doc.title,
            content=content,
            change_summary="协同编辑保存",
            author_id=current_user.id,
        )
        db.add(version)

    await db.flush()
    return {"message": "已保存", "version": doc.current_version}
