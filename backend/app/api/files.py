import os
import uuid as uuid_lib
from uuid import UUID
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File as FastAPIFile, Query
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.database import get_db
from app.config import settings
from app.models.user import User
from app.models.file import File
from app.schemas.comment import FileResponse as FileResponseSchema
from app.dependencies import get_current_user, check_workspace_permission
from app.api.audit_utils import create_audit_log

router = APIRouter(prefix="/files", tags=["文件"])

PREVIEWABLE_EXTENSIONS = {"pdf", "docx", "pptx", "png", "jpg", "jpeg", "gif"}


@router.post("/upload", response_model=FileResponseSchema, status_code=201)
async def upload_file(
    workspace_id: UUID,
    document_id: UUID | None = None,
    file: UploadFile = FastAPIFile(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await check_workspace_permission(db, user, workspace_id, "editor")

    if file.size and file.size > settings.MAX_UPLOAD_SIZE:
        raise HTTPException(status_code=413, detail=f"文件大小超过限制（最大 {settings.MAX_UPLOAD_SIZE // 1024 // 1024}MB）")

    ext = ""
    if file.filename:
        ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if ext and ext not in settings.allowed_extensions_list:
        raise HTTPException(status_code=400, detail=f"不支持的文件类型: .{ext}")

    content = await file.read()
    if len(content) > settings.MAX_UPLOAD_SIZE:
        raise HTTPException(status_code=413, detail=f"文件大小超过限制（最大 {settings.MAX_UPLOAD_SIZE // 1024 // 1024}MB）")

    stored_name = f"{uuid_lib.uuid4()}.{ext}" if ext else str(uuid_lib.uuid4())
    workspace_dir = Path(settings.UPLOAD_DIR) / str(workspace_id)
    workspace_dir.mkdir(parents=True, exist_ok=True)
    file_path = workspace_dir / stored_name

    with open(file_path, "wb") as f:
        f.write(content)

    relative_path = f"{workspace_id}/{stored_name}"
    is_previewable = ext in PREVIEWABLE_EXTENSIONS

    db_file = File(
        workspace_id=workspace_id,
        document_id=document_id,
        uploader_id=user.id,
        original_name=file.filename or "unnamed",
        stored_name=stored_name,
        file_path=relative_path,
        file_size=len(content),
        mime_type=file.content_type or "application/octet-stream",
        file_extension=ext or None,
        is_previewable=is_previewable,
    )
    db.add(db_file)
    await db.flush()
    await db.refresh(db_file)
    await create_audit_log(
        db, user_id=user.id, workspace_id=workspace_id,
        action="file.upload", resource_type="file", resource_id=db_file.id,
        details={"filename": db_file.original_name, "size": db_file.file_size},
    )
    return db_file


@router.get("/{file_id}", response_model=FileResponseSchema)
async def get_file_info(file_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(File).where(File.id == file_id))
    f = result.scalar_one_or_none()
    if not f:
        raise HTTPException(status_code=404, detail="文件不存在")
    await check_workspace_permission(db, user, f.workspace_id, "viewer")
    return f


@router.get("/{file_id}/download")
async def download_file(file_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(File).where(File.id == file_id))
    f = result.scalar_one_or_none()
    if not f:
        raise HTTPException(status_code=404, detail="文件不存在")
    await check_workspace_permission(db, user, f.workspace_id, "viewer")

    full_path = Path(settings.UPLOAD_DIR) / f.file_path
    if not full_path.exists():
        raise HTTPException(status_code=404, detail="文件已丢失")

    return FileResponse(
        path=str(full_path),
        filename=f.original_name,
        media_type=f.mime_type,
    )


@router.get("/{file_id}/preview")
async def preview_file(file_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(File).where(File.id == file_id))
    f = result.scalar_one_or_none()
    if not f:
        raise HTTPException(status_code=404, detail="文件不存在")
    await check_workspace_permission(db, user, f.workspace_id, "viewer")

    if not f.is_previewable:
        raise HTTPException(status_code=400, detail="该文件类型不支持预览")

    full_path = Path(settings.UPLOAD_DIR) / f.file_path
    if not full_path.exists():
        raise HTTPException(status_code=404, detail="文件已丢失")

    return FileResponse(path=str(full_path), media_type=f.mime_type)


@router.get("", response_model=list[FileResponseSchema])
async def list_files(
    workspace_id: UUID,
    document_id: UUID | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await check_workspace_permission(db, user, workspace_id, "viewer")

    query = select(File).where(File.workspace_id == workspace_id)
    if document_id:
        query = query.where(File.document_id == document_id)
    query = query.order_by(File.created_at.desc())
    result = await db.execute(query)
    return result.scalars().all()


@router.delete("/{file_id}", status_code=204)
async def delete_file(file_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(File).where(File.id == file_id))
    f = result.scalar_one_or_none()
    if not f:
        raise HTTPException(status_code=404, detail="文件不存在")
    await check_workspace_permission(db, user, f.workspace_id, "editor")

    full_path = Path(settings.UPLOAD_DIR) / f.file_path
    if full_path.exists():
        os.remove(full_path)

    await create_audit_log(
        db, user_id=user.id, workspace_id=f.workspace_id,
        action="file.delete", resource_type="file", resource_id=f.id,
        details={"filename": f.original_name},
    )
    await db.delete(f)
