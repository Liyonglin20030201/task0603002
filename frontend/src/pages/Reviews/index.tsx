import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Table, Tag, Button, Space, Card, message } from 'antd';
import { CheckOutlined, CloseOutlined, EyeOutlined } from '@ant-design/icons';
import api from '../../api';
import dayjs from 'dayjs';

export default function ReviewQueue() {
  const { wsId } = useParams<{ wsId: string }>();
  const navigate = useNavigate();
  const [reviews, setReviews] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    loadReviews();
  }, [wsId]);

  const loadReviews = async () => {
    setLoading(true);
    try {
      const res = await api.get('/reviews/pending', { params: { workspace_id: wsId } });
      setReviews(res.data);
    } catch {
      message.error('加载审核列表失败');
    } finally {
      setLoading(false);
    }
  };

  const handleAction = async (reviewId: string, action: string) => {
    try {
      await api.post(`/reviews/${reviewId}/${action}`, { comment: null });
      message.success('操作成功');
      loadReviews();
    } catch (err: any) {
      message.error(err.response?.data?.detail || '操作失败');
    }
  };

  const columns = [
    {
      title: '文档',
      dataIndex: 'document_title',
      key: 'document_title',
      render: (title: string, record: any) => (
        <a onClick={() => navigate(`/workspace/${wsId}/doc/${record.document_id}`)}>{title}</a>
      ),
    },
    {
      title: '提交人',
      dataIndex: 'submitter_name',
      key: 'submitter_name',
    },
    {
      title: '版本',
      dataIndex: 'version_number',
      key: 'version_number',
      render: (v: number) => `v${v}`,
    },
    {
      title: '提交时间',
      dataIndex: 'created_at',
      key: 'created_at',
      render: (t: string) => dayjs(t).format('YYYY-MM-DD HH:mm'),
    },
    {
      title: '备注',
      dataIndex: 'comment',
      key: 'comment',
      ellipsis: true,
    },
    {
      title: '操作',
      key: 'actions',
      render: (_: any, record: any) => (
        <Space>
          <Button size="small" icon={<EyeOutlined />} onClick={() => navigate(`/workspace/${wsId}/doc/${record.document_id}`)}>
            查看
          </Button>
          <Button size="small" type="primary" icon={<CheckOutlined />} onClick={() => handleAction(record.id, 'approve')}>
            通过
          </Button>
          <Button size="small" danger icon={<CloseOutlined />} onClick={() => handleAction(record.id, 'reject')}>
            拒绝
          </Button>
        </Space>
      ),
    },
  ];

  return (
    <div style={{ padding: 24 }}>
      <Card title="待审核文档">
        <Table columns={columns} dataSource={reviews} rowKey="id" loading={loading} />
      </Card>
    </div>
  );
}
