"""
Comprehensive integration tests for workspace data isolation.
Tests that all modules enforce workspace membership correctly and
that cross-workspace data leakage is impossible.
"""
import pytest
from uuid import uuid4


@pytest.mark.asyncio
class TestDocumentsCRUD:
    """Full document lifecycle within a workspace."""

    async def test_create_and_get_document(self, client, test_workspace, auth_headers):
        res = await client.post("/api/v1/documents", json={
            "workspace_id": str(test_workspace.id),
            "title": "完整文档",
            "content": "# 标题\n\n正文内容",
            "status": "published",
        }, headers=auth_headers)
        assert res.status_code == 201
        doc = res.json()
        assert doc["title"] == "完整文档"
        assert doc["current_version"] == 1
        assert doc["status"] == "published"

        get_res = await client.get(f"/api/v1/documents/{doc['id']}", headers=auth_headers)
        assert get_res.status_code == 200
        assert get_res.json()["view_count"] == 1

    async def test_update_document_creates_version(self, client, test_workspace, auth_headers):
        create_res = await client.post("/api/v1/documents", json={
            "workspace_id": str(test_workspace.id),
            "title": "版本文档",
            "content": "初始版本",
        }, headers=auth_headers)
        doc_id = create_res.json()["id"]

        update_res = await client.put(f"/api/v1/documents/{doc_id}", json={
            "content": "第二个版本内容",
            "change_summary": "更新正文",
        }, headers=auth_headers)
        assert update_res.status_code == 200
        assert update_res.json()["current_version"] == 2

        versions_res = await client.get(f"/api/v1/documents/{doc_id}/versions", headers=auth_headers)
        assert len(versions_res.json()) == 2
        assert versions_res.json()[0]["version_number"] == 2

    async def test_rollback_version(self, client, test_workspace, auth_headers):
        create_res = await client.post("/api/v1/documents", json={
            "workspace_id": str(test_workspace.id),
            "title": "回滚文档",
            "content": "原始内容",
        }, headers=auth_headers)
        doc_id = create_res.json()["id"]

        await client.put(f"/api/v1/documents/{doc_id}", json={
            "content": "修改后内容",
        }, headers=auth_headers)

        rollback_res = await client.post(
            f"/api/v1/documents/{doc_id}/rollback/1", headers=auth_headers
        )
        assert rollback_res.status_code == 200
        assert rollback_res.json()["content"] == "原始内容"
        assert rollback_res.json()["current_version"] == 3

    async def test_delete_requires_admin_role(self, client, test_workspace, workspace_with_viewer, auth_headers, viewer_headers):
        create_res = await client.post("/api/v1/documents", json={
            "workspace_id": str(test_workspace.id),
            "title": "删除测试",
            "content": "内容",
        }, headers=auth_headers)
        doc_id = create_res.json()["id"]

        del_res = await client.delete(f"/api/v1/documents/{doc_id}", headers=viewer_headers)
        assert del_res.status_code == 403

        del_res = await client.delete(f"/api/v1/documents/{doc_id}", headers=auth_headers)
        assert del_res.status_code == 204

    async def test_pin_document(self, client, test_workspace, auth_headers):
        create_res = await client.post("/api/v1/documents", json={
            "workspace_id": str(test_workspace.id),
            "title": "置顶文档",
            "content": "内容",
        }, headers=auth_headers)
        doc_id = create_res.json()["id"]

        pin_res = await client.post(f"/api/v1/documents/{doc_id}/pin", headers=auth_headers)
        assert pin_res.status_code == 200
        assert pin_res.json()["is_pinned"] is True

        pin_res = await client.post(f"/api/v1/documents/{doc_id}/pin", headers=auth_headers)
        assert pin_res.json()["is_pinned"] is False

    async def test_non_member_cannot_get_document(self, client, test_workspace, auth_headers, other_headers):
        create_res = await client.post("/api/v1/documents", json={
            "workspace_id": str(test_workspace.id),
            "title": "隔离文档",
            "content": "机密内容",
        }, headers=auth_headers)
        doc_id = create_res.json()["id"]

        get_res = await client.get(f"/api/v1/documents/{doc_id}", headers=other_headers)
        assert get_res.status_code == 403


@pytest.mark.asyncio
class TestDocumentLocking:
    """Multi-user editing conflict prevention."""

    async def test_lock_and_release(self, client, test_workspace, auth_headers):
        doc_res = await client.post("/api/v1/documents", json={
            "workspace_id": str(test_workspace.id),
            "title": "锁文档", "content": "内容",
        }, headers=auth_headers)
        doc_id = doc_res.json()["id"]

        lock_res = await client.post(f"/api/v1/documents/{doc_id}/lock", headers=auth_headers)
        assert lock_res.status_code == 200

        status_res = await client.get(f"/api/v1/documents/{doc_id}/lock", headers=auth_headers)
        assert status_res.json()["locked"] is True

        release_res = await client.delete(f"/api/v1/documents/{doc_id}/lock", headers=auth_headers)
        assert release_res.status_code == 204

        status_res = await client.get(f"/api/v1/documents/{doc_id}/lock", headers=auth_headers)
        assert status_res.json()["locked"] is False

    async def test_update_conflict_when_locked_by_other(self, client, test_workspace, workspace_with_viewer, auth_headers, viewer_headers, db_session):
        """Viewer can't edit, but even if a user has editor role, lock prevents update."""
        from app.models.workspace import WorkspaceMember
        from app.core.security import create_access_token
        from app.models.user import User
        from uuid import uuid4
        from app.core.security import hash_password

        editor_user = User(
            id=uuid4(), username="editor_lock_test",
            email="editor_lock@example.com",
            hashed_password=hash_password("pass123"),
            display_name="编辑用户", is_active=True,
        )
        db_session.add(editor_user)
        await db_session.flush()
        member = WorkspaceMember(
            id=uuid4(), workspace_id=test_workspace.id,
            user_id=editor_user.id, role="editor",
        )
        db_session.add(member)
        await db_session.flush()
        editor_headers = {"Authorization": f"Bearer {create_access_token({'sub': str(editor_user.id)})}"}

        doc_res = await client.post("/api/v1/documents", json={
            "workspace_id": str(test_workspace.id),
            "title": "冲突测试", "content": "初始",
        }, headers=auth_headers)
        doc_id = doc_res.json()["id"]

        await client.post(f"/api/v1/documents/{doc_id}/lock", headers=auth_headers)

        update_res = await client.put(f"/api/v1/documents/{doc_id}", json={
            "content": "编辑者尝试修改",
        }, headers=editor_headers)
        assert update_res.status_code == 409


@pytest.mark.asyncio
class TestComments:
    """Comment creation, nesting, mentions, and workspace isolation."""

    async def _create_doc(self, client, workspace_id, auth_headers):
        res = await client.post("/api/v1/documents", json={
            "workspace_id": str(workspace_id),
            "title": "评论测试文档",
            "content": "内容",
        }, headers=auth_headers)
        return res.json()["id"]

    async def test_create_and_list_comments(self, client, test_workspace, auth_headers):
        doc_id = await self._create_doc(client, test_workspace.id, auth_headers)

        create_res = await client.post(f"/api/v1/documents/{doc_id}/comments", json={
            "content": "第一条评论",
        }, headers=auth_headers)
        assert create_res.status_code == 201
        assert create_res.json()["content"] == "第一条评论"

        list_res = await client.get(f"/api/v1/documents/{doc_id}/comments", headers=auth_headers)
        assert list_res.status_code == 200
        assert len(list_res.json()) == 1

    async def test_nested_reply(self, client, test_workspace, auth_headers):
        doc_id = await self._create_doc(client, test_workspace.id, auth_headers)

        parent_res = await client.post(f"/api/v1/documents/{doc_id}/comments", json={
            "content": "父评论",
        }, headers=auth_headers)
        parent_id = parent_res.json()["id"]

        reply_res = await client.post(f"/api/v1/documents/{doc_id}/comments", json={
            "content": "回复评论",
            "parent_id": parent_id,
        }, headers=auth_headers)
        assert reply_res.status_code == 201
        assert reply_res.json()["parent_id"] == parent_id

        list_res = await client.get(f"/api/v1/documents/{doc_id}/comments", headers=auth_headers)
        comments = list_res.json()
        assert len(comments) == 1
        assert len(comments[0]["replies"]) == 1

    async def test_mention_creates_notification(self, client, test_workspace, auth_headers, db_session):
        from app.models.user import User
        from app.core.security import hash_password, create_access_token
        from app.models.workspace import WorkspaceMember

        mentioned = User(
            id=uuid4(), username="mentioned_user",
            email="mentioned@example.com",
            hashed_password=hash_password("pass123"),
            display_name="被提及用户", is_active=True,
        )
        db_session.add(mentioned)
        await db_session.flush()
        db_session.add(WorkspaceMember(
            id=uuid4(), workspace_id=test_workspace.id,
            user_id=mentioned.id, role="editor",
        ))
        await db_session.flush()
        mentioned_headers = {"Authorization": f"Bearer {create_access_token({'sub': str(mentioned.id)})}"}

        doc_id = await self._create_doc(client, test_workspace.id, auth_headers)
        await client.post(f"/api/v1/documents/{doc_id}/comments", json={
            "content": "@mentioned_user 请看一下",
            "mentioned_users": [str(mentioned.id)],
        }, headers=auth_headers)

        notif_res = await client.get("/api/v1/notifications", headers=mentioned_headers)
        assert notif_res.status_code == 200
        notifications = notif_res.json()
        assert len(notifications) >= 1
        assert "提到了你" in notifications[0]["title"]

    async def test_non_member_cannot_comment(self, client, test_workspace, auth_headers, other_headers):
        doc_id = await self._create_doc(client, test_workspace.id, auth_headers)

        res = await client.post(f"/api/v1/documents/{doc_id}/comments", json={
            "content": "非法评论",
        }, headers=other_headers)
        assert res.status_code == 403

    async def test_non_member_cannot_list_comments(self, client, test_workspace, auth_headers, other_headers):
        doc_id = await self._create_doc(client, test_workspace.id, auth_headers)

        res = await client.get(f"/api/v1/documents/{doc_id}/comments", headers=other_headers)
        assert res.status_code == 403

    async def test_only_author_can_edit_comment(self, client, test_workspace, auth_headers, db_session):
        from app.models.user import User
        from app.core.security import hash_password, create_access_token
        from app.models.workspace import WorkspaceMember

        other_member = User(
            id=uuid4(), username="other_member_comment",
            email="other_comment@example.com",
            hashed_password=hash_password("pass123"),
            display_name="其他成员", is_active=True,
        )
        db_session.add(other_member)
        await db_session.flush()
        db_session.add(WorkspaceMember(
            id=uuid4(), workspace_id=test_workspace.id,
            user_id=other_member.id, role="editor",
        ))
        await db_session.flush()
        other_member_headers = {"Authorization": f"Bearer {create_access_token({'sub': str(other_member.id)})}"}

        doc_id = await self._create_doc(client, test_workspace.id, auth_headers)
        comment_res = await client.post(f"/api/v1/documents/{doc_id}/comments", json={
            "content": "原始评论",
        }, headers=auth_headers)
        comment_id = comment_res.json()["id"]

        edit_res = await client.put(f"/api/v1/comments/{comment_id}", json={
            "content": "被他人修改",
        }, headers=other_member_headers)
        assert edit_res.status_code == 403

    async def test_resolve_comment(self, client, test_workspace, auth_headers):
        doc_id = await self._create_doc(client, test_workspace.id, auth_headers)
        comment_res = await client.post(f"/api/v1/documents/{doc_id}/comments", json={
            "content": "待解决评论",
        }, headers=auth_headers)
        comment_id = comment_res.json()["id"]

        resolve_res = await client.put(f"/api/v1/comments/{comment_id}/resolve", headers=auth_headers)
        assert resolve_res.status_code == 200
        assert resolve_res.json()["is_resolved"] is True


@pytest.mark.asyncio
class TestSearch:
    """Full-text search with workspace isolation."""

    async def test_search_only_returns_own_workspaces(self, client, test_workspace, auth_headers, other_headers, db_session):
        from app.models.workspace import Workspace, WorkspaceMember
        from app.models.user import User
        from app.core.security import hash_password, create_access_token

        other_user = User(
            id=uuid4(), username="search_other",
            email="search_other@example.com",
            hashed_password=hash_password("pass123"),
            display_name="搜索隔离", is_active=True,
        )
        db_session.add(other_user)
        await db_session.flush()
        other_ws = Workspace(id=uuid4(), name="其他空间", owner_id=other_user.id)
        db_session.add(other_ws)
        await db_session.flush()
        db_session.add(WorkspaceMember(
            id=uuid4(), workspace_id=other_ws.id, user_id=other_user.id, role="admin",
        ))
        await db_session.flush()
        other_token = {"Authorization": f"Bearer {create_access_token({'sub': str(other_user.id)})}"}

        await client.post("/api/v1/documents", json={
            "workspace_id": str(test_workspace.id),
            "title": "独特搜索词ABC",
            "content": "工作空间内容",
        }, headers=auth_headers)

        search_res = await client.get(
            f"/api/v1/search?q=独特搜索词ABC&workspace_id={test_workspace.id}",
            headers=other_token,
        )
        assert search_res.status_code == 403

    async def test_search_suggest_respects_workspace(self, client, test_workspace, auth_headers, other_headers):
        await client.post("/api/v1/documents", json={
            "workspace_id": str(test_workspace.id),
            "title": "建议搜索测试",
            "content": "内容",
        }, headers=auth_headers)

        suggest_res = await client.get(
            f"/api/v1/search/suggest?q=建议搜索&workspace_id={test_workspace.id}",
            headers=other_headers,
        )
        assert suggest_res.status_code == 403

        suggest_res = await client.get(
            f"/api/v1/search/suggest?q=建议搜索&workspace_id={test_workspace.id}",
            headers=auth_headers,
        )
        assert suggest_res.status_code == 200


@pytest.mark.asyncio
class TestCrossWorkspaceIsolation:
    """Ensure data from one workspace cannot leak to another."""

    async def test_document_in_workspace_a_invisible_to_workspace_b_member(
        self, client, auth_headers, db_session
    ):
        from app.models.workspace import Workspace, WorkspaceMember
        from app.models.user import User
        from app.core.security import hash_password, create_access_token

        user_a = User(
            id=uuid4(), username="user_a_iso",
            email="user_a_iso@example.com",
            hashed_password=hash_password("pass123"),
            display_name="用户A", is_active=True,
        )
        user_b = User(
            id=uuid4(), username="user_b_iso",
            email="user_b_iso@example.com",
            hashed_password=hash_password("pass123"),
            display_name="用户B", is_active=True,
        )
        db_session.add_all([user_a, user_b])
        await db_session.flush()

        ws_a = Workspace(id=uuid4(), name="空间A", owner_id=user_a.id)
        ws_b = Workspace(id=uuid4(), name="空间B", owner_id=user_b.id)
        db_session.add_all([ws_a, ws_b])
        await db_session.flush()

        db_session.add(WorkspaceMember(id=uuid4(), workspace_id=ws_a.id, user_id=user_a.id, role="admin"))
        db_session.add(WorkspaceMember(id=uuid4(), workspace_id=ws_b.id, user_id=user_b.id, role="admin"))
        await db_session.flush()

        headers_a = {"Authorization": f"Bearer {create_access_token({'sub': str(user_a.id)})}"}
        headers_b = {"Authorization": f"Bearer {create_access_token({'sub': str(user_b.id)})}"}

        doc_res = await client.post("/api/v1/documents", json={
            "workspace_id": str(ws_a.id),
            "title": "A的机密文档",
            "content": "机密内容",
        }, headers=headers_a)
        doc_id = doc_res.json()["id"]

        get_res = await client.get(f"/api/v1/documents/{doc_id}", headers=headers_b)
        assert get_res.status_code == 403

        list_res = await client.get(f"/api/v1/documents?workspace_id={ws_a.id}", headers=headers_b)
        assert list_res.status_code == 403

        update_res = await client.put(f"/api/v1/documents/{doc_id}", json={
            "title": "B尝试修改",
        }, headers=headers_b)
        assert update_res.status_code == 403

        lock_res = await client.post(f"/api/v1/documents/{doc_id}/lock", headers=headers_b)
        assert lock_res.status_code == 403

        versions_res = await client.get(f"/api/v1/documents/{doc_id}/versions", headers=headers_b)
        assert versions_res.status_code == 403

        comment_res = await client.post(f"/api/v1/documents/{doc_id}/comments", json={
            "content": "B的非法评论",
        }, headers=headers_b)
        assert comment_res.status_code == 403

    async def test_categories_isolated_between_workspaces(self, client, db_session):
        from app.models.workspace import Workspace, WorkspaceMember
        from app.models.user import User
        from app.core.security import hash_password, create_access_token

        user = User(
            id=uuid4(), username="cat_iso_user",
            email="cat_iso@example.com",
            hashed_password=hash_password("pass123"),
            display_name="分类隔离", is_active=True,
        )
        other = User(
            id=uuid4(), username="cat_iso_other",
            email="cat_iso_other@example.com",
            hashed_password=hash_password("pass123"),
            display_name="无权用户", is_active=True,
        )
        db_session.add_all([user, other])
        await db_session.flush()

        ws = Workspace(id=uuid4(), name="分类空间", owner_id=user.id)
        db_session.add(ws)
        await db_session.flush()
        db_session.add(WorkspaceMember(id=uuid4(), workspace_id=ws.id, user_id=user.id, role="admin"))
        await db_session.flush()

        headers = {"Authorization": f"Bearer {create_access_token({'sub': str(user.id)})}"}
        other_headers = {"Authorization": f"Bearer {create_access_token({'sub': str(other.id)})}"}

        cat_res = await client.post("/api/v1/categories", json={
            "workspace_id": str(ws.id),
            "name": "内部分类",
        }, headers=headers)
        assert cat_res.status_code == 201
        cat_id = cat_res.json()["id"]

        list_res = await client.get(f"/api/v1/categories?workspace_id={ws.id}", headers=other_headers)
        assert list_res.status_code == 403

        update_res = await client.put(f"/api/v1/categories/{cat_id}", json={
            "name": "非法修改",
        }, headers=other_headers)
        assert update_res.status_code == 403

    async def test_tags_isolated_between_workspaces(self, client, db_session):
        from app.models.workspace import Workspace, WorkspaceMember
        from app.models.user import User
        from app.core.security import hash_password, create_access_token

        user = User(
            id=uuid4(), username="tag_iso_user",
            email="tag_iso@example.com",
            hashed_password=hash_password("pass123"),
            display_name="标签隔离", is_active=True,
        )
        outsider = User(
            id=uuid4(), username="tag_iso_outsider",
            email="tag_outsider@example.com",
            hashed_password=hash_password("pass123"),
            display_name="外人", is_active=True,
        )
        db_session.add_all([user, outsider])
        await db_session.flush()

        ws = Workspace(id=uuid4(), name="标签空间", owner_id=user.id)
        db_session.add(ws)
        await db_session.flush()
        db_session.add(WorkspaceMember(id=uuid4(), workspace_id=ws.id, user_id=user.id, role="admin"))
        await db_session.flush()

        headers = {"Authorization": f"Bearer {create_access_token({'sub': str(user.id)})}"}
        outsider_headers = {"Authorization": f"Bearer {create_access_token({'sub': str(outsider.id)})}"}

        tag_res = await client.post("/api/v1/tags", json={
            "workspace_id": str(ws.id),
            "name": "内部标签",
            "color": "#ff0000",
        }, headers=headers)
        assert tag_res.status_code == 201
        tag_id = tag_res.json()["id"]

        list_res = await client.get(f"/api/v1/tags?workspace_id={ws.id}", headers=outsider_headers)
        assert list_res.status_code == 403

        update_res = await client.put(f"/api/v1/tags/{tag_id}", json={
            "name": "非法修改",
        }, headers=outsider_headers)
        assert update_res.status_code == 403
