import { useEffect, useRef, useState, useCallback } from 'react';
import * as Y from 'yjs';
import { Awareness, encodeAwarenessUpdate, applyAwarenessUpdate, removeAwarenessStates } from 'y-protocols/awareness';
import { useAuthStore } from '../store/authStore';

const MSG_DOC_UPDATE = 0;
const MSG_AWARENESS = 1;

export interface CollabUser {
  userId: string;
  name: string;
  color: string;
}

export class CollabProvider {
  awareness: Awareness;
  private ws: WebSocket | null = null;

  constructor(doc: Y.Doc) {
    this.awareness = new Awareness(doc);
  }

  setWebSocket(ws: WebSocket | null) {
    this.ws = ws;
  }

  broadcastAwareness(changedClients?: number[]) {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) return;
    const clients = changedClients || [this.awareness.doc.clientID];
    const update = encodeAwarenessUpdate(this.awareness, clients);
    const msg = new Uint8Array(update.length + 1);
    msg[0] = MSG_AWARENESS;
    msg.set(update, 1);
    this.ws.send(msg.buffer);
  }

  destroy() {
    removeAwarenessStates(this.awareness, [this.awareness.doc.clientID], null);
    this.awareness.destroy();
  }
}

export function useCollaboration(documentId: string | undefined) {
  const wsRef = useRef<WebSocket | null>(null);
  const { accessToken } = useAuthStore();
  const [connected, setConnected] = useState(false);
  const [onlineUsers, setOnlineUsers] = useState<CollabUser[]>([]);
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const ydocRef = useRef<Y.Doc>(new Y.Doc());
  const providerRef = useRef<CollabProvider>(new CollabProvider(ydocRef.current));

  const connect = useCallback(() => {
    if (!documentId || !accessToken) return;
    if (wsRef.current?.readyState === WebSocket.OPEN) return;

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/ws/collab/${documentId}?token=${accessToken}`;

    const ws = new WebSocket(wsUrl);
    ws.binaryType = 'arraybuffer';

    ws.onopen = () => {
      setConnected(true);
      providerRef.current.setWebSocket(ws);
      providerRef.current.broadcastAwareness();

      const pingInterval = setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: 'ping' }));
        }
      }, 25000);
      (ws as any).__pingInterval = pingInterval;
    };

    ws.onmessage = (event) => {
      if (event.data instanceof ArrayBuffer) {
        const data = new Uint8Array(event.data);
        if (data.length < 2) return;

        const msgType = data[0];
        const payload = data.slice(1);

        if (msgType === MSG_DOC_UPDATE) {
          Y.applyUpdate(ydocRef.current, payload, 'remote');
        } else if (msgType === MSG_AWARENESS) {
          applyAwarenessUpdate(providerRef.current.awareness, payload, 'remote');
        }
      } else if (typeof event.data === 'string') {
        try {
          const msg = JSON.parse(event.data);
          handleTextMessage(msg);
        } catch {}
      }
    };

    ws.onclose = () => {
      setConnected(false);
      providerRef.current.setWebSocket(null);
      if ((ws as any).__pingInterval) {
        clearInterval((ws as any).__pingInterval);
      }
      reconnectTimerRef.current = setTimeout(connect, 3000);
    };

    ws.onerror = () => {
      ws.close();
    };

    wsRef.current = ws;
  }, [documentId, accessToken]);

  const handleTextMessage = (msg: any) => {
    switch (msg.type) {
      case 'user_joined':
      case 'user_left':
        setOnlineUsers(
          (msg.online_users || []).map((u: any) => ({
            userId: u.user_id,
            name: u.user_name || u.user_id?.slice(0, 8) || '匿名',
            color: u.user_color || '#999',
          }))
        );
        break;
      case 'pong':
      case 'save_ack':
        break;
    }
  };

  useEffect(() => {
    connect();
    return () => {
      if (reconnectTimerRef.current) {
        clearTimeout(reconnectTimerRef.current);
      }
      if (wsRef.current) {
        if ((wsRef.current as any).__pingInterval) {
          clearInterval((wsRef.current as any).__pingInterval);
        }
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [connect]);

  useEffect(() => {
    const ydoc = ydocRef.current;
    const updateHandler = (update: Uint8Array, origin: any) => {
      if (origin === 'remote') return;
      const ws = wsRef.current;
      if (!ws || ws.readyState !== WebSocket.OPEN) return;
      const msg = new Uint8Array(update.length + 1);
      msg[0] = MSG_DOC_UPDATE;
      msg.set(update, 1);
      ws.send(msg.buffer);
    };
    ydoc.on('update', updateHandler);
    return () => { ydoc.off('update', updateHandler); };
  }, []);

  useEffect(() => {
    const awareness = providerRef.current.awareness;
    const handler = ({ added, updated, removed }: any, origin: any) => {
      if (origin === 'remote') return;
      const changed = [...(added || []), ...(updated || []), ...(removed || [])];
      if (changed.length > 0) {
        providerRef.current.broadcastAwareness(changed);
      }
    };
    awareness.on('change', handler);
    return () => { awareness.off('change', handler); };
  }, []);

  const requestSave = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'save_request' }));
    }
  }, []);

  return {
    connected,
    onlineUsers,
    ydoc: ydocRef.current,
    provider: providerRef.current,
    requestSave,
    ws: wsRef,
  };
}
