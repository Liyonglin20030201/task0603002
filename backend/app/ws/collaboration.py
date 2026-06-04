import json
import logging
from uuid import UUID
from fastapi import WebSocket, WebSocketDisconnect
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session
from app.core.security import decode_token
from app.models.user import User
from app.models.document import Document
from app.models.workspace import WorkspaceMember
from app.models.collaboration import CollaborationSession, YDocState

logger = logging.getLogger(__name__)


class CollaborationManager:
    def __init__(self):
        self.rooms: dict[UUID, dict[UUID, WebSocket]] = {}
        self.doc_states: dict[UUID, bytes] = {}

    async def connect(self, websocket: WebSocket, document_id: UUID, user_id: UUID):
        await websocket.accept()
        if document_id not in self.rooms:
            self.rooms[document_id] = {}
        self.rooms[document_id][user_id] = websocket

        if document_id in self.doc_states:
            try:
                await websocket.send_bytes(self.doc_states[document_id])
            except Exception:
                pass

        await self.broadcast_awareness(document_id, user_id, "join")

    async def disconnect(self, document_id: UUID, user_id: UUID):
        if document_id in self.rooms:
            self.rooms[document_id].pop(user_id, None)
            if not self.rooms[document_id]:
                del self.rooms[document_id]
                await self.persist_state(document_id)
            else:
                await self.broadcast_awareness(document_id, user_id, "leave")

    async def broadcast(self, document_id: UUID, data: bytes, exclude_user: UUID | None = None):
        if document_id not in self.rooms:
            return
        disconnected = []
        for uid, ws in self.rooms[document_id].items():
            if uid != exclude_user:
                try:
                    await ws.send_bytes(data)
                except Exception:
                    disconnected.append(uid)
        for uid in disconnected:
            self.rooms[document_id].pop(uid, None)

    async def broadcast_awareness(self, document_id: UUID, user_id: UUID, action: str):
        if document_id not in self.rooms:
            return
        message = json.dumps({
            "type": "awareness",
            "action": action,
            "user_id": str(user_id),
            "active_users": [str(uid) for uid in self.rooms[document_id].keys()],
        }).encode()

        for uid, ws in list(self.rooms[document_id].items()):
            try:
                await ws.send_text(message.decode())
            except Exception:
                pass

    def update_state(self, document_id: UUID, data: bytes):
        self.doc_states[document_id] = data

    async def persist_state(self, document_id: UUID):
        if document_id not in self.doc_states:
            return
        state_data = self.doc_states[document_id]
        try:
            async with async_session() as db:
                result = await db.execute(
                    select(YDocState).where(YDocState.document_id == document_id)
                )
                ydoc = result.scalar_one_or_none()
                if ydoc:
                    ydoc.state_data = state_data
                else:
                    ydoc = YDocState(document_id=document_id, state_data=state_data)
                    db.add(ydoc)
                await db.commit()
        except Exception as e:
            logger.error(f"Failed to persist Y.Doc state for {document_id}: {e}")

    async def load_state(self, document_id: UUID) -> bytes | None:
        if document_id in self.doc_states:
            return self.doc_states[document_id]
        try:
            async with async_session() as db:
                result = await db.execute(
                    select(YDocState).where(YDocState.document_id == document_id)
                )
                ydoc = result.scalar_one_or_none()
                if ydoc:
                    self.doc_states[document_id] = ydoc.state_data
                    return ydoc.state_data
        except Exception as e:
            logger.error(f"Failed to load Y.Doc state for {document_id}: {e}")
        return None


collab_manager = CollaborationManager()


async def authenticate_collab_ws(websocket: WebSocket, document_id: UUID) -> UUID | None:
    token = websocket.query_params.get("token")
    if not token:
        return None

    payload = decode_token(token)
    if not payload or payload.get("type") != "access":
        return None

    user_id = payload.get("sub")
    if not user_id:
        return None

    try:
        user_uuid = UUID(user_id)
    except ValueError:
        return None

    async with async_session() as db:
        user_result = await db.execute(select(User).where(User.id == user_uuid, User.is_active == True))
        user = user_result.scalar_one_or_none()
        if not user:
            return None

        doc_result = await db.execute(select(Document).where(Document.id == document_id))
        doc = doc_result.scalar_one_or_none()
        if not doc:
            return None

        if not user.is_superadmin:
            member_result = await db.execute(
                select(WorkspaceMember).where(
                    WorkspaceMember.workspace_id == doc.workspace_id,
                    WorkspaceMember.user_id == user_uuid,
                )
            )
            member = member_result.scalar_one_or_none()
            if not member or member.role not in ("admin", "editor"):
                return None

    return user_uuid


async def collab_websocket_handler(websocket: WebSocket, document_id: UUID):
    user_id = await authenticate_collab_ws(websocket, document_id)
    if not user_id:
        await websocket.close(code=4001, reason="认证失败")
        return

    await collab_manager.load_state(document_id)
    await collab_manager.connect(websocket, document_id, user_id)

    async with async_session() as db:
        session = CollaborationSession(
            document_id=document_id,
            user_id=user_id,
            cursor_color=collab_manager.__class__.__name__,
        )

    try:
        while True:
            data = await websocket.receive()
            if "bytes" in data and data["bytes"]:
                collab_manager.update_state(document_id, data["bytes"])
                await collab_manager.broadcast(document_id, data["bytes"], exclude_user=user_id)
            elif "text" in data and data["text"]:
                try:
                    msg = json.loads(data["text"])
                    if msg.get("type") == "cursor":
                        cursor_msg = json.dumps({
                            "type": "cursor",
                            "user_id": str(user_id),
                            "position": msg.get("position"),
                            "selection": msg.get("selection"),
                        })
                        for uid, ws in collab_manager.rooms.get(document_id, {}).items():
                            if uid != user_id:
                                try:
                                    await ws.send_text(cursor_msg)
                                except Exception:
                                    pass
                except json.JSONDecodeError:
                    pass
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.error(f"Collab WS error for doc {document_id}, user {user_id}: {e}")
    finally:
        await collab_manager.disconnect(document_id, user_id)
        async with async_session() as db:
            await db.execute(
                update(CollaborationSession)
                .where(
                    CollaborationSession.document_id == document_id,
                    CollaborationSession.user_id == user_id,
                    CollaborationSession.is_active == True,
                )
                .values(is_active=False)
            )
            await db.commit()
