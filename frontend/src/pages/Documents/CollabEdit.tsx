import { useState, useEffect, useRef } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Card, Button, Space, Avatar, Tooltip, Tag, Spin, message } from 'antd';
import {
  SaveOutlined, ArrowLeftOutlined, UserOutlined,
  BoldOutlined, ItalicOutlined, StrikethroughOutlined,
  OrderedListOutlined, UnorderedListOutlined, CodeOutlined,
  UndoOutlined, RedoOutlined,
} from '@ant-design/icons';
import { useEditor, EditorContent } from '@tiptap/react';
import StarterKit from '@tiptap/starter-kit';
import Collaboration from '@tiptap/extension-collaboration';
import CollaborationCursor from '@tiptap/extension-collaboration-cursor';
import Placeholder from '@tiptap/extension-placeholder';
import api from '../../api';
import { useAuthStore } from '../../store/authStore';
import { useCollaboration, type CollabUser } from '../../hooks/useCollaboration';

const CURSOR_COLORS = [
  '#1890ff', '#52c41a', '#fa8c16', '#eb2f96',
  '#722ed1', '#13c2c2', '#f5222d', '#faad14',
  '#2f54eb', '#a0d911', '#fa541c', '#597ef7',
];

function getUserColor(userId: string): string {
  let hash = 0;
  for (let i = 0; i < userId.length; i++) {
    hash = ((hash << 5) - hash) + userId.charCodeAt(i);
    hash |= 0;
  }
  return CURSOR_COLORS[Math.abs(hash) % CURSOR_COLORS.length];
}

export default function CollabEdit() {
  const { wsId, docId } = useParams();
  const navigate = useNavigate();
  const { user } = useAuthStore();
  const [doc, setDoc] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [initialized, setInitialized] = useState(false);
  const autoSaveRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const {
    connected,
    onlineUsers,
    ydoc,
    provider,
    requestSave,
  } = useCollaboration(docId);

  const editor = useEditor({
    extensions: [
      StarterKit.configure({
        history: false,
      }),
      Collaboration.configure({
        document: ydoc,
      }),
      CollaborationCursor.configure({
        provider,
        user: {
          name: user?.display_name || '匿名',
          color: getUserColor(user?.id || ''),
        },
      }),
      Placeholder.configure({
        placeholder: '开始协同编辑...',
      }),
    ],
    editorProps: {
      attributes: {
        class: 'collab-editor-content',
        spellcheck: 'false',
      },
    },
  });

  useEffect(() => {
    loadDocument();
    joinSession();
    return () => {
      leaveSession();
      if (autoSaveRef.current) clearInterval(autoSaveRef.current);
    };
  }, [docId]);

  useEffect(() => {
    if (!editor || !doc || initialized) return;

    const yXml = ydoc.getXmlFragment('default');
    const timer = setTimeout(() => {
      if (yXml.length === 0 && doc.content) {
        editor.commands.setContent(doc.content);
      }
      setInitialized(true);
    }, 1500);

    return () => clearTimeout(timer);
  }, [editor, doc, initialized]);

  useEffect(() => {
    if (!editor || !connected) return;

    autoSaveRef.current = setInterval(async () => {
      try {
        const html = editor.getHTML();
        await api.post(`/collab/documents/${docId}/save`, { content: html });
      } catch {}
    }, 30000);

    return () => {
      if (autoSaveRef.current) clearInterval(autoSaveRef.current);
    };
  }, [editor, connected, docId]);

  const loadDocument = async () => {
    try {
      const res = await api.get(`/documents/${docId}`);
      setDoc(res.data);
    } catch {
      message.error('加载文档失败');
    }
    setLoading(false);
  };

  const joinSession = async () => {
    try { await api.post(`/collab/documents/${docId}/join`); } catch {}
  };

  const leaveSession = async () => {
    try { await api.post(`/collab/documents/${docId}/leave`); } catch {}
  };

  const handleSave = async () => {
    if (!editor) return;
    setSaving(true);
    try {
      const content = editor.getHTML();
      await api.post(`/collab/documents/${docId}/save`, { content });
      message.success('文档已保存');
    } catch (err: any) {
      message.error(err.response?.data?.detail || '保存失败');
    }
    setSaving(false);
  };

  if (loading) return <Spin style={{ display: 'block', margin: '100px auto' }} />;

  const selfUser: CollabUser = {
    userId: user?.id || '',
    name: user?.display_name || '我',
    color: getUserColor(user?.id || ''),
  };
  const allUsers = [selfUser, ...onlineUsers];

  return (
    <div style={{ padding: 16, height: 'calc(100vh - 64px)', display: 'flex', flexDirection: 'column' }}>
      <Card
        size="small"
        style={{ marginBottom: 8, flexShrink: 0 }}
        styles={{ body: { padding: '8px 16px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' } }}
      >
        <Space>
          <Button
            icon={<ArrowLeftOutlined />}
            size="small"
            onClick={() => navigate(`/workspace/${wsId}/doc/${docId}`)}
          >
            返回
          </Button>
          <span style={{ fontWeight: 600, fontSize: 15 }}>{doc?.title}</span>
          <Tag color={connected ? 'green' : 'orange'}>
            {connected ? '已同步' : '连接中...'}
          </Tag>
        </Space>
        <Space>
          <Space size={-6}>
            {allUsers.map((u) => (
              <Tooltip key={u.userId} title={u.name}>
                <Avatar
                  size={28}
                  icon={<UserOutlined />}
                  style={{
                    backgroundColor: u.color,
                    border: '2px solid #fff',
                    boxShadow: `0 0 0 1px ${u.color}`,
                    cursor: 'default',
                  }}
                />
              </Tooltip>
            ))}
          </Space>
          <Tag>{allUsers.length} 人协作</Tag>
          <Button
            type="primary"
            icon={<SaveOutlined />}
            loading={saving}
            onClick={handleSave}
            size="small"
          >
            保存
          </Button>
        </Space>
      </Card>

      {editor && (
        <Card size="small" style={{ marginBottom: 8, flexShrink: 0 }} styles={{ body: { padding: '4px 12px' } }}>
          <Space size={2} wrap>
            <Button
              size="small"
              type={editor.isActive('bold') ? 'primary' : 'text'}
              icon={<BoldOutlined />}
              onClick={() => editor.chain().focus().toggleBold().run()}
            />
            <Button
              size="small"
              type={editor.isActive('italic') ? 'primary' : 'text'}
              icon={<ItalicOutlined />}
              onClick={() => editor.chain().focus().toggleItalic().run()}
            />
            <Button
              size="small"
              type={editor.isActive('strike') ? 'primary' : 'text'}
              icon={<StrikethroughOutlined />}
              onClick={() => editor.chain().focus().toggleStrike().run()}
            />
            <Button
              size="small"
              type={editor.isActive('code') ? 'primary' : 'text'}
              icon={<CodeOutlined />}
              onClick={() => editor.chain().focus().toggleCode().run()}
            />
            <div style={{ width: 1, height: 20, background: '#e8e8e8', margin: '0 6px' }} />
            <Button
              size="small"
              type={editor.isActive('heading', { level: 1 }) ? 'primary' : 'text'}
              onClick={() => editor.chain().focus().toggleHeading({ level: 1 }).run()}
            >
              H1
            </Button>
            <Button
              size="small"
              type={editor.isActive('heading', { level: 2 }) ? 'primary' : 'text'}
              onClick={() => editor.chain().focus().toggleHeading({ level: 2 }).run()}
            >
              H2
            </Button>
            <Button
              size="small"
              type={editor.isActive('heading', { level: 3 }) ? 'primary' : 'text'}
              onClick={() => editor.chain().focus().toggleHeading({ level: 3 }).run()}
            >
              H3
            </Button>
            <div style={{ width: 1, height: 20, background: '#e8e8e8', margin: '0 6px' }} />
            <Button
              size="small"
              type={editor.isActive('bulletList') ? 'primary' : 'text'}
              icon={<UnorderedListOutlined />}
              onClick={() => editor.chain().focus().toggleBulletList().run()}
            />
            <Button
              size="small"
              type={editor.isActive('orderedList') ? 'primary' : 'text'}
              icon={<OrderedListOutlined />}
              onClick={() => editor.chain().focus().toggleOrderedList().run()}
            />
            <Button
              size="small"
              type={editor.isActive('blockquote') ? 'primary' : 'text'}
              onClick={() => editor.chain().focus().toggleBlockquote().run()}
            >
              引用
            </Button>
            <Button
              size="small"
              type={editor.isActive('codeBlock') ? 'primary' : 'text'}
              onClick={() => editor.chain().focus().toggleCodeBlock().run()}
            >
              代码块
            </Button>
            <div style={{ width: 1, height: 20, background: '#e8e8e8', margin: '0 6px' }} />
            <Button
              size="small"
              type="text"
              icon={<UndoOutlined />}
              onClick={() => editor.chain().focus().undo().run()}
              disabled={!editor.can().undo()}
            />
            <Button
              size="small"
              type="text"
              icon={<RedoOutlined />}
              onClick={() => editor.chain().focus().redo().run()}
              disabled={!editor.can().redo()}
            />
          </Space>
        </Card>
      )}

      <div style={{ flex: 1, overflow: 'auto', border: '1px solid #d9d9d9', borderRadius: 6, background: '#fff' }}>
        <EditorContent editor={editor} />
      </div>

      <style>{`
        .collab-editor-content {
          padding: 32px 40px;
          min-height: 100%;
          outline: none;
          font-size: 15px;
          line-height: 1.8;
          color: #333;
        }
        .collab-editor-content > * + * {
          margin-top: 0.6em;
        }
        .collab-editor-content h1 {
          font-size: 1.8em;
          font-weight: 700;
          margin-top: 1.2em;
          margin-bottom: 0.4em;
          color: #1a1a1a;
        }
        .collab-editor-content h2 {
          font-size: 1.5em;
          font-weight: 600;
          margin-top: 1em;
          margin-bottom: 0.3em;
          color: #1a1a1a;
        }
        .collab-editor-content h3 {
          font-size: 1.25em;
          font-weight: 600;
          margin-top: 0.8em;
          color: #1a1a1a;
        }
        .collab-editor-content p {
          margin-bottom: 0.3em;
        }
        .collab-editor-content code {
          background: #f0f0f0;
          padding: 2px 6px;
          border-radius: 3px;
          font-size: 0.88em;
          font-family: 'JetBrains Mono', 'Fira Code', 'Menlo', monospace;
          color: #e83e8c;
        }
        .collab-editor-content pre {
          background: #282c34;
          color: #abb2bf;
          padding: 16px 20px;
          border-radius: 8px;
          overflow-x: auto;
          font-size: 0.9em;
          line-height: 1.6;
        }
        .collab-editor-content pre code {
          background: none;
          padding: 0;
          color: inherit;
          font-size: inherit;
        }
        .collab-editor-content blockquote {
          border-left: 4px solid #1890ff;
          padding-left: 16px;
          color: #555;
          margin-left: 0;
          margin-right: 0;
          font-style: italic;
        }
        .collab-editor-content ul,
        .collab-editor-content ol {
          padding-left: 28px;
        }
        .collab-editor-content li {
          margin-bottom: 0.2em;
        }
        .collab-editor-content hr {
          border: none;
          border-top: 2px solid #f0f0f0;
          margin: 2em 0;
        }
        .collab-editor-content p.is-editor-empty:first-child::before {
          content: attr(data-placeholder);
          float: left;
          color: #bbb;
          pointer-events: none;
          height: 0;
        }

        .collaboration-cursor__caret {
          position: relative;
          margin-left: -1px;
          margin-right: -1px;
          border-left: 2px solid;
          border-right: none;
          word-break: normal;
          pointer-events: none;
          animation: cursor-blink 1.1s step-end infinite;
        }
        @keyframes cursor-blink {
          0%, 100% { opacity: 1; }
          50% { opacity: 0.3; }
        }

        .collaboration-cursor__label {
          position: absolute;
          top: -1.6em;
          left: -1px;
          font-size: 11px;
          font-weight: 600;
          line-height: 1.3;
          white-space: nowrap;
          color: #fff;
          padding: 1px 6px 2px;
          border-radius: 4px 4px 4px 0;
          user-select: none;
          pointer-events: none;
          z-index: 10;
          opacity: 0.95;
          transition: opacity 0.2s ease;
        }

        .collaboration-cursor__selection {
          opacity: 0.15;
        }
      `}</style>
    </div>
  );
}
