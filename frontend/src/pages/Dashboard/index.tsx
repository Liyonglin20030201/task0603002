import { useState, useEffect } from 'react';
import { Card, Row, Col, Statistic, List, Button, Modal, Form, Input, message } from 'antd';
import { PlusOutlined, FileTextOutlined, TeamOutlined, FolderOutlined } from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';
import api from '../../api';
import { useAuthStore } from '../../store/authStore';

interface Workspace {
  id: string;
  name: string;
  description?: string;
  created_at: string;
}

export default function Dashboard() {
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [showCreate, setShowCreate] = useState(false);
  const [form] = Form.useForm();
  const navigate = useNavigate();
  const user = useAuthStore((s) => s.user);

  useEffect(() => {
    loadWorkspaces();
  }, []);

  const loadWorkspaces = async () => {
    try {
      const res = await api.get('/workspaces');
      setWorkspaces(res.data);
    } catch {}
  };

  const handleCreate = async (values: { name: string; description?: string }) => {
    try {
      await api.post('/workspaces', values);
      message.success('创建成功');
      setShowCreate(false);
      form.resetFields();
      loadWorkspaces();
    } catch (err: any) {
      message.error(err.response?.data?.detail || '创建失败');
    }
  };

  return (
    <div style={{ padding: 24 }}>
      <Row gutter={16} style={{ marginBottom: 24 }}>
        <Col span={8}>
          <Card>
            <Statistic title="工作空间" value={workspaces.length} prefix={<FolderOutlined />} />
          </Card>
        </Col>
        <Col span={8}>
          <Card>
            <Statistic title="欢迎" value={user?.display_name || ''} prefix={<TeamOutlined />} />
          </Card>
        </Col>
        <Col span={8}>
          <Card>
            <Statistic title="文档" value="-" prefix={<FileTextOutlined />} />
          </Card>
        </Col>
      </Row>

      <Card
        title="我的工作空间"
        extra={<Button type="primary" icon={<PlusOutlined />} onClick={() => setShowCreate(true)}>新建</Button>}
      >
        <List
          dataSource={workspaces}
          renderItem={(ws) => (
            <List.Item
              actions={[<a onClick={() => navigate(`/workspace/${ws.id}/docs`)}>进入</a>]}
            >
              <List.Item.Meta title={ws.name} description={ws.description || '暂无描述'} />
            </List.Item>
          )}
          locale={{ emptyText: '暂无工作空间，点击右上角新建' }}
        />
      </Card>

      <Modal
        title="新建工作空间"
        open={showCreate}
        onCancel={() => setShowCreate(false)}
        onOk={() => form.submit()}
      >
        <Form form={form} onFinish={handleCreate} layout="vertical">
          <Form.Item name="name" label="名称" rules={[{ required: true, message: '请输入名称' }]}>
            <Input placeholder="工作空间名称" />
          </Form.Item>
          <Form.Item name="description" label="描述">
            <Input.TextArea placeholder="简要描述" rows={3} />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
