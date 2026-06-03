import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Table, Button, Tag, Space, Input, Select, message, Modal, Form } from 'antd';
import { PlusOutlined, SearchOutlined, PushpinOutlined } from '@ant-design/icons';
import api from '../../api';
import dayjs from 'dayjs';

interface DocItem {
  id: string;
  title: string;
  status: string;
  author_name?: string;
  category_name?: string;
  is_pinned: boolean;
  view_count: number;
  updated_at: string;
  tags: { id: string; name: string; color: string }[];
}

export default function DocumentList() {
  const { wsId } = useParams<{ wsId: string }>();
  const navigate = useNavigate();
  const [docs, setDocs] = useState<DocItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [showCreate, setShowCreate] = useState(false);
  const [form] = Form.useForm();

  useEffect(() => {
    loadDocs();
  }, [wsId]);

  const loadDocs = async () => {
    setLoading(true);
    try {
      const res = await api.get('/documents', { params: { workspace_id: wsId } });
      setDocs(res.data);
    } catch {} finally {
      setLoading(false);
    }
  };

  const handleCreate = async (values: { title: string }) => {
    try {
      const res = await api.post('/documents', {
        workspace_id: wsId,
        title: values.title,
        content: '',
        status: 'draft',
      });
      message.success('创建成功');
      setShowCreate(false);
      form.resetFields();
      navigate(`/workspace/${wsId}/doc/${res.data.id}/edit`);
    } catch (err: any) {
      message.error(err.response?.data?.detail || '创建失败');
    }
  };

  const statusMap: Record<string, { color: string; text: string }> = {
    draft: { color: 'default', text: '草稿' },
    pending_review: { color: 'processing', text: '审核中' },
    approved: { color: 'blue', text: '已通过' },
    rejected: { color: 'red', text: '已拒绝' },
    published: { color: 'green', text: '已发布' },
    archived: { color: 'orange', text: '已归档' },
  };

  const columns = [
    {
      title: '标题',
      dataIndex: 'title',
      key: 'title',
      render: (text: string, record: DocItem) => (
        <Space>
          {record.is_pinned && <PushpinOutlined style={{ color: '#1890ff' }} />}
          <a onClick={() => navigate(`/workspace/${wsId}/doc/${record.id}`)}>{text}</a>
        </Space>
      ),
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      render: (status: string) => {
        const s = statusMap[status] || { color: 'default', text: status };
        return <Tag color={s.color}>{s.text}</Tag>;
      },
    },
    {
      title: '标签',
      dataIndex: 'tags',
      key: 'tags',
      render: (tags: { name: string; color: string }[]) =>
        tags.map((t) => <Tag key={t.name} color={t.color}>{t.name}</Tag>),
    },
    {
      title: '作者',
      dataIndex: 'author_name',
      key: 'author_name',
    },
    {
      title: '更新时间',
      dataIndex: 'updated_at',
      key: 'updated_at',
      render: (t: string) => dayjs(t).format('YYYY-MM-DD HH:mm'),
    },
    {
      title: '浏览',
      dataIndex: 'view_count',
      key: 'view_count',
    },
  ];

  return (
    <div style={{ padding: 24 }}>
      <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between' }}>
        <Space>
          <Input.Search placeholder="搜索文档..." onSearch={(v) => navigate(`/workspace/${wsId}/search?q=${v}`)} style={{ width: 300 }} />
        </Space>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setShowCreate(true)}>
          新建文档
        </Button>
      </div>

      <Table columns={columns} dataSource={docs} rowKey="id" loading={loading} />

      <Modal title="新建文档" open={showCreate} onCancel={() => setShowCreate(false)} onOk={() => form.submit()}>
        <Form form={form} onFinish={handleCreate} layout="vertical">
          <Form.Item name="title" label="标题" rules={[{ required: true, message: '请输入标题' }]}>
            <Input placeholder="文档标题" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
