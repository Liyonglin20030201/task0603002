import json
import logging
import struct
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

MSG_SYNC = 0
MSG_AWARENESS = 1
MSG_SYNC_STEP1 = 0
MSG_SYNC_STEP2 = 1
MSG_SYNC_UPDATE = 2


class YjsRoom:
    """管理单个文档的 yjs 协同状态"""

    def __init__(self, document_id: UUID):
        self.document_id = document_id
        self.clients: dict[UUID, WebSocket] = {}
        self.awareness_states: dict[int, bytes] = {}
        self.doc_updates: list[bytes] = []
        self.state_vector: bytes = b''

    def add_client(self, user_id: UUID, ws: WebSocket):
        self.clients[user_id] = ws

    def remove_client(self, user_id: UUID):
        self.clients.pop(user_id, None)

    @property
    def is_empty(self) -> bool:
        return len(self.clients) == 0

    async def broadcast(self, data: bytes, exclude: UUID | None = None):
        disconnected = []
        for uid, ws in self.clients.items():
            if uid != exclude:
                try:
                    await ws.send_bytes(data)
                except Exception:
                    disconnected.append(uid)
        for uid in disconnected:
            self.clients.pop(uid, None)

    async def broadcast_text(self, text: str, exclude: UUID | None = None):
        disconnected = []
        for uid, ws in self.clients.items():
            if uid != exclude:
                try:
                    await ws.send_text(text)
                except Exception:
                    disconnected.append(uid)
        for uid in disconnected:
            self.clients.pop(uid, None)


class CollaborationManager:
    """管理所有文档的协同编辑房间"""

    def __init__(self):
        self.rooms: dict[UUID, YjsRoom] = {}

    def get_or_create_room(self, document_id: UUID) -> YjsRoom:
        if document_id not in self.rooms:
            self.rooms[document_id] = YjsRoom(document_id)
        return self.rooms[document_id]

    def remove_room(self, document_id: UUID):
        self.rooms.pop(document_id, None)

    async def connect(self, websocket: WebSocket, document_id: UUID, user_id: UUID, user_info: dict):
        await websocket.accept()
        room = self.get_or_create_room(document_id)
        room.add_client(user_id, websocket)

        # 广播用户加入的 awareness 给其他人
        awareness_msg = json.dumps({
            "type": "user_joined",
            "user_id": str(user_id),
            "user_name": user_info.get("name", "匿名"),
            "user_color": user_info.get("color", "#1890ff"),
            "online_users": [
                {"user_id": str(uid)} for uid in room.clients.keys()
            ],
        })
        await room.broadcast_text(awareness_msg)

        # 把已有的 doc updates 发送给新连接的客户端以同步状态
        for update_data in room.doc_updates:
            try:
                await websocket.send_bytes(update_data)
            except Exception:
                break

    async def disconnect(self, document_id: UUID, user_id: UUID):
        if document_id not in self.rooms:
            return

        room = self.rooms[document_id]
        room.remove_client(user_id)

        if room.is_empty:
            # 最后一个人离开，持久化状态
            await self._persist_room_state(document_id, room)
            self.remove_room(document_id)
        else:
            # 通知其他人用户离开
            awareness_msg = json.dumps({
                "type": "user_left",
                "user_id": str(user_id),
                "online_users": [
                    {"user_id": str(uid)} for uid in room.clients.keys()
                ],
            })
            await room.broadcast_text(awareness_msg)

    async def handle_binary_message(self, document_id: UUID, user_id: UUID, data: bytes):
        """处理带类型前缀的二进制消息: 0=doc update, 1=awareness"""
        if document_id not in self.rooms:
            return
        if len(data) < 2:
            return

        room = self.rooms[document_id]
        msg_type = data[0]

        if msg_type == 0:
            room.doc_updates.append(data)
            if len(room.doc_updates) > 500:
                room.doc_updates = room.doc_updates[-300:]

        await room.broadcast(data, exclude=user_id)

    async def handle_awareness_message(self, document_id: UUID, user_id: UUID, msg: dict):
        """处理旧版 awareness 消息（兼容旧客户端）"""
        if document_id not in self.rooms:
            return

        room = self.rooms[document_id]
        broadcast_msg = json.dumps({
            "type": "cursor_update",
            "user_id": str(user_id),
            "cursor": msg.get("cursor"),
            "selection": msg.get("selection"),
            "user_name": msg.get("user_name", ""),
            "user_color": msg.get("user_color", "#1890ff"),
        })
        await room.broadcast_text(broadcast_msg, exclude=user_id)

    async def load_room_state(self, document_id: UUID) -> bool:
        """从数据库加载 yjs 文档状态，加上类型前缀字节"""
        room = self.get_or_create_room(document_id)
        if room.doc_updates:
            return True

        try:
            async with async_session() as db:
                result = await db.execute(
                    select(YDocState).where(YDocState.document_id == document_id)
                )
                ydoc_state = result.scalar_one_or_none()
                if ydoc_state and ydoc_state.state_data:
                    prefixed = b'\x00' + ydoc_state.state_data
                    room.doc_updates = [prefixed]
                    return True
        except Exception as e:
            logger.error(f"Failed to load room state for {document_id}: {e}")

        return False

    async def _persist_room_state(self, document_id: UUID, room: YjsRoom):
        """持久化 yjs 文档状态到数据库"""
        if not room.doc_updates:
            return

        # 合并所有 doc updates（去掉类型前缀字节）为完整状态
        payloads = []
        for data in room.doc_updates:
            if len(data) > 1 and data[0] == 0:
                payloads.append(data[1:])
            else:
                payloads.append(data)
        merged_state = b''.join(payloads)

        try:
            async with async_session() as db:
                result = await db.execute(
                    select(YDocState).where(YDocState.document_id == document_id)
                )
                ydoc_state = result.scalar_one_or_none()
                if ydoc_state:
                    ydoc_state.state_data = merged_state
                else:
                    ydoc_state = YDocState(document_id=document_id, state_data=merged_state)
                    db.add(ydoc_state)
                await db.commit()
                logger.info(f"Persisted Y.Doc state for document {document_id} ({len(merged_state)} bytes)")
        except Exception as e:
            logger.error(f"Failed to persist Y.Doc state for {document_id}: {e}")

    async def force_persist(self, document_id: UUID):
        """强制持久化当前房间状态（定时保存用）"""
        if document_id in self.rooms:
            await self._persist_room_state(document_id, self.rooms[document_id])


collab_manager = CollaborationManager()


async def authenticate_collab_ws(websocket: WebSocket, document_id: UUID) -> tuple[UUID, dict] | tuple[None, None]:
    """验证 WebSocket 连接的用户身份和权限"""
    token = websocket.query_params.get("token")
    if not token:
        return None, None

    payload = decode_token(token)
    if not payload or payload.get("type") != "access":
        return None, None

    user_id_str = payload.get("sub")
    if not user_id_str:
        return None, None

    try:
        user_uuid = UUID(user_id_str)
    except ValueError:
        return None, None

    async with async_session() as db:
        user_result = await db.execute(select(User).where(User.id == user_uuid, User.is_active == True))
        user = user_result.scalar_one_or_none()
        if not user:
            return None, None

        doc_result = await db.execute(select(Document).where(Document.id == document_id))
        doc = doc_result.scalar_one_or_none()
        if not doc:
            return None, None

        if not user.is_superadmin:
            member_result = await db.execute(
                select(WorkspaceMember).where(
                    WorkspaceMember.workspace_id == doc.workspace_id,
                    WorkspaceMember.user_id == user_uuid,
                )
            )
            member = member_result.scalar_one_or_none()
            if not member or member.role not in ("admin", "editor"):
                return None, None

        from app.api.collaboration import get_color_for_user
        user_info = {
            "name": user.display_name or user.username,
            "color": get_color_for_user(user_uuid),
        }
        return user_uuid, user_info


async def collab_websocket_handler(websocket: WebSocket, document_id: UUID):
    """处理协同编辑 WebSocket 连接"""
    auth_result = await authenticate_collab_ws(websocket, document_id)
    user_id, user_info = auth_result
    if not user_id:
        await websocket.close(code=4001, reason="认证失败或权限不足")
        return

    # 加载已有的文档状态
    await collab_manager.load_room_state(document_id)

    # 连接到房间
    await collab_manager.connect(websocket, document_id, user_id, user_info)

    # 记录协同会话到数据库
    async with async_session() as db:
        existing = await db.execute(
            select(CollaborationSession).where(
                CollaborationSession.document_id == document_id,
                CollaborationSession.user_id == user_id,
                CollaborationSession.is_active == True,
            )
        )
        session = existing.scalar_one_or_none()
        if not session:
            from app.api.collaboration import get_color_for_user
            session = CollaborationSession(
                document_id=document_id,
                user_id=user_id,
                cursor_color=get_color_for_user(user_id),
            )
            db.add(session)
            await db.commit()

    try:
        while True:
            raw = await websocket.receive()

            if "bytes" in raw and raw["bytes"]:
                # yjs 二进制同步消息 - 处理文档更新
                await collab_manager.handle_binary_message(document_id, user_id, raw["bytes"])

            elif "text" in raw and raw["text"]:
                # JSON 文本消息 - 处理 awareness（光标/选区）
                try:
                    msg = json.loads(raw["text"])
                    msg_type = msg.get("type")

                    if msg_type == "cursor":
                        await collab_manager.handle_awareness_message(document_id, user_id, msg)
                    elif msg_type == "ping":
                        await websocket.send_text(json.dumps({"type": "pong"}))
                    elif msg_type == "save_request":
                        await collab_manager.force_persist(document_id)
                        await websocket.send_text(json.dumps({"type": "save_ack"}))
                except json.JSONDecodeError:
                    pass

    except WebSocketDisconnect:
        logger.info(f"User {user_id} disconnected from collab doc {document_id}")
    except Exception as e:
        logger.error(f"Collab WS error for doc {document_id}, user {user_id}: {e}")
    finally:
        # 断开连接处理
        await collab_manager.disconnect(document_id, user_id)

        # 更新数据库中的会话状态
        try:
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
        except Exception as e:
            logger.error(f"Failed to update session state: {e}")
