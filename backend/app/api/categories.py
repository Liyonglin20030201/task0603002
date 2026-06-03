from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.database import get_db
from app.models.user import User
from app.models.category import Category
from app.schemas.category import CategoryCreate, CategoryUpdate, CategoryMove, CategoryResponse
from app.dependencies import get_current_user, check_workspace_permission

router = APIRouter(prefix="/categories", tags=["分类"])


@router.get("", response_model=list[CategoryResponse])
async def list_categories(
    workspace_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await check_workspace_permission(db, user, workspace_id, "viewer")

    result = await db.execute(
        select(Category).where(Category.workspace_id == workspace_id)
        .order_by(Category.sort_order, Category.created_at)
    )
    categories = result.scalars().all()

    cat_map = {}
    roots = []
    for cat in categories:
        cat_map[cat.id] = CategoryResponse(
            id=cat.id, workspace_id=cat.workspace_id, parent_id=cat.parent_id,
            name=cat.name, path=cat.path, sort_order=cat.sort_order,
            created_at=cat.created_at, children=[]
        )

    for cat in categories:
        node = cat_map[cat.id]
        if cat.parent_id and cat.parent_id in cat_map:
            cat_map[cat.parent_id].children.append(node)
        else:
            roots.append(node)

    return roots


@router.post("", response_model=CategoryResponse, status_code=201)
async def create_category(data: CategoryCreate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await check_workspace_permission(db, user, data.workspace_id, "editor")

    path = "/"
    if data.parent_id:
        parent_result = await db.execute(select(Category).where(Category.id == data.parent_id))
        parent = parent_result.scalar_one_or_none()
        if not parent:
            raise HTTPException(status_code=404, detail="父分类不存在")
        path = f"{parent.path}{parent.id}/"

    cat = Category(
        workspace_id=data.workspace_id, parent_id=data.parent_id,
        name=data.name, path=path, sort_order=data.sort_order
    )
    db.add(cat)
    await db.flush()
    await db.refresh(cat)
    return cat


@router.put("/{category_id}", response_model=CategoryResponse)
async def update_category(category_id: UUID, data: CategoryUpdate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Category).where(Category.id == category_id))
    cat = result.scalar_one_or_none()
    if not cat:
        raise HTTPException(status_code=404, detail="分类不存在")
    await check_workspace_permission(db, user, cat.workspace_id, "editor")

    if data.name is not None:
        cat.name = data.name
    if data.sort_order is not None:
        cat.sort_order = data.sort_order
    await db.flush()
    await db.refresh(cat)
    return cat


@router.put("/{category_id}/move", response_model=CategoryResponse)
async def move_category(category_id: UUID, data: CategoryMove, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Category).where(Category.id == category_id))
    cat = result.scalar_one_or_none()
    if not cat:
        raise HTTPException(status_code=404, detail="分类不存在")
    await check_workspace_permission(db, user, cat.workspace_id, "editor")

    new_path = "/"
    if data.parent_id:
        parent_result = await db.execute(select(Category).where(Category.id == data.parent_id))
        parent = parent_result.scalar_one_or_none()
        if not parent:
            raise HTTPException(status_code=404, detail="目标父分类不存在")
        new_path = f"{parent.path}{parent.id}/"

    cat.parent_id = data.parent_id
    cat.path = new_path
    if data.sort_order is not None:
        cat.sort_order = data.sort_order
    await db.flush()
    await db.refresh(cat)
    return cat


@router.delete("/{category_id}", status_code=204)
async def delete_category(category_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Category).where(Category.id == category_id))
    cat = result.scalar_one_or_none()
    if not cat:
        raise HTTPException(status_code=404, detail="分类不存在")
    await check_workspace_permission(db, user, cat.workspace_id, "admin")
    await db.delete(cat)
