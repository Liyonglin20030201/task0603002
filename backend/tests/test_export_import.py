import pytest
import json
import zipfile
import io
from uuid import uuid4
from httpx import AsyncClient

from app.models.document import Document, DocumentVersion, document_tags
from app.models.category import Category
from app.models.tag import Tag


@pytest.fixture
async def export_category(db_session, test_workspace):
    cat = Category(
        id=uuid4(),
        workspace_id=test_workspace.id,
        name="导出分类",
        path="/导出分类",
    )
    db_session.add(cat)
    await db_session.flush()
    return cat


@pytest.fixture
async def export_tag(db_session, test_workspace):
    tag = Tag(id=uuid4(), workspace_id=test_workspace.id, name="导出标签", color="#00ff00")
    db_session.add(tag)
    await db_session.flush()
    return tag


@pytest.fixture
async def export_doc(db_session, test_workspace, test_user, export_category, export_tag):
    doc = Document(
        id=uuid4(),
        workspace_id=test_workspace.id,
        title="导出测试文档",
        content="# 测试内容\n\n这是测试。",
        status="published",
        author_id=test_user.id,
        category_id=export_category.id,
        current_version=1,
    )
    db_session.add(doc)
    await db_session.flush()
    version = DocumentVersion(
        id=uuid4(),
        document_id=doc.id,
        version_number=1,
        title=doc.title,
        content=doc.content,
        author_id=test_user.id,
    )
    db_session.add(version)
    from sqlalchemy import insert
    await db_session.execute(insert(document_tags).values(document_id=doc.id, tag_id=export_tag.id))
    await db_session.flush()
    return doc


class TestSingleDocExport:
    async def test_export_markdown(self, client: AsyncClient, auth_headers, export_doc):
        res = await client.get(
            f"/api/v1/export-import/documents/{export_doc.id}/export",
            params={"format": "md"},
            headers=auth_headers,
        )
        assert res.status_code == 200
        assert "text/markdown" in res.headers["content-type"]
        content = res.content.decode("utf-8")
        assert "# 导出测试文档" in content
        assert "测试内容" in content

    async def test_export_html(self, client: AsyncClient, auth_headers, export_doc):
        res = await client.get(
            f"/api/v1/export-import/documents/{export_doc.id}/export",
            params={"format": "html"},
            headers=auth_headers,
        )
        assert res.status_code == 200
        assert "text/html" in res.headers["content-type"]
        content = res.content.decode("utf-8")
        assert "<html" in content
        assert "导出测试文档" in content

    async def test_export_no_permission(self, client: AsyncClient, other_headers, export_doc):
        res = await client.get(
            f"/api/v1/export-import/documents/{export_doc.id}/export",
            params={"format": "md"},
            headers=other_headers,
        )
        assert res.status_code == 403

    async def test_export_not_found(self, client: AsyncClient, auth_headers):
        res = await client.get(
            f"/api/v1/export-import/documents/{uuid4()}/export",
            params={"format": "md"},
            headers=auth_headers,
        )
        assert res.status_code == 404


class TestWorkspaceExport:
    async def test_export_workspace(self, client: AsyncClient, auth_headers, test_workspace, export_doc, export_category, export_tag):
        res = await client.post(
            f"/api/v1/export-import/workspaces/{test_workspace.id}/export",
            headers=auth_headers,
        )
        assert res.status_code == 200
        assert "application/zip" in res.headers["content-type"]

        zf = zipfile.ZipFile(io.BytesIO(res.content))
        names = zf.namelist()
        assert "manifest.json" in names
        assert "categories.json" in names
        assert "tags.json" in names

        manifest = json.loads(zf.read("manifest.json"))
        assert manifest["document_count"] >= 1

        categories = json.loads(zf.read("categories.json"))
        assert any(c["name"] == "导出分类" for c in categories)

        tags = json.loads(zf.read("tags.json"))
        assert any(t["name"] == "导出标签" for t in tags)

        doc_dirs = [n for n in names if n.startswith("documents/") and n.endswith("/content.md")]
        assert len(doc_dirs) >= 1

    async def test_export_requires_editor(self, client: AsyncClient, viewer_headers, test_workspace, workspace_with_viewer):
        res = await client.post(
            f"/api/v1/export-import/workspaces/{test_workspace.id}/export",
            headers=viewer_headers,
        )
        assert res.status_code == 403


class TestWorkspaceImport:
    def _create_zip(self, docs=None):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as zf:
            manifest = {"workspace_name": "test", "export_date": "2024-01-01", "version": "1.0", "document_count": len(docs or [])}
            zf.writestr("manifest.json", json.dumps(manifest))
            zf.writestr("categories.json", json.dumps([{"id": str(uuid4()), "name": "导入分类", "path": "/导入分类"}]))
            zf.writestr("tags.json", json.dumps([{"name": "导入标签", "color": "#0000ff"}]))

            for doc in (docs or [{"title": "导入文档", "content": "# 导入内容"}]):
                doc_id = str(uuid4())
                metadata = {
                    "id": doc_id,
                    "title": doc["title"],
                    "status": "published",
                    "content_type": "markdown",
                    "category_path": "/导入分类",
                    "tags": ["导入标签"],
                }
                zf.writestr(f"documents/{doc_id}/metadata.json", json.dumps(metadata))
                zf.writestr(f"documents/{doc_id}/content.md", doc["content"])

        buffer.seek(0)
        return buffer

    async def test_import_success(self, client: AsyncClient, auth_headers, test_workspace):
        zip_buffer = self._create_zip()
        res = await client.post(
            f"/api/v1/export-import/workspaces/{test_workspace.id}/import",
            params={"conflict_strategy": "skip"},
            files={"file": ("export.zip", zip_buffer, "application/zip")},
            headers=auth_headers,
        )
        assert res.status_code == 200
        data = res.json()
        assert data["total"] == 1
        assert data["imported"] == 1
        assert data["skipped"] == 0

    async def test_import_skip_conflict(self, client: AsyncClient, auth_headers, test_workspace, export_doc):
        zip_buffer = self._create_zip([{"title": export_doc.title, "content": "new content"}])
        res = await client.post(
            f"/api/v1/export-import/workspaces/{test_workspace.id}/import",
            params={"conflict_strategy": "skip"},
            files={"file": ("export.zip", zip_buffer, "application/zip")},
            headers=auth_headers,
        )
        assert res.status_code == 200
        assert res.json()["skipped"] == 1

    async def test_import_rename_conflict(self, client: AsyncClient, auth_headers, test_workspace, export_doc):
        zip_buffer = self._create_zip([{"title": export_doc.title, "content": "new content"}])
        res = await client.post(
            f"/api/v1/export-import/workspaces/{test_workspace.id}/import",
            params={"conflict_strategy": "rename"},
            files={"file": ("export.zip", zip_buffer, "application/zip")},
            headers=auth_headers,
        )
        assert res.status_code == 200
        assert res.json()["imported"] == 1

    async def test_import_invalid_zip(self, client: AsyncClient, auth_headers, test_workspace):
        res = await client.post(
            f"/api/v1/export-import/workspaces/{test_workspace.id}/import",
            files={"file": ("bad.zip", b"not a zip", "application/zip")},
            headers=auth_headers,
        )
        assert res.status_code == 400

    async def test_import_requires_admin(self, client: AsyncClient, editor_headers, test_workspace, workspace_with_editor):
        zip_buffer = self._create_zip()
        res = await client.post(
            f"/api/v1/export-import/workspaces/{test_workspace.id}/import",
            files={"file": ("export.zip", zip_buffer, "application/zip")},
            headers=editor_headers,
        )
        assert res.status_code == 403


# Reuse fixtures from conftest
@pytest.fixture
async def editor_user(db_session):
    from app.core.security import hash_password
    user = __import__("app.models.user", fromlist=["User"]).User(
        id=uuid4(),
        username="editor_export",
        email="editor_export@example.com",
        hashed_password=hash_password("password123"),
        display_name="编辑者",
        is_active=True,
        is_superadmin=False,
    )
    db_session.add(user)
    await db_session.flush()
    return user


@pytest.fixture
async def editor_headers(editor_user):
    from app.core.security import create_access_token
    token = create_access_token({"sub": str(editor_user.id)})
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def workspace_with_editor(db_session, test_workspace, editor_user):
    from app.models.workspace import WorkspaceMember
    member = WorkspaceMember(
        id=uuid4(), workspace_id=test_workspace.id, user_id=editor_user.id, role="editor"
    )
    db_session.add(member)
    await db_session.flush()
    return test_workspace
