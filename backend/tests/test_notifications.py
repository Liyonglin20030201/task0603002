"""Tests for the notification module — user isolation and CRUD."""
import pytest
from uuid import uuid4

from app.models.notification import Notification


@pytest.mark.asyncio
class TestNotifications:
    async def test_list_own_notifications(self, client, test_user, auth_headers, db_session):
        notif = Notification(
            id=uuid4(), user_id=test_user.id, type="mention",
            title="测试通知", content="通知内容",
            reference_type="document", reference_id=uuid4(),
        )
        db_session.add(notif)
        await db_session.flush()

        res = await client.get("/api/v1/notifications", headers=auth_headers)
        assert res.status_code == 200
        items = res.json()
        assert len(items) >= 1
        assert items[0]["title"] == "测试通知"

    async def test_cannot_see_other_user_notifications(self, client, test_user, other_user, auth_headers, other_headers, db_session):
        notif = Notification(
            id=uuid4(), user_id=test_user.id, type="mention",
            title="只属于test_user的通知", content="隐私内容",
        )
        db_session.add(notif)
        await db_session.flush()

        res = await client.get("/api/v1/notifications", headers=other_headers)
        assert res.status_code == 200
        titles = [n["title"] for n in res.json()]
        assert "只属于test_user的通知" not in titles

    async def test_unread_count(self, client, test_user, auth_headers, db_session):
        for i in range(3):
            db_session.add(Notification(
                id=uuid4(), user_id=test_user.id, type="info",
                title=f"未读通知{i}", is_read=False,
            ))
        await db_session.flush()

        res = await client.get("/api/v1/notifications/unread-count", headers=auth_headers)
        assert res.status_code == 200
        assert res.json()["count"] >= 3

    async def test_mark_single_read(self, client, test_user, auth_headers, db_session):
        notif = Notification(
            id=uuid4(), user_id=test_user.id, type="info",
            title="标记已读测试", is_read=False,
        )
        db_session.add(notif)
        await db_session.flush()

        res = await client.put(f"/api/v1/notifications/{notif.id}/read", headers=auth_headers)
        assert res.status_code == 200
        assert "已标记" in res.json()["message"]

    async def test_mark_all_read(self, client, test_user, auth_headers, db_session):
        for i in range(2):
            db_session.add(Notification(
                id=uuid4(), user_id=test_user.id, type="info",
                title=f"批量标记{i}", is_read=False,
            ))
        await db_session.flush()

        res = await client.put("/api/v1/notifications/read-all", headers=auth_headers)
        assert res.status_code == 200

        count_res = await client.get("/api/v1/notifications/unread-count", headers=auth_headers)
        assert count_res.json()["count"] == 0

    async def test_cannot_mark_other_user_notification(self, client, test_user, other_headers, db_session):
        notif = Notification(
            id=uuid4(), user_id=test_user.id, type="info",
            title="他人通知", is_read=False,
        )
        db_session.add(notif)
        await db_session.flush()

        res = await client.put(f"/api/v1/notifications/{notif.id}/read", headers=other_headers)
        assert res.status_code == 200

        from sqlalchemy import select
        result = await db_session.execute(select(Notification).where(Notification.id == notif.id))
        n = result.scalar_one()
        assert n.is_read is False

    async def test_unauthenticated_cannot_access(self, client):
        res = await client.get("/api/v1/notifications")
        assert res.status_code == 403
