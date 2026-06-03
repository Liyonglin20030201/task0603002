import pytest
from uuid import uuid4
from httpx import AsyncClient

from app.models.document import Document, document_tags
from app.models.tag import Tag
from app.models.category import Category
from app.models.relation import DocumentRelation


@pytest.fixture
async def category(db_session, test_workspace):
    cat = Category(
        id=uuid4(),
        workspace_id=test_workspace.id,
        name="测试分类",
        path="/测试分类",
    )
    db_session.add(cat)
    await db_session.flush()
    return cat


@pytest.fixture
async def tag1(db_session, test_workspace):
    tag = Tag(id=uuid4(), workspace_id=test_workspace.id, name="标签A", color="#ff0000")
    db_session.add(tag)
    await db_session.flush()
    return tag


@pytest.fixture
async def doc_a(db_session, test_workspace, test_user, category, tag1):
    doc = Document(
        id=uuid4(),
        workspace_id=test_workspace.id,
        title="文档A",
        content="内容A",
        status="published",
        author_id=test_user.id,
        category_id=category.id,
        current_version=1,
    )
    db_session.add(doc)
    await db_session.flush()
    from sqlalchemy import insert
    await db_session.execute(insert(document_tags).values(document_id=doc.id, tag_id=tag1.id))
    await db_session.flush()
    return doc


@pytest.fixture
async def doc_b(db_session, test_workspace, test_user, category, tag1):
    doc = Document(
        id=uuid4(),
        workspace_id=test_workspace.id,
        title="文档B",
        content="内容B",
        status="draft",
        author_id=test_user.id,
        category_id=category.id,
        current_version=1,
    )
    db_session.add(doc)
    await db_session.flush()
    from sqlalchemy import insert
    await db_session.execute(insert(document_tags).values(document_id=doc.id, tag_id=tag1.id))
    await db_session.flush()
    return doc


class TestKnowledgeGraph:
    async def test_get_graph(self, client: AsyncClient, auth_headers, test_workspace, doc_a, doc_b):
        res = await client.get(
            f"/api/v1/graph/workspaces/{test_workspace.id}",
            headers=auth_headers,
        )
        assert res.status_code == 200
        data = res.json()
        assert "nodes" in data
        assert "edges" in data
        assert len(data["nodes"]) == 2
        # Should have shared_tag and same_category edges
        edge_types = {e["type"] for e in data["edges"]}
        assert "shared_tag" in edge_types
        assert "same_category" in edge_types

    async def test_get_graph_no_permission(self, client: AsyncClient, other_headers, test_workspace, doc_a):
        res = await client.get(
            f"/api/v1/graph/workspaces/{test_workspace.id}",
            headers=other_headers,
        )
        assert res.status_code == 403

    async def test_get_graph_with_filter(self, client: AsyncClient, auth_headers, test_workspace, doc_a, doc_b):
        res = await client.get(
            f"/api/v1/graph/workspaces/{test_workspace.id}",
            params={"relation_types": "shared_tag"},
            headers=auth_headers,
        )
        assert res.status_code == 200
        data = res.json()
        for e in data["edges"]:
            assert e["type"] == "shared_tag"


class TestRelations:
    async def test_create_relation(self, client: AsyncClient, auth_headers, doc_a, doc_b):
        res = await client.post(
            f"/api/v1/graph/documents/{doc_a.id}/relations",
            json={"target_id": str(doc_b.id), "relation_type": "reference"},
            headers=auth_headers,
        )
        assert res.status_code == 201
        data = res.json()
        assert data["source_id"] == str(doc_a.id)
        assert data["target_id"] == str(doc_b.id)
        assert data["relation_type"] == "reference"

    async def test_create_duplicate_relation(self, client: AsyncClient, auth_headers, doc_a, doc_b, db_session):
        rel = DocumentRelation(
            id=uuid4(),
            workspace_id=doc_a.workspace_id,
            source_id=doc_a.id,
            target_id=doc_b.id,
            relation_type="reference",
        )
        db_session.add(rel)
        await db_session.flush()

        res = await client.post(
            f"/api/v1/graph/documents/{doc_a.id}/relations",
            json={"target_id": str(doc_b.id), "relation_type": "reference"},
            headers=auth_headers,
        )
        assert res.status_code == 409

    async def test_create_self_relation(self, client: AsyncClient, auth_headers, doc_a):
        res = await client.post(
            f"/api/v1/graph/documents/{doc_a.id}/relations",
            json={"target_id": str(doc_a.id), "relation_type": "related"},
            headers=auth_headers,
        )
        assert res.status_code == 400

    async def test_get_relations(self, client: AsyncClient, auth_headers, doc_a, doc_b, db_session):
        rel = DocumentRelation(
            id=uuid4(),
            workspace_id=doc_a.workspace_id,
            source_id=doc_a.id,
            target_id=doc_b.id,
            relation_type="related",
        )
        db_session.add(rel)
        await db_session.flush()

        res = await client.get(
            f"/api/v1/graph/documents/{doc_a.id}/relations",
            headers=auth_headers,
        )
        assert res.status_code == 200
        assert len(res.json()) >= 1

    async def test_delete_relation(self, client: AsyncClient, auth_headers, doc_a, doc_b, db_session):
        rel = DocumentRelation(
            id=uuid4(),
            workspace_id=doc_a.workspace_id,
            source_id=doc_a.id,
            target_id=doc_b.id,
            relation_type="depends_on",
        )
        db_session.add(rel)
        await db_session.flush()

        res = await client.delete(
            f"/api/v1/graph/relations/{rel.id}",
            headers=auth_headers,
        )
        assert res.status_code == 204

    async def test_invalid_relation_type(self, client: AsyncClient, auth_headers, doc_a, doc_b):
        res = await client.post(
            f"/api/v1/graph/documents/{doc_a.id}/relations",
            json={"target_id": str(doc_b.id), "relation_type": "invalid_type"},
            headers=auth_headers,
        )
        assert res.status_code == 422
