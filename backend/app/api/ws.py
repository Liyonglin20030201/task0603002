from uuid import UUID
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.database import async_session
from app.core.security import decode_token
from app.models.user import User
from app.models.workspace import WorkspaceMember
from app.ws.manager import manager

router = APIRouter(tags=["WebSocket"])


@router.websocket("/ws/{workspace_id}")
async def websocket_endpoint(websocket: WebSocket, workspace_id: UUID):
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4001)
        return

    payload = decode_token(token)
    if not payload or payload.get("type") != "access":
        await websocket.close(code=4001)
        return

    user_id = UUID(payload["sub"])

    async with async_session() as db:
        user_result = await db.execute(select(User).where(User.id == user_id))
        user = user_result.scalar_one_or_none()
        if not user or not user.is_active:
            await websocket.close(code=4003)
            return

        if not user.is_superadmin:
            member_result = await db.execute(
                select(WorkspaceMember).where(
                    WorkspaceMember.workspace_id == workspace_id,
                    WorkspaceMember.user_id == user_id,
                )
            )
            if not member_result.scalar_one_or_none():
                await websocket.close(code=4003)
                return

    await manager.connect(websocket, workspace_id, user_id)

    try:
        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type")

            if msg_type == "ping":
                await websocket.send_json({"type": "pong"})
            elif msg_type == "presence":
                await manager.broadcast_to_workspace(
                    workspace_id,
                    {"type": "user_presence", "user_id": str(user_id), "status": "active"},
                    exclude_user=user_id,
                )
    except WebSocketDisconnect:
        await manager.disconnect(workspace_id, user_id)
