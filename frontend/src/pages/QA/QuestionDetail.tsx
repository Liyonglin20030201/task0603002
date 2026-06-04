import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Card, Button, Tag, Space, Typography, Divider, List, Input, Avatar, Spin, message, Empty } from 'antd';
import { LikeOutlined, LikeFilled, CheckCircleOutlined, ArrowLeftOutlined, QuestionCircleOutlined } from '@ant-design/icons';
import api from '../../api';
import dayjs from 'dayjs';
import { useAuthStore } from '../../store/authStore';

const { Title, Paragraph, Text } = Typography;
const { TextArea } = Input;

export default function QuestionDetail() {
  const { wsId, questionId } = useParams();
  const navigate = useNavigate();
  const { user } = useAuthStore();
  const [question, setQuestion] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [answerText, setAnswerText] = useState('');
  const [followUpTexts, setFollowUpTexts] = useState<Record<string, string>>({});

  useEffect(() => {
    loadQuestion();
  }, [questionId]);

  const loadQuestion = async () => {
    try {
      const res = await api.get(`/qa/questions/${questionId}`);
      setQuestion(res.data);
    } catch {
      message.error('加载失败');
    }
    setLoading(false);
  };

  const handleAnswer = async () => {
    if (!answerText.trim()) return;
    try {
      await api.post(`/qa/questions/${questionId}/answers`, { content: answerText });
      setAnswerText('');
      message.success('回答已提交');
      loadQuestion();
    } catch (err: any) {
      message.error(err.response?.data?.detail || '提交失败');
    }
  };

  const handleVote = async (targetType: string, targetId: string, isUpvoted: boolean) => {
    try {
      if (isUpvoted) {
        await api.delete('/qa/vote', { data: { target_type: targetType, target_id: targetId } });
      } else {
        await api.post('/qa/vote', { target_type: targetType, target_id: targetId });
      }
      loadQuestion();
    } catch (err: any) {
      message.error(err.response?.data?.detail || '操作失败');
    }
  };

  const handleBestAnswer = async (answerId: string) => {
    try {
      await api.post(`/qa/questions/${questionId}/best-answer`, { answer_id: answerId });
      message.success('已设为最佳答案');
      loadQuestion();
    } catch (err: any) {
      message.error(err.response?.data?.detail || '操作失败');
    }
  };

  const handleFollowUp = async (answerId: string) => {
    const text = followUpTexts[answerId];
    if (!text?.trim()) return;
    try {
      await api.post(`/qa/answers/${answerId}/follow-ups`, { content: text });
      setFollowUpTexts({ ...followUpTexts, [answerId]: '' });
      message.success('追问已提交');
      loadQuestion();
    } catch (err: any) {
      message.error(err.response?.data?.detail || '提交失败');
    }
  };

  if (loading) return <Spin style={{ display: 'block', margin: '100px auto' }} />;
  if (!question) return <Empty description="问题不存在" />;

  const isAuthor = question.author_id === user?.id;

  return (
    <div style={{ padding: 24, maxWidth: 900, margin: '0 auto' }}>
      <Button icon={<ArrowLeftOutlined />} type="link" onClick={() => navigate(`/workspace/${wsId}/qa`)}>
        返回列表
      </Button>

      <Card style={{ marginTop: 8 }}>
        <Space align="start">
          <div style={{ textAlign: 'center', minWidth: 50 }}>
            <Button
              type="text"
              icon={question.is_upvoted ? <LikeFilled style={{ color: '#1890ff' }} /> : <LikeOutlined />}
              onClick={() => handleVote('question', question.id, question.is_upvoted)}
            />
            <div>{question.upvote_count}</div>
          </div>
          <div style={{ flex: 1 }}>
            <Title level={3}>{question.title}</Title>
            <Space size={8} style={{ marginBottom: 8 }}>
              <Tag color={question.status === 'open' ? 'processing' : 'success'}>
                {question.status === 'open' ? '待解答' : '已回答'}
              </Tag>
              <Text type="secondary">{question.author_name} · {dayjs(question.created_at).format('YYYY-MM-DD HH:mm')}</Text>
              <Text type="secondary">浏览 {question.view_count}</Text>
            </Space>
            {question.related_document_title && (
              <div style={{ marginBottom: 8 }}>
                <Tag color="blue">关联文档: {question.related_document_title}</Tag>
              </div>
            )}
            <Paragraph>{question.content}</Paragraph>
          </div>
        </Space>
      </Card>

      <Divider orientation="left">{question.answer_count} 个回答</Divider>

      {question.answers?.map((ans: any) => (
        <Card
          key={ans.id}
          style={{ marginBottom: 12, borderLeft: ans.is_best ? '3px solid #52c41a' : undefined }}
        >
          <Space align="start">
            <div style={{ textAlign: 'center', minWidth: 50 }}>
              <Button
                type="text"
                icon={ans.is_upvoted ? <LikeFilled style={{ color: '#1890ff' }} /> : <LikeOutlined />}
                onClick={() => handleVote('answer', ans.id, ans.is_upvoted)}
              />
              <div>{ans.upvote_count}</div>
              {ans.is_best && <CheckCircleOutlined style={{ color: '#52c41a', fontSize: 20 }} />}
            </div>
            <div style={{ flex: 1 }}>
              <div style={{ marginBottom: 8 }}>
                <Text strong>{ans.author_name || '匿名'}</Text>
                <Text type="secondary" style={{ marginLeft: 8 }}>{dayjs(ans.created_at).format('YYYY-MM-DD HH:mm')}</Text>
              </div>
              <Paragraph>{ans.content}</Paragraph>

              <Space>
                {isAuthor && !question.best_answer_id && (
                  <Button size="small" type="link" onClick={() => handleBestAnswer(ans.id)}>
                    采纳为最佳答案
                  </Button>
                )}
              </Space>

              {ans.follow_ups?.length > 0 && (
                <div style={{ marginTop: 12, padding: 12, background: '#f9f9f9', borderRadius: 4 }}>
                  {ans.follow_ups.map((fu: any) => (
                    <div key={fu.id} style={{ marginBottom: 8 }}>
                      <Text strong>{fu.author_name}:</Text> {fu.content}
                      {fu.reply_content && <div style={{ marginLeft: 16, color: '#666' }}>回复: {fu.reply_content}</div>}
                    </div>
                  ))}
                </div>
              )}

              <div style={{ marginTop: 8 }}>
                <Input.Search
                  placeholder="追问..."
                  value={followUpTexts[ans.id] || ''}
                  onChange={(e) => setFollowUpTexts({ ...followUpTexts, [ans.id]: e.target.value })}
                  enterButton="追问"
                  onSearch={() => handleFollowUp(ans.id)}
                  size="small"
                />
              </div>
            </div>
          </Space>
        </Card>
      ))}

      <Card title="写下你的回答" style={{ marginTop: 16 }}>
        <TextArea
          value={answerText}
          onChange={(e) => setAnswerText(e.target.value)}
          placeholder="分享你的知识和经验..."
          rows={4}
        />
        <Button type="primary" style={{ marginTop: 8 }} onClick={handleAnswer}>
          提交回答
        </Button>
      </Card>
    </div>
  );
}
