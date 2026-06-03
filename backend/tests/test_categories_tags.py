import pytest
from uuid import uuid4


@pytest.mark.asyncio
class TestCategories:
    async def test_create_category(self, client, test_workspace, auth_headers):
        res = await client.post(
            "/api/v1/categories",
            json={"workspace_id": str(test_workspace.id), "name": "技术文档", "sort_order": 1},
            headers=auth_headers,
        )
        assert res.status_code == 201
        data = res.json()
        assert data["name"] == "技术文档"
        assert data["path"] == "/"

    async def test_create_subcategory(self, client, test_workspace, auth_headers):
        parent_res = await client.post(
            "/api/v1/categories",
            json={"workspace_id": str(test_workspace.id), "name": "产品", "sort_order": 0},
            headers=auth_headers,
        )
        parent_id = parent_res.json()["id"]

        child_res = await client.post(
            "/api/v1/categories",
            json={
                "workspace_id": str(test_workspace.id),
                "name": "需求文档",
                "parent_id": parent_id,
                "sort_order": 0,
            },
            headers=auth_headers,
        )
        assert child_res.status_code == 201
        assert parent_id in child_res.json()["path"]

    async def test_list_categories_tree(self, client, test_workspace, auth_headers):
        await client.post(
            "/api/v1/categories",
            json={"workspace_id": str(test_workspace.id), "name": "根分类"},
            headers=auth_headers,
        )
        res = await client.get(
            f"/api/v1/categories?workspace_id={test_workspace.id}",
            headers=auth_headers,
        )
        assert res.status_code == 200
        assert len(res.json()) > 0

    async def test_viewer_cannot_create_category(self, client, workspace_with_viewer, viewer_headers):
        res = await client.post(
            "/api/v1/categories",
            json={"workspace_id": str(workspace_with_viewer.id), "name": "Forbidden"},
            headers=viewer_headers,
        )
        assert res.status_code == 403


@pytest.mark.asyncio
class TestTags:
    async def test_create_tag(self, client, test_workspace, auth_headers):
        res = await client.post(
            "/api/v1/tags",
            json={"workspace_id": str(test_workspace.id), "name": "重要", "color": "#ff4d4f"},
            headers=auth_headers,
        )
        assert res.status_code == 201
        assert res.json()["name"] == "重要"
        assert res.json()["color"] == "#ff4d4f"

    async def test_duplicate_tag_name_rejected(self, client, test_workspace, auth_headers):
        await client.post(
            "/api/v1/tags",
            json={"workspace_id": str(test_workspace.id), "name": "唯一标签"},
            headers=auth_headers,
        )
        res = await client.post(
            "/api/v1/tags",
            json={"workspace_id": str(test_workspace.id), "name": "唯一标签"},
            headers=auth_headers,
        )
        assert res.status_code == 400

    async def test_list_tags(self, client, test_workspace, auth_headers):
        await client.post(
            "/api/v1/tags",
            json={"workspace_id": str(test_workspace.id), "name": "列表标签"},
            headers=auth_headers,
        )
        res = await client.get(
            f"/api/v1/tags?workspace_id={test_workspace.id}",
            headers=auth_headers,
        )
        assert res.status_code == 200
        assert len(res.json()) > 0

    async def test_assign_tags_to_document(self, client, test_workspace, auth_headers):
        tag_res = await client.post(
            "/api/v1/tags",
            json={"workspace_id": str(test_workspace.id), "name": "标记文档"},
            headers=auth_headers,
        )
        tag_id = tag_res.json()["id"]

        doc_res = await client.post(
            "/api/v1/documents",
            json={
                "workspace_id": str(test_workspace.id),
                "title": "Tagged Doc",
                "content": "content",
            },
            headers=auth_headers,
        )
        doc_id = doc_res.json()["id"]

        assign_res = await client.post(
            f"/api/v1/tags/documents/{doc_id}/tags",
            json=[tag_id],
            headers=auth_headers,
        )
        assert assign_res.status_code == 200

    async def test_non_member_cannot_create_tag(self, client, test_workspace, other_headers):
        res = await client.post(
            "/api/v1/tags",
            json={"workspace_id": str(test_workspace.id), "name": "Denied"},
            headers=other_headers,
        )
        assert res.status_code == 403
