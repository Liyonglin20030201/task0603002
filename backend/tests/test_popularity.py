import pytest
from uuid import uuid4
from datetime import date, timedelta

from app.models.document import Document
from app.models.popularity import DocumentStats, PopularitySnapshot, DocumentViewLog


@pytest.mark.asyncio
class TestPopularity:
    async def test_get_document_stats(self, client, db_session, test_user, test_workspace, auth_headers):
        doc = Document(
            id=uuid4(), workspace_id=test_workspace.id, title="热度测试文档",
            content="内容", author_id=test_user.id, status="published"
        )
        db_session.add(doc)
        await db_session.flush()

        stats = DocumentStats(
            document_id=doc.id, view_count=100, download_count=5,
            comment_count=10, favorite_count=20, popularity_score=250.0
        )
        db_session.add(stats)
        await db_session.flush()

        resp = await client.get(f"/api/v1/popularity/documents/{doc.id}/stats", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["view_count"] == 100
        assert data["comment_count"] == 10
        assert data["favorite_count"] == 20
        assert data["popularity_score"] == 250.0

    async def test_get_document_stats_no_stats_record(self, client, db_session, test_user, test_workspace, auth_headers):
        doc = Document(
            id=uuid4(), workspace_id=test_workspace.id, title="无统计文档",
            content="内容", author_id=test_user.id, status="published", view_count=5
        )
        db_session.add(doc)
        await db_session.flush()

        resp = await client.get(f"/api/v1/popularity/documents/{doc.id}/stats", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["view_count"] == 5
        assert data["popularity_score"] == 0.0

    async def test_get_rankings(self, client, db_session, test_user, test_workspace, auth_headers):
        today = date.today()
        for i in range(3):
            doc = Document(
                id=uuid4(), workspace_id=test_workspace.id, title=f"排行文档{i}",
                content="内容", author_id=test_user.id, status="published"
            )
            db_session.add(doc)
            await db_session.flush()

            snapshot = PopularitySnapshot(
                document_id=doc.id, workspace_id=test_workspace.id,
                date=today - timedelta(days=1),
                view_count=(i + 1) * 10, download_count=0,
                comment_count=(i + 1) * 2, favorite_count=(i + 1),
                score=(i + 1) * 20.0
            )
            db_session.add(snapshot)
        await db_session.flush()

        resp = await client.get(
            "/api/v1/popularity/rankings",
            params={"workspace_id": str(test_workspace.id), "period": "weekly", "limit": 10},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["period"] == "weekly"
        assert len(data["items"]) == 3
        assert data["items"][0]["score"] >= data["items"][1]["score"]

    async def test_rankings_permission_check(self, client, db_session, test_workspace, other_headers):
        resp = await client.get(
            "/api/v1/popularity/rankings",
            params={"workspace_id": str(test_workspace.id), "period": "daily"},
            headers=other_headers,
        )
        assert resp.status_code == 403

    async def test_view_log_created_on_doc_access(self, client, db_session, test_user, test_workspace, auth_headers):
        doc = Document(
            id=uuid4(), workspace_id=test_workspace.id, title="浏览日志测试",
            content="内容", author_id=test_user.id, status="published"
        )
        db_session.add(doc)
        await db_session.flush()

        await client.get(f"/api/v1/documents/{doc.id}", headers=auth_headers)

        from sqlalchemy import select, func
        count_result = await db_session.execute(
            select(func.count()).select_from(DocumentViewLog).where(DocumentViewLog.document_id == doc.id)
        )
        count = count_result.scalar()
        assert count >= 1

    async def test_trending(self, client, db_session, test_user, test_workspace, auth_headers):
        resp = await client.get(
            "/api/v1/popularity/trending",
            params={"workspace_id": str(test_workspace.id)},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)
