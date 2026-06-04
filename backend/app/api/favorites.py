import uuid
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, delete

from app.database import get_db
from app.dependencies import get_current_user, check_workspace_permission
from app.models.user import User
from app.models.document import Document
from app.models.favorite import Favorite, FavoriteFolder
from app.schemas.favorite import (
    FavoriteCreate,
    FavoriteResponse,
    FavoriteCheckResponse,
    FavoriteMoveRequest,
    FavoriteFolderCreate,
    FavoriteFolderUpdate,
    FavoriteFolderResponse,
    MyDocumentResponse,
)

router = APIRouter(prefix="/favorites", tags=["收藏"])


@router.post("", response_model=FavoriteResponse, status_code=status.HTTP_201_CREATED)
async def add_favorite(
    data: FavoriteCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(Document).where(Document.id == data.document_id))
    document = result.scalar_one_or_none()
    if not document:
        raise HTTPException(status_code=404, detail="文档不存在")

    await check_workspace_permission(db, current_user, document.workspace_id)

    existing = await db.execute(
        select(Favorite).where(
            Favorite.user_id == current_user.id,
            Favorite.document_id == data.document_id,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="已收藏该文档")

    if data.folder_id:
        folder_result = await db.execute(
            select(FavoriteFolder).where(
                FavoriteFolder.id == data.folder_id,
                FavoriteFolder.user_id == current_user.id,
            )
        )
        if not folder_result.scalar_one_or_none():
            raise HTTPException(status_code=404, detail="收藏夹不存在")

    favorite = Favorite(
        user_id=current_user.id,
        document_id=data.document_id,
        folder_id=data.folder_id,
    )
    db.add(favorite)
    await db.commit()
    await db.refresh(favorite)

    return FavoriteResponse(
        id=favorite.id,
        document_id=favorite.document_id,
        document_title=document.title,
        document_workspace_id=document.workspace_id,
        folder_id=favorite.folder_id,
        created_at=favorite.created_at,
    )


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_favorite(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Favorite).where(
            Favorite.user_id == current_user.id,
            Favorite.document_id == document_id,
        )
    )
    favorite = result.scalar_one_or_none()
    if not favorite:
        raise HTTPException(status_code=404, detail="未收藏该文档")

    await db.delete(favorite)
    await db.commit()


@router.get("", response_model=list[FavoriteResponse])
async def list_favorites(
    folder_id: uuid.UUID | None = Query(None),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = select(Favorite).where(Favorite.user_id == current_user.id)
    if folder_id:
        query = query.where(Favorite.folder_id == folder_id)
    else:
        query = query.where(Favorite.folder_id.is_(None))

    query = query.order_by(Favorite.created_at.desc())
    query = query.offset((page - 1) * size).limit(size)

    result = await db.execute(query)
    favorites = result.scalars().all()

    responses = []
    for fav in favorites:
        doc_result = await db.execute(select(Document).where(Document.id == fav.document_id))
        doc = doc_result.scalar_one_or_none()
        if doc:
            responses.append(FavoriteResponse(
                id=fav.id,
                document_id=fav.document_id,
                document_title=doc.title,
                document_workspace_id=doc.workspace_id,
                folder_id=fav.folder_id,
                created_at=fav.created_at,
            ))

    return responses


@router.get("/check/{document_id}", response_model=FavoriteCheckResponse)
async def check_favorite(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Favorite).where(
            Favorite.user_id == current_user.id,
            Favorite.document_id == document_id,
        )
    )
    favorite = result.scalar_one_or_none()
    return FavoriteCheckResponse(
        is_favorited=favorite is not None,
        favorite_id=favorite.id if favorite else None,
    )


@router.put("/{document_id}/move", response_model=FavoriteResponse)
async def move_favorite(
    document_id: uuid.UUID,
    data: FavoriteMoveRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Favorite).where(
            Favorite.user_id == current_user.id,
            Favorite.document_id == document_id,
        )
    )
    favorite = result.scalar_one_or_none()
    if not favorite:
        raise HTTPException(status_code=404, detail="未收藏该文档")

    if data.folder_id:
        folder_result = await db.execute(
            select(FavoriteFolder).where(
                FavoriteFolder.id == data.folder_id,
                FavoriteFolder.user_id == current_user.id,
            )
        )
        if not folder_result.scalar_one_or_none():
            raise HTTPException(status_code=404, detail="收藏夹不存在")

    favorite.folder_id = data.folder_id
    await db.commit()
    await db.refresh(favorite)

    doc_result = await db.execute(select(Document).where(Document.id == favorite.document_id))
    doc = doc_result.scalar_one()

    return FavoriteResponse(
        id=favorite.id,
        document_id=favorite.document_id,
        document_title=doc.title,
        document_workspace_id=doc.workspace_id,
        folder_id=favorite.folder_id,
        created_at=favorite.created_at,
    )


@router.post("/folders", response_model=FavoriteFolderResponse, status_code=status.HTTP_201_CREATED)
async def create_folder(
    data: FavoriteFolderCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if data.parent_id:
        parent_result = await db.execute(
            select(FavoriteFolder).where(
                FavoriteFolder.id == data.parent_id,
                FavoriteFolder.user_id == current_user.id,
            )
        )
        if not parent_result.scalar_one_or_none():
            raise HTTPException(status_code=404, detail="父文件夹不存在")

    folder = FavoriteFolder(
        user_id=current_user.id,
        name=data.name,
        parent_id=data.parent_id,
    )
    db.add(folder)
    await db.commit()
    await db.refresh(folder)

    return FavoriteFolderResponse(
        id=folder.id,
        name=folder.name,
        parent_id=folder.parent_id,
        sort_order=folder.sort_order,
        item_count=0,
        created_at=folder.created_at,
        updated_at=folder.updated_at,
    )


@router.put("/folders/{folder_id}", response_model=FavoriteFolderResponse)
async def update_folder(
    folder_id: uuid.UUID,
    data: FavoriteFolderUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(FavoriteFolder).where(
            FavoriteFolder.id == folder_id,
            FavoriteFolder.user_id == current_user.id,
        )
    )
    folder = result.scalar_one_or_none()
    if not folder:
        raise HTTPException(status_code=404, detail="收藏夹不存在")

    if data.name is not None:
        folder.name = data.name
    if data.parent_id is not None:
        if data.parent_id == folder.id:
            raise HTTPException(status_code=400, detail="不能将文件夹移动到自身")
        folder.parent_id = data.parent_id

    await db.commit()
    await db.refresh(folder)

    count_result = await db.execute(
        select(func.count()).where(Favorite.folder_id == folder.id)
    )
    item_count = count_result.scalar() or 0

    return FavoriteFolderResponse(
        id=folder.id,
        name=folder.name,
        parent_id=folder.parent_id,
        sort_order=folder.sort_order,
        item_count=item_count,
        created_at=folder.created_at,
        updated_at=folder.updated_at,
    )


@router.delete("/folders/{folder_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_folder(
    folder_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(FavoriteFolder).where(
            FavoriteFolder.id == folder_id,
            FavoriteFolder.user_id == current_user.id,
        )
    )
    folder = result.scalar_one_or_none()
    if not folder:
        raise HTTPException(status_code=404, detail="收藏夹不存在")

    await db.execute(
        select(Favorite).where(Favorite.folder_id == folder_id)
    )
    from sqlalchemy import update
    await db.execute(
        update(Favorite).where(Favorite.folder_id == folder_id).values(folder_id=None)
    )
    await db.execute(
        update(FavoriteFolder).where(FavoriteFolder.parent_id == folder_id).values(parent_id=None)
    )

    await db.delete(folder)
    await db.commit()


@router.get("/folders", response_model=list[FavoriteFolderResponse])
async def list_folders(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(FavoriteFolder)
        .where(FavoriteFolder.user_id == current_user.id)
        .order_by(FavoriteFolder.sort_order, FavoriteFolder.created_at)
    )
    folders = result.scalars().all()

    responses = []
    for folder in folders:
        count_result = await db.execute(
            select(func.count()).where(Favorite.folder_id == folder.id)
        )
        item_count = count_result.scalar() or 0
        responses.append(FavoriteFolderResponse(
            id=folder.id,
            name=folder.name,
            parent_id=folder.parent_id,
            sort_order=folder.sort_order,
            item_count=item_count,
            created_at=folder.created_at,
            updated_at=folder.updated_at,
        ))

    return responses


@router.get("/my-documents", response_model=list[MyDocumentResponse])
async def list_my_documents(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Document)
        .where(Document.author_id == current_user.id)
        .order_by(Document.updated_at.desc())
        .offset((page - 1) * size)
        .limit(size)
    )
    documents = result.scalars().all()

    return [
        MyDocumentResponse(
            id=doc.id,
            title=doc.title,
            workspace_id=doc.workspace_id,
            status=doc.status,
            view_count=doc.view_count,
            created_at=doc.created_at,
            updated_at=doc.updated_at,
        )
        for doc in documents
    ]
