import uuid
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, update

from app.database import get_db
from app.dependencies import get_current_user, check_workspace_permission
from app.models.user import User
from app.models.document import Document
from app.models.qa import Question, Answer, QAVote, FollowUp
from app.schemas.qa import (
    QuestionCreate, QuestionUpdate, QuestionResponse, QuestionListItem,
    AnswerCreate, AnswerResponse, VoteRequest, FollowUpCreate,
)

router = APIRouter(prefix="/qa", tags=["问答"])


@router.post("/questions", response_model=QuestionResponse, status_code=201)
async def create_question(
    data: QuestionCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await check_workspace_permission(db, current_user, data.workspace_id)

    if data.related_document_id:
        doc_result = await db.execute(select(Document).where(Document.id == data.related_document_id))
        if not doc_result.scalar_one_or_none():
            raise HTTPException(status_code=404, detail="关联文档不存在")

    question = Question(
        workspace_id=data.workspace_id,
        author_id=current_user.id,
        title=data.title,
        content=data.content,
        related_document_id=data.related_document_id,
        tags=data.tags,
    )
    db.add(question)
    await db.flush()
    await db.refresh(question)

    return QuestionResponse(
        id=question.id, workspace_id=question.workspace_id,
        author_id=question.author_id, author_name=current_user.display_name,
        title=question.title, content=question.content,
        related_document_id=question.related_document_id,
        status=question.status, view_count=0, upvote_count=0, answer_count=0,
        tags=question.tags, created_at=question.created_at, updated_at=question.updated_at,
    )


@router.get("/questions", response_model=list[QuestionListItem])
async def list_questions(
    workspace_id: uuid.UUID = Query(...),
    status: str | None = None,
    sort: str = Query("newest", regex="^(newest|votes|views)$"),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await check_workspace_permission(db, current_user, workspace_id)

    query = select(Question).where(Question.workspace_id == workspace_id)
    if status:
        query = query.where(Question.status == status)

    if sort == "votes":
        query = query.order_by(Question.upvote_count.desc())
    elif sort == "views":
        query = query.order_by(Question.view_count.desc())
    else:
        query = query.order_by(Question.created_at.desc())

    query = query.offset((page - 1) * size).limit(size)
    result = await db.execute(query)
    questions = result.scalars().all()

    items = []
    for q in questions:
        author_name = None
        if q.author_id:
            author_result = await db.execute(select(User.display_name).where(User.id == q.author_id))
            author_name = author_result.scalar_one_or_none()
        items.append(QuestionListItem(
            id=q.id, title=q.title, author_name=author_name,
            status=q.status, view_count=q.view_count,
            upvote_count=q.upvote_count, answer_count=q.answer_count,
            tags=q.tags, has_best_answer=q.best_answer_id is not None,
            created_at=q.created_at,
        ))
    return items


@router.get("/questions/{question_id}", response_model=QuestionResponse)
async def get_question(
    question_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(Question).where(Question.id == question_id))
    question = result.scalar_one_or_none()
    if not question:
        raise HTTPException(status_code=404, detail="问题不存在")

    await check_workspace_permission(db, current_user, question.workspace_id)

    question.view_count += 1
    await db.flush()

    author_name = None
    if question.author_id:
        author_result = await db.execute(select(User.display_name).where(User.id == question.author_id))
        author_name = author_result.scalar_one_or_none()

    related_doc_title = None
    if question.related_document_id:
        doc_result = await db.execute(select(Document.title).where(Document.id == question.related_document_id))
        related_doc_title = doc_result.scalar_one_or_none()

    vote_result = await db.execute(
        select(QAVote).where(
            QAVote.user_id == current_user.id,
            QAVote.target_type == "question",
            QAVote.target_id == question.id,
        )
    )
    is_upvoted = vote_result.scalar_one_or_none() is not None

    answers_result = await db.execute(
        select(Answer).where(Answer.question_id == question_id)
        .order_by(Answer.is_best.desc(), Answer.upvote_count.desc(), Answer.created_at)
    )
    answers = answers_result.scalars().all()

    answer_responses = []
    for ans in answers:
        ans_author_name = None
        if ans.author_id:
            ans_author_result = await db.execute(select(User.display_name).where(User.id == ans.author_id))
            ans_author_name = ans_author_result.scalar_one_or_none()

        ans_vote = await db.execute(
            select(QAVote).where(
                QAVote.user_id == current_user.id,
                QAVote.target_type == "answer",
                QAVote.target_id == ans.id,
            )
        )
        ans_is_upvoted = ans_vote.scalar_one_or_none() is not None

        followups_result = await db.execute(
            select(FollowUp).where(FollowUp.answer_id == ans.id).order_by(FollowUp.created_at)
        )
        followups = []
        for fu in followups_result.scalars().all():
            fu_author = None
            if fu.author_id:
                fu_author_result = await db.execute(select(User.display_name).where(User.id == fu.author_id))
                fu_author = fu_author_result.scalar_one_or_none()
            followups.append({
                "id": str(fu.id), "content": fu.content,
                "author_name": fu_author, "reply_content": fu.reply_content,
                "created_at": fu.created_at.isoformat(),
            })

        answer_responses.append(AnswerResponse(
            id=ans.id, question_id=ans.question_id,
            author_id=ans.author_id, author_name=ans_author_name,
            content=ans.content, is_best=ans.is_best,
            upvote_count=ans.upvote_count, is_upvoted=ans_is_upvoted,
            follow_ups=followups,
            created_at=ans.created_at, updated_at=ans.updated_at,
        ))

    return QuestionResponse(
        id=question.id, workspace_id=question.workspace_id,
        author_id=question.author_id, author_name=author_name,
        title=question.title, content=question.content,
        related_document_id=question.related_document_id,
        related_document_title=related_doc_title,
        status=question.status, view_count=question.view_count,
        upvote_count=question.upvote_count, answer_count=question.answer_count,
        best_answer_id=question.best_answer_id, tags=question.tags,
        is_upvoted=is_upvoted, answers=answer_responses,
        created_at=question.created_at, updated_at=question.updated_at,
    )


@router.put("/questions/{question_id}", response_model=QuestionResponse)
async def update_question(
    question_id: uuid.UUID,
    data: QuestionUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(Question).where(Question.id == question_id))
    question = result.scalar_one_or_none()
    if not question:
        raise HTTPException(status_code=404, detail="问题不存在")
    if question.author_id != current_user.id and not current_user.is_superadmin:
        raise HTTPException(status_code=403, detail="只能编辑自己的问题")

    if data.title is not None:
        question.title = data.title
    if data.content is not None:
        question.content = data.content

    await db.flush()
    await db.refresh(question)

    return QuestionResponse(
        id=question.id, workspace_id=question.workspace_id,
        author_id=question.author_id, title=question.title,
        content=question.content, status=question.status,
        view_count=question.view_count, upvote_count=question.upvote_count,
        answer_count=question.answer_count, tags=question.tags,
        created_at=question.created_at, updated_at=question.updated_at,
    )


@router.delete("/questions/{question_id}", status_code=204)
async def delete_question(
    question_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(Question).where(Question.id == question_id))
    question = result.scalar_one_or_none()
    if not question:
        raise HTTPException(status_code=404, detail="问题不存在")

    if question.author_id != current_user.id and not current_user.is_superadmin:
        await check_workspace_permission(db, current_user, question.workspace_id, "admin")

    await db.delete(question)
    await db.flush()


@router.post("/questions/{question_id}/answers", response_model=AnswerResponse, status_code=201)
async def create_answer(
    question_id: uuid.UUID,
    data: AnswerCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(Question).where(Question.id == question_id))
    question = result.scalar_one_or_none()
    if not question:
        raise HTTPException(status_code=404, detail="问题不存在")

    await check_workspace_permission(db, current_user, question.workspace_id)

    answer = Answer(
        question_id=question_id,
        author_id=current_user.id,
        content=data.content,
    )
    db.add(answer)
    question.answer_count += 1
    if question.status == "open":
        question.status = "answered"
    await db.flush()
    await db.refresh(answer)

    return AnswerResponse(
        id=answer.id, question_id=answer.question_id,
        author_id=answer.author_id, author_name=current_user.display_name,
        content=answer.content, is_best=answer.is_best,
        upvote_count=0, is_upvoted=False, follow_ups=[],
        created_at=answer.created_at, updated_at=answer.updated_at,
    )


@router.put("/answers/{answer_id}", response_model=AnswerResponse)
async def update_answer(
    answer_id: uuid.UUID,
    data: AnswerCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(Answer).where(Answer.id == answer_id))
    answer = result.scalar_one_or_none()
    if not answer:
        raise HTTPException(status_code=404, detail="答案不存在")
    if answer.author_id != current_user.id and not current_user.is_superadmin:
        raise HTTPException(status_code=403, detail="只能编辑自己的答案")

    answer.content = data.content
    await db.flush()
    await db.refresh(answer)

    return AnswerResponse(
        id=answer.id, question_id=answer.question_id,
        author_id=answer.author_id, content=answer.content,
        is_best=answer.is_best, upvote_count=answer.upvote_count,
        is_upvoted=False, follow_ups=[],
        created_at=answer.created_at, updated_at=answer.updated_at,
    )


@router.delete("/answers/{answer_id}", status_code=204)
async def delete_answer(
    answer_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(Answer).where(Answer.id == answer_id))
    answer = result.scalar_one_or_none()
    if not answer:
        raise HTTPException(status_code=404, detail="答案不存在")
    if answer.author_id != current_user.id and not current_user.is_superadmin:
        raise HTTPException(status_code=403, detail="权限不足")

    question_result = await db.execute(select(Question).where(Question.id == answer.question_id))
    question = question_result.scalar_one_or_none()
    if question:
        question.answer_count = max(0, question.answer_count - 1)
        if question.best_answer_id == answer_id:
            question.best_answer_id = None

    await db.delete(answer)
    await db.flush()


@router.post("/questions/{question_id}/best-answer")
async def mark_best_answer(
    question_id: uuid.UUID,
    data: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(Question).where(Question.id == question_id))
    question = result.scalar_one_or_none()
    if not question:
        raise HTTPException(status_code=404, detail="问题不存在")
    if question.author_id != current_user.id and not current_user.is_superadmin:
        raise HTTPException(status_code=403, detail="只有提问者才能选择最佳答案")

    answer_id = data.get("answer_id")
    if not answer_id:
        raise HTTPException(status_code=400, detail="缺少 answer_id")

    answer_result = await db.execute(
        select(Answer).where(Answer.id == answer_id, Answer.question_id == question_id)
    )
    answer = answer_result.scalar_one_or_none()
    if not answer:
        raise HTTPException(status_code=404, detail="答案不存在")

    if question.best_answer_id:
        await db.execute(
            update(Answer).where(Answer.id == question.best_answer_id).values(is_best=False)
        )

    answer.is_best = True
    question.best_answer_id = answer.id
    question.status = "answered"
    await db.flush()

    return {"message": "已选择最佳答案"}


@router.post("/vote")
async def vote(
    data: VoteRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    existing = await db.execute(
        select(QAVote).where(
            QAVote.user_id == current_user.id,
            QAVote.target_type == data.target_type,
            QAVote.target_id == data.target_id,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="已经投过票了")

    vote = QAVote(
        user_id=current_user.id,
        target_type=data.target_type,
        target_id=data.target_id,
    )
    db.add(vote)

    if data.target_type == "question":
        await db.execute(
            update(Question).where(Question.id == data.target_id)
            .values(upvote_count=Question.upvote_count + 1)
        )
    else:
        await db.execute(
            update(Answer).where(Answer.id == data.target_id)
            .values(upvote_count=Answer.upvote_count + 1)
        )

    await db.flush()
    return {"message": "投票成功"}


@router.delete("/vote")
async def remove_vote(
    data: VoteRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(QAVote).where(
            QAVote.user_id == current_user.id,
            QAVote.target_type == data.target_type,
            QAVote.target_id == data.target_id,
        )
    )
    vote = result.scalar_one_or_none()
    if not vote:
        raise HTTPException(status_code=404, detail="未投票")

    await db.delete(vote)

    if data.target_type == "question":
        await db.execute(
            update(Question).where(Question.id == data.target_id)
            .values(upvote_count=Question.upvote_count - 1)
        )
    else:
        await db.execute(
            update(Answer).where(Answer.id == data.target_id)
            .values(upvote_count=Answer.upvote_count - 1)
        )

    await db.flush()
    return {"message": "已取消投票"}


@router.post("/answers/{answer_id}/follow-ups", status_code=201)
async def create_follow_up(
    answer_id: uuid.UUID,
    data: FollowUpCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(Answer).where(Answer.id == answer_id))
    answer = result.scalar_one_or_none()
    if not answer:
        raise HTTPException(status_code=404, detail="答案不存在")

    follow_up = FollowUp(
        answer_id=answer_id,
        author_id=current_user.id,
        content=data.content,
    )
    db.add(follow_up)
    await db.flush()
    await db.refresh(follow_up)

    return {
        "id": str(follow_up.id),
        "content": follow_up.content,
        "author_name": current_user.display_name,
        "created_at": follow_up.created_at.isoformat(),
    }


@router.get("/documents/{document_id}/related", response_model=list[QuestionListItem])
async def get_related_questions(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    doc_result = await db.execute(select(Document).where(Document.id == document_id))
    doc = doc_result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")

    await check_workspace_permission(db, current_user, doc.workspace_id)

    result = await db.execute(
        select(Question)
        .where(Question.related_document_id == document_id)
        .order_by(Question.created_at.desc())
        .limit(20)
    )
    questions = result.scalars().all()

    items = []
    for q in questions:
        author_name = None
        if q.author_id:
            author_result = await db.execute(select(User.display_name).where(User.id == q.author_id))
            author_name = author_result.scalar_one_or_none()
        items.append(QuestionListItem(
            id=q.id, title=q.title, author_name=author_name,
            status=q.status, view_count=q.view_count,
            upvote_count=q.upvote_count, answer_count=q.answer_count,
            tags=q.tags, has_best_answer=q.best_answer_id is not None,
            created_at=q.created_at,
        ))
    return items


@router.get("/search", response_model=list[QuestionListItem])
async def search_questions(
    q: str = Query(..., min_length=1),
    workspace_id: uuid.UUID = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await check_workspace_permission(db, current_user, workspace_id)

    result = await db.execute(
        select(Question)
        .where(
            Question.workspace_id == workspace_id,
            Question.title.ilike(f"%{q}%") | Question.content.ilike(f"%{q}%"),
        )
        .order_by(Question.created_at.desc())
        .limit(20)
    )
    questions = result.scalars().all()

    items = []
    for question in questions:
        author_name = None
        if question.author_id:
            author_result = await db.execute(select(User.display_name).where(User.id == question.author_id))
            author_name = author_result.scalar_one_or_none()
        items.append(QuestionListItem(
            id=question.id, title=question.title, author_name=author_name,
            status=question.status, view_count=question.view_count,
            upvote_count=question.upvote_count, answer_count=question.answer_count,
            tags=question.tags, has_best_answer=question.best_answer_id is not None,
            created_at=question.created_at,
        ))
    return items
