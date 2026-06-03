from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.database import get_db
from app.models.user import User
from app.models.workspace import Workspace
from app.models.document import Document
from app.models.file import File
from app.models.audit_log import AuditLog
from app.schemas.user import UserResponse
from app.dependencies import require_superadmin
from app.api.audit_utils import create_audit_log

router = APIRouter(prefix="/admin", tags=["后台管理"])


@router.get("/users", response_model=list[UserResponse])
async def list_users(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    user: User = Depends(require_superadmin),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(User).order_by(User.created_at.desc())
        .offset((page - 1) * size).limit(size)
    )
    return result.scalars().all()


@router.put("/users/{user_id}/status")
async def toggle_user_status(user_id: UUID, user: User = Depends(require_superadmin), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="用户不存在")
    target.is_active = not target.is_active
    await db.flush()
    await create_audit_log(
        db, user_id=user.id, action="admin.toggle_user_status",
        resource_type="user", resource_id=target.id,
        details={"is_active": target.is_active},
    )
    return {"is_active": target.is_active}


@router.put("/users/{user_id}/superadmin")
async def toggle_superadmin(user_id: UUID, user: User = Depends(require_superadmin), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="用户不存在")
    target.is_superadmin = not target.is_superadmin
    await db.flush()
    await create_audit_log(
        db, user_id=user.id, action="admin.toggle_superadmin",
        resource_type="user", resource_id=target.id,
        details={"is_superadmin": target.is_superadmin},
    )
    return {"is_superadmin": target.is_superadmin}


@router.get("/stats")
async def get_stats(user: User = Depends(require_superadmin), db: AsyncSession = Depends(get_db)):
    user_count = (await db.execute(select(func.count()).select_from(User))).scalar()
    workspace_count = (await db.execute(select(func.count()).select_from(Workspace))).scalar()
    doc_count = (await db.execute(select(func.count()).select_from(Document))).scalar()
    file_count = (await db.execute(select(func.count()).select_from(File))).scalar()
    total_storage = (await db.execute(select(func.coalesce(func.sum(File.file_size), 0)))).scalar()

    return {
        "user_count": user_count,
        "workspace_count": workspace_count,
        "document_count": doc_count,
        "file_count": file_count,
        "total_storage_bytes": total_storage,
        "total_storage_mb": round(total_storage / 1024 / 1024, 2) if total_storage else 0,
    }


@router.get("/audit-logs")
async def list_audit_logs(
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    user: User = Depends(require_superadmin),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(AuditLog).order_by(AuditLog.created_at.desc())
        .offset((page - 1) * size).limit(size)
    )
    logs = result.scalars().all()
    return [
        {
            "id": str(log.id),
            "user_id": str(log.user_id) if log.user_id else None,
            "action": log.action,
            "resource_type": log.resource_type,
            "resource_id": str(log.resource_id) if log.resource_id else None,
            "details": log.details,
            "created_at": log.created_at.isoformat(),
        }
        for log in logs
    ]
