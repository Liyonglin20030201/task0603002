import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Card, Form, Input, Button, Select, Space, message } from 'antd';
import { ArrowLeftOutlined } from '@ant-design/icons';
import api from '../../api';

const { TextArea } = Input;

export default function AskQuestion() {
  const { wsId } = useParams();
  const navigate = useNavigate();
  const [form] = Form.useForm();
  const [documents, setDocuments] = useState<any[]>([]);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    loadDocuments();
  }, [wsId]);

  const loadDocuments = async () => {
    if (!wsId) return;
    try {
      const res = await api.get('/documents', { params: { workspace_id: wsId, page: 1, size: 100 } });
      setDocuments(res.data);
    } catch {}
  };

  const handleSubmit = async (values: any) => {
    setSubmitting(true);
    try {
      const res = await api.post('/qa/questions', {
        workspace_id: wsId,
        title: values.title,
        content: values.content,
        related_document_id: values.related_document_id || null,
        tags: values.tags || null,
      });
      message.success('问题已发布');
      navigate(`/workspace/${wsId}/qa/${res.data.id}`);
    } catch (err: any) {
      message.error(err.response?.data?.detail || '发布失败');
    }
    setSubmitting(false);
  };

  return (
    <div style={{ padding: 24, maxWidth: 800, margin: '0 auto' }}>
      <Button icon={<ArrowLeftOutlined />} type="link" onClick={() => navigate(`/workspace/${wsId}/qa`)}>
        返回列表
      </Button>

      <Card title="提出问题" style={{ marginTop: 8 }}>
        <Form form={form} layout="vertical" onFinish={handleSubmit}>
          <Form.Item
            name="title"
            label="问题标题"
            rules={[
              { required: true, message: '请输入标题' },
              { min: 5, message: '标题至少5个字符' },
            ]}
          >
            <Input placeholder="简洁地描述你的问题" maxLength={500} showCount />
          </Form.Item>

          <Form.Item
            name="content"
            label="问题描述"
            rules={[
              { required: true, message: '请输入详细描述' },
              { min: 10, message: '描述至少10个字符' },
            ]}
          >
            <TextArea
              placeholder="详细描述你遇到的问题、尝试过的方法、期望的结果..."
              rows={6}
              showCount
            />
          </Form.Item>

          <Form.Item name="related_document_id" label="关联文档（可选）">
            <Select
              placeholder="选择关联文档"
              allowClear
              showSearch
              optionFilterProp="label"
              options={documents.map((doc: any) => ({ label: doc.title, value: doc.id }))}
            />
          </Form.Item>

          <Form.Item name="tags" label="标签（可选）">
            <Input placeholder="多个标签用逗号分隔" />
          </Form.Item>

          <Form.Item>
            <Space>
              <Button type="primary" htmlType="submit" loading={submitting}>
                发布问题
              </Button>
              <Button onClick={() => navigate(`/workspace/${wsId}/qa`)}>取消</Button>
            </Space>
          </Form.Item>
        </Form>
      </Card>
    </div>
  );
}
