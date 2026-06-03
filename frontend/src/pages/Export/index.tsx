import { useState } from 'react';
import { useParams } from 'react-router-dom';
import { Card, Button, Upload, Select, Space, message, Alert, Descriptions, Progress } from 'antd';
import { DownloadOutlined, UploadOutlined, InboxOutlined } from '@ant-design/icons';
import api from '../../api';

const { Dragger } = Upload;

export default function ExportImport() {
  const { wsId } = useParams<{ wsId: string }>();
  const [exporting, setExporting] = useState(false);
  const [importing, setImporting] = useState(false);
  const [conflictStrategy, setConflictStrategy] = useState('skip');
  const [importResult, setImportResult] = useState<any>(null);

  const handleExportWorkspace = async () => {
    setExporting(true);
    try {
      const res = await api.post(`/export-import/workspaces/${wsId}/export`, null, {
        responseType: 'blob',
      });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement('a');
      a.href = url;
      const disposition = res.headers['content-disposition'];
      const filename = disposition?.match(/filename="(.+)"/)?.[1] || 'workspace_export.zip';
      a.download = filename;
      a.click();
      URL.revokeObjectURL(url);
      message.success('导出成功');
    } catch {
      message.error('导出失败');
    } finally {
      setExporting(false);
    }
  };

  const handleImport = async (file: File) => {
    setImporting(true);
    setImportResult(null);
    const formData = new FormData();
    formData.append('file', file);

    try {
      const res = await api.post(
        `/export-import/workspaces/${wsId}/import?conflict_strategy=${conflictStrategy}`,
        formData,
        { headers: { 'Content-Type': 'multipart/form-data' } }
      );
      setImportResult(res.data);
      message.success('导入完成');
    } catch (err: any) {
      message.error(err.response?.data?.detail || '导入失败');
    } finally {
      setImporting(false);
    }
  };

  return (
    <div style={{ padding: 24 }}>
      <Card title="导出知识库" style={{ marginBottom: 24 }}>
        <p>将当前工作空间的所有文档、分类、标签导出为 ZIP 压缩包，用于备份或迁移。</p>
        <Button
          type="primary"
          icon={<DownloadOutlined />}
          loading={exporting}
          onClick={handleExportWorkspace}
          size="large"
        >
          导出工作空间
        </Button>
      </Card>

      <Card title="导入知识库">
        <Alert
          message="导入说明"
          description="请上传通过本系统导出的 ZIP 文件。导入会自动创建不存在的分类和标签。"
          type="info"
          showIcon
          style={{ marginBottom: 16 }}
        />

        <Space style={{ marginBottom: 16 }}>
          <span>冲突策略:</span>
          <Select value={conflictStrategy} onChange={setConflictStrategy} style={{ width: 200 }}>
            <Select.Option value="skip">跳过 - 不导入同名文档</Select.Option>
            <Select.Option value="overwrite">覆盖 - 用导入内容替换</Select.Option>
            <Select.Option value="rename">重命名 - 添加后缀导入</Select.Option>
          </Select>
        </Space>

        <Dragger
          accept=".zip"
          maxCount={1}
          showUploadList={false}
          disabled={importing}
          beforeUpload={(file) => {
            handleImport(file);
            return false;
          }}
        >
          <p className="ant-upload-drag-icon"><InboxOutlined /></p>
          <p className="ant-upload-text">点击或拖拽 ZIP 文件到此区域</p>
          <p className="ant-upload-hint">仅支持通过本系统导出的 ZIP 格式文件，最大 100MB</p>
        </Dragger>

        {importing && <Progress percent={99} status="active" style={{ marginTop: 16 }} />}

        {importResult && (
          <Card size="small" style={{ marginTop: 16 }}>
            <Descriptions column={3} size="small">
              <Descriptions.Item label="总数">{importResult.total}</Descriptions.Item>
              <Descriptions.Item label="已导入">{importResult.imported}</Descriptions.Item>
              <Descriptions.Item label="已跳过">{importResult.skipped}</Descriptions.Item>
            </Descriptions>
            {importResult.errors?.length > 0 && (
              <Alert
                type="warning"
                message="部分导入失败"
                description={importResult.errors.join('\n')}
                style={{ marginTop: 8 }}
              />
            )}
          </Card>
        )}
      </Card>
    </div>
  );
}
