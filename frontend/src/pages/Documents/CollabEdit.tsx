import { useState, useEffect, useRef } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Card, Button, Space, Avatar, Tooltip, Tag, Spin, message } from 'antd';
import { SaveOutlined, ArrowLeftOutlined, UserOutlined } from '@ant-design/icons';
import api from '../../api';
import { useCollaboration } from '../../hooks/useCollaboration';

const CURSOR_COLORS = [
  '#1890ff', '#52c41a', '#fa8c16', '#eb2f96',
  '#722ed1', '#13c2c2', '#f5222d', '#faad14',
  '#2f54eb', '#a0d911', '#fa541c', '#597ef7',
];

export default function CollabEdit() {
  const { wsId, docId } = useParams();
  const navigate = useNavigate();
  const [doc, setDoc] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [content, setContent] = useState('');
  const [saving, setSaving] = useState(false);
  const editorRef = useRef<HTMLTextAreaElement>(null);
  const { activeUsers, cursors, sendUpdate, sendCursor, setOnUpdate } = useCollaboration(docId);

  useEffect(() => {
    loadDocument();
    joinSession();
    return () => { leaveSession(); };
  }, [docId]);

  useEffect(() => {
    setOnUpdate((data: ArrayBuffer) => {
      const decoder = new TextDecoder();
      const text = decoder.decode(data);
      try {
        const parsed = JSON.parse(text);
        if (parsed.content) {
          setContent(parsed.content);
        }
      } catch {
        setContent(text);
      }
    });
  }, [setOnUpdate]);

  const loadDocument = async () => {
    try {
      const res = await api.get(`/documents/${docId}`);
      setDoc(res.data);
      setContent(res.data.content || '');
    } catch {
      message.error('加载文档失败');
    }
    setLoading(false);
  };

  const joinSession = async () => {
    try {
      await api.post(`/collab/documents/${docId}/join`);
    } catch {}
  };

  const leaveSession = async () => {
    try {
      await api.post(`/collab/documents/${docId}/leave`);
    } catch {}
  };

  const handleContentChange = (newContent: string) => {
    setContent(newContent);
    const encoder = new TextEncoder();
    sendUpdate(encoder.encode(JSON.stringify({ content: newContent })));
  };

  const handleCursorChange = () => {
    if (editorRef.current) {
      const { selectionStart, selectionEnd } = editorRef.current;
      sendCursor({ start: selectionStart, end: selectionEnd });
    }
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      await api.post(`/collab/documents/${docId}/save`, { content });
      message.success('已保存');
    } catch (err: any) {
      message.error(err.response?.data?.detail || '保存失败');
    }
    setSaving(false);
  };

  if (loading) return <Spin style={{ display: 'block', margin: '100px auto' }} />;

  return (
    <div style={{ padding: 24, height: 'calc(100vh - 64px)', display: 'flex', flexDirection: 'column' }}>
      <Card
        size="small"
        style={{ marginBottom: 8 }}
        bodyStyle={{ padding: '8px 16px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}
      >
        <Space>
          <Button icon={<ArrowLeftOutlined />} size="small" onClick={() => navigate(`/workspace/${wsId}/doc/${docId}`)}>
            返回
          </Button>
          <span style={{ fontWeight: 'bold' }}>{doc?.title}</span>
          <Tag color="green">协同编辑中</Tag>
        </Space>
        <Space>
          <Space size={-8}>
            {activeUsers.map((userId, idx) => (
              <Tooltip key={userId} title={`用户 ${userId.slice(0, 8)}`}>
                <Avatar
                  size="small"
                  icon={<UserOutlined />}
                  style={{ backgroundColor: CURSOR_COLORS[idx % CURSOR_COLORS.length], border: '2px solid #fff' }}
                />
              </Tooltip>
            ))}
          </Space>
          <Tag>{activeUsers.length} 人在线</Tag>
          <Button type="primary" icon={<SaveOutlined />} loading={saving} onClick={handleSave} size="small">
            保存
          </Button>
        </Space>
      </Card>

      <div style={{ flex: 1, position: 'relative' }}>
        <textarea
          ref={editorRef}
          value={content}
          onChange={(e) => handleContentChange(e.target.value)}
          onSelect={handleCursorChange}
          onClick={handleCursorChange}
          onKeyUp={handleCursorChange}
          style={{
            width: '100%',
            height: '100%',
            padding: 16,
            fontSize: 14,
            lineHeight: 1.6,
            fontFamily: 'Menlo, Monaco, "Courier New", monospace',
            border: '1px solid #d9d9d9',
            borderRadius: 4,
            resize: 'none',
            outline: 'none',
          }}
          placeholder="开始协同编辑..."
        />

        {Object.entries(cursors).map(([userId, cursor]) => {
          const colorIdx = parseInt(userId.slice(0, 8), 16) % CURSOR_COLORS.length;
          return (
            <div
              key={userId}
              style={{
                position: 'absolute',
                top: 0,
                left: 0,
                pointerEvents: 'none',
              }}
            >
              <Tag
                color={CURSOR_COLORS[colorIdx]}
                style={{ position: 'absolute', top: -20, fontSize: 10 }}
              >
                {userId.slice(0, 6)}
              </Tag>
            </div>
          );
        })}
      </div>
    </div>
  );
}
