import { useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { Input, List, Card, Tag, Empty, Spin } from 'antd';
import { SearchOutlined } from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';
import api from '../../api';
import dayjs from 'dayjs';

export default function SearchPage() {
  const { wsId } = useParams();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const [query, setQuery] = useState(searchParams.get('q') || '');
  const [results, setResults] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);

  const handleSearch = async (value: string) => {
    if (!value.trim()) return;
    setLoading(true);
    setSearched(true);
    try {
      const res = await api.get('/search', { params: { q: value, workspace_id: wsId } });
      setResults(res.data.items || []);
    } catch {
      setResults([]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ padding: 24, maxWidth: 800, margin: '0 auto' }}>
      <Input.Search
        size="large"
        placeholder="搜索知识库..."
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        onSearch={handleSearch}
        enterButton={<><SearchOutlined /> 搜索</>}
        style={{ marginBottom: 24 }}
      />

      {loading ? (
        <Spin style={{ display: 'block', margin: '40px auto' }} />
      ) : searched && results.length === 0 ? (
        <Empty description="未找到相关文档" />
      ) : (
        <List
          dataSource={results}
          renderItem={(item: any) => (
            <Card
              style={{ marginBottom: 12, cursor: 'pointer' }}
              onClick={() => navigate(`/workspace/${wsId}/doc/${item.id}`)}
              hoverable
              size="small"
            >
              <Card.Meta
                title={item.title}
                description={
                  <div>
                    <div
                      dangerouslySetInnerHTML={{ __html: item.highlight }}
                      style={{ color: '#666', marginBottom: 8 }}
                    />
                    <span style={{ color: '#999', fontSize: 12 }}>
                      {item.author_name} · {dayjs(item.updated_at).format('YYYY-MM-DD')}
                    </span>
                  </div>
                }
              />
            </Card>
          )}
        />
      )}
    </div>
  );
}
