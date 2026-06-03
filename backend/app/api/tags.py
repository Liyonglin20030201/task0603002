from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete

from app.database import get_db
from app.models.user import User
from app.models.tag import Tag
from app.models.document import Document, document_tags
from app.schemas.category import TagCreate, TagUpdate, TagResponse
from app.dependencies import get_current_user, check_workspace_permission

router = APIRouter(prefix="/tags", tags=["标签"])


@router.get("", response_model=list[TagResponse])
async def list_tags(workspace_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await check_workspace_permission(db, user, workspace_id, "viewer")

    result = await db.execute(
        select(Tag).where(Tag.workspace_id == workspace_id).order_by(Tag.name)
    )
    return result.scalars().all()


@router.post("", response_model=TagResponse, status_code=201)
async def create_tag(data: TagCreate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await check_workspace_permission(db, user, data.workspace_id, "editor")

    existing = await db.execute(
        select(Tag).where(Tag.workspace_id == data.workspace_id, Tag.name == data.name)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="标签已存在")

    tag = Tag(workspace_id=data.workspace_id, name=data.name, color=data.color)
    db.add(tag)
    await db.flush()
    await db.refresh(tag)
    return tag


@router.put("/{tag_id}", response_model=TagResponse)
async def update_tag(tag_id: UUID, data: TagUpdate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Tag).where(Tag.id == tag_id))
    tag = result.scalar_one_or_none()
    if not tag:
        raise HTTPException(status_code=404, detail="标签不存在")
    await check_workspace_permission(db, user, tag.workspace_id, "editor")
    if data.name is not None:
        tag.name = data.name
    if data.color is not None:
        tag.color = data.color
    await db.flush()
    await db.refresh(tag)
    return tag


@router.delete("/{tag_id}", status_code=204)
async def delete_tag(tag_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Tag).where(Tag.id == tag_id))
    tag = result.scalar_one_or_none()
    if not tag:
        raise HTTPException(status_code=404, detail="标签不存在")
    await check_workspace_permission(db, user, tag.workspace_id, "admin")
    await db.execute(delete(document_tags).where(document_tags.c.tag_id == tag_id))
    await db.delete(tag)


@router.post("/documents/{document_id}/tags")
async def assign_tags(document_id: UUID, tag_ids: list[UUID], user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    doc_result = await db.execute(select(Document).where(Document.id == document_id))
    doc = doc_result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    await check_workspace_permission(db, user, doc.workspace_id, "editor")

    await db.execute(delete(document_tags).where(document_tags.c.document_id == document_id))
    for tag_id in tag_ids:
        await db.execute(document_tags.insert().values(document_id=document_id, tag_id=tag_id))
    return {"message": "标签更新成功"}
