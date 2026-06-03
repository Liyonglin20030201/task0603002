from uuid import UUID
from fastapi import WebSocket


class ConnectionManager:
    def __init__(self):
        self.connections: dict[UUID, dict[UUID, WebSocket]] = {}

    async def connect(self, websocket: WebSocket, workspace_id: UUID, user_id: UUID):
        await websocket.accept()
        if workspace_id not in self.connections:
            self.connections[workspace_id] = {}
        self.connections[workspace_id][user_id] = websocket
        await self.broadcast_presence(workspace_id)

    async def disconnect(self, workspace_id: UUID, user_id: UUID):
        if workspace_id in self.connections:
            self.connections[workspace_id].pop(user_id, None)
            if not self.connections[workspace_id]:
                del self.connections[workspace_id]
            else:
                await self.broadcast_presence(workspace_id)

    async def broadcast_to_workspace(self, workspace_id: UUID, message: dict, exclude_user: UUID | None = None):
        if workspace_id not in self.connections:
            return
        disconnected = []
        for uid, ws in self.connections[workspace_id].items():
            if uid != exclude_user:
                try:
                    await ws.send_json(message)
                except Exception:
                    disconnected.append(uid)
        for uid in disconnected:
            self.connections[workspace_id].pop(uid, None)

    async def send_to_user(self, workspace_id: UUID, user_id: UUID, message: dict):
        ws = self.connections.get(workspace_id, {}).get(user_id)
        if ws:
            try:
                await ws.send_json(message)
            except Exception:
                pass

    async def broadcast_presence(self, workspace_id: UUID):
        online_users = [str(uid) for uid in self.connections.get(workspace_id, {}).keys()]
        await self.broadcast_to_workspace(
            workspace_id,
            {"type": "presence_update", "online_users": online_users},
        )


manager = ConnectionManager()
