import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Table, Tag, Button, Space, Card, message, Modal, Input } from 'antd';
import { CheckOutlined, CloseOutlined, EyeOutlined, EditOutlined } from '@ant-design/icons';
import api from '../../api';
import dayjs from 'dayjs';

const { TextArea } = Input;

export default function ReviewQueue() {
  const { wsId } = useParams<{ wsId: string }>();
  const navigate = useNavigate();
  const [reviews, setReviews] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [actionModal, setActionModal] = useState<{ visible: boolean; reviewId: string; action: string; title: string }>({
    visible: false, reviewId: '', action: '', title: '',
  });
  const [actionComment, setActionComment] = useState('');
  const [submitting, setSubmitting] = useState(false);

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

  const openActionModal = (reviewId: string, action: string) => {
    const titles: Record<string, string> = {
      approve: '通过审核',
      reject: '拒绝文档',
      'request-changes': '请求修改',
    };
    setActionModal({ visible: true, reviewId, action, title: titles[action] || '审核操作' });
    setActionComment('');
  };

  const handleSubmitAction = async () => {
    setSubmitting(true);
    try {
      await api.post(`/reviews/${actionModal.reviewId}/${actionModal.action}`, {
        comment: actionComment || null,
      });
      message.success('操作成功');
      setActionModal({ visible: false, reviewId: '', action: '', title: '' });
      setActionComment('');
      loadReviews();
    } catch (err: any) {
      message.error(err.response?.data?.detail || '操作失败');
    } finally {
      setSubmitting(false);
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
          <Button size="small" type="primary" icon={<CheckOutlined />} onClick={() => openActionModal(record.id, 'approve')}>
            通过
          </Button>
          <Button size="small" icon={<EditOutlined />} onClick={() => openActionModal(record.id, 'request-changes')}>
            请求修改
          </Button>
          <Button size="small" danger icon={<CloseOutlined />} onClick={() => openActionModal(record.id, 'reject')}>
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

      <Modal
        title={actionModal.title}
        open={actionModal.visible}
        onCancel={() => setActionModal({ visible: false, reviewId: '', action: '', title: '' })}
        onOk={handleSubmitAction}
        confirmLoading={submitting}
        okText="确认"
        cancelText="取消"
      >
        <div style={{ marginBottom: 8, color: '#666' }}>
          {actionModal.action === 'approve' && '请填写通过意见（可选）：'}
          {actionModal.action === 'reject' && '请填写拒绝原因：'}
          {actionModal.action === 'request-changes' && '请填写需要修改的内容：'}
        </div>
        <TextArea
          value={actionComment}
          onChange={(e) => setActionComment(e.target.value)}
          placeholder={actionModal.action === 'approve' ? '审核意见（可选）' : '请说明原因或修改建议...'}
          rows={4}
          autoFocus
        />
      </Modal>
    </div>
  );
}
