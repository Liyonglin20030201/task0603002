import pytest
from uuid import uuid4

from app.models.document import Document
from app.core.security import create_access_token


@pytest.mark.asyncio
class TestFavorites:
    async def test_add_favorite(self, client, db_session, test_user, test_workspace, auth_headers):
        doc = Document(
            id=uuid4(), workspace_id=test_workspace.id, title="收藏测试文档",
            content="内容", author_id=test_user.id, status="published"
        )
        db_session.add(doc)
        await db_session.flush()

        resp = await client.post("/api/v1/favorites", json={"document_id": str(doc.id)}, headers=auth_headers)
        assert resp.status_code == 201
        data = resp.json()
        assert data["document_id"] == str(doc.id)
        assert data["document_title"] == "收藏测试文档"
        assert data["folder_id"] is None

    async def test_duplicate_favorite_returns_409(self, client, db_session, test_user, test_workspace, auth_headers):
        doc = Document(
            id=uuid4(), workspace_id=test_workspace.id, title="重复收藏测试",
            content="内容", author_id=test_user.id, status="published"
        )
        db_session.add(doc)
        await db_session.flush()

        await client.post("/api/v1/favorites", json={"document_id": str(doc.id)}, headers=auth_headers)
        resp = await client.post("/api/v1/favorites", json={"document_id": str(doc.id)}, headers=auth_headers)
        assert resp.status_code == 409

    async def test_remove_favorite(self, client, db_session, test_user, test_workspace, auth_headers):
        doc = Document(
            id=uuid4(), workspace_id=test_workspace.id, title="取消收藏测试",
            content="内容", author_id=test_user.id, status="published"
        )
        db_session.add(doc)
        await db_session.flush()

        await client.post("/api/v1/favorites", json={"document_id": str(doc.id)}, headers=auth_headers)
        resp = await client.delete(f"/api/v1/favorites/{doc.id}", headers=auth_headers)
        assert resp.status_code == 204

    async def test_check_favorite(self, client, db_session, test_user, test_workspace, auth_headers):
        doc = Document(
            id=uuid4(), workspace_id=test_workspace.id, title="检查收藏测试",
            content="内容", author_id=test_user.id, status="published"
        )
        db_session.add(doc)
        await db_session.flush()

        resp = await client.get(f"/api/v1/favorites/check/{doc.id}", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["is_favorited"] is False

        await client.post("/api/v1/favorites", json={"document_id": str(doc.id)}, headers=auth_headers)
        resp = await client.get(f"/api/v1/favorites/check/{doc.id}", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["is_favorited"] is True

    async def test_list_favorites(self, client, db_session, test_user, test_workspace, auth_headers):
        for i in range(3):
            doc = Document(
                id=uuid4(), workspace_id=test_workspace.id, title=f"列表测试文档{i}",
                content="内容", author_id=test_user.id, status="published"
            )
            db_session.add(doc)
            await db_session.flush()
            await client.post("/api/v1/favorites", json={"document_id": str(doc.id)}, headers=auth_headers)

        resp = await client.get("/api/v1/favorites", headers=auth_headers)
        assert resp.status_code == 200
        assert len(resp.json()) >= 3

    async def test_non_member_cannot_favorite(self, client, db_session, test_user, test_workspace, other_user, other_headers):
        doc = Document(
            id=uuid4(), workspace_id=test_workspace.id, title="权限测试文档",
            content="内容", author_id=test_user.id, status="published"
        )
        db_session.add(doc)
        await db_session.flush()

        resp = await client.post("/api/v1/favorites", json={"document_id": str(doc.id)}, headers=other_headers)
        assert resp.status_code == 403

    async def test_favorite_nonexistent_document(self, client, auth_headers):
        resp = await client.post("/api/v1/favorites", json={"document_id": str(uuid4())}, headers=auth_headers)
        assert resp.status_code == 404


@pytest.mark.asyncio
class TestFavoriteFolders:
    async def test_create_folder(self, client, auth_headers):
        resp = await client.post(
            "/api/v1/favorites/folders",
            json={"name": "技术文档"},
            headers=auth_headers,
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "技术文档"
        assert data["parent_id"] is None

    async def test_create_nested_folder(self, client, auth_headers):
        resp = await client.post(
            "/api/v1/favorites/folders",
            json={"name": "父文件夹"},
            headers=auth_headers,
        )
        parent_id = resp.json()["id"]

        resp = await client.post(
            "/api/v1/favorites/folders",
            json={"name": "子文件夹", "parent_id": parent_id},
            headers=auth_headers,
        )
        assert resp.status_code == 201
        assert resp.json()["parent_id"] == parent_id

    async def test_update_folder(self, client, auth_headers):
        resp = await client.post(
            "/api/v1/favorites/folders",
            json={"name": "旧名称"},
            headers=auth_headers,
        )
        folder_id = resp.json()["id"]

        resp = await client.put(
            f"/api/v1/favorites/folders/{folder_id}",
            json={"name": "新名称"},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "新名称"

    async def test_delete_folder(self, client, auth_headers):
        resp = await client.post(
            "/api/v1/favorites/folders",
            json={"name": "待删除"},
            headers=auth_headers,
        )
        folder_id = resp.json()["id"]

        resp = await client.delete(f"/api/v1/favorites/folders/{folder_id}", headers=auth_headers)
        assert resp.status_code == 204

    async def test_list_folders(self, client, auth_headers):
        await client.post("/api/v1/favorites/folders", json={"name": "文件夹A"}, headers=auth_headers)
        await client.post("/api/v1/favorites/folders", json={"name": "文件夹B"}, headers=auth_headers)

        resp = await client.get("/api/v1/favorites/folders", headers=auth_headers)
        assert resp.status_code == 200
        assert len(resp.json()) >= 2

    async def test_favorite_with_folder(self, client, db_session, test_user, test_workspace, auth_headers):
        resp = await client.post(
            "/api/v1/favorites/folders",
            json={"name": "工作收藏"},
            headers=auth_headers,
        )
        folder_id = resp.json()["id"]

        doc = Document(
            id=uuid4(), workspace_id=test_workspace.id, title="分类收藏测试",
            content="内容", author_id=test_user.id, status="published"
        )
        db_session.add(doc)
        await db_session.flush()

        resp = await client.post(
            "/api/v1/favorites",
            json={"document_id": str(doc.id), "folder_id": folder_id},
            headers=auth_headers,
        )
        assert resp.status_code == 201
        assert resp.json()["folder_id"] == folder_id

    async def test_move_favorite_to_folder(self, client, db_session, test_user, test_workspace, auth_headers):
        doc = Document(
            id=uuid4(), workspace_id=test_workspace.id, title="移动收藏测试",
            content="内容", author_id=test_user.id, status="published"
        )
        db_session.add(doc)
        await db_session.flush()

        await client.post("/api/v1/favorites", json={"document_id": str(doc.id)}, headers=auth_headers)

        resp = await client.post("/api/v1/favorites/folders", json={"name": "目标文件夹"}, headers=auth_headers)
        folder_id = resp.json()["id"]

        resp = await client.put(
            f"/api/v1/favorites/{doc.id}/move",
            json={"folder_id": folder_id},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["folder_id"] == folder_id


@pytest.mark.asyncio
class TestMyDocuments:
    async def test_list_my_documents(self, client, db_session, test_user, test_workspace, auth_headers):
        for i in range(3):
            doc = Document(
                id=uuid4(), workspace_id=test_workspace.id, title=f"我的文档{i}",
                content="内容", author_id=test_user.id, status="published"
            )
            db_session.add(doc)
        await db_session.flush()

        resp = await client.get("/api/v1/favorites/my-documents", headers=auth_headers)
        assert resp.status_code == 200
        assert len(resp.json()) >= 3

    async def test_unauthenticated_access(self, client):
        resp = await client.get("/api/v1/favorites/my-documents")
        assert resp.status_code == 403
