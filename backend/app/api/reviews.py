from uuid import UUID
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from app.database import get_db
from app.models.user import User
from app.models.document import Document
from app.models.review import DocumentReview
from app.models.notification import Notification
from app.schemas.review import ReviewSubmit, ReviewAction, ReviewResponse
from app.dependencies import get_current_user, check_workspace_permission
from app.api.audit_utils import create_audit_log

router = APIRouter(prefix="/reviews", tags=["文档审核"])

VALID_TRANSITIONS = {
    "draft": ["pending_review"],
    "pending_review": ["approved", "rejected"],
    "rejected": ["pending_review"],
    "approved": ["published"],
    "published": ["draft"],
}


@router.post("/documents/{document_id}/submit-review", response_model=ReviewResponse, status_code=201)
async def submit_for_review(
    document_id: UUID,
    data: ReviewSubmit,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Document).where(Document.id == document_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")

    await check_workspace_permission(db, user, doc.workspace_id, "editor")

    if doc.author_id != user.id and not user.is_superadmin:
        raise HTTPException(status_code=403, detail="只有作者可以提交审核")

    if doc.status not in ("draft", "rejected"):
        raise HTTPException(status_code=400, detail=f"当前状态 '{doc.status}' 不能提交审核")

    doc.status = "pending_review"

    review = DocumentReview(
        document_id=doc.id,
        workspace_id=doc.workspace_id,
        submitter_id=user.id,
        status="pending",
        comment=data.comment,
        version_number=doc.current_version,
    )
    db.add(review)
    await db.flush()
    await db.refresh(review)

    await create_audit_log(
        db, user_id=user.id, workspace_id=doc.workspace_id,
        action="review.submit", resource_type="document", resource_id=doc.id,
    )

    return ReviewResponse(
        id=review.id,
        document_id=review.document_id,
        workspace_id=review.workspace_id,
        submitter_id=review.submitter_id,
        reviewer_id=review.reviewer_id,
        status=review.status,
        comment=review.comment,
        version_number=review.version_number,
        created_at=review.created_at,
        resolved_at=review.resolved_at,
        submitter_name=user.display_name,
    )


@router.get("/documents/{document_id}/reviews", response_model=list[ReviewResponse])
async def list_reviews(
    document_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Document).where(Document.id == document_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")

    await check_workspace_permission(db, user, doc.workspace_id, "viewer")

    result = await db.execute(
        select(DocumentReview)
        .where(DocumentReview.document_id == document_id)
        .order_by(desc(DocumentReview.created_at))
    )
    reviews = result.scalars().all()

    user_ids = set()
    for r in reviews:
        user_ids.add(r.submitter_id)
        if r.reviewer_id:
            user_ids.add(r.reviewer_id)

    from app.models.user import User as UserModel
    user_result = await db.execute(select(UserModel).where(UserModel.id.in_(user_ids)))
    users_map = {u.id: u.display_name for u in user_result.scalars().all()}

    return [
        ReviewResponse(
            id=r.id,
            document_id=r.document_id,
            workspace_id=r.workspace_id,
            submitter_id=r.submitter_id,
            reviewer_id=r.reviewer_id,
            status=r.status,
            comment=r.comment,
            version_number=r.version_number,
            created_at=r.created_at,
            resolved_at=r.resolved_at,
            submitter_name=users_map.get(r.submitter_id),
            reviewer_name=users_map.get(r.reviewer_id) if r.reviewer_id else None,
        )
        for r in reviews
    ]


@router.post("/{review_id}/approve", response_model=ReviewResponse)
async def approve_review(
    review_id: UUID,
    data: ReviewAction,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await _resolve_review(db, user, review_id, "approved", data.comment)


@router.post("/{review_id}/reject", response_model=ReviewResponse)
async def reject_review(
    review_id: UUID,
    data: ReviewAction,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await _resolve_review(db, user, review_id, "rejected", data.comment)


@router.post("/{review_id}/request-changes", response_model=ReviewResponse)
async def request_changes(
    review_id: UUID,
    data: ReviewAction,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await _resolve_review(db, user, review_id, "changes_requested", data.comment)


@router.post("/documents/{document_id}/publish", response_model=dict)
async def publish_document(
    document_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Document).where(Document.id == document_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")

    await check_workspace_permission(db, user, doc.workspace_id, "admin")

    if doc.status != "approved":
        raise HTTPException(status_code=400, detail="只有已审核通过的文档才能发布")

    doc.status = "published"
    await db.flush()

    notification = Notification(
        user_id=doc.author_id,
        type="document_published",
        title="文档已发布",
        content=f"您的文档《{doc.title}》已被发布",
        reference_type="document",
        reference_id=doc.id,
    )
    db.add(notification)

    await create_audit_log(
        db, user_id=user.id, workspace_id=doc.workspace_id,
        action="document.publish", resource_type="document", resource_id=doc.id,
    )

    return {"message": "文档已发布", "document_id": str(doc.id), "status": "published"}


@router.get("/pending", response_model=list[ReviewResponse])
async def list_pending_reviews(
    workspace_id: UUID,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await check_workspace_permission(db, user, workspace_id, "editor")

    offset = (page - 1) * size
    result = await db.execute(
        select(DocumentReview)
        .where(DocumentReview.workspace_id == workspace_id, DocumentReview.status == "pending")
        .order_by(desc(DocumentReview.created_at))
        .offset(offset)
        .limit(size)
    )
    reviews = result.scalars().all()

    user_ids = set()
    doc_ids = set()
    for r in reviews:
        user_ids.add(r.submitter_id)
        doc_ids.add(r.document_id)

    from app.models.user import User as UserModel
    user_result = await db.execute(select(UserModel).where(UserModel.id.in_(user_ids)))
    users_map = {u.id: u.display_name for u in user_result.scalars().all()}

    doc_result = await db.execute(select(Document).where(Document.id.in_(doc_ids)))
    docs_map = {d.id: d.title for d in doc_result.scalars().all()}

    return [
        ReviewResponse(
            id=r.id,
            document_id=r.document_id,
            workspace_id=r.workspace_id,
            submitter_id=r.submitter_id,
            reviewer_id=r.reviewer_id,
            status=r.status,
            comment=r.comment,
            version_number=r.version_number,
            created_at=r.created_at,
            resolved_at=r.resolved_at,
            submitter_name=users_map.get(r.submitter_id),
            document_title=docs_map.get(r.document_id),
        )
        for r in reviews
    ]


async def _resolve_review(
    db: AsyncSession, user: User, review_id: UUID, action: str, comment: str | None
) -> ReviewResponse:
    result = await db.execute(select(DocumentReview).where(DocumentReview.id == review_id))
    review = result.scalar_one_or_none()
    if not review:
        raise HTTPException(status_code=404, detail="审核记录不存在")

    await check_workspace_permission(db, user, review.workspace_id, "editor")

    if review.status != "pending":
        raise HTTPException(status_code=400, detail="该审核已处理")

    if review.submitter_id == user.id and not user.is_superadmin:
        raise HTTPException(status_code=403, detail="不能审核自己提交的文档")

    review.status = action
    review.reviewer_id = user.id
    review.comment = comment
    review.resolved_at = datetime.now(timezone.utc)

    doc_result = await db.execute(select(Document).where(Document.id == review.document_id))
    doc = doc_result.scalar_one_or_none()

    if action == "approved":
        doc.status = "approved"
        notif_title = "文档审核通过"
        notif_content = f"您的文档《{doc.title}》已通过审核"
    elif action == "rejected":
        doc.status = "rejected"
        notif_title = "文档审核未通过"
        notif_content = f"您的文档《{doc.title}》未通过审核"
        if comment:
            notif_content += f"，原因：{comment}"
    else:
        doc.status = "rejected"
        notif_title = "文档需要修改"
        notif_content = f"您的文档《{doc.title}》需要修改"
        if comment:
            notif_content += f"，建议：{comment}"

    notification = Notification(
        user_id=review.submitter_id,
        type="review_result",
        title=notif_title,
        content=notif_content,
        reference_type="document",
        reference_id=doc.id,
    )
    db.add(notification)
    await db.flush()

    await create_audit_log(
        db, user_id=user.id, workspace_id=review.workspace_id,
        action=f"review.{action}", resource_type="document", resource_id=doc.id,
    )

    return ReviewResponse(
        id=review.id,
        document_id=review.document_id,
        workspace_id=review.workspace_id,
        submitter_id=review.submitter_id,
        reviewer_id=review.reviewer_id,
        status=review.status,
        comment=review.comment,
        version_number=review.version_number,
        created_at=review.created_at,
        resolved_at=review.resolved_at,
        reviewer_name=user.display_name,
    )
