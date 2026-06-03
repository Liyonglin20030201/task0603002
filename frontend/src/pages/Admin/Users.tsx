import { useState, useEffect } from 'react';
import { Table, Button, Tag, Space, message, Card } from 'antd';
import { CheckCircleOutlined, StopOutlined } from '@ant-design/icons';
import api from '../../api';
import dayjs from 'dayjs';

export default function AdminUsers() {
  const [users, setUsers] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => { loadUsers(); }, []);

  const loadUsers = async () => {
    setLoading(true);
    try {
      const res = await api.get('/admin/users');
      setUsers(res.data);
    } catch (err: any) {
      message.error('加载用户列表失败');
    } finally {
      setLoading(false);
    }
  };

  const toggleStatus = async (userId: string) => {
    try {
      await api.put(`/admin/users/${userId}/status`);
      loadUsers();
      message.success('操作成功');
    } catch {}
  };

  const toggleAdmin = async (userId: string) => {
    try {
      await api.put(`/admin/users/${userId}/superadmin`);
      loadUsers();
      message.success('操作成功');
    } catch {}
  };

  const columns = [
    { title: '用户名', dataIndex: 'username', key: 'username' },
    { title: '显示名', dataIndex: 'display_name', key: 'display_name' },
    { title: '邮箱', dataIndex: 'email', key: 'email' },
    {
      title: '状态', dataIndex: 'is_active', key: 'is_active',
      render: (active: boolean) => active
        ? <Tag icon={<CheckCircleOutlined />} color="success">正常</Tag>
        : <Tag icon={<StopOutlined />} color="error">禁用</Tag>,
    },
    {
      title: '角色', dataIndex: 'is_superadmin', key: 'is_superadmin',
      render: (admin: boolean) => admin ? <Tag color="gold">超级管理员</Tag> : <Tag>普通用户</Tag>,
    },
    {
      title: '注册时间', dataIndex: 'created_at', key: 'created_at',
      render: (t: string) => dayjs(t).format('YYYY-MM-DD'),
    },
    {
      title: '操作', key: 'action',
      render: (_: any, record: any) => (
        <Space>
          <Button size="small" onClick={() => toggleStatus(record.id)}>
            {record.is_active ? '禁用' : '启用'}
          </Button>
          <Button size="small" onClick={() => toggleAdmin(record.id)}>
            {record.is_superadmin ? '取消管理员' : '设为管理员'}
          </Button>
        </Space>
      ),
    },
  ];

  return (
    <div style={{ padding: 24 }}>
      <Card title="用户管理">
        <Table columns={columns} dataSource={users} rowKey="id" loading={loading} />
      </Card>
    </div>
  );
}
