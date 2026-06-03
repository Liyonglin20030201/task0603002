import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Card, Button, Tag, Space, Typography, Divider, Spin, message, Descriptions, List, Input, Drawer } from 'antd';
import { EditOutlined, HistoryOutlined, CommentOutlined, DownloadOutlined, LockOutlined } from '@ant-design/icons';
import api from '../../api';
import dayjs from 'dayjs';

const { Title, Paragraph } = Typography;

export default function DocumentDetail() {
  const { wsId, docId } = useParams();
  const navigate = useNavigate();
  const [doc, setDoc] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [comments, setComments] = useState<any[]>([]);
  const [versions, setVersions] = useState<any[]>([]);
  const [showVersions, setShowVersions] = useState(false);
  const [commentText, setCommentText] = useState('');

  useEffect(() => {
    loadDoc();
    loadComments();
  }, [docId]);

  const loadDoc = async () => {
    try {
      const res = await api.get(`/documents/${docId}`);
      setDoc(res.data);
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

  if (loading) return <Spin style={{ display: 'block', margin: '100px auto' }} />;
  if (!doc) return <div style={{ padding: 24 }}>文档不存在</div>;

  return (
    <div style={{ padding: 24, maxWidth: 900, margin: '0 auto' }}>
      <Card
        title={
          <Space>
            <Title level={4} style={{ margin: 0 }}>{doc.title}</Title>
            <Tag color={doc.status === 'published' ? 'green' : 'default'}>{doc.status === 'published' ? '已发布' : '草稿'}</Tag>
          </Space>
        }
        extra={
          <Space>
            {doc.lock_info && (
              <Tag icon={<LockOutlined />} color="orange">{doc.lock_info.username} 编辑中</Tag>
            )}
            <Button icon={<HistoryOutlined />} onClick={loadVersions}>版本历史</Button>
            <Button type="primary" icon={<EditOutlined />} onClick={handleEdit} disabled={!!doc.lock_info}>
              编辑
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

      <Drawer
        title="版本历史"
        open={showVersions}
        onClose={() => setShowVersions(false)}
        width={500}
      >
        <List
          dataSource={versions}
          renderItem={(v: any) => (
            <List.Item
              actions={[
                <Button size="small" onClick={() => handleRollback(v.version_number)}>回滚</Button>
              ]}
            >
              <List.Item.Meta
                title={`v${v.version_number} - ${v.change_summary || '无描述'}`}
                description={`${v.author_name || '未知'} · ${dayjs(v.created_at).format('YYYY-MM-DD HH:mm')}`}
              />
            </List.Item>
          )}
        />
      </Drawer>
    </div>
  );
}
