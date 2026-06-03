import uuid
from typing import Optional
from pydantic import BaseModel, Field


class ImportResult(BaseModel):
    total: int
    imported: int
    skipped: int
    errors: list[str] = []


class ExportManifest(BaseModel):
    workspace_name: str
    export_date: str
    version: str = "1.0"
    document_count: int
