import { useState, useEffect, useRef } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Card, Spin, message, Select, Space, Tag, Empty } from 'antd';
import api from '../../api';

interface GraphData {
  nodes: { id: string; title: string; status: string; category_name?: string; tags: string[] }[];
  edges: { source: string; target: string; type: string; label?: string }[];
}

const COLORS: Record<string, string> = {
  draft: '#d9d9d9',
  pending_review: '#1890ff',
  approved: '#52c41a',
  rejected: '#ff4d4f',
  published: '#13c2c2',
};

const EDGE_COLORS: Record<string, string> = {
  shared_tag: '#faad14',
  same_category: '#722ed1',
  reference: '#1890ff',
  related: '#52c41a',
  depends_on: '#ff4d4f',
};

export default function KnowledgeGraph() {
  const { wsId } = useParams<{ wsId: string }>();
  const navigate = useNavigate();
  const containerRef = useRef<HTMLDivElement>(null);
  const graphRef = useRef<any>(null);
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<GraphData | null>(null);
  const [filterTypes, setFilterTypes] = useState<string[]>([]);

  useEffect(() => {
    loadGraph();
  }, [wsId]);

  useEffect(() => {
    if (data && containerRef.current) {
      renderGraph();
    }
    return () => {
      if (graphRef.current) {
        graphRef.current.destroy();
        graphRef.current = null;
      }
    };
  }, [data, filterTypes]);

  const loadGraph = async () => {
    setLoading(true);
    try {
      const params: any = { max_nodes: 200 };
      const res = await api.get(`/graph/workspaces/${wsId}`, { params });
      setData(res.data);
    } catch {
      message.error('加载知识图谱失败');
    } finally {
      setLoading(false);
    }
  };

  const renderGraph = async () => {
    if (!data || !containerRef.current) return;
    if (graphRef.current) {
      graphRef.current.destroy();
      graphRef.current = null;
    }

    try {
      const G6 = await import('@antv/g6');

      let edges = data.edges;
      if (filterTypes.length > 0) {
        edges = edges.filter((e) => filterTypes.includes(e.type));
      }

      const connectedNodeIds = new Set<string>();
      edges.forEach((e) => { connectedNodeIds.add(e.source); connectedNodeIds.add(e.target); });

      const nodes = filterTypes.length > 0
        ? data.nodes.filter((n) => connectedNodeIds.has(n.id))
        : data.nodes;

      const graphData = {
        nodes: nodes.map((n) => ({
          id: n.id,
          data: {
            label: n.title.length > 12 ? n.title.slice(0, 12) + '...' : n.title,
            fullTitle: n.title,
            status: n.status,
            category: n.category_name,
          },
        })),
        edges: edges.map((e, i) => ({
          id: `edge-${i}`,
          source: e.source,
          target: e.target,
          data: { type: e.type, label: e.label },
        })),
      };

      const container = containerRef.current;
      const width = container.clientWidth || 800;
      const height = container.clientHeight || 600;

      const graph = new G6.Graph({
        container,
        width,
        height,
        data: graphData,
        layout: {
          type: 'force',
          preventOverlap: true,
          nodeStrength: -200,
          edgeStrength: 0.1,
        },
        node: {
          style: {
            size: 30,
            fill: (d: any) => COLORS[d.data?.status] || '#d9d9d9',
            labelText: (d: any) => d.data?.label || '',
            labelFontSize: 10,
            labelPlacement: 'bottom',
          },
        },
        edge: {
          style: {
            stroke: (d: any) => EDGE_COLORS[d.data?.type] || '#ccc',
            lineWidth: 1.5,
          },
        },
        behaviors: ['drag-canvas', 'zoom-canvas', 'drag-element'],
      });

      graph.render();
      graphRef.current = graph;

      graph.on('node:click', (evt: any) => {
        const nodeId = evt.target?.id;
        if (nodeId) {
          navigate(`/workspace/${wsId}/doc/${nodeId}`);
        }
      });
    } catch (err) {
      console.error('G6 render error:', err);
    }
  };

  if (loading) return <Spin style={{ display: 'block', margin: '100px auto' }} />;

  if (!data || data.nodes.length === 0) {
    return (
      <div style={{ padding: 24 }}>
        <Card title="知识图谱">
          <Empty description="暂无文档数据，请先创建文档" />
        </Card>
      </div>
    );
  }

  return (
    <div style={{ padding: 24 }}>
      <Card
        title="知识图谱"
        extra={
          <Space>
            <span>筛选关系:</span>
            <Select
              mode="multiple"
              placeholder="全部关系"
              style={{ minWidth: 200 }}
              value={filterTypes}
              onChange={setFilterTypes}
              options={[
                { value: 'shared_tag', label: '共享标签' },
                { value: 'same_category', label: '同一分类' },
                { value: 'reference', label: '引用' },
                { value: 'related', label: '相关' },
                { value: 'depends_on', label: '依赖' },
              ]}
            />
          </Space>
        }
      >
        <div style={{ marginBottom: 12 }}>
          <Space>
            <Tag color="#d9d9d9">草稿</Tag>
            <Tag color="#1890ff">审核中</Tag>
            <Tag color="#52c41a">已通过</Tag>
            <Tag color="#ff4d4f">已拒绝</Tag>
            <Tag color="#13c2c2">已发布</Tag>
          </Space>
        </div>
        <div ref={containerRef} style={{ width: '100%', height: 600, border: '1px solid #f0f0f0', borderRadius: 4 }} />
      </Card>
    </div>
  );
}
