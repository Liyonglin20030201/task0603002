import { useEffect, useRef, useCallback, useState } from 'react';
import { useAuthStore } from '../store/authStore';

interface CollabUser {
  user_id: string;
  position?: any;
  selection?: any;
}

export function useCollaboration(documentId: string | undefined) {
  const wsRef = useRef<WebSocket | null>(null);
  const { accessToken } = useAuthStore();
  const [activeUsers, setActiveUsers] = useState<string[]>([]);
  const [cursors, setCursors] = useState<Record<string, any>>({});
  const onUpdateRef = useRef<((data: ArrayBuffer) => void) | null>(null);

  const connect = useCallback(() => {
    if (!documentId || !accessToken) return;

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/ws/collab/${documentId}?token=${accessToken}`;

    const ws = new WebSocket(wsUrl);
    ws.binaryType = 'arraybuffer';

    ws.onopen = () => {
      console.log('Collab WS connected');
    };

    ws.onmessage = (event) => {
      if (event.data instanceof ArrayBuffer) {
        if (onUpdateRef.current) {
          onUpdateRef.current(event.data);
        }
      } else {
        try {
          const msg = JSON.parse(event.data);
          if (msg.type === 'awareness') {
            setActiveUsers(msg.active_users || []);
          } else if (msg.type === 'cursor') {
            setCursors((prev) => ({
              ...prev,
              [msg.user_id]: { position: msg.position, selection: msg.selection },
            }));
          }
        } catch {}
      }
    };

    ws.onclose = () => {
      setTimeout(connect, 3000);
    };

    wsRef.current = ws;
  }, [documentId, accessToken]);

  useEffect(() => {
    connect();
    return () => {
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [connect]);

  const sendUpdate = useCallback((data: Uint8Array) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(data);
    }
  }, []);

  const sendCursor = useCallback((position: any, selection?: any) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'cursor', position, selection }));
    }
  }, []);

  const setOnUpdate = useCallback((fn: (data: ArrayBuffer) => void) => {
    onUpdateRef.current = fn;
  }, []);

  return {
    activeUsers,
    cursors,
    sendUpdate,
    sendCursor,
    setOnUpdate,
  };
}
