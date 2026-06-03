import { useState, useEffect } from 'react';
import { useParams } from 'react-router-dom';
import { Spin, Button, Alert, Card } from 'antd';
import { DownloadOutlined } from '@ant-design/icons';
import api from '../../api';

export default function FilePreview() {
  const { fileId } = useParams();
  const [fileInfo, setFileInfo] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    loadFile();
  }, [fileId]);

  const loadFile = async () => {
    try {
      const res = await api.get(`/files/${fileId}`);
      setFileInfo(res.data);
    } catch {
      setError('文件信息加载失败');
    } finally {
      setLoading(false);
    }
  };

  const renderPreview = () => {
    if (!fileInfo) return null;

    const ext = fileInfo.file_extension?.toLowerCase();
    const previewUrl = `/api/v1/files/${fileId}/preview`;

    if (ext === 'pdf') {
      return (
        <iframe
          src={previewUrl}
          style={{ width: '100%', height: 'calc(100vh - 200px)', border: 'none' }}
          title="PDF 预览"
        />
      );
    }

    if (['png', 'jpg', 'jpeg', 'gif'].includes(ext || '')) {
      return <img src={previewUrl} alt={fileInfo.original_name} style={{ maxWidth: '100%' }} />;
    }

    if (['docx', 'pptx'].includes(ext || '')) {
      return (
        <div style={{ textAlign: 'center', padding: '60px 0' }}>
          <Alert
            message="该文件类型需要下载后查看"
            description="Word 和 PPT 文件暂不支持在线预览，请下载到本地打开"
            type="info"
            showIcon
          />
          <Button
            type="primary"
            icon={<DownloadOutlined />}
            size="large"
            style={{ marginTop: 24 }}
            href={`/api/v1/files/${fileId}/download`}
          >
            下载文件
          </Button>
        </div>
      );
    }

    return <PreviewFallback fileId={fileId!} fileName={fileInfo.original_name} />;
  };

  if (loading) return <Spin style={{ display: 'block', margin: '100px auto' }} />;

  return (
    <div style={{ padding: 24 }}>
      <Card title={fileInfo?.original_name || '文件预览'} extra={
        <Button icon={<DownloadOutlined />} href={`/api/v1/files/${fileId}/download`}>下载</Button>
      }>
        {error ? (
          <PreviewFallback fileId={fileId!} fileName="未知文件" errorMsg={error} />
        ) : (
          renderPreview()
        )}
      </Card>
    </div>
  );
}

function PreviewFallback({ fileId, fileName, errorMsg }: { fileId: string; fileName: string; errorMsg?: string }) {
  return (
    <div style={{ textAlign: 'center', padding: '60px 0' }}>
      <Alert
        message="预览失败"
        description={errorMsg || `文件 "${fileName}" 无法预览，请下载后查看`}
        type="warning"
        showIcon
      />
      <Button
        type="primary"
        icon={<DownloadOutlined />}
        size="large"
        style={{ marginTop: 24 }}
        href={`/api/v1/files/${fileId}/download`}
      >
        下载文件
      </Button>
    </div>
  );
}
