import { useState, useEffect, useRef } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Button, Space, message, Input, Alert, Upload, Tag } from 'antd';
import { SaveOutlined, ArrowLeftOutlined, UploadOutlined, UnlockOutlined } from '@ant-design/icons';
import Vditor from 'vditor';
import 'vditor/dist/index.css';
import api from '../../api';

export default function DocumentEdit() {
  const { wsId, docId } = useParams();
  const navigate = useNavigate();
  const vditorRef = useRef<Vditor | null>(null);
  const [doc, setDoc] = useState<any>(null);
  const [title, setTitle] = useState('');
  const [saving, setSaving] = useState(false);
  const [lockInfo, setLockInfo] = useState<any>(null);

  useEffect(() => {
    loadDoc();
    return () => {
      releaseLock();
    };
  }, [docId]);

  const loadDoc = async () => {
    try {
      const res = await api.get(`/documents/${docId}`);
      setDoc(res.data);
      setTitle(res.data.title);
      setLockInfo(res.data.lock_info);
      initEditor(res.data.content || '');
    } catch (err: any) {
      message.error('文档加载失败');
    }
  };

  const initEditor = (content: string) => {
    if (vditorRef.current) return;
    const vd = new Vditor('vditor-container', {
      height: 'calc(100vh - 200px)',
      mode: 'ir',
      placeholder: '开始编写...',
      toolbar: [
        'headings', 'bold', 'italic', 'strike', '|',
        'list', 'ordered-list', 'check', '|',
        'quote', 'code', 'inline-code', '|',
        'table', 'link', 'upload', '|',
        'undo', 'redo', '|',
        'fullscreen',
      ],
      cache: { enable: false },
      after: () => {
        vd.setValue(content);
      },
      upload: {
        url: '/api/v1/files/upload',
        fieldName: 'file',
        max: 50 * 1024 * 1024,
        extraData: { workspace_id: wsId || '', document_id: docId || '' },
        format: (files: File[], responseText: string) => {
          try {
            const res = JSON.parse(responseText);
            return JSON.stringify({
              msg: '',
              code: 0,
              data: { errFiles: [], succMap: { [res.original_name]: `/api/v1/files/${res.id}/preview` } },
            });
          } catch {
            return responseText;
          }
        },
      },
    });
    vditorRef.current = vd;
  };

  const handleSave = async () => {
    if (!vditorRef.current) return;
    setSaving(true);
    try {
      const content = vditorRef.current.getValue();
      await api.put(`/documents/${docId}`, { title, content, change_summary: '内容更新' });
      message.success('保存成功');
    } catch (err: any) {
      if (err.response?.status === 409) {
        message.error('保存冲突：文档已被他人修改，请刷新后重试');
      } else {
        message.error('保存失败');
      }
    } finally {
      setSaving(false);
    }
  };

  const releaseLock = async () => {
    try {
      await api.delete(`/documents/${docId}/lock`);
    } catch {}
  };

  const handleBack = async () => {
    await releaseLock();
    navigate(`/workspace/${wsId}/doc/${docId}`);
  };

  return (
    <div style={{ padding: '16px 24px' }}>
      {lockInfo && (
        <Alert
          message={`你正在编辑此文档，锁定将在 ${new Date(lockInfo.expires_at).toLocaleTimeString()} 过期`}
          type="info"
          showIcon
          icon={<UnlockOutlined />}
          style={{ marginBottom: 12 }}
        />
      )}
      <div style={{ marginBottom: 12, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <Space>
          <Button icon={<ArrowLeftOutlined />} onClick={handleBack}>返回</Button>
          <Input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            style={{ width: 400, fontSize: 16, fontWeight: 'bold' }}
            placeholder="文档标题"
          />
        </Space>
        <Space>
          <Upload
            action={`/api/v1/files/upload?workspace_id=${wsId}&document_id=${docId}`}
            showUploadList={false}
            headers={{ Authorization: `Bearer ${localStorage.getItem('auth-storage') ? JSON.parse(localStorage.getItem('auth-storage')!).state?.accessToken : ''}` }}
            onChange={(info) => {
              if (info.file.status === 'done') message.success(`${info.file.name} 上传成功`);
              else if (info.file.status === 'error') message.error(`${info.file.name} 上传失败`);
            }}
          >
            <Button icon={<UploadOutlined />}>上传附件</Button>
          </Upload>
          <Button type="primary" icon={<SaveOutlined />} onClick={handleSave} loading={saving}>
            保存
          </Button>
        </Space>
      </div>
      <div id="vditor-container" />
    </div>
  );
}
