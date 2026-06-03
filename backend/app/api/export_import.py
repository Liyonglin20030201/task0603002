import io
import json
import zipfile
from uuid import UUID
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from fastapi.responses import StreamingResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.database import get_db
from app.models.user import User
from app.models.document import Document, DocumentVersion, document_tags
from app.models.category import Category
from app.models.tag import Tag
from app.models.workspace import Workspace
from app.models.relation import DocumentRelation
from app.schemas.export_import import ImportResult
from app.dependencies import get_current_user, check_workspace_permission
from app.api.audit_utils import create_audit_log

router = APIRouter(prefix="/export-import", tags=["导出导入"])


@router.get("/documents/{document_id}/export")
async def export_document(
    document_id: UUID,
    format: str = Query("md", pattern="^(md|html)$"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Document).where(Document.id == document_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")

    await check_workspace_permission(db, user, doc.workspace_id, "viewer")

    if format == "md":
        content = f"# {doc.title}\n\n{doc.content or ''}"
        return Response(
            content=content.encode("utf-8"),
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{doc.title}.md"'},
        )
    else:
        html_content = _markdown_to_html(doc.title, doc.content or "")
        return Response(
            content=html_content.encode("utf-8"),
            media_type="text/html; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{doc.title}.html"'},
        )


@router.post("/workspaces/{workspace_id}/export")
async def export_workspace(
    workspace_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await check_workspace_permission(db, user, workspace_id, "editor")

    ws_result = await db.execute(select(Workspace).where(Workspace.id == workspace_id))
    workspace = ws_result.scalar_one_or_none()
    if not workspace:
        raise HTTPException(status_code=404, detail="工作空间不存在")

    # Fetch all data
    docs_result = await db.execute(select(Document).where(Document.workspace_id == workspace_id))
    docs = docs_result.scalars().all()

    cats_result = await db.execute(select(Category).where(Category.workspace_id == workspace_id))
    categories = cats_result.scalars().all()

    tags_result = await db.execute(select(Tag).where(Tag.workspace_id == workspace_id))
    tags = tags_result.scalars().all()

    # Fetch document tags
    doc_ids = [d.id for d in docs]
    doc_tag_rows = []
    if doc_ids:
        dt_result = await db.execute(
            select(document_tags.c.document_id, Tag.name)
            .join(Tag, Tag.id == document_tags.c.tag_id)
            .where(document_tags.c.document_id.in_(doc_ids))
        )
        doc_tag_rows = dt_result.all()

    doc_tags_map: dict[UUID, list[str]] = {}
    for row in doc_tag_rows:
        doc_tags_map.setdefault(row[0], []).append(row[1])

    # Fetch relations
    relations = []
    if doc_ids:
        rel_result = await db.execute(
            select(DocumentRelation).where(DocumentRelation.workspace_id == workspace_id)
        )
        relations = rel_result.scalars().all()

    # Category map for paths
    cats_map = {c.id: c for c in categories}

    # Build ZIP
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        manifest = {
            "workspace_name": workspace.name,
            "export_date": datetime.now(timezone.utc).isoformat(),
            "version": "1.0",
            "document_count": len(docs),
        }
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))

        cats_data = [
            {"id": str(c.id), "name": c.name, "parent_id": str(c.parent_id) if c.parent_id else None, "path": c.path}
            for c in categories
        ]
        zf.writestr("categories.json", json.dumps(cats_data, ensure_ascii=False, indent=2))

        tags_data = [{"name": t.name, "color": t.color} for t in tags]
        zf.writestr("tags.json", json.dumps(tags_data, ensure_ascii=False, indent=2))

        for doc in docs:
            doc_dir = f"documents/{doc.id}"
            metadata = {
                "id": str(doc.id),
                "title": doc.title,
                "status": doc.status,
                "content_type": doc.content_type,
                "category_path": cats_map[doc.category_id].path if doc.category_id and doc.category_id in cats_map else None,
                "tags": doc_tags_map.get(doc.id, []),
                "created_at": doc.created_at.isoformat() if doc.created_at else None,
                "updated_at": doc.updated_at.isoformat() if doc.updated_at else None,
            }
            zf.writestr(f"{doc_dir}/metadata.json", json.dumps(metadata, ensure_ascii=False, indent=2))
            zf.writestr(f"{doc_dir}/content.md", doc.content or "")

        if relations:
            rel_data = [
                {
                    "source_id": str(r.source_id),
                    "target_id": str(r.target_id),
                    "relation_type": r.relation_type,
                }
                for r in relations
            ]
            zf.writestr("relations.json", json.dumps(rel_data, ensure_ascii=False, indent=2))

    buffer.seek(0)

    await create_audit_log(
        db, user_id=user.id, workspace_id=workspace_id,
        action="workspace.export", resource_type="workspace", resource_id=workspace_id,
    )

    filename = f"{workspace.name}_export.zip"
    return StreamingResponse(
        buffer,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/workspaces/{workspace_id}/import", response_model=ImportResult)
async def import_workspace(
    workspace_id: UUID,
    file: UploadFile = File(...),
    conflict_strategy: str = Query("skip", pattern="^(skip|overwrite|rename)$"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await check_workspace_permission(db, user, workspace_id, "admin")

    if not file.filename or not file.filename.endswith(".zip"):
        raise HTTPException(status_code=400, detail="请上传 ZIP 文件")

    content = await file.read()
    if len(content) > 100 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="文件大小不能超过 100MB")

    try:
        zf = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="无效的 ZIP 文件")

    # Parse manifest
    if "manifest.json" not in zf.namelist():
        raise HTTPException(status_code=400, detail="缺少 manifest.json")

    manifest = json.loads(zf.read("manifest.json"))

    # Import categories
    cats_id_map: dict[str, UUID] = {}
    if "categories.json" in zf.namelist():
        cats_data = json.loads(zf.read("categories.json"))
        for cat_data in cats_data:
            existing = await db.execute(
                select(Category).where(Category.workspace_id == workspace_id, Category.name == cat_data["name"])
            )
            existing_cat = existing.scalar_one_or_none()
            if existing_cat:
                cats_id_map[cat_data["id"]] = existing_cat.id
            else:
                import uuid as uuid_mod
                new_cat = Category(
                    id=uuid_mod.uuid4(),
                    workspace_id=workspace_id,
                    name=cat_data["name"],
                    path=cat_data.get("path", f"/{cat_data['name']}"),
                )
                db.add(new_cat)
                await db.flush()
                cats_id_map[cat_data["id"]] = new_cat.id

    # Import tags
    tags_name_map: dict[str, UUID] = {}
    if "tags.json" in zf.namelist():
        tags_data = json.loads(zf.read("tags.json"))
        for tag_data in tags_data:
            existing = await db.execute(
                select(Tag).where(Tag.workspace_id == workspace_id, Tag.name == tag_data["name"])
            )
            existing_tag = existing.scalar_one_or_none()
            if existing_tag:
                tags_name_map[tag_data["name"]] = existing_tag.id
            else:
                import uuid as uuid_mod
                new_tag = Tag(
                    id=uuid_mod.uuid4(),
                    workspace_id=workspace_id,
                    name=tag_data["name"],
                    color=tag_data.get("color"),
                )
                db.add(new_tag)
                await db.flush()
                tags_name_map[tag_data["name"]] = new_tag.id

    # Import documents
    total = 0
    imported = 0
    skipped = 0
    errors: list[str] = []

    doc_dirs = [name for name in zf.namelist() if name.startswith("documents/") and name.endswith("/metadata.json")]

    for meta_path in doc_dirs:
        total += 1
        try:
            metadata = json.loads(zf.read(meta_path))
            doc_dir = meta_path.replace("/metadata.json", "")
            content_path = f"{doc_dir}/content.md"
            doc_content = zf.read(content_path).decode("utf-8") if content_path in zf.namelist() else ""

            # Check for conflicts
            existing = await db.execute(
                select(Document).where(
                    Document.workspace_id == workspace_id,
                    Document.title == metadata["title"],
                )
            )
            existing_doc = existing.scalar_one_or_none()

            if existing_doc:
                if conflict_strategy == "skip":
                    skipped += 1
                    continue
                elif conflict_strategy == "overwrite":
                    existing_doc.content = doc_content
                    existing_doc.status = metadata.get("status", "draft")
                    imported += 1
                    continue
                else:  # rename
                    metadata["title"] = f"{metadata['title']} (导入)"

            import uuid as uuid_mod
            new_doc = Document(
                id=uuid_mod.uuid4(),
                workspace_id=workspace_id,
                title=metadata["title"],
                content=doc_content,
                content_type=metadata.get("content_type", "markdown"),
                status="draft",
                author_id=user.id,
                current_version=1,
            )

            # Set category
            if metadata.get("category_path"):
                for old_id, new_id in cats_id_map.items():
                    cat_result = await db.execute(select(Category).where(Category.id == new_id))
                    cat = cat_result.scalar_one_or_none()
                    if cat and cat.path == metadata["category_path"]:
                        new_doc.category_id = new_id
                        break

            db.add(new_doc)
            await db.flush()

            # Set tags
            if metadata.get("tags"):
                from sqlalchemy import insert
                for tag_name in metadata["tags"]:
                    if tag_name in tags_name_map:
                        await db.execute(
                            insert(document_tags).values(
                                document_id=new_doc.id, tag_id=tags_name_map[tag_name]
                            )
                        )

            # Create initial version
            version = DocumentVersion(
                document_id=new_doc.id,
                version_number=1,
                title=new_doc.title,
                content=doc_content,
                change_summary="导入文档",
                author_id=user.id,
            )
            db.add(version)
            imported += 1

        except Exception as e:
            errors.append(f"导入文档失败: {meta_path} - {str(e)}")

    await db.flush()

    await create_audit_log(
        db, user_id=user.id, workspace_id=workspace_id,
        action="workspace.import", resource_type="workspace", resource_id=workspace_id,
        details={"total": total, "imported": imported, "skipped": skipped},
    )

    return ImportResult(total=total, imported=imported, skipped=skipped, errors=errors)


def _markdown_to_html(title: str, content: str) -> str:
    try:
        import markdown2
        html_body = markdown2.markdown(content, extras=["fenced-code-blocks", "tables", "strike"])
    except ImportError:
        html_body = f"<pre>{content}</pre>"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <title>{title}</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; max-width: 800px; margin: 0 auto; padding: 20px; line-height: 1.6; }}
        h1 {{ border-bottom: 2px solid #eee; padding-bottom: 10px; }}
        pre {{ background: #f5f5f5; padding: 12px; border-radius: 4px; overflow-x: auto; }}
        code {{ background: #f0f0f0; padding: 2px 4px; border-radius: 3px; }}
        table {{ border-collapse: collapse; width: 100%; }}
        th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
        th {{ background: #f5f5f5; }}
    </style>
</head>
<body>
    <h1>{title}</h1>
    {html_body}
</body>
</html>"""
