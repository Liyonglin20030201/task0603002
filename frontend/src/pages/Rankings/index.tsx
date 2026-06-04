import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Card, Table, Tabs, Tag, Space, Statistic, Row, Col, Spin } from 'antd';
import { FireOutlined, EyeOutlined, CommentOutlined, StarOutlined, RiseOutlined } from '@ant-design/icons';
import api from '../../api';

export default function Rankings() {
  const { wsId } = useParams();
  const navigate = useNavigate();
  const [period, setPeriod] = useState('weekly');
  const [rankings, setRankings] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadRankings();
  }, [wsId, period]);

  const loadRankings = async () => {
    if (!wsId) return;
    setLoading(true);
    try {
      const res = await api.get('/popularity/rankings', { params: { workspace_id: wsId, period, limit: 30 } });
      setRankings(res.data);
    } catch {}
    setLoading(false);
  };

  const columns = [
    {
      title: '排名',
      dataIndex: 'rank',
      width: 60,
      render: (rank: number) => {
        if (rank <= 3) return <Tag color={rank === 1 ? 'gold' : rank === 2 ? 'silver' : 'bronze'}>{rank}</Tag>;
        return rank;
      },
    },
    {
      title: '文档',
      dataIndex: 'title',
      ellipsis: true,
      render: (title: string, record: any) => (
        <a onClick={() => navigate(`/workspace/${wsId}/doc/${record.document_id}`)}>{title}</a>
      ),
    },
    { title: '作者', dataIndex: 'author_name', width: 100 },
    {
      title: '浏览',
      dataIndex: 'view_count',
      width: 80,
      render: (v: number) => <Space><EyeOutlined />{v}</Space>,
    },
    {
      title: '评论',
      dataIndex: 'comment_count',
      width: 80,
      render: (v: number) => <Space><CommentOutlined />{v}</Space>,
    },
    {
      title: '收藏',
      dataIndex: 'favorite_count',
      width: 80,
      render: (v: number) => <Space><StarOutlined />{v}</Space>,
    },
    {
      title: '热度分',
      dataIndex: 'score',
      width: 100,
      render: (v: number) => <Tag color="red" icon={<FireOutlined />}>{v.toFixed(1)}</Tag>,
    },
  ];

  return (
    <div style={{ padding: 24 }}>
      <Card title={<Space><FireOutlined style={{ color: '#ff4d4f' }} /> 热度排行榜</Space>}>
        {rankings && (
          <Row gutter={16} style={{ marginBottom: 16 }}>
            <Col span={6}>
              <Statistic title="统计周期" value={`${rankings.start_date} ~ ${rankings.end_date}`} valueStyle={{ fontSize: 14 }} />
            </Col>
            <Col span={6}>
              <Statistic title="上榜文档" value={rankings.items?.length || 0} suffix="篇" />
            </Col>
          </Row>
        )}
        <Tabs
          activeKey={period}
          onChange={setPeriod}
          items={[
            { key: 'daily', label: '今日' },
            { key: 'weekly', label: '本周' },
            { key: 'monthly', label: '本月' },
          ]}
        />
        <Spin spinning={loading}>
          <Table
            dataSource={rankings?.items || []}
            columns={columns}
            rowKey="document_id"
            pagination={false}
          />
        </Spin>
      </Card>
    </div>
  );
}
