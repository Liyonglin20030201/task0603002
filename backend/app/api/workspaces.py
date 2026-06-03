from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.database import get_db
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember
from app.schemas.workspace import (
    WorkspaceCreate, WorkspaceUpdate, WorkspaceResponse,
    MemberAdd, MemberUpdate, MemberResponse
)
from app.dependencies import get_current_user, require_workspace_admin, check_workspace_permission
from app.api.audit_utils import create_audit_log

router = APIRouter(prefix="/workspaces", tags=["工作空间"])


@router.get("", response_model=list[WorkspaceResponse])
async def list_workspaces(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Workspace).join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .where(WorkspaceMember.user_id == user.id)
    )
    return result.scalars().all()


@router.post("", response_model=WorkspaceResponse, status_code=201)
async def create_workspace(data: WorkspaceCreate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    workspace = Workspace(name=data.name, description=data.description, owner_id=user.id)
    db.add(workspace)
    await db.flush()

    member = WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="admin")
    db.add(member)
    await db.flush()
    await db.refresh(workspace)
    await create_audit_log(
        db, user_id=user.id, workspace_id=workspace.id,
        action="workspace.create", resource_type="workspace", resource_id=workspace.id,
    )
    return workspace


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
async def get_workspace(workspace_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await check_workspace_permission(db, user, workspace_id, "viewer")

    result = await db.execute(select(Workspace).where(Workspace.id == workspace_id))
    workspace = result.scalar_one_or_none()
    if not workspace:
        raise HTTPException(status_code=404, detail="工作空间不存在")
    return workspace


@router.put("/{workspace_id}", response_model=WorkspaceResponse)
async def update_workspace(
    workspace_id: UUID,
    data: WorkspaceUpdate,
    user: User = Depends(require_workspace_admin),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Workspace).where(Workspace.id == workspace_id))
    workspace = result.scalar_one_or_none()
    if not workspace:
        raise HTTPException(status_code=404, detail="工作空间不存在")

    if data.name is not None:
        workspace.name = data.name
    if data.description is not None:
        workspace.description = data.description
    await db.flush()
    await db.refresh(workspace)
    return workspace


@router.delete("/{workspace_id}", status_code=204)
async def delete_workspace(
    workspace_id: UUID,
    user: User = Depends(require_workspace_admin),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Workspace).where(Workspace.id == workspace_id))
    workspace = result.scalar_one_or_none()
    if not workspace:
        raise HTTPException(status_code=404, detail="工作空间不存在")
    await create_audit_log(
        db, user_id=user.id, workspace_id=workspace.id,
        action="workspace.delete", resource_type="workspace", resource_id=workspace.id,
    )
    await db.delete(workspace)


@router.get("/{workspace_id}/members", response_model=list[MemberResponse])
async def list_members(workspace_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await check_workspace_permission(db, user, workspace_id, "viewer")

    result = await db.execute(
        select(WorkspaceMember, User)
        .join(User, User.id == WorkspaceMember.user_id)
        .where(WorkspaceMember.workspace_id == workspace_id)
    )
    members = []
    for member, u in result.all():
        members.append(MemberResponse(
            id=member.id, user_id=u.id, username=u.username,
            display_name=u.display_name, role=member.role, created_at=member.created_at
        ))
    return members


@router.post("/{workspace_id}/members", response_model=MemberResponse, status_code=201)
async def add_member(
    workspace_id: UUID,
    data: MemberAdd,
    user: User = Depends(require_workspace_admin),
    db: AsyncSession = Depends(get_db),
):
    existing = await db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == data.user_id,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="用户已是该工作空间成员")

    target_user_result = await db.execute(select(User).where(User.id == data.user_id))
    target_user = target_user_result.scalar_one_or_none()
    if not target_user:
        raise HTTPException(status_code=404, detail="用户不存在")

    member = WorkspaceMember(workspace_id=workspace_id, user_id=data.user_id, role=data.role)
    db.add(member)
    await db.flush()
    await db.refresh(member)
    return MemberResponse(
        id=member.id, user_id=target_user.id, username=target_user.username,
        display_name=target_user.display_name, role=member.role, created_at=member.created_at
    )


@router.put("/{workspace_id}/members/{user_id}")
async def update_member_role(
    workspace_id: UUID, user_id: UUID, data: MemberUpdate,
    user: User = Depends(require_workspace_admin),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user_id,
        )
    )
    member = result.scalar_one_or_none()
    if not member:
        raise HTTPException(status_code=404, detail="成员不存在")
    member.role = data.role
    await db.flush()
    return {"message": "角色更新成功"}


@router.delete("/{workspace_id}/members/{user_id}", status_code=204)
async def remove_member(
    workspace_id: UUID, user_id: UUID,
    user: User = Depends(require_workspace_admin),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user_id,
        )
    )
    member = result.scalar_one_or_none()
    if not member:
        raise HTTPException(status_code=404, detail="成员不存在")
    await db.delete(member)
