import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_create_workspace(client: AsyncClient, auth_headers):
    response = await client.post("/api/v1/workspaces", json={
        "name": "测试空间",
        "description": "这是一个测试工作空间",
    }, headers=auth_headers)
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "测试空间"


@pytest.mark.asyncio
async def test_list_workspaces(client: AsyncClient, auth_headers):
    await client.post("/api/v1/workspaces", json={"name": "空间1"}, headers=auth_headers)
    response = await client.get("/api/v1/workspaces", headers=auth_headers)
    assert response.status_code == 200
    assert len(response.json()) >= 1


@pytest.mark.asyncio
async def test_create_document(client: AsyncClient, auth_headers):
    ws_resp = await client.post("/api/v1/workspaces", json={"name": "文档测试空间"}, headers=auth_headers)
    ws_id = ws_resp.json()["id"]

    response = await client.post("/api/v1/documents", json={
        "workspace_id": ws_id,
        "title": "测试文档",
        "content": "# 这是测试内容",
        "status": "published",
    }, headers=auth_headers)
    assert response.status_code == 201
    data = response.json()
    assert data["title"] == "测试文档"
    assert data["current_version"] == 1


@pytest.mark.asyncio
async def test_document_lock(client: AsyncClient, auth_headers):
    ws_resp = await client.post("/api/v1/workspaces", json={"name": "锁测试空间"}, headers=auth_headers)
    ws_id = ws_resp.json()["id"]

    doc_resp = await client.post("/api/v1/documents", json={
        "workspace_id": ws_id, "title": "锁测试", "content": "内容"
    }, headers=auth_headers)
    doc_id = doc_resp.json()["id"]

    lock_resp = await client.post(f"/api/v1/documents/{doc_id}/lock", headers=auth_headers)
    assert lock_resp.status_code == 200
    assert lock_resp.json()["document_id"] == doc_id

    status_resp = await client.get(f"/api/v1/documents/{doc_id}/lock", headers=auth_headers)
    assert status_resp.json()["locked"] is True

    release_resp = await client.delete(f"/api/v1/documents/{doc_id}/lock", headers=auth_headers)
    assert release_resp.status_code == 204


@pytest.mark.asyncio
async def test_document_versions(client: AsyncClient, auth_headers):
    ws_resp = await client.post("/api/v1/workspaces", json={"name": "版本测试空间"}, headers=auth_headers)
    ws_id = ws_resp.json()["id"]

    doc_resp = await client.post("/api/v1/documents", json={
        "workspace_id": ws_id, "title": "版本测试", "content": "v1"
    }, headers=auth_headers)
    doc_id = doc_resp.json()["id"]

    await client.put(f"/api/v1/documents/{doc_id}", json={
        "content": "v2", "change_summary": "更新为v2"
    }, headers=auth_headers)

    versions_resp = await client.get(f"/api/v1/documents/{doc_id}/versions", headers=auth_headers)
    assert versions_resp.status_code == 200
    versions = versions_resp.json()
    assert len(versions) == 2
