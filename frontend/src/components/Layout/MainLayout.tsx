import { useState, useEffect } from 'react';
import { Outlet, useNavigate, useLocation } from 'react-router-dom';
import { Layout, Menu, Avatar, Dropdown, Badge, Space, Typography, message } from 'antd';
import {
  HomeOutlined, FileTextOutlined, SearchOutlined,
  BellOutlined, UserOutlined, SettingOutlined,
  LogoutOutlined, TeamOutlined, AuditOutlined,
  ApartmentOutlined, ExportOutlined, StarOutlined, FireOutlined, QuestionCircleOutlined,
} from '@ant-design/icons';
import { useAuthStore } from '../../store/authStore';
import api from '../../api';

const { Header, Sider, Content } = Layout;
const { Text } = Typography;

export default function MainLayout() {
  const navigate = useNavigate();
  const location = useLocation();
  const { user, logout } = useAuthStore();
  const [collapsed, setCollapsed] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);

  useEffect(() => {
    loadUnreadCount();
    const timer = setInterval(loadUnreadCount, 30000);
    return () => clearInterval(timer);
  }, []);

  const loadUnreadCount = async () => {
    try {
      const res = await api.get('/notifications/unread-count');
      setUnreadCount(res.data.count);
    } catch {}
  };

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  const menuItems = [
    { key: '/', icon: <HomeOutlined />, label: '首页' },
    { key: '/personal', icon: <StarOutlined />, label: '个人中心' },
    { key: 'rankings', icon: <FireOutlined />, label: '热度排行' },
    { key: 'qa', icon: <QuestionCircleOutlined />, label: '问答社区' },
    { key: 'reviews', icon: <AuditOutlined />, label: '审核队列' },
    { key: 'graph', icon: <ApartmentOutlined />, label: '知识图谱' },
    { key: 'export-import', icon: <ExportOutlined />, label: '导出导入' },
    { key: '/admin/stats', icon: <SettingOutlined />, label: '系统管理', hidden: !user?.is_superadmin },
    { key: '/admin/users', icon: <TeamOutlined />, label: '用户管理', hidden: !user?.is_superadmin },
  ].filter((item) => !item.hidden);

  const userMenuItems = [
    { key: 'profile', icon: <UserOutlined />, label: '个人信息' },
    { key: 'logout', icon: <LogoutOutlined />, label: '退出登录' },
  ];

  const currentWsId = location.pathname.match(/\/workspace\/([^/]+)/)?.[1];

  const handleMenuClick = (key: string) => {
    if (key.startsWith('/')) {
      navigate(key);
    } else if (currentWsId) {
      navigate(`/workspace/${currentWsId}/${key}`);
    } else {
      message.info('请先选择一个工作空间');
    }
  };

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Sider collapsible collapsed={collapsed} onCollapse={setCollapsed}>
        <div style={{ height: 32, margin: 16, color: '#fff', fontSize: 18, textAlign: 'center', fontWeight: 'bold' }}>
          {collapsed ? 'KB' : '团队知识库'}
        </div>
        <Menu
          theme="dark"
          mode="inline"
          selectedKeys={[location.pathname]}
          items={menuItems}
          onClick={({ key }) => handleMenuClick(key)}
        />
      </Sider>
      <Layout>
        <Header style={{ background: '#fff', padding: '0 24px', display: 'flex', justifyContent: 'flex-end', alignItems: 'center' }}>
          <Space size={16}>
            <Badge count={unreadCount} size="small">
              <BellOutlined style={{ fontSize: 18, cursor: 'pointer' }} />
            </Badge>
            <Dropdown
              menu={{
                items: userMenuItems,
                onClick: ({ key }) => {
                  if (key === 'logout') handleLogout();
                },
              }}
            >
              <Space style={{ cursor: 'pointer' }}>
                <Avatar icon={<UserOutlined />} size="small" />
                <Text>{user?.display_name}</Text>
              </Space>
            </Dropdown>
          </Space>
        </Header>
        <Content style={{ margin: 0, background: '#f5f5f5', minHeight: 'calc(100vh - 64px)', overflow: 'auto' }}>
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  );
}
