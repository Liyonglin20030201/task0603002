from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from app.database import get_db
from app.models.user import User
from app.models.document import Document, document_tags
from app.models.relation import DocumentRelation
from app.models.tag import Tag
from app.models.category import Category
from app.schemas.graph import RelationCreate, RelationResponse, GraphNode, GraphEdge, GraphResponse
from app.dependencies import get_current_user, check_workspace_permission
from app.api.audit_utils import create_audit_log

router = APIRouter(prefix="/graph", tags=["知识图谱"])


@router.get("/workspaces/{workspace_id}", response_model=GraphResponse)
async def get_workspace_graph(
    workspace_id: UUID,
    relation_types: str | None = Query(None, description="逗号分隔的关系类型过滤"),
    max_nodes: int = Query(200, ge=1, le=500),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await check_workspace_permission(db, user, workspace_id, "viewer")

    doc_result = await db.execute(
        select(Document)
        .where(Document.workspace_id == workspace_id)
        .order_by(Document.updated_at.desc())
        .limit(max_nodes)
    )
    docs = doc_result.scalars().all()
    if not docs:
        return GraphResponse(nodes=[], edges=[])

    doc_ids = [d.id for d in docs]
    doc_map = {d.id: d for d in docs}

    # Fetch categories
    cat_ids = {d.category_id for d in docs if d.category_id}
    cats_map = {}
    if cat_ids:
        cat_result = await db.execute(select(Category).where(Category.id.in_(cat_ids)))
        cats_map = {c.id: c.name for c in cat_result.scalars().all()}

    # Fetch authors
    author_ids = {d.author_id for d in docs if d.author_id}
    authors_map = {}
    if author_ids:
        author_result = await db.execute(select(User).where(User.id.in_(author_ids)))
        authors_map = {u.id: u.display_name for u in author_result.scalars().all()}

    # Fetch tags for all docs
    tag_result = await db.execute(
        select(document_tags.c.document_id, Tag.name)
        .join(Tag, Tag.id == document_tags.c.tag_id)
        .where(document_tags.c.document_id.in_(doc_ids))
    )
    doc_tags: dict[UUID, list[str]] = {}
    for row in tag_result:
        doc_tags.setdefault(row[0], []).append(row[1])

    # Build nodes
    nodes = []
    for d in docs:
        nodes.append(GraphNode(
            id=str(d.id),
            title=d.title,
            status=d.status,
            category_id=str(d.category_id) if d.category_id else None,
            category_name=cats_map.get(d.category_id),
            author_id=str(d.author_id) if d.author_id else None,
            author_name=authors_map.get(d.author_id),
            tags=doc_tags.get(d.id, []),
        ))

    # Build edges
    edges: list[GraphEdge] = []
    type_filter = set(relation_types.split(",")) if relation_types else None

    # 1. Explicit relations
    if not type_filter or type_filter & {"reference", "related", "depends_on"}:
        rel_result = await db.execute(
            select(DocumentRelation).where(
                DocumentRelation.workspace_id == workspace_id,
                DocumentRelation.source_id.in_(doc_ids),
                DocumentRelation.target_id.in_(doc_ids),
            )
        )
        for rel in rel_result.scalars().all():
            if type_filter and rel.relation_type not in type_filter:
                continue
            edges.append(GraphEdge(
                source=str(rel.source_id),
                target=str(rel.target_id),
                type=rel.relation_type,
                label=rel.relation_type,
            ))

    # 2. Shared tags
    if not type_filter or "shared_tag" in type_filter:
        tag_docs_result = await db.execute(
            select(document_tags.c.tag_id, document_tags.c.document_id)
            .where(document_tags.c.document_id.in_(doc_ids))
        )
        tag_to_docs: dict[UUID, list[UUID]] = {}
        for row in tag_docs_result:
            tag_to_docs.setdefault(row[0], []).append(row[1])

        seen_pairs = set()
        for tag_id, tag_doc_ids in tag_to_docs.items():
            if len(tag_doc_ids) < 2:
                continue
            for i in range(len(tag_doc_ids)):
                for j in range(i + 1, len(tag_doc_ids)):
                    pair = tuple(sorted([str(tag_doc_ids[i]), str(tag_doc_ids[j])]))
                    if pair not in seen_pairs:
                        seen_pairs.add(pair)
                        edges.append(GraphEdge(
                            source=pair[0],
                            target=pair[1],
                            type="shared_tag",
                        ))

    # 3. Same category
    if not type_filter or "same_category" in type_filter:
        cat_to_docs: dict[UUID, list[UUID]] = {}
        for d in docs:
            if d.category_id:
                cat_to_docs.setdefault(d.category_id, []).append(d.id)

        seen_cat_pairs = set()
        for cat_id, cat_doc_ids in cat_to_docs.items():
            if len(cat_doc_ids) < 2:
                continue
            for i in range(len(cat_doc_ids)):
                for j in range(i + 1, len(cat_doc_ids)):
                    pair = tuple(sorted([str(cat_doc_ids[i]), str(cat_doc_ids[j])]))
                    if pair not in seen_cat_pairs:
                        seen_cat_pairs.add(pair)
                        edges.append(GraphEdge(
                            source=pair[0],
                            target=pair[1],
                            type="same_category",
                            label=cats_map.get(cat_id),
                        ))

    return GraphResponse(nodes=nodes, edges=edges)


@router.get("/documents/{document_id}/relations", response_model=list[RelationResponse])
async def get_document_relations(
    document_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    doc_result = await db.execute(select(Document).where(Document.id == document_id))
    doc = doc_result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")

    await check_workspace_permission(db, user, doc.workspace_id, "viewer")

    result = await db.execute(
        select(DocumentRelation).where(
            (DocumentRelation.source_id == document_id) | (DocumentRelation.target_id == document_id)
        )
    )
    relations = result.scalars().all()

    all_doc_ids = set()
    for r in relations:
        all_doc_ids.add(r.source_id)
        all_doc_ids.add(r.target_id)

    titles_result = await db.execute(select(Document.id, Document.title).where(Document.id.in_(all_doc_ids)))
    titles_map = {row[0]: row[1] for row in titles_result}

    return [
        RelationResponse(
            id=r.id,
            workspace_id=r.workspace_id,
            source_id=r.source_id,
            target_id=r.target_id,
            relation_type=r.relation_type,
            created_by=r.created_by,
            created_at=r.created_at,
            source_title=titles_map.get(r.source_id),
            target_title=titles_map.get(r.target_id),
        )
        for r in relations
    ]


@router.post("/documents/{document_id}/relations", response_model=RelationResponse, status_code=201)
async def create_relation(
    document_id: UUID,
    data: RelationCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    doc_result = await db.execute(select(Document).where(Document.id == document_id))
    doc = doc_result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="源文档不存在")

    await check_workspace_permission(db, user, doc.workspace_id, "editor")

    target_result = await db.execute(select(Document).where(Document.id == data.target_id))
    target = target_result.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="目标文档不存在")

    if target.workspace_id != doc.workspace_id:
        raise HTTPException(status_code=400, detail="不能关联不同工作空间的文档")

    if document_id == data.target_id:
        raise HTTPException(status_code=400, detail="不能关联自身")

    existing = await db.execute(
        select(DocumentRelation).where(
            DocumentRelation.source_id == document_id,
            DocumentRelation.target_id == data.target_id,
            DocumentRelation.relation_type == data.relation_type,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="关系已存在")

    relation = DocumentRelation(
        workspace_id=doc.workspace_id,
        source_id=document_id,
        target_id=data.target_id,
        relation_type=data.relation_type,
        created_by=user.id,
    )
    db.add(relation)
    await db.flush()
    await db.refresh(relation)

    await create_audit_log(
        db, user_id=user.id, workspace_id=doc.workspace_id,
        action="relation.create", resource_type="document_relation", resource_id=relation.id,
    )

    return RelationResponse(
        id=relation.id,
        workspace_id=relation.workspace_id,
        source_id=relation.source_id,
        target_id=relation.target_id,
        relation_type=relation.relation_type,
        created_by=relation.created_by,
        created_at=relation.created_at,
        source_title=doc.title,
        target_title=target.title,
    )


@router.delete("/relations/{relation_id}", status_code=204)
async def delete_relation(
    relation_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(DocumentRelation).where(DocumentRelation.id == relation_id))
    relation = result.scalar_one_or_none()
    if not relation:
        raise HTTPException(status_code=404, detail="关系不存在")

    await check_workspace_permission(db, user, relation.workspace_id, "editor")

    await db.delete(relation)
    await db.flush()

    await create_audit_log(
        db, user_id=user.id, workspace_id=relation.workspace_id,
        action="relation.delete", resource_type="document_relation", resource_id=relation.id,
    )
