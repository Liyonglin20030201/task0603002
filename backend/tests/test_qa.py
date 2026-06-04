import pytest
from uuid import uuid4

from app.models.document import Document
from app.models.qa import Question, Answer


@pytest.mark.asyncio
class TestQAQuestions:
    async def test_create_question(self, client, db_session, test_user, test_workspace, auth_headers):
        resp = await client.post("/api/v1/qa/questions", json={
            "workspace_id": str(test_workspace.id),
            "title": "如何使用知识库的搜索功能？",
            "content": "我想了解一下搜索功能的具体使用方法，有哪些高级搜索技巧？",
        }, headers=auth_headers)
        assert resp.status_code == 201
        data = resp.json()
        assert data["title"] == "如何使用知识库的搜索功能？"
        assert data["status"] == "open"
        assert data["answer_count"] == 0

    async def test_create_question_with_related_doc(self, client, db_session, test_user, test_workspace, auth_headers):
        doc = Document(
            id=uuid4(), workspace_id=test_workspace.id, title="搜索指南",
            content="内容", author_id=test_user.id, status="published"
        )
        db_session.add(doc)
        await db_session.flush()

        resp = await client.post("/api/v1/qa/questions", json={
            "workspace_id": str(test_workspace.id),
            "title": "关于搜索指南文档的一些疑问",
            "content": "文档中提到了全文搜索功能，但我不太明白怎么使用。",
            "related_document_id": str(doc.id),
        }, headers=auth_headers)
        assert resp.status_code == 201
        assert resp.json()["related_document_id"] == str(doc.id)

    async def test_list_questions(self, client, db_session, test_user, test_workspace, auth_headers):
        for i in range(3):
            q = Question(
                id=uuid4(), workspace_id=test_workspace.id, author_id=test_user.id,
                title=f"测试问题{i}", content="问题内容内容内容",
            )
            db_session.add(q)
        await db_session.flush()

        resp = await client.get("/api/v1/qa/questions", params={"workspace_id": str(test_workspace.id)}, headers=auth_headers)
        assert resp.status_code == 200
        assert len(resp.json()) >= 3

    async def test_get_question_detail(self, client, db_session, test_user, test_workspace, auth_headers):
        q = Question(
            id=uuid4(), workspace_id=test_workspace.id, author_id=test_user.id,
            title="详情测试问题标题", content="这是问题的详细内容",
        )
        db_session.add(q)
        await db_session.flush()

        resp = await client.get(f"/api/v1/qa/questions/{q.id}", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["title"] == "详情测试问题标题"
        assert resp.json()["view_count"] >= 1

    async def test_update_question(self, client, db_session, test_user, test_workspace, auth_headers):
        q = Question(
            id=uuid4(), workspace_id=test_workspace.id, author_id=test_user.id,
            title="原标题比较长长长", content="原内容比较长长长",
        )
        db_session.add(q)
        await db_session.flush()

        resp = await client.put(f"/api/v1/qa/questions/{q.id}", json={"title": "新标题也比较长长"}, headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["title"] == "新标题也比较长长"

    async def test_delete_question(self, client, db_session, test_user, test_workspace, auth_headers):
        q = Question(
            id=uuid4(), workspace_id=test_workspace.id, author_id=test_user.id,
            title="待删除的问题标题标题", content="待删除的内容内容",
        )
        db_session.add(q)
        await db_session.flush()

        resp = await client.delete(f"/api/v1/qa/questions/{q.id}", headers=auth_headers)
        assert resp.status_code == 204

    async def test_non_member_cannot_create_question(self, client, db_session, test_workspace, other_headers):
        resp = await client.post("/api/v1/qa/questions", json={
            "workspace_id": str(test_workspace.id),
            "title": "非成员尝试提问的标题",
            "content": "非成员不应该能提问这个内容",
        }, headers=other_headers)
        assert resp.status_code == 403


@pytest.mark.asyncio
class TestQAAnswers:
    async def test_create_answer(self, client, db_session, test_user, test_workspace, auth_headers):
        q = Question(
            id=uuid4(), workspace_id=test_workspace.id, author_id=test_user.id,
            title="需要回答的问题标题", content="问题内容问题内容",
        )
        db_session.add(q)
        await db_session.flush()

        resp = await client.post(f"/api/v1/qa/questions/{q.id}/answers", json={
            "content": "这是一个详细的回答内容",
        }, headers=auth_headers)
        assert resp.status_code == 201
        data = resp.json()
        assert data["content"] == "这是一个详细的回答内容"
        assert data["is_best"] is False

    async def test_mark_best_answer(self, client, db_session, test_user, test_workspace, auth_headers):
        q = Question(
            id=uuid4(), workspace_id=test_workspace.id, author_id=test_user.id,
            title="选最佳答案的问题", content="问题内容问题内容",
        )
        db_session.add(q)
        await db_session.flush()

        ans = Answer(id=uuid4(), question_id=q.id, author_id=test_user.id, content="好的回答内容")
        db_session.add(ans)
        await db_session.flush()

        resp = await client.post(f"/api/v1/qa/questions/{q.id}/best-answer", json={
            "answer_id": str(ans.id),
        }, headers=auth_headers)
        assert resp.status_code == 200


@pytest.mark.asyncio
class TestQAVoting:
    async def test_upvote_question(self, client, db_session, test_user, test_workspace, auth_headers):
        q = Question(
            id=uuid4(), workspace_id=test_workspace.id, author_id=test_user.id,
            title="投票测试问题的标题", content="问题内容问题内容",
        )
        db_session.add(q)
        await db_session.flush()

        resp = await client.post("/api/v1/qa/vote", json={
            "target_type": "question", "target_id": str(q.id),
        }, headers=auth_headers)
        assert resp.status_code == 200

    async def test_duplicate_vote_returns_409(self, client, db_session, test_user, test_workspace, auth_headers):
        q = Question(
            id=uuid4(), workspace_id=test_workspace.id, author_id=test_user.id,
            title="重复投票测试问题标题", content="问题内容问题内容",
        )
        db_session.add(q)
        await db_session.flush()

        await client.post("/api/v1/qa/vote", json={
            "target_type": "question", "target_id": str(q.id),
        }, headers=auth_headers)
        resp = await client.post("/api/v1/qa/vote", json={
            "target_type": "question", "target_id": str(q.id),
        }, headers=auth_headers)
        assert resp.status_code == 409

    async def test_remove_vote(self, client, db_session, test_user, test_workspace, auth_headers):
        q = Question(
            id=uuid4(), workspace_id=test_workspace.id, author_id=test_user.id,
            title="取消投票测试问题标题", content="问题内容问题内容",
        )
        db_session.add(q)
        await db_session.flush()

        await client.post("/api/v1/qa/vote", json={
            "target_type": "question", "target_id": str(q.id),
        }, headers=auth_headers)
        resp = await client.delete("/api/v1/qa/vote", json={
            "target_type": "question", "target_id": str(q.id),
        }, headers=auth_headers)
        assert resp.status_code == 200


@pytest.mark.asyncio
class TestQAFollowUps:
    async def test_create_follow_up(self, client, db_session, test_user, test_workspace, auth_headers):
        q = Question(
            id=uuid4(), workspace_id=test_workspace.id, author_id=test_user.id,
            title="追问测试的问题标题", content="问题内容问题内容",
        )
        db_session.add(q)
        await db_session.flush()

        ans = Answer(id=uuid4(), question_id=q.id, author_id=test_user.id, content="回答内容回答内容")
        db_session.add(ans)
        await db_session.flush()

        resp = await client.post(f"/api/v1/qa/answers/{ans.id}/follow-ups", json={
            "content": "关于这个回答，我还想追问一下",
        }, headers=auth_headers)
        assert resp.status_code == 201
        assert resp.json()["content"] == "关于这个回答，我还想追问一下"


@pytest.mark.asyncio
class TestQASearch:
    async def test_search_questions(self, client, db_session, test_user, test_workspace, auth_headers):
        q = Question(
            id=uuid4(), workspace_id=test_workspace.id, author_id=test_user.id,
            title="Python装饰器使用方法", content="有没有人能解释一下装饰器的原理",
        )
        db_session.add(q)
        await db_session.flush()

        resp = await client.get("/api/v1/qa/search", params={
            "q": "装饰器", "workspace_id": str(test_workspace.id),
        }, headers=auth_headers)
        assert resp.status_code == 200
        assert len(resp.json()) >= 1

    async def test_related_questions(self, client, db_session, test_user, test_workspace, auth_headers):
        doc = Document(
            id=uuid4(), workspace_id=test_workspace.id, title="API文档",
            content="内容", author_id=test_user.id, status="published"
        )
        db_session.add(doc)
        await db_session.flush()

        q = Question(
            id=uuid4(), workspace_id=test_workspace.id, author_id=test_user.id,
            title="关于API文档的疑问有些", content="问题详细内容描述",
            related_document_id=doc.id,
        )
        db_session.add(q)
        await db_session.flush()

        resp = await client.get(f"/api/v1/qa/documents/{doc.id}/related", headers=auth_headers)
        assert resp.status_code == 200
        assert len(resp.json()) >= 1
