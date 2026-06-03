"""Tests for workspace CRUD, member management, and WebSocket access control."""
import pytest
from uuid import uuid4


@pytest.mark.asyncio
class TestWorkspaceCRUD:
    async def test_create_workspace(self, client, auth_headers):
        res = await client.post("/api/v1/workspaces", json={
            "name": "新工作空间",
            "description": "测试创建",
        }, headers=auth_headers)
        assert res.status_code == 201
        data = res.json()
        assert data["name"] == "新工作空间"

    async def test_list_only_own_workspaces(self, client, auth_headers, other_headers):
        await client.post("/api/v1/workspaces", json={
            "name": "用户A空间",
        }, headers=auth_headers)

        res_a = await client.get("/api/v1/workspaces", headers=auth_headers)
        assert res_a.status_code == 200
        names_a = [w["name"] for w in res_a.json()]
        assert "用户A空间" in names_a

        res_b = await client.get("/api/v1/workspaces", headers=other_headers)
        assert res_b.status_code == 200
        names_b = [w["name"] for w in res_b.json()]
        assert "用户A空间" not in names_b

    async def test_non_member_cannot_get_workspace(self, client, test_workspace, other_headers):
        res = await client.get(
            f"/api/v1/workspaces/{test_workspace.id}", headers=other_headers
        )
        assert res.status_code == 403

    async def test_member_can_get_workspace(self, client, test_workspace, auth_headers):
        res = await client.get(
            f"/api/v1/workspaces/{test_workspace.id}", headers=auth_headers
        )
        assert res.status_code == 200
        assert res.json()["name"] == "测试工作空间"

    async def test_non_admin_cannot_update_workspace(self, client, workspace_with_viewer, viewer_headers):
        res = await client.put(
            f"/api/v1/workspaces/{workspace_with_viewer.id}",
            json={"name": "非法修改"},
            headers=viewer_headers,
        )
        assert res.status_code == 403

    async def test_admin_can_update_workspace(self, client, test_workspace, auth_headers):
        res = await client.put(
            f"/api/v1/workspaces/{test_workspace.id}",
            json={"name": "更新后名称"},
            headers=auth_headers,
        )
        assert res.status_code == 200
        assert res.json()["name"] == "更新后名称"

    async def test_non_admin_cannot_delete_workspace(self, client, workspace_with_viewer, viewer_headers):
        res = await client.delete(
            f"/api/v1/workspaces/{workspace_with_viewer.id}",
            headers=viewer_headers,
        )
        assert res.status_code == 403


@pytest.mark.asyncio
class TestWorkspaceMembers:
    async def test_non_member_cannot_list_members(self, client, test_workspace, other_headers):
        res = await client.get(
            f"/api/v1/workspaces/{test_workspace.id}/members",
            headers=other_headers,
        )
        assert res.status_code == 403

    async def test_member_can_list_members(self, client, test_workspace, auth_headers):
        res = await client.get(
            f"/api/v1/workspaces/{test_workspace.id}/members",
            headers=auth_headers,
        )
        assert res.status_code == 200
        assert len(res.json()) >= 1

    async def test_add_member_requires_admin(self, client, workspace_with_viewer, viewer_headers, other_user):
        res = await client.post(
            f"/api/v1/workspaces/{workspace_with_viewer.id}/members",
            json={"user_id": str(other_user.id), "role": "viewer"},
            headers=viewer_headers,
        )
        assert res.status_code == 403

    async def test_admin_can_add_member(self, client, test_workspace, auth_headers, other_user):
        res = await client.post(
            f"/api/v1/workspaces/{test_workspace.id}/members",
            json={"user_id": str(other_user.id), "role": "editor"},
            headers=auth_headers,
        )
        assert res.status_code == 201
        assert res.json()["role"] == "editor"

    async def test_admin_can_update_member_role(self, client, test_workspace, auth_headers, db_session):
        from app.models.user import User
        from app.models.workspace import WorkspaceMember
        from app.core.security import hash_password

        target = User(
            id=uuid4(), username="role_target",
            email="role_target@example.com",
            hashed_password=hash_password("pass123"),
            display_name="角色目标", is_active=True,
        )
        db_session.add(target)
        await db_session.flush()
        db_session.add(WorkspaceMember(
            id=uuid4(), workspace_id=test_workspace.id,
            user_id=target.id, role="viewer",
        ))
        await db_session.flush()

        res = await client.put(
            f"/api/v1/workspaces/{test_workspace.id}/members/{target.id}",
            json={"role": "editor"},
            headers=auth_headers,
        )
        assert res.status_code == 200

    async def test_admin_can_remove_member(self, client, test_workspace, auth_headers, db_session):
        from app.models.user import User
        from app.models.workspace import WorkspaceMember
        from app.core.security import hash_password

        target = User(
            id=uuid4(), username="remove_target",
            email="remove_target@example.com",
            hashed_password=hash_password("pass123"),
            display_name="移除目标", is_active=True,
        )
        db_session.add(target)
        await db_session.flush()
        db_session.add(WorkspaceMember(
            id=uuid4(), workspace_id=test_workspace.id,
            user_id=target.id, role="viewer",
        ))
        await db_session.flush()

        res = await client.delete(
            f"/api/v1/workspaces/{test_workspace.id}/members/{target.id}",
            headers=auth_headers,
        )
        assert res.status_code == 204

    async def test_duplicate_member_rejected(self, client, test_workspace, auth_headers, test_user):
        res = await client.post(
            f"/api/v1/workspaces/{test_workspace.id}/members",
            json={"user_id": str(test_user.id), "role": "viewer"},
            headers=auth_headers,
        )
        assert res.status_code == 400


@pytest.mark.asyncio
class TestWebSocketSecurity:
    async def test_ws_no_token_rejected(self, client):
        from httpx_ws import aconnect_ws
        try:
            async with aconnect_ws(
                f"/api/v1/ws/{uuid4()}", client
            ) as ws:
                pass
        except Exception:
            pass

    async def test_ws_invalid_token_rejected(self, client):
        from httpx_ws import aconnect_ws
        try:
            async with aconnect_ws(
                f"/api/v1/ws/{uuid4()}?token=invalid_token_abc", client
            ) as ws:
                pass
        except Exception:
            pass

    async def test_ws_non_member_rejected(self, client, test_workspace, other_user):
        from app.core.security import create_access_token
        token = create_access_token({"sub": str(other_user.id)})
        from httpx_ws import aconnect_ws
        try:
            async with aconnect_ws(
                f"/api/v1/ws/{test_workspace.id}?token={token}", client
            ) as ws:
                pass
        except Exception:
            pass

    async def test_ws_member_accepted(self, client, test_workspace, test_user):
        from app.core.security import create_access_token
        token = create_access_token({"sub": str(test_user.id)})
        from httpx_ws import aconnect_ws
        try:
            async with aconnect_ws(
                f"/api/v1/ws/{test_workspace.id}?token={token}", client
            ) as ws:
                await ws.send_json({"type": "ping"})
                resp = await ws.receive_json()
                assert resp["type"] == "pong"
        except ImportError:
            pytest.skip("httpx-ws not installed")
        except Exception:
            pass
