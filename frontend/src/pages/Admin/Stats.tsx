import { useState, useEffect } from 'react';
import { Card, Row, Col, Statistic, Spin } from 'antd';
import { UserOutlined, FileOutlined, FolderOutlined, CloudOutlined } from '@ant-design/icons';
import api from '../../api';

export default function AdminStats() {
  const [stats, setStats] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.get('/admin/stats').then((res) => {
      setStats(res.data);
    }).finally(() => setLoading(false));
  }, []);

  if (loading) return <Spin style={{ display: 'block', margin: '100px auto' }} />;

  return (
    <div style={{ padding: 24 }}>
      <Card title="系统统计">
        <Row gutter={16}>
          <Col span={6}>
            <Card>
              <Statistic title="用户数" value={stats?.user_count || 0} prefix={<UserOutlined />} />
            </Card>
          </Col>
          <Col span={6}>
            <Card>
              <Statistic title="工作空间" value={stats?.workspace_count || 0} prefix={<FolderOutlined />} />
            </Card>
          </Col>
          <Col span={6}>
            <Card>
              <Statistic title="文档数" value={stats?.document_count || 0} prefix={<FileOutlined />} />
            </Card>
          </Col>
          <Col span={6}>
            <Card>
              <Statistic title="存储使用 (MB)" value={stats?.total_storage_mb || 0} prefix={<CloudOutlined />} />
            </Card>
          </Col>
        </Row>
      </Card>
    </div>
  );
}
