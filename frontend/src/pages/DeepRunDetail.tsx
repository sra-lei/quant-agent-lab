import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'
import {
  Alert,
  Button,
  Card,
  Empty,
  Progress,
  Space,
  Spin,
  Tabs,
  Tag,
  Typography,
} from 'antd'
import { ArrowLeftOutlined, ReloadOutlined } from '@ant-design/icons'
import ReportView from '../components/ReportView'
import StockCode from '../components/StockCode'
import { api } from '../api/client'
import type { DeepRun, DeepStep } from '../api/client'

const { Text } = Typography

const STATUS_META: Record<DeepStep['status'], { color: string; text: string }> = {
  pending: { color: 'default', text: '待运行' },
  running: { color: 'processing', text: '运行中' },
  done: { color: 'success', text: '完成' },
  failed: { color: 'error', text: '失败' },
}

/** 综合分析排在最前面，其余按后端顺序 */
function tabItems(steps: DeepStep[]) {
  const sorted = [...steps].sort((a, b) => {
    if (a.key === 'full') return -1
    if (b.key === 'full') return 1
    return 0
  })
  return sorted
    .filter((s) => s.status === 'done' || s.status === 'failed')
    .map((s) => ({
      key: s.key,
      label: (
        <Space size={6}>
          <span>{s.label}</span>
          {s.status === 'failed' && <Tag color="error">失败</Tag>}
        </Space>
      ),
      children: (
        <div style={{ paddingTop: 8 }}>
          {s.status === 'failed' ? (
            <Alert type="error" showIcon message="这一路分析没有跑出结果" description={s.error} />
          ) : (
            <>
              <Space size={16} wrap style={{ marginBottom: 12 }}>
                <Text type="secondary">
                  {s.tokens} tokens · {s.rounds} 轮工具调用 · 数据日 {s.data_as_of || '—'}
                </Text>
                {s.report_id && (
                  <Text type="secondary" copyable={{ text: s.report_id }}>
                    报告 {s.report_id}
                  </Text>
                )}
              </Space>
              <ReportView content={s.output} />
            </>
          )}
        </div>
      ),
    }))
}

/** 报告详情：一次深度分析的全部产出，按 Tab 切换 */
export default function DeepRunDetail() {
  const { runId = '' } = useParams()
  const [activeTab, setActiveTab] = useState<string>('full')

  const run = useQuery({
    queryKey: ['deep-run', runId],
    queryFn: () => api.deepAnalysisRun(runId),
    enabled: !!runId,
    // 还在跑就 3 秒轮询；跑完/失败自动停
    refetchInterval: (q) => {
      const data = q.state.data as DeepRun | undefined
      return data && data.status === 'running' ? 3000 : false
    },
  })

  const data = run.data
  const steps = data?.steps ?? []
  const finished = steps.filter((s) => s.status === 'done' || s.status === 'failed').length
  const percent = steps.length ? Math.round((finished / steps.length) * 100) : 0
  const items = useMemo(() => tabItems(steps), [steps])
  const isRunning = data?.status === 'running'

  const activeKey = items.some((i) => i.key === activeTab) ? activeTab : (items[0]?.key ?? 'full')

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      <Space>
        <Link to="/deep">
          <Button icon={<ArrowLeftOutlined />}>返回列表</Button>
        </Link>
        <Button icon={<ReloadOutlined />} onClick={() => run.refetch()} loading={run.isFetching}>
          刷新
        </Button>
      </Space>

      {run.isError && (
        <Alert
          type="error"
          showIcon
          message="加载失败"
          description={String((run.error as Error)?.message ?? run.error)}
        />
      )}

      {!data && run.isLoading && (
        <Card>
          <div style={{ padding: '48px 0', textAlign: 'center' }}>
            <Spin tip="加载报告…" />
          </div>
        </Card>
      )}

      {data && (
        <Card
          title={
            <Space size={10} wrap>
              <span>
                {data.stock_name ? `${data.stock_name} ` : ''}
                <StockCode code={data.code} />
              </span>
              <Tag color={data.status === 'done' ? 'success' : data.status === 'failed' ? 'error' : data.status === 'partial' ? 'warning' : 'processing'}>
                {data.status === 'done' ? '全部完成' : data.status === 'failed' ? '全部失败' : data.status === 'partial' ? '部分完成' : '分析中'}
              </Tag>
            </Space>
          }
          extra={
            <Space size={12}>
              <Text type="secondary">{data.created_at?.replace('T', ' ')}</Text>
              <Text type="secondary" copyable={{ text: data.run_id }}>
                {data.run_id}
              </Text>
            </Space>
          }
        >
          <Space direction="vertical" size={16} style={{ width: '100%' }}>
            <div>
              <Progress percent={percent} size="small" status={isRunning ? 'active' : 'normal'} />
              <Space wrap size={[8, 8]} style={{ marginTop: 8 }}>
                {data.steps.map((s) => (
                  <Tag key={s.key} color={STATUS_META[s.status].color}>
                    {s.label} · {STATUS_META[s.status].text}
                  </Tag>
                ))}
              </Space>
            </div>

            {data.question && (
              <Alert type="info" showIcon message="本次问题" description={data.question} />
            )}

            {items.length > 0 ? (
              <Tabs activeKey={activeKey} onChange={setActiveTab} items={items} destroyInactiveTabPane />
            ) : (
              <div style={{ padding: '32px 0', textAlign: 'center' }}>
                {isRunning ? <Spin tip="智能体正在取数分析…" /> : <Empty description="还没有产出" />}
              </div>
            )}
          </Space>
        </Card>
      )}
    </Space>
  )
}
