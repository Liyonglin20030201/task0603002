import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Card, Tabs, List, Button, Tree, Modal, Form, Input, Space, Tag, Empty, message, Popconfirm } from 'antd';
import { StarOutlined, FileTextOutlined, FolderOutlined, FolderAddOutlined, DeleteOutlined, EditOutlined } from '@ant-design/icons';
import api from '../../api';
import dayjs from 'dayjs';

export default function PersonalCenter() {
  const navigate = useNavigate();
  const [favorites, setFavorites] = useState<any[]>([]);
  const [myDocs, setMyDocs] = useState<any[]>([]);
  const [folders, setFolders] = useState<any[]>([]);
  const [selectedFolder, setSelectedFolder] = useState<string | null>(null);
  const [showFolderModal, setShowFolderModal] = useState(false);
  const [editingFolder, setEditingFolder] = useState<any>(null);
  const [form] = Form.useForm();

  useEffect(() => {
    loadFolders();
    loadFavorites();
    loadMyDocs();
  }, []);

  useEffect(() => {
    loadFavorites();
  }, [selectedFolder]);

  const loadFolders = async () => {
    try {
      const res = await api.get('/favorites/folders');
      setFolders(res.data);
    } catch {}
  };

  const loadFavorites = async () => {
    try {
      const params: any = { page: 1, size: 50 };
      if (selectedFolder) params.folder_id = selectedFolder;
      const res = await api.get('/favorites', { params });
      setFavorites(res.data);
    } catch {}
  };

  const loadMyDocs = async () => {
    try {
      const res = await api.get('/favorites/my-documents', { params: { page: 1, size: 50 } });
      setMyDocs(res.data);
    } catch {}
  };

  const handleRemoveFavorite = async (documentId: string) => {
    try {
      await api.delete(`/favorites/${documentId}`);
      message.success('已取消收藏');
      loadFavorites();
    } catch {}
  };

  const handleCreateFolder = async () => {
    try {
      const values = await form.validateFields();
      if (editingFolder) {
        await api.put(`/favorites/folders/${editingFolder.id}`, values);
        message.success('文件夹已更新');
      } else {
        await api.post('/favorites/folders', values);
        message.success('文件夹已创建');
      }
      setShowFolderModal(false);
      setEditingFolder(null);
      form.resetFields();
      loadFolders();
    } catch {}
  };

  const handleDeleteFolder = async (folderId: string) => {
    try {
      await api.delete(`/favorites/folders/${folderId}`);
      message.success('文件夹已删除');
      if (selectedFolder === folderId) setSelectedFolder(null);
      loadFolders();
    } catch {}
  };

  const treeData = [
    {
      title: '全部收藏',
      key: 'all',
      icon: <StarOutlined />,
    },
    ...folders.map((f: any) => ({
      title: (
        <Space size={4}>
          <span>{f.name}</span>
          <Tag>{f.item_count}</Tag>
          <EditOutlined style={{ fontSize: 12 }} onClick={(e) => { e.stopPropagation(); setEditingFolder(f); form.setFieldsValue({ name: f.name }); setShowFolderModal(true); }} />
          <Popconfirm title="确定删除该文件夹?" onConfirm={() => handleDeleteFolder(f.id)}>
            <DeleteOutlined style={{ fontSize: 12, color: '#ff4d4f' }} onClick={(e) => e.stopPropagation()} />
          </Popconfirm>
        </Space>
      ),
      key: f.id,
      icon: <FolderOutlined />,
    })),
  ];

  const statusMap: Record<string, { color: string; text: string }> = {
    draft: { color: 'default', text: '草稿' },
    pending_review: { color: 'processing', text: '审核中' },
    approved: { color: 'blue', text: '已通过' },
    published: { color: 'green', text: '已发布' },
  };

  return (
    <div style={{ padding: 24 }}>
      <Card title="个人中心">
        <Tabs defaultActiveKey="favorites" items={[
          {
            key: 'favorites',
            label: <span><StarOutlined /> 我的收藏</span>,
            children: (
              <div style={{ display: 'flex', gap: 16 }}>
                <div style={{ width: 240 }}>
                  <Button
                    icon={<FolderAddOutlined />}
                    block
                    style={{ marginBottom: 8 }}
                    onClick={() => { setEditingFolder(null); form.resetFields(); setShowFolderModal(true); }}
                  >
                    新建文件夹
                  </Button>
                  <Tree
                    showIcon
                    treeData={treeData}
                    selectedKeys={[selectedFolder || 'all']}
                    onSelect={(keys) => {
                      const key = keys[0] as string;
                      setSelectedFolder(key === 'all' ? null : key);
                    }}
                  />
                </div>
                <div style={{ flex: 1 }}>
                  {favorites.length === 0 ? (
                    <Empty description="暂无收藏" />
                  ) : (
                    <List
                      dataSource={favorites}
                      renderItem={(item: any) => (
                        <List.Item
                          actions={[
                            <Button size="small" type="link" onClick={() => navigate(`/workspace/${item.document_workspace_id}/doc/${item.document_id}`)}>查看</Button>,
                            <Popconfirm title="取消收藏?" onConfirm={() => handleRemoveFavorite(item.document_id)}>
                              <Button size="small" type="link" danger>取消收藏</Button>
                            </Popconfirm>,
                          ]}
                        >
                          <List.Item.Meta
                            avatar={<FileTextOutlined style={{ fontSize: 20 }} />}
                            title={item.document_title}
                            description={`收藏于 ${dayjs(item.created_at).format('YYYY-MM-DD HH:mm')}`}
                          />
                        </List.Item>
                      )}
                    />
                  )}
                </div>
              </div>
            ),
          },
          {
            key: 'my-docs',
            label: <span><FileTextOutlined /> 我的文档</span>,
            children: (
              <List
                dataSource={myDocs}
                locale={{ emptyText: '暂无文档' }}
                renderItem={(item: any) => {
                  const s = statusMap[item.status] || { color: 'default', text: item.status };
                  return (
                    <List.Item
                      actions={[
                        <Button size="small" type="link" onClick={() => navigate(`/workspace/${item.workspace_id}/doc/${item.id}`)}>查看</Button>,
                      ]}
                    >
                      <List.Item.Meta
                        avatar={<FileTextOutlined style={{ fontSize: 20 }} />}
                        title={<Space>{item.title} <Tag color={s.color}>{s.text}</Tag></Space>}
                        description={`浏览 ${item.view_count} · 更新于 ${dayjs(item.updated_at).format('YYYY-MM-DD HH:mm')}`}
                      />
                    </List.Item>
                  );
                }}
              />
            ),
          },
        ]} />
      </Card>

      <Modal
        title={editingFolder ? '编辑文件夹' : '新建文件夹'}
        open={showFolderModal}
        onCancel={() => { setShowFolderModal(false); setEditingFolder(null); }}
        onOk={handleCreateFolder}
      >
        <Form form={form} layout="vertical">
          <Form.Item name="name" label="文件夹名称" rules={[{ required: true, message: '请输入名称' }]}>
            <Input placeholder="输入文件夹名称" maxLength={200} />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
