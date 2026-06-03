import pytest
from uuid import uuid4
from httpx import AsyncClient

from app.core.security import create_access_token
from app.models.user import User
from app.models.workspace import WorkspaceMember
from app.models.document import Document, DocumentVersion
from app.models.review import DocumentReview


@pytest.fixture
async def editor_user(db_session):
    user = User(
        id=uuid4(),
        username="editor_reviewer",
        email="editor_review@example.com",
        hashed_password="hashed",
        display_name="审核员",
        is_active=True,
        is_superadmin=False,
    )
    db_session.add(user)
    await db_session.flush()
    return user


@pytest.fixture
async def editor_headers(editor_user):
    token = create_access_token({"sub": str(editor_user.id)})
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def workspace_with_editor(db_session, test_workspace, editor_user):
    member = WorkspaceMember(
        id=uuid4(), workspace_id=test_workspace.id, user_id=editor_user.id, role="editor"
    )
    db_session.add(member)
    await db_session.flush()
    return test_workspace


@pytest.fixture
async def draft_document(db_session, test_workspace, test_user):
    doc = Document(
        id=uuid4(),
        workspace_id=test_workspace.id,
        title="测试审核文档",
        content="# 内容",
        status="draft",
        author_id=test_user.id,
        current_version=1,
    )
    db_session.add(doc)
    version = DocumentVersion(
        id=uuid4(),
        document_id=doc.id,
        version_number=1,
        title=doc.title,
        content=doc.content,
        author_id=test_user.id,
    )
    db_session.add(version)
    await db_session.flush()
    return doc


class TestReviewSubmission:
    async def test_submit_review_success(self, client: AsyncClient, auth_headers, draft_document, workspace_with_editor):
        res = await client.post(
            f"/api/v1/reviews/documents/{draft_document.id}/submit-review",
            json={"comment": "请审核"},
            headers=auth_headers,
        )
        assert res.status_code == 201
        data = res.json()
        assert data["status"] == "pending"
        assert data["version_number"] == 1
        assert data["comment"] == "请审核"

    async def test_submit_review_wrong_status(self, client: AsyncClient, auth_headers, draft_document, db_session):
        draft_document.status = "published"
        await db_session.flush()

        res = await client.post(
            f"/api/v1/reviews/documents/{draft_document.id}/submit-review",
            json={},
            headers=auth_headers,
        )
        assert res.status_code == 400

    async def test_submit_review_not_author(self, client: AsyncClient, editor_headers, draft_document, workspace_with_editor):
        res = await client.post(
            f"/api/v1/reviews/documents/{draft_document.id}/submit-review",
            json={},
            headers=editor_headers,
        )
        assert res.status_code == 403

    async def test_submit_review_no_permission(self, client: AsyncClient, other_headers, draft_document):
        res = await client.post(
            f"/api/v1/reviews/documents/{draft_document.id}/submit-review",
            json={},
            headers=other_headers,
        )
        assert res.status_code == 403


class TestReviewActions:
    @pytest.fixture
    async def pending_review(self, db_session, draft_document, test_user, workspace_with_editor):
        draft_document.status = "pending_review"
        review = DocumentReview(
            id=uuid4(),
            document_id=draft_document.id,
            workspace_id=draft_document.workspace_id,
            submitter_id=test_user.id,
            status="pending",
            version_number=1,
        )
        db_session.add(review)
        await db_session.flush()
        return review

    async def test_approve_review(self, client: AsyncClient, editor_headers, pending_review, draft_document):
        res = await client.post(
            f"/api/v1/reviews/{pending_review.id}/approve",
            json={"comment": "很好"},
            headers=editor_headers,
        )
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "approved"

    async def test_reject_review(self, client: AsyncClient, editor_headers, pending_review, draft_document):
        res = await client.post(
            f"/api/v1/reviews/{pending_review.id}/reject",
            json={"comment": "需要修改"},
            headers=editor_headers,
        )
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "rejected"

    async def test_cannot_self_review(self, client: AsyncClient, auth_headers, pending_review):
        res = await client.post(
            f"/api/v1/reviews/{pending_review.id}/approve",
            json={},
            headers=auth_headers,
        )
        assert res.status_code == 403

    async def test_list_reviews(self, client: AsyncClient, auth_headers, pending_review, draft_document):
        res = await client.get(
            f"/api/v1/reviews/documents/{draft_document.id}/reviews",
            headers=auth_headers,
        )
        assert res.status_code == 200
        assert len(res.json()) >= 1

    async def test_list_pending_reviews(self, client: AsyncClient, editor_headers, pending_review, workspace_with_editor):
        res = await client.get(
            "/api/v1/reviews/pending",
            params={"workspace_id": str(workspace_with_editor.id)},
            headers=editor_headers,
        )
        assert res.status_code == 200
        assert len(res.json()) >= 1


class TestPublish:
    async def test_publish_approved_doc(self, client: AsyncClient, admin_headers, draft_document, db_session):
        draft_document.status = "approved"
        await db_session.flush()

        res = await client.post(
            f"/api/v1/reviews/documents/{draft_document.id}/publish",
            headers=admin_headers,
        )
        assert res.status_code == 200
        assert res.json()["status"] == "published"

    async def test_publish_not_approved(self, client: AsyncClient, admin_headers, draft_document):
        res = await client.post(
            f"/api/v1/reviews/documents/{draft_document.id}/publish",
            headers=admin_headers,
        )
        assert res.status_code == 400

    async def test_publish_requires_admin(self, client: AsyncClient, editor_headers, draft_document, workspace_with_editor, db_session):
        draft_document.status = "approved"
        await db_session.flush()

        res = await client.post(
            f"/api/v1/reviews/documents/{draft_document.id}/publish",
            headers=editor_headers,
        )
        assert res.status_code == 403
