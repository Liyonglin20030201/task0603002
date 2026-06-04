import os
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.api.router import api_router
from app.database import async_session
from app.tasks.popularity_task import popularity_scheduler
from app.ws.collaboration import collab_websocket_handler


@asynccontextmanager
async def lifespan(app: FastAPI):
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    task = asyncio.create_task(popularity_scheduler(async_session))
    yield
    task.cancel()


app = FastAPI(
    title="团队知识库管理系统",
    description="Team Knowledge Base Management System API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


from uuid import UUID
from fastapi import WebSocket


@app.websocket("/ws/collab/{document_id}")
async def collab_ws_endpoint(websocket: WebSocket, document_id: UUID):
    await collab_websocket_handler(websocket, document_id)


@app.get("/health")
async def health_check():
    return {"status": "ok"}
