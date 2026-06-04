import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Card, Button, Tag, Space, Typography, Divider, Spin, message, Descriptions, List, Input, Drawer, Modal, Dropdown } from 'antd';
import { EditOutlined, HistoryOutlined, CommentOutlined, DownloadOutlined, LockOutlined, CheckOutlined, CloseOutlined, SendOutlined, StarOutlined, StarFilled, TeamOutlined } from '@ant-design/icons';
import api from '../../api';
import dayjs from 'dayjs';
import { useAuthStore } from '../../store/authStore';

const { Title, Paragraph } = Typography;
const { TextArea } = Input;

export default function DocumentDetail() {
  const { wsId, docId } = useParams();
  const navigate = useNavigate();
  const { user } = useAuthStore();
  const [doc, setDoc] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [comments, setComments] = useState<any[]>([]);
  const [versions, setVersions] = useState<any[]>([]);
  const [reviews, setReviews] = useState<any[]>([]);
  const [showVersions, setShowVersions] = useState(false);
  const [showReviews, setShowReviews] = useState(false);
  const [commentText, setCommentText] = useState('');
  const [reviewComment, setReviewComment] = useState('');
  const [showReviewModal, setShowReviewModal] = useState(false);
  const [reviewAction, setReviewAction] = useState<string>('');
  const [pendingReviewId, setPendingReviewId] = useState<string | null>(null);
  const [isFavorited, setIsFavorited] = useState(false);

  useEffect(() => {
    loadDoc();
    loadComments();
    checkFavorite();
  }, [docId]);

  const loadDoc = async () => {
    try {
      const res = await api.get(`/documents/${docId}`);
      setDoc(res.data);
      loadReviews();
    } catch (err: any) {
      message.error('文档加载失败');
    } finally {
      setLoading(false);
    }
  };

  const loadComments = async () => {
    try {
      const res = await api.get(`/documents/${docId}/comments`);
      setComments(res.data);
    } catch {}
  };

  const loadReviews = async () => {
    try {
      const res = await api.get(`/reviews/documents/${docId}/reviews`);
      setReviews(res.data);
      const pending = res.data.find((r: any) => r.status === 'pending');
      setPendingReviewId(pending?.id || null);
    } catch {}
  };

  const loadVersions = async () => {
    try {
      const res = await api.get(`/documents/${docId}/versions`);
      setVersions(res.data);
      setShowVersions(true);
    } catch {}
  };

  const handleEdit = async () => {
    try {
      await api.post(`/documents/${docId}/lock`);
      navigate(`/workspace/${wsId}/doc/${docId}/edit`);
    } catch (err: any) {
      message.error(err.response?.data?.detail || '无法获取编辑锁');
    }
  };

  const handleComment = async () => {
    if (!commentText.trim()) return;
    try {
      await api.post(`/documents/${docId}/comments`, { content: commentText });
      setCommentText('');
      loadComments();
      message.success('评论已发送');
    } catch (err: any) {
      message.error('评论发送失败');
    }
  };

  const handleRollback = async (versionNumber: number) => {
    try {
      await api.post(`/documents/${docId}/rollback/${versionNumber}`);
      message.success('回滚成功');
      loadDoc();
      setShowVersions(false);
    } catch (err: any) {
      message.error('回滚失败');
    }
  };

  const checkFavorite = async () => {
    try {
      const res = await api.get(`/favorites/check/${docId}`);
      setIsFavorited(res.data.is_favorited);
    } catch {}
  };

  const toggleFavorite = async () => {
    try {
      if (isFavorited) {
        await api.delete(`/favorites/${docId}`);
        setIsFavorited(false);
        message.success('已取消收藏');
      } else {
        await api.post('/favorites', { document_id: docId });
        setIsFavorited(true);
        message.success('已收藏');
      }
    } catch (err: any) {
      message.error(err.response?.data?.detail || '操作失败');
    }
  };

  const handleSubmitReview = async () => {
    try {
      await api.post(`/reviews/documents/${docId}/submit-review`, { comment: reviewComment || null });
      message.success('已提交审核');
      setReviewComment('');
      loadDoc();
    } catch (err: any) {
      message.error(err.response?.data?.detail || '提交审核失败');
    }
  };

  const handleReviewAction = async () => {
    if (!pendingReviewId || !reviewAction) return;
    try {
      await api.post(`/reviews/${pendingReviewId}/${reviewAction}`, { comment: reviewComment || null });
      message.success('审核操作完成');
      setShowReviewModal(false);
      setReviewComment('');
      loadDoc();
    } catch (err: any) {
      message.error(err.response?.data?.detail || '操作失败');
    }
  };

  const handlePublish = async () => {
    try {
      await api.post(`/reviews/documents/${docId}/publish`);
      message.success('文档已发布');
      loadDoc();
    } catch (err: any) {
      message.error(err.response?.data?.detail || '发布失败');
    }
  };

  const handleExport = async (format: string) => {
    try {
      const res = await api.get(`/export-import/documents/${docId}/export`, {
        params: { format },
        responseType: 'blob',
      });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${doc.title}.${format === 'md' ? 'md' : 'html'}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      message.error('导出失败');
    }
  };

  const statusMap: Record<string, { color: string; text: string }> = {
    draft: { color: 'default', text: '草稿' },
    pending_review: { color: 'processing', text: '审核中' },
    approved: { color: 'blue', text: '已通过' },
    rejected: { color: 'red', text: '已拒绝' },
    published: { color: 'green', text: '已发布' },
  };

  const canSubmitReview = doc && (doc.status === 'draft' || doc.status === 'rejected') && doc.author_id === user?.id;
  const canReview = pendingReviewId && doc?.author_id !== user?.id;
  const canPublish = doc?.status === 'approved';

  if (loading) return <Spin style={{ display: 'block', margin: '100px auto' }} />;
  if (!doc) return <div style={{ padding: 24 }}>文档不存在</div>;

  const statusInfo = statusMap[doc.status] || { color: 'default', text: doc.status };

  return (
    <div style={{ padding: 24, maxWidth: 900, margin: '0 auto' }}>
      <Card
        title={
          <Space>
            <Title level={4} style={{ margin: 0 }}>{doc.title}</Title>
            <Tag color={statusInfo.color}>{statusInfo.text}</Tag>
          </Space>
        }
        extra={
          <Space>
            <Button
              icon={isFavorited ? <StarFilled style={{ color: '#faad14' }} /> : <StarOutlined />}
              onClick={toggleFavorite}
            >
              {isFavorited ? '已收藏' : '收藏'}
            </Button>
            {doc.lock_info && (
              <Tag icon={<LockOutlined />} color="orange">{doc.lock_info.username} 编辑中</Tag>
            )}
            {canSubmitReview && (
              <Button icon={<SendOutlined />} onClick={handleSubmitReview}>提交审核</Button>
            )}
            {canReview && (
              <>
                <Button type="primary" icon={<CheckOutlined />} onClick={() => { setReviewAction('approve'); setShowReviewModal(true); }}>
                  通过
                </Button>
                <Button danger icon={<CloseOutlined />} onClick={() => { setReviewAction('reject'); setShowReviewModal(true); }}>
                  拒绝
                </Button>
              </>
            )}
            {canPublish && (
              <Button type="primary" onClick={handlePublish}>发布</Button>
            )}
            <Dropdown menu={{ items: [
              { key: 'md', label: '导出 Markdown', onClick: () => handleExport('md') },
              { key: 'html', label: '导出 HTML', onClick: () => handleExport('html') },
            ]}}>
              <Button icon={<DownloadOutlined />}>导出</Button>
            </Dropdown>
            <Button icon={<HistoryOutlined />} onClick={loadVersions}>版本历史</Button>
            <Button onClick={() => setShowReviews(true)}>审核记录</Button>
            <Button type="primary" icon={<EditOutlined />} onClick={handleEdit} disabled={!!doc.lock_info}>
              编辑
            </Button>
            <Button icon={<TeamOutlined />} onClick={() => navigate(`/workspace/${wsId}/doc/${docId}/collab`)}>
              协同编辑
            </Button>
          </Space>
        }
      >
        <Descriptions size="small" column={3} style={{ marginBottom: 16 }}>
          <Descriptions.Item label="版本">v{doc.current_version}</Descriptions.Item>
          <Descriptions.Item label="浏览">{doc.view_count}</Descriptions.Item>
          <Descriptions.Item label="更新时间">{dayjs(doc.updated_at).format('YYYY-MM-DD HH:mm')}</Descriptions.Item>
        </Descriptions>
        {doc.tags?.length > 0 && (
          <div style={{ marginBottom: 16 }}>
            {doc.tags.map((t: any) => <Tag key={t.id} color={t.color}>{t.name}</Tag>)}
          </div>
        )}
        <Divider />
        <div
          className="markdown-body"
          style={{ minHeight: 200 }}
          dangerouslySetInnerHTML={{ __html: doc.content || '<p style="color:#999">暂无内容</p>' }}
        />
      </Card>

      <Card title="评论" style={{ marginTop: 16 }}>
        <List
          dataSource={comments}
          locale={{ emptyText: '暂无评论' }}
          renderItem={(item: any) => (
            <List.Item>
              <List.Item.Meta
                title={<span>{item.author_name} <small style={{ color: '#999' }}>{dayjs(item.created_at).format('MM-DD HH:mm')}</small></span>}
                description={item.content}
              />
            </List.Item>
          )}
        />
        <div style={{ marginTop: 16, display: 'flex', gap: 8 }}>
          <Input.TextArea
            value={commentText}
            onChange={(e) => setCommentText(e.target.value)}
            placeholder="写下你的评论..."
            rows={2}
            style={{ flex: 1 }}
          />
          <Button type="primary" onClick={handleComment} icon={<CommentOutlined />}>发送</Button>
        </div>
      </Card>

      <Drawer title="版本历史" open={showVersions} onClose={() => setShowVersions(false)} width={500}>
        <List
          dataSource={versions}
          renderItem={(v: any) => (
            <List.Item actions={[<Button size="small" onClick={() => handleRollback(v.version_number)}>回滚</Button>]}>
              <List.Item.Meta
                title={`v${v.version_number} - ${v.change_summary || '无描述'}`}
                description={`${v.author_name || '未知'} · ${dayjs(v.created_at).format('YYYY-MM-DD HH:mm')}`}
              />
            </List.Item>
          )}
        />
      </Drawer>

      <Drawer title="审核记录" open={showReviews} onClose={() => setShowReviews(false)} width={500}>
        <List
          dataSource={reviews}
          locale={{ emptyText: '暂无审核记录' }}
          renderItem={(r: any) => (
            <List.Item>
              <List.Item.Meta
                title={
                  <Space>
                    <Tag color={r.status === 'approved' ? 'green' : r.status === 'rejected' ? 'red' : r.status === 'pending' ? 'blue' : 'orange'}>
                      {r.status === 'approved' ? '通过' : r.status === 'rejected' ? '拒绝' : r.status === 'pending' ? '待审核' : '需修改'}
                    </Tag>
                    <span>v{r.version_number}</span>
                  </Space>
                }
                description={
                  <div>
                    <div>提交人: {r.submitter_name} · {dayjs(r.created_at).format('YYYY-MM-DD HH:mm')}</div>
                    {r.reviewer_name && <div>审核人: {r.reviewer_name} · {dayjs(r.resolved_at).format('YYYY-MM-DD HH:mm')}</div>}
                    {r.comment && <div style={{ marginTop: 4, color: '#666' }}>备注: {r.comment}</div>}
                  </div>
                }
              />
            </List.Item>
          )}
        />
      </Drawer>

      <Modal
        title={reviewAction === 'approve' ? '通过审核' : '拒绝审核'}
        open={showReviewModal}
        onCancel={() => { setShowReviewModal(false); setReviewComment(''); }}
        onOk={handleReviewAction}
        okText="确认"
        cancelText="取消"
      >
        <TextArea
          value={reviewComment}
          onChange={(e) => setReviewComment(e.target.value)}
          placeholder="审核意见（可选）"
          rows={3}
        />
      </Modal>
    </div>
  );
}
