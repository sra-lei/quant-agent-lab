import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import {
  Alert,
  Button,
  Card,
  Empty,
  Input,
  List,
  Space,
  Tag,
  Typography,
} from 'antd'
import { PlayCircleOutlined } from '@ant-design/icons'
import { api } from '../api/client'
import type { DeepRun } from '../api/client'

const { Text } = Typography

const STATUS_TAG: Record<DeepRun['status'], { color: string; text: string }> = {
  running: { color: 'processing', text: '分析中' },
  done: { color: 'success', text: '全部完成' },
  partial: { color: 'warning', text: '部分完成' },
  failed: { color: 'error', text: '全部失败' },
}

/** 列表页：发起分析 + 回看历史；具体报告进详情页看 */
export default function DeepAnalysis() {
  const navigate = useNavigate()
  const [code, setCode] = useState('')
  const [question, setQuestion] = useState('')
  const [historyCode, setHistoryCode] = useState('')

  const create = useMutation({
    mutationFn: () => api.deepAnalysis({ code, question }),
    // 建完直接进详情页看进度，列表只负责发起和检索
    onSuccess: (res) => navigate(`/deep/${res.run_id}`),
  })

  const history = useQuery({
    queryKey: ['deep-runs', historyCode],
    queryFn: () => api.deepAnalysisRuns(60, historyCode || undefined),
    refetchInterval: (q) => {
      const rows = q.state.data as DeepRun[] | undefined
      return rows?.some((r) => r.status === 'running') ? 10000 : false
    },
  })

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      <Card title="新建深度分析">
        <Space direction="vertical" size={12} style={{ width: '100%' }}>
          <Space wrap>
            <Input
              placeholder="股票代码，如 600519"
              value={code}
              onChange={(e) => setCode(e.target.value.trim())}
              onPressEnter={() => code.length === 6 && create.mutate()}
              style={{ width: 180 }}
              maxLength={6}
            />
            <Input
              placeholder="可选：想问的问题，如「当前估值和筹码结构怎么看」"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              style={{ width: 460 }}
            />
            <Button
              type="primary"
              icon={<PlayCircleOutlined />}
              loading={create.isPending}
              disabled={code.length !== 6}
              onClick={() => create.mutate()}
            >
              开始深度分析
            </Button>
          </Space>
          <Text type="secondary" style={{ fontSize: 12 }}>
            依次跑：基本面、量化、宏观、风险（并行）→ 综合分析，一轮约 1–2 分钟。
            每次运行都会存成一份可长期回看的记录。
          </Text>
          {create.isError && (
            <Alert
              type="error"
              showIcon
              message="启动失败"
              description={String((create.error as Error)?.message ?? create.error)}
            />
          )}
        </Space>
      </Card>

      <Card
        title="历史分析"
        extra={
          <Input
            allowClear
            size="small"
            placeholder="按代码筛选"
            value={historyCode}
            onChange={(e) => setHistoryCode(e.target.value.trim())}
            style={{ width: 140 }}
          />
        }
      >
        <List
          size="small"
          loading={history.isLoading}
          dataSource={history.data ?? []}
          locale={{ emptyText: <Empty description="还没有分析记录" image={Empty.PRESENTED_IMAGE_SIMPLE} /> }}
          renderItem={(item) => {
            const meta = STATUS_TAG[item.status]
            return (
              <List.Item
                actions={[
                  <Button
                    key="open"
                    size="small"
                    type="link"
                    onClick={() => navigate(`/deep/${item.run_id}`)}
                  >
                    查看报告
                  </Button>,
                ]}
              >
                <Space size={12} wrap>
                  <Tag color={meta.color}>{meta.text}</Tag>
                  <Text strong>{item.stock_name || item.code}</Text>
                  <Text type="secondary">{item.code}</Text>
                  <Text type="secondary">{item.created_at?.replace('T', ' ')}</Text>
                  <Text type="secondary">数据日 {item.steps?.[0]?.data_as_of || '—'}</Text>
                  {item.question && (
                    <Text type="secondary" ellipsis style={{ maxWidth: 320 }}>
                      {item.question}
                    </Text>
                  )}
                </Space>
              </List.Item>
            )
          }}
        />
      </Card>
    </Space>
  )
}
