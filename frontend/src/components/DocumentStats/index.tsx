import { Space } from 'antd';
import { EyeOutlined, CommentOutlined, StarOutlined } from '@ant-design/icons';

interface Props {
  viewCount: number;
  commentCount?: number;
  favoriteCount?: number;
}

export default function DocumentStatsBar({ viewCount, commentCount, favoriteCount }: Props) {
  return (
    <Space size={16}>
      <span><EyeOutlined /> {viewCount}</span>
      {commentCount !== undefined && <span><CommentOutlined /> {commentCount}</span>}
      {favoriteCount !== undefined && <span><StarOutlined /> {favoriteCount}</span>}
    </Space>
  );
}
