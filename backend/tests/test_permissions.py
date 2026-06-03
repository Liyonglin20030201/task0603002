import pytest
from uuid import uuid4


@pytest.mark.asyncio
class TestWorkspacePermissions:
    async def test_non_member_cannot_list_documents(self, client, test_workspace, other_headers):
        res = await client.get(
            f"/api/v1/documents?workspace_id={test_workspace.id}",
            headers=other_headers,
        )
        assert res.status_code == 403

    async def test_member_can_list_documents(self, client, test_workspace, auth_headers):
        res = await client.get(
            f"/api/v1/documents?workspace_id={test_workspace.id}",
            headers=auth_headers,
        )
        assert res.status_code == 200

    async def test_non_member_cannot_create_document(self, client, test_workspace, other_headers):
        res = await client.post(
            "/api/v1/documents",
            json={
                "workspace_id": str(test_workspace.id),
                "title": "Unauthorized Doc",
                "content": "test",
            },
            headers=other_headers,
        )
        assert res.status_code == 403

    async def test_viewer_cannot_create_document(self, client, workspace_with_viewer, viewer_headers):
        res = await client.post(
            "/api/v1/documents",
            json={
                "workspace_id": str(workspace_with_viewer.id),
                "title": "Viewer Doc",
                "content": "test",
            },
            headers=viewer_headers,
        )
        assert res.status_code == 403

    async def test_admin_can_create_document(self, client, test_workspace, auth_headers):
        res = await client.post(
            "/api/v1/documents",
            json={
                "workspace_id": str(test_workspace.id),
                "title": "Admin Doc",
                "content": "test content",
            },
            headers=auth_headers,
        )
        assert res.status_code == 201
        assert res.json()["title"] == "Admin Doc"

    async def test_non_member_cannot_list_categories(self, client, test_workspace, other_headers):
        res = await client.get(
            f"/api/v1/categories?workspace_id={test_workspace.id}",
            headers=other_headers,
        )
        assert res.status_code == 403

    async def test_non_member_cannot_list_tags(self, client, test_workspace, other_headers):
        res = await client.get(
            f"/api/v1/tags?workspace_id={test_workspace.id}",
            headers=other_headers,
        )
        assert res.status_code == 403

    async def test_non_member_cannot_list_files(self, client, test_workspace, other_headers):
        res = await client.get(
            f"/api/v1/files?workspace_id={test_workspace.id}",
            headers=other_headers,
        )
        assert res.status_code == 403

    async def test_superadmin_bypasses_permission(self, client, test_workspace, admin_headers):
        res = await client.get(
            f"/api/v1/documents?workspace_id={test_workspace.id}",
            headers=admin_headers,
        )
        assert res.status_code == 200

    async def test_viewer_can_list_documents(self, client, workspace_with_viewer, viewer_headers):
        res = await client.get(
            f"/api/v1/documents?workspace_id={workspace_with_viewer.id}",
            headers=viewer_headers,
        )
        assert res.status_code == 200
