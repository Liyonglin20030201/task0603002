import pytest
import io
from uuid import uuid4


@pytest.mark.asyncio
class TestFileUpload:
    async def test_upload_valid_file(self, client, test_workspace, auth_headers):
        file_content = b"Hello, this is a test file content."
        files = {"file": ("test.txt", io.BytesIO(file_content), "text/plain")}
        res = await client.post(
            f"/api/v1/files/upload?workspace_id={test_workspace.id}",
            files=files,
            headers=auth_headers,
        )
        assert res.status_code == 201
        data = res.json()
        assert data["original_name"] == "test.txt"
        assert data["file_size"] == len(file_content)
        assert data["file_extension"] == "txt"

    async def test_upload_invalid_extension(self, client, test_workspace, auth_headers):
        files = {"file": ("malware.exe", io.BytesIO(b"bad"), "application/octet-stream")}
        res = await client.post(
            f"/api/v1/files/upload?workspace_id={test_workspace.id}",
            files=files,
            headers=auth_headers,
        )
        assert res.status_code == 400
        assert "不支持的文件类型" in res.json()["detail"]

    async def test_non_member_cannot_upload(self, client, test_workspace, other_headers):
        files = {"file": ("test.pdf", io.BytesIO(b"pdf content"), "application/pdf")}
        res = await client.post(
            f"/api/v1/files/upload?workspace_id={test_workspace.id}",
            files=files,
            headers=other_headers,
        )
        assert res.status_code == 403

    async def test_download_requires_auth(self, client, test_workspace, auth_headers, other_headers):
        file_content = b"download test content"
        files = {"file": ("dl.txt", io.BytesIO(file_content), "text/plain")}
        upload_res = await client.post(
            f"/api/v1/files/upload?workspace_id={test_workspace.id}",
            files=files,
            headers=auth_headers,
        )
        file_id = upload_res.json()["id"]

        dl_res = await client.get(f"/api/v1/files/{file_id}/download", headers=other_headers)
        assert dl_res.status_code == 403

    async def test_member_can_download(self, client, test_workspace, auth_headers):
        file_content = b"member download test"
        files = {"file": ("member.txt", io.BytesIO(file_content), "text/plain")}
        upload_res = await client.post(
            f"/api/v1/files/upload?workspace_id={test_workspace.id}",
            files=files,
            headers=auth_headers,
        )
        file_id = upload_res.json()["id"]

        dl_res = await client.get(f"/api/v1/files/{file_id}/download", headers=auth_headers)
        assert dl_res.status_code == 200

    async def test_delete_file(self, client, test_workspace, auth_headers):
        files = {"file": ("delete_me.txt", io.BytesIO(b"to delete"), "text/plain")}
        upload_res = await client.post(
            f"/api/v1/files/upload?workspace_id={test_workspace.id}",
            files=files,
            headers=auth_headers,
        )
        file_id = upload_res.json()["id"]

        del_res = await client.delete(f"/api/v1/files/{file_id}", headers=auth_headers)
        assert del_res.status_code == 204

        get_res = await client.get(f"/api/v1/files/{file_id}", headers=auth_headers)
        assert get_res.status_code == 404
