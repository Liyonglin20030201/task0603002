from uuid import UUID
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, delete

from app.database import get_db
from app.config import settings
from app.models.user import User
from app.models.document import Document, DocumentVersion, DocumentLock, document_tags
from app.models.tag import Tag
from app.models.category import Category
from app.models.popularity import DocumentViewLog
from app.schemas.document import (
    DocumentCreate, DocumentUpdate, DocumentResponse,
    DocumentListItem, VersionResponse, LockResponse
)
from app.dependencies import get_current_user, check_workspace_permission
from app.api.audit_utils import create_audit_log

router = APIRouter(prefix="/documents", tags=["文档"])


@router.get("", response_model=list[DocumentListItem])
async def list_documents(
    workspace_id: UUID,
    category_id: UUID | None = None,
    tag_id: UUID | None = None,
    status: str | None = None,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await check_workspace_permission(db, user, workspace_id, "viewer")

    query = select(Document).where(Document.workspace_id == workspace_id)
    if category_id:
        query = query.where(Document.category_id == category_id)
    if status:
        query = query.where(Document.status == status)
    if tag_id:
        query = query.join(document_tags).where(document_tags.c.tag_id == tag_id)

    query = query.order_by(Document.is_pinned.desc(), Document.updated_at.desc())
    query = query.offset((page - 1) * size).limit(size)

    result = await db.execute(query)
    documents = result.scalars().all()

    items = []
    for doc in documents:
        author_name = None
        if doc.author_id:
            author_result = await db.execute(select(User.display_name).where(User.id == doc.author_id))
            author_name = author_result.scalar_one_or_none()

        category_name = None
        if doc.category_id:
            cat_result = await db.execute(select(Category.name).where(Category.id == doc.category_id))
            category_name = cat_result.scalar_one_or_none()

        tag_result = await db.execute(
            select(Tag).join(document_tags).where(document_tags.c.document_id == doc.id)
        )
        tags = [{"id": str(t.id), "name": t.name, "color": t.color} for t in tag_result.scalars().all()]

        items.append(DocumentListItem(
            id=doc.id, title=doc.title, status=doc.status,
            author_name=author_name, category_name=category_name,
            is_pinned=doc.is_pinned, view_count=doc.view_count,
            updated_at=doc.updated_at, tags=tags
        ))
    return items


@router.post("", response_model=DocumentResponse, status_code=201)
async def create_document(data: DocumentCreate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await check_workspace_permission(db, user, data.workspace_id, "editor")

    doc = Document(
        workspace_id=data.workspace_id,
        category_id=data.category_id,
        title=data.title,
        content=data.content,
        content_type=data.content_type,
        author_id=user.id,
        last_editor_id=user.id,
        status=data.status,
    )
    db.add(doc)
    await db.flush()

    if data.tag_ids:
        for tag_id in data.tag_ids:
            await db.execute(document_tags.insert().values(document_id=doc.id, tag_id=tag_id))

    version = DocumentVersion(
        document_id=doc.id, version_number=1,
        title=doc.title, content=doc.content,
        change_summary="初始创建", author_id=user.id
    )
    db.add(version)
    await db.flush()
    await db.refresh(doc)
    await create_audit_log(
        db, user_id=user.id, workspace_id=data.workspace_id,
        action="document.create", resource_type="document", resource_id=doc.id,
    )
    return doc


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(document_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Document).where(Document.id == document_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")

    await check_workspace_permission(db, user, doc.workspace_id, "viewer")

    doc.view_count += 1
    view_log = DocumentViewLog(document_id=doc.id, user_id=user.id)
    db.add(view_log)
    await db.flush()

    tag_result = await db.execute(
        select(Tag).join(document_tags).where(document_tags.c.document_id == doc.id)
    )
    tags = [{"id": str(t.id), "name": t.name, "color": t.color} for t in tag_result.scalars().all()]

    lock_info = None
    lock_result = await db.execute(
        select(DocumentLock).where(DocumentLock.document_id == doc.id, DocumentLock.is_active == True)
    )
    lock = lock_result.scalar_one_or_none()
    if lock and lock.expires_at > datetime.now(timezone.utc):
        lock_user = await db.execute(select(User).where(User.id == lock.user_id))
        lu = lock_user.scalar_one_or_none()
        lock_info = {
            "user_id": str(lock.user_id),
            "username": lu.display_name if lu else "未知",
            "acquired_at": lock.acquired_at.isoformat(),
            "expires_at": lock.expires_at.isoformat(),
        }

    response = DocumentResponse(
        id=doc.id, workspace_id=doc.workspace_id, category_id=doc.category_id,
        title=doc.title, content=doc.content, content_type=doc.content_type,
        author_id=doc.author_id, last_editor_id=doc.last_editor_id,
        status=doc.status, is_pinned=doc.is_pinned, view_count=doc.view_count,
        current_version=doc.current_version, created_at=doc.created_at,
        updated_at=doc.updated_at, tags=tags, lock_info=lock_info
    )
    return response


@router.put("/{document_id}", response_model=DocumentResponse)
async def update_document(
    document_id: UUID, data: DocumentUpdate,
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Document).where(Document.id == document_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")

    await check_workspace_permission(db, user, doc.workspace_id, "editor")

    lock_result = await db.execute(
        select(DocumentLock).where(
            DocumentLock.document_id == document_id,
            DocumentLock.is_active == True,
        )
    )
    lock = lock_result.scalar_one_or_none()
    if lock and lock.user_id != user.id and lock.expires_at > datetime.now(timezone.utc):
        raise HTTPException(status_code=409, detail="文档正被其他用户编辑")

    if data.title is not None:
        doc.title = data.title
    if data.content is not None:
        doc.content = data.content
    if data.category_id is not None:
        doc.category_id = data.category_id
    if data.status is not None:
        doc.status = data.status

    doc.last_editor_id = user.id
    doc.current_version += 1

    version = DocumentVersion(
        document_id=doc.id, version_number=doc.current_version,
        title=doc.title, content=doc.content,
        change_summary=data.change_summary or "内容更新",
        author_id=user.id
    )
    db.add(version)

    if lock and lock.user_id == user.id:
        lock.expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.LOCK_TIMEOUT_MINUTES)

    await db.flush()
    await db.refresh(doc)
    await create_audit_log(
        db, user_id=user.id, workspace_id=doc.workspace_id,
        action="document.update", resource_type="document", resource_id=doc.id,
    )
    return doc


@router.delete("/{document_id}", status_code=204)
async def delete_document(document_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Document).where(Document.id == document_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    await check_workspace_permission(db, user, doc.workspace_id, "admin")
    await create_audit_log(
        db, user_id=user.id, workspace_id=doc.workspace_id,
        action="document.delete", resource_type="document", resource_id=doc.id,
    )
    await db.delete(doc)


@router.post("/{document_id}/lock", response_model=LockResponse)
async def acquire_lock(document_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    doc_result = await db.execute(select(Document).where(Document.id == document_id))
    doc = doc_result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    await check_workspace_permission(db, user, doc.workspace_id, "editor")

    result = await db.execute(
        select(DocumentLock).where(DocumentLock.document_id == document_id, DocumentLock.is_active == True)
    )
    existing_lock = result.scalar_one_or_none()

    now = datetime.now(timezone.utc)

    if existing_lock:
        if existing_lock.expires_at <= now:
            existing_lock.is_active = False
        elif existing_lock.user_id == user.id:
            existing_lock.expires_at = now + timedelta(minutes=settings.LOCK_TIMEOUT_MINUTES)
            await db.flush()
            return LockResponse(
                document_id=document_id, user_id=user.id,
                username=user.display_name,
                acquired_at=existing_lock.acquired_at, expires_at=existing_lock.expires_at
            )
        else:
            lock_user_result = await db.execute(select(User).where(User.id == existing_lock.user_id))
            lock_user = lock_user_result.scalar_one_or_none()
            raise HTTPException(
                status_code=409,
                detail=f"文档正被 {lock_user.display_name if lock_user else '其他用户'} 编辑中"
            )

    expires = now + timedelta(minutes=settings.LOCK_TIMEOUT_MINUTES)
    lock = DocumentLock(document_id=document_id, user_id=user.id, expires_at=expires)
    db.add(lock)
    await db.flush()

    return LockResponse(
        document_id=document_id, user_id=user.id,
        username=user.display_name, acquired_at=now, expires_at=expires
    )


@router.delete("/{document_id}/lock", status_code=204)
async def release_lock(document_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    doc_result = await db.execute(select(Document).where(Document.id == document_id))
    doc = doc_result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    await check_workspace_permission(db, user, doc.workspace_id, "editor")

    result = await db.execute(
        select(DocumentLock).where(
            DocumentLock.document_id == document_id,
            DocumentLock.user_id == user.id,
            DocumentLock.is_active == True,
        )
    )
    lock = result.scalar_one_or_none()
    if lock:
        lock.is_active = False


@router.get("/{document_id}/lock")
async def get_lock_status(document_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    doc_result = await db.execute(select(Document).where(Document.id == document_id))
    doc = doc_result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    await check_workspace_permission(db, user, doc.workspace_id, "viewer")

    result = await db.execute(
        select(DocumentLock).where(DocumentLock.document_id == document_id, DocumentLock.is_active == True)
    )
    lock = result.scalar_one_or_none()
    if not lock or lock.expires_at <= datetime.now(timezone.utc):
        return {"locked": False}

    lock_user = await db.execute(select(User).where(User.id == lock.user_id))
    lu = lock_user.scalar_one_or_none()
    return {
        "locked": True,
        "user_id": str(lock.user_id),
        "username": lu.display_name if lu else "未知",
        "expires_at": lock.expires_at.isoformat(),
    }


@router.get("/{document_id}/versions", response_model=list[VersionResponse])
async def list_versions(document_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    doc_result = await db.execute(select(Document).where(Document.id == document_id))
    doc = doc_result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    await check_workspace_permission(db, user, doc.workspace_id, "viewer")

    result = await db.execute(
        select(DocumentVersion).where(DocumentVersion.document_id == document_id)
        .order_by(DocumentVersion.version_number.desc())
    )
    versions = result.scalars().all()
    items = []
    for v in versions:
        author_name = None
        if v.author_id:
            ar = await db.execute(select(User.display_name).where(User.id == v.author_id))
            author_name = ar.scalar_one_or_none()
        items.append(VersionResponse(
            id=v.id, document_id=v.document_id, version_number=v.version_number,
            title=v.title, content=v.content, change_summary=v.change_summary,
            author_id=v.author_id, author_name=author_name, created_at=v.created_at
        ))
    return items


@router.post("/{document_id}/rollback/{version_number}", response_model=DocumentResponse)
async def rollback_version(
    document_id: UUID, version_number: int,
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
):
    doc_result = await db.execute(select(Document).where(Document.id == document_id))
    doc = doc_result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    await check_workspace_permission(db, user, doc.workspace_id, "editor")

    version_result = await db.execute(
        select(DocumentVersion).where(
            DocumentVersion.document_id == document_id,
            DocumentVersion.version_number == version_number,
        )
    )
    version = version_result.scalar_one_or_none()
    if not version:
        raise HTTPException(status_code=404, detail="版本不存在")

    doc.title = version.title
    doc.content = version.content
    doc.last_editor_id = user.id
    doc.current_version += 1

    new_version = DocumentVersion(
        document_id=doc.id, version_number=doc.current_version,
        title=doc.title, content=doc.content,
        change_summary=f"回滚至版本 {version_number}",
        author_id=user.id
    )
    db.add(new_version)
    await db.flush()
    await db.refresh(doc)
    return doc


@router.post("/{document_id}/pin")
async def toggle_pin(document_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Document).where(Document.id == document_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    await check_workspace_permission(db, user, doc.workspace_id, "editor")
    doc.is_pinned = not doc.is_pinned
    await db.flush()
    return {"is_pinned": doc.is_pinned}
