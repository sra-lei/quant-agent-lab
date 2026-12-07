import { useEffect, useMemo, useRef, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { useSearchParams } from 'react-router-dom'
import {
  Alert,
  Button,
  Card,
  Empty,
  Input,
  List,
  Progress,
  Space,
  Spin,
  Tabs,
  Tag,
  Typography,
} from 'antd'
import { PlayCircleOutlined, ReloadOutlined } from '@ant-design/icons'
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

/** 步骤标签的展示文案 */
function stepTag(step: DeepStep) {
  return STATUS_META[step.status]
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

export default function DeepAnalysis() {
  // 链接里带 run 参数就能直接打开某次分析，方便收藏/分享
  const [searchParams, setSearchParams] = useSearchParams()
  const [code, setCode] = useState('')
  const [question, setQuestion] = useState('')
  const [runId, setRunId] = useState<string | null>(searchParams.get('run'))
  const [activeTab, setActiveTab] = useState<string>('full')
  const [historyCode, setHistoryCode] = useState('')

  const create = useMutation({
    mutationFn: () => api.deepAnalysis({ code, question }),
    onSuccess: (res) => {
      setRunId(res.run_id)
      setActiveTab('full')
    },
  })

  const run = useQuery({
    queryKey: ['deep-run', runId],
    queryFn: () => api.deepAnalysisRun(runId as string),
    enabled: !!runId,
    // 还在跑就 3 秒轮询一次；跑完/失败自动停
    refetchInterval: (q) => {
      const data = q.state.data as DeepRun | undefined
      return data && data.status === 'running' ? 3000 : false
    },
  })

  const history = useQuery({
    queryKey: ['deep-runs'],
    queryFn: () => api.deepAnalysisRuns(60, historyCode || undefined),
    refetchInterval: run.data?.status === 'running' ? 10000 : false,
  })

  // 选了哪次分析就同步到地址栏，刷新/收藏都能回到同一份报告
  useEffect(() => {
    if (!runId) return
    if (searchParams.get('run') === runId) return
    const next = new URLSearchParams(searchParams)
    next.set('run', runId)
    setSearchParams(next, { replace: true })
  }, [runId]) // eslint-disable-line react-hooks/exhaustive-deps

  // 首次进入时自动打开最近一次分析，省得每次都要从历史里点
  const autoOpened = useRef(false)
  useEffect(() => {
    if (autoOpened.current || runId) return
    const latest = history.data?.[0]
    if (latest) {
      autoOpened.current = true
      setRunId(latest.run_id)
    }
  }, [history.data, runId])

  const data = run.data
  const steps = data?.steps ?? []
  const finished = steps.filter((s) => s.status === 'done' || s.status === 'failed').length
  const percent = steps.length ? Math.round((finished / steps.length) * 100) : 0
  const items = useMemo(() => tabItems(steps), [steps])

  // 有新报告时自动切到综合分析；没有综合就往第一份靠
  useEffect(() => {
    if (!data) return
    const done = data.steps.filter((s) => s.status === 'done')
    if (!done.length) return
    if (data.steps.some((s) => s.key === 'full' && s.status === 'done')) {
      setActiveTab('full')
    } else if (!data.steps.some((s) => s.key === activeTab && s.status === 'done')) {
      setActiveTab(done[0].key)
    }
  }, [data?.run_id, data?.status]) // eslint-disable-line react-hooks/exhaustive-deps

  const isRunning = data?.status === 'running' || create.isPending

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      <Card>
        <Space direction="vertical" size={12} style={{ width: '100%' }}>
          <Space wrap>
            <Input
              placeholder="股票代码，如 600519"
              value={code}
              onChange={(e) => setCode(e.target.value.trim())}
              onPressEnter={() => code && create.mutate()}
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
            {runId && (
              <Button icon={<ReloadOutlined />} onClick={() => run.refetch()}>
                刷新
              </Button>
            )}
          </Space>
          <Text type="secondary" style={{ fontSize: 12 }}>
            依次跑：基本面、量化、宏观、风险（并行）→ 综合分析，一轮约 1–2 分钟。
            每次运行都会存成一份可长期回看的记录，历史里按代码可查。
          </Text>
        </Space>
      </Card>

      {create.isError && (
        <Alert
          type="error"
          showIcon
          message="启动失败"
          description={String((create.error as Error)?.message ?? create.error)}
        />
      )}

      {data && (
        <Card
          title={
            <Space size={10}>
              <span>
                {data.stock_name ? `${data.stock_name} ` : ''}
                <StockCode code={data.code} />
              </span>
              <Tag color={data.status === 'done' ? 'success' : data.status === 'failed' ? 'error' : 'processing'}>
                {data.status === 'done' ? '全部完成' : data.status === 'failed' ? '全部失败' : data.status === 'partial' ? '部分完成' : '分析中'}
              </Tag>
            </Space>
          }
          extra={<Text type="secondary">{data.created_at?.replace('T', ' ')}</Text>}
        >
          <Space direction="vertical" size={16} style={{ width: '100%' }}>
            <div>
              <Progress percent={percent} size="small" status={isRunning ? 'active' : 'normal'} />
              <Space wrap size={[8, 8]} style={{ marginTop: 8 }}>
                {data.steps.map((s) => {
                  const meta = stepTag(s)
                  return (
                    <Tag key={s.key} color={meta.color}>
                      {s.label} · {meta.text}
                    </Tag>
                  )
                })}
              </Space>
            </div>

            {data.question && (
              <Alert type="info" showIcon message="本次问题" description={data.question} />
            )}

            {items.length > 0 ? (
              <Tabs activeKey={activeTab} onChange={setActiveTab} items={items} destroyInactiveTabPane />
            ) : (
              <div style={{ padding: '32px 0', textAlign: 'center' }}>
                {isRunning ? <Spin tip="智能体正在取数分析…" /> : <Empty description="还没有产出" />}
              </div>
            )}
          </Space>
        </Card>
      )}

      <Card
        title="历史分析"
        size="small"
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
          dataSource={history.data ?? []}
          locale={{ emptyText: <Empty description="还没有分析记录" image={Empty.PRESENTED_IMAGE_SIMPLE} /> }}
          renderItem={(item) => (
            <List.Item
              actions={[
                <Button key="open" size="small" type={item.run_id === runId ? 'primary' : 'link'} onClick={() => { setRunId(item.run_id); setActiveTab('full') }}>
                  {item.run_id === runId ? '当前' : '查看'}
                </Button>,
              ]}
            >
              <Space size={12} wrap>
                <Tag color={item.status === 'done' ? 'success' : item.status === 'failed' ? 'error' : item.status === 'partial' ? 'warning' : 'processing'}>
                  {item.status}
                </Tag>
                <Text strong>{item.stock_name || item.code}</Text>
                <Text type="secondary">{item.code}</Text>
                <Text type="secondary">{item.created_at?.replace('T', ' ')}</Text>
                <Text type="secondary">
                  数据日 {item.steps?.[0]?.data_as_of || '—'}
                </Text>
                {item.question && <Text type="secondary" ellipsis style={{ maxWidth: 320 }}>{item.question}</Text>}
              </Space>
            </List.Item>
          )}
        />
      </Card>
    </Space>
  )
}
