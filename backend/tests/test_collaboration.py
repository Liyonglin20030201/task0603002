import pytest
from uuid import uuid4

from app.models.document import Document
from app.models.collaboration import CollaborationSession


@pytest.mark.asyncio
class TestCollaboration:
    async def test_get_active_sessions_empty(self, client, db_session, test_user, test_workspace, auth_headers):
        doc = Document(
            id=uuid4(), workspace_id=test_workspace.id, title="协同测试文档",
            content="内容", author_id=test_user.id, status="published"
        )
        db_session.add(doc)
        await db_session.flush()

        resp = await client.get(f"/api/v1/collab/documents/{doc.id}/sessions", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] == 0
        assert data["editors"] == []

    async def test_join_session(self, client, db_session, test_user, test_workspace, auth_headers):
        doc = Document(
            id=uuid4(), workspace_id=test_workspace.id, title="加入协同测试",
            content="内容", author_id=test_user.id, status="published"
        )
        db_session.add(doc)
        await db_session.flush()

        resp = await client.post(f"/api/v1/collab/documents/{doc.id}/join", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "session_id" in data
        assert "cursor_color" in data

    async def test_join_session_creates_active_record(self, client, db_session, test_user, test_workspace, auth_headers):
        doc = Document(
            id=uuid4(), workspace_id=test_workspace.id, title="Session记录测试",
            content="内容", author_id=test_user.id, status="published"
        )
        db_session.add(doc)
        await db_session.flush()

        await client.post(f"/api/v1/collab/documents/{doc.id}/join", headers=auth_headers)

        resp = await client.get(f"/api/v1/collab/documents/{doc.id}/sessions", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["count"] == 1

    async def test_leave_session(self, client, db_session, test_user, test_workspace, auth_headers):
        doc = Document(
            id=uuid4(), workspace_id=test_workspace.id, title="离开协同测试",
            content="内容", author_id=test_user.id, status="published"
        )
        db_session.add(doc)
        await db_session.flush()

        await client.post(f"/api/v1/collab/documents/{doc.id}/join", headers=auth_headers)
        resp = await client.post(f"/api/v1/collab/documents/{doc.id}/leave", headers=auth_headers)
        assert resp.status_code == 200

        resp = await client.get(f"/api/v1/collab/documents/{doc.id}/sessions", headers=auth_headers)
        assert resp.json()["count"] == 0

    async def test_save_document(self, client, db_session, test_user, test_workspace, auth_headers):
        doc = Document(
            id=uuid4(), workspace_id=test_workspace.id, title="协同保存测试",
            content="原始内容", author_id=test_user.id, status="published",
            current_version=1,
        )
        db_session.add(doc)
        await db_session.flush()

        resp = await client.post(
            f"/api/v1/collab/documents/{doc.id}/save",
            json={"content": "协同编辑后的新内容"},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["version"] == 2

    async def test_non_member_cannot_join(self, client, db_session, test_user, test_workspace, other_headers):
        doc = Document(
            id=uuid4(), workspace_id=test_workspace.id, title="权限测试文档",
            content="内容", author_id=test_user.id, status="published"
        )
        db_session.add(doc)
        await db_session.flush()

        resp = await client.post(f"/api/v1/collab/documents/{doc.id}/join", headers=other_headers)
        assert resp.status_code == 403

    async def test_viewer_cannot_join(self, client, db_session, test_user, workspace_with_viewer, viewer_headers):
        doc = Document(
            id=uuid4(), workspace_id=workspace_with_viewer.id, title="Viewer权限测试",
            content="内容", author_id=test_user.id, status="published"
        )
        db_session.add(doc)
        await db_session.flush()

        resp = await client.post(f"/api/v1/collab/documents/{doc.id}/join", headers=viewer_headers)
        assert resp.status_code == 403
