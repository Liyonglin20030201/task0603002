import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Card, List, Tag, Space, Button, Tabs, Input, Empty, Spin } from 'antd';
import { QuestionCircleOutlined, CheckCircleOutlined, LikeOutlined, EyeOutlined, PlusOutlined } from '@ant-design/icons';
import api from '../../api';
import dayjs from 'dayjs';

export default function QAList() {
  const { wsId } = useParams();
  const navigate = useNavigate();
  const [questions, setQuestions] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [status, setStatus] = useState<string | undefined>(undefined);
  const [searchText, setSearchText] = useState('');

  useEffect(() => {
    loadQuestions();
  }, [wsId, status]);

  const loadQuestions = async () => {
    if (!wsId) return;
    setLoading(true);
    try {
      const params: any = { workspace_id: wsId, page: 1, size: 50 };
      if (status) params.status = status;
      const res = await api.get('/qa/questions', { params });
      setQuestions(res.data);
    } catch {}
    setLoading(false);
  };

  const handleSearch = async () => {
    if (!searchText.trim() || !wsId) return;
    setLoading(true);
    try {
      const res = await api.get('/qa/search', { params: { q: searchText, workspace_id: wsId } });
      setQuestions(res.data);
    } catch {}
    setLoading(false);
  };

  const statusColor = (s: string) => {
    if (s === 'open') return 'processing';
    if (s === 'answered') return 'success';
    return 'default';
  };

  const statusText = (s: string) => {
    if (s === 'open') return '待解答';
    if (s === 'answered') return '已回答';
    return '已关闭';
  };

  return (
    <div style={{ padding: 24 }}>
      <Card
        title={<Space><QuestionCircleOutlined /> 问答社区</Space>}
        extra={
          <Button type="primary" icon={<PlusOutlined />} onClick={() => navigate(`/workspace/${wsId}/qa/ask`)}>
            提问
          </Button>
        }
      >
        <Space style={{ marginBottom: 16, width: '100%' }} direction="vertical">
          <Input.Search
            placeholder="搜索问题..."
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
            onSearch={handleSearch}
            allowClear
            onClear={loadQuestions}
          />
        </Space>

        <Tabs
          onChange={(key) => setStatus(key === 'all' ? undefined : key)}
          items={[
            { key: 'all', label: '全部' },
            { key: 'open', label: '待解答' },
            { key: 'answered', label: '已回答' },
          ]}
        />

        <Spin spinning={loading}>
          {questions.length === 0 ? (
            <Empty description="暂无问题" />
          ) : (
            <List
              dataSource={questions}
              renderItem={(item: any) => (
                <List.Item
                  style={{ cursor: 'pointer' }}
                  onClick={() => navigate(`/workspace/${wsId}/qa/${item.id}`)}
                  actions={[
                    <Space><EyeOutlined />{item.view_count}</Space>,
                    <Space><LikeOutlined />{item.upvote_count}</Space>,
                    <Space><QuestionCircleOutlined />{item.answer_count} 回答</Space>,
                  ]}
                >
                  <List.Item.Meta
                    title={
                      <Space>
                        <Tag color={statusColor(item.status)}>{statusText(item.status)}</Tag>
                        {item.has_best_answer && <CheckCircleOutlined style={{ color: '#52c41a' }} />}
                        <span>{item.title}</span>
                      </Space>
                    }
                    description={
                      <span>{item.author_name || '匿名'} · {dayjs(item.created_at).format('YYYY-MM-DD HH:mm')}</span>
                    }
                  />
                </List.Item>
              )}
            />
          )}
        </Spin>
      </Card>
    </div>
  );
}
