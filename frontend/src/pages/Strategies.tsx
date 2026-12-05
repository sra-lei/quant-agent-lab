import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Alert,
  Button,
  Card,
  Descriptions,
  Input,
  InputNumber,
  Modal,
  Space,
  Spin,
  Statistic,
  Table,
  Tag,
  Typography,
  message,
} from 'antd'
import { PlayCircleOutlined } from '@ant-design/icons'

import { api, type StrategyPreset, type StrategyRunSummary } from '../api/client'

const { Text, Paragraph } = Typography

function verdict(avg: number | undefined, randAvg: number | null | undefined): { color: string; text: string } {
  if (avg == null) return { color: 'default', text: '—' }
  if (randAvg == null) return { color: 'default', text: '无对照' }
  const diff = avg - randAvg
  if (diff > 0.05) return { color: 'green', text: '跑赢随机' }
  if (diff < -0.05) return { color: 'red', text: '跑输随机' }
  return { color: 'default', text: '与随机持平' }
}

function ParamField({
  name,
  value,
  onChange,
}: {
  name: string
  value: unknown
  onChange: (v: unknown) => void
}) {
  const isNum = typeof value === 'number'
  return (
    <Space style={{ width: '100%', justifyContent: 'space-between' }}>
      <Text code style={{ fontSize: 12 }}>
        {name}
      </Text>
      {isNum ? (
        <InputNumber
          size="small"
          value={value as number}
          step={Number.isInteger(value) ? 1 : 0.01}
          onChange={(v) => onChange(v)}
          style={{ width: 160 }}
        />
      ) : (
        <Input
          size="small"
          value={value as string}
          onChange={(e) => onChange(e.target.value)}
          style={{ width: 160 }}
        />
      )}
    </Space>
  )
}

export default function Strategies() {
  const qc = useQueryClient()
  const [editing, setEditing] = useState<StrategyPreset | null>(null)
  const [draft, setDraft] = useState<Record<string, unknown>>({})
  const [permutations, setPermutations] = useState(20)
  const [runId, setRunId] = useState<string | null>(null)

  const presets = useQuery({ queryKey: ['strategy-presets'], queryFn: api.strategyPresets })
  const runs = useQuery({ queryKey: ['strategy-runs'], queryFn: () => api.strategyRuns(undefined, 30) })

  const active = useQuery({
    queryKey: ['strategy-run', runId],
    queryFn: () => api.strategyRun(runId as string),
    enabled: Boolean(runId),
    refetchInterval: (q) => (q.state.data?.status === 'running' ? 1500 : false),
  })

  const start = useMutation({
    mutationFn: (preset: StrategyPreset) => api.runStrategy(preset.kind, draft, permutations),
    onSuccess: (r) => {
      setRunId(r.run_id)
      void qc.invalidateQueries({ queryKey: ['strategy-runs'] })
      message.info(`${r.label} 已提交后台运行`)
    },
    onError: (e: Error) => message.error(`提交失败：${e.message}`),
  })

  const data = active.data
  const finished = Boolean(data && data.status !== 'running')
  useEffect(() => {
    if (finished) void qc.invalidateQueries({ queryKey: ['strategy-runs'] })
  }, [finished, qc])

  const openEditor = (p: StrategyPreset) => {
    setEditing(p)
    setDraft({ ...p.params })
    setRunId(null)
  }

  const closeModal = () => {
    setEditing(null)
    setRunId(null)
  }

  const presetColumns = [
    { title: '策略', dataIndex: 'label', width: 130, render: (v: string) => <Text strong>{v}</Text> },
    {
      title: '说明',
      dataIndex: 'desc',
      render: (v: string) => <Text type="secondary" style={{ fontSize: 12 }}>{v}</Text>,
    },
    {
      title: '默认参数',
      dataIndex: 'params',
      width: 250,
      render: (v: Record<string, unknown>) => (
        <Text type="secondary" style={{ fontSize: 12 }}>
          {Object.entries(v).map(([k, val]) => `${k}=${val}`).join(' · ')}
        </Text>
      ),
    },
    {
      title: '操作',
      width: 110,
      render: (_: unknown, row: StrategyPreset) => (
        <Button type="link" size="small" icon={<PlayCircleOutlined />} onClick={() => openEditor(row)}>
          运行回测
        </Button>
      ),
    },
  ]

  const historyColumns = [
    {
      title: '时间',
      dataIndex: 'created_at',
      width: 125,
      render: (v: string | null) => (v ? v.replace('T', ' ').slice(5, 16) : '—'),
    },
    { title: '策略', dataIndex: 'label', width: 110 },
    {
      title: '周期',
      width: 70,
      render: (_: unknown, r: StrategyRunSummary) => r.metrics?.periods ?? '—',
    },
    {
      title: '胜率',
      width: 75,
      render: (_: unknown, r: StrategyRunSummary) =>
        r.metrics?.win_rate != null ? `${r.metrics.win_rate.toFixed(1)}%` : '—',
    },
    {
      title: '每期均值',
      width: 95,
      render: (_: unknown, r: StrategyRunSummary) =>
        r.metrics?.avg != null ? (
          <Text type={r.metrics.avg >= 0 ? 'success' : 'danger'}>{r.metrics.avg.toFixed(3)}%</Text>
        ) : (
          '—'
        ),
    },
    {
      title: '随机对照',
      width: 95,
      render: (_: unknown, r: StrategyRunSummary) =>
        r.random?.mean_avg != null ? `${(r.random.mean_avg as number).toFixed(3)}%` : '—',
    },
    {
      title: '判定',
      width: 105,
      render: (_: unknown, r: StrategyRunSummary) => {
        if (r.status === 'running') return <Tag color="processing">运行中</Tag>
        if (r.status === 'failed') return <Tag color="error">失败</Tag>
        const v = verdict(r.metrics?.avg, r.random?.mean_avg)
        return <Tag color={v.color}>{v.text}</Tag>
      },
    },
    {
      title: '耗时',
      dataIndex: 'duration_ms',
      width: 75,
      render: (v: number, r: StrategyRunSummary) =>
        r.status === 'running' ? '—' : `${(v / 1000).toFixed(1)}s`,
    },
  ]

  const m = data?.metrics
  const randAvg = (data?.random?.mean_avg as number | undefined) ?? null
  const v = verdict(m?.avg, randAvg)
  const isRunning = Boolean(runId) && (!data || data.status === 'running')

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      <Card
        size="small"
        title="策略回测"
        extra={
          <Space>
            <Text type="secondary" style={{ fontSize: 12 }}>
              随机对照次数
            </Text>
            <InputNumber
              size="small"
              min={5}
              max={200}
              step={5}
              value={permutations}
              onChange={(x) => setPermutations(Number(x ?? 20))}
              style={{ width: 80 }}
            />
          </Space>
        }
      >
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          message="回测在后台执行，提交后可继续操作；每个策略都会跑 N 次随机选股作为对照。"
        />
        <Table<StrategyPreset>
          rowKey="kind"
          size="small"
          loading={presets.isLoading}
          dataSource={presets.data ?? []}
          columns={presetColumns}
          pagination={false}
        />
      </Card>

      <Card size="small" title="运行记录">
        <Table<StrategyRunSummary>
          rowKey="run_id"
          size="small"
          loading={runs.isLoading}
          dataSource={runs.data ?? []}
          columns={historyColumns}
          pagination={{ pageSize: 10, showSizeChanger: false }}
        />
      </Card>

      <Modal
        title={editing ? `运行策略：${editing.label}` : '运行策略'}
        open={Boolean(editing)}
        onCancel={closeModal}
        width={720}
        footer={
          isRunning || (data && data.status !== 'running') ? (
            <Button onClick={closeModal}>关闭</Button>
          ) : (
            <Space>
              <Button onClick={() => editing && setDraft({ ...editing.params })}>恢复默认</Button>
              <Button
                type="primary"
                loading={start.isPending}
                onClick={() => editing && start.mutate(editing)}
              >
                开始运行
              </Button>
            </Space>
          )
        }
      >
        {isRunning && (
          <Space direction="vertical" align="center" style={{ width: '100%', padding: '36px 0' }}>
            <Spin size="large" />
            <Text type="secondary">回测执行中…（后台任务，可关闭窗口，稍后在运行记录里查看）</Text>
          </Space>
        )}

        {!isRunning && data && data.status === 'failed' && (
          <Alert type="error" showIcon message="回测失败" description={data.error ?? '未知错误'} />
        )}

        {!isRunning && data && data.status === 'ok' && (
          <Space direction="vertical" size={14} style={{ width: '100%' }}>
            <Space size={32} wrap>
              <Statistic title="周期数" value={m?.periods ?? 0} />
              <Statistic title="胜率" value={m?.win_rate ?? 0} precision={1} suffix="%" />
              <Statistic
                title="每期均值"
                value={m?.avg ?? 0}
                precision={3}
                suffix="%"
                valueStyle={{ color: (m?.avg ?? 0) >= 0 ? '#3f8600' : '#cf1322' }}
              />
              <Statistic
                title="随机对照"
                value={randAvg == null ? '—' : `${randAvg.toFixed(3)}%`}
                valueStyle={{ color: '#8c8c8c' }}
              />
            </Space>

            <Alert
              type={v.color === 'green' ? 'success' : v.color === 'red' ? 'error' : 'warning'}
              showIcon
              message={`判定：${v.text}`}
              description={
                randAvg != null && m?.avg != null
                  ? `策略每期 ${m.avg.toFixed(3)}% vs 随机 ${randAvg.toFixed(3)}%，差 ${(m.avg - randAvg).toFixed(3)} 个百分点。`
                  : '没有随机对照数据。'
              }
            />

            <Descriptions size="small" bordered column={2}>
              <Descriptions.Item label="参数" span={2}>
                <Text style={{ fontSize: 12 }}>
                  {Object.entries(data.params ?? {}).map(([k, val]) => `${k}=${val}`).join(' · ')}
                </Text>
              </Descriptions.Item>
              <Descriptions.Item label="累计（参考）">
                {m?.total != null ? `${m.total.toFixed(1)}%` : '—'}
              </Descriptions.Item>
              <Descriptions.Item label="随机累计（参考）">
                {data.random?.mean_total != null
                  ? `${(data.random.mean_total as number).toFixed(1)}%`
                  : '—'}
              </Descriptions.Item>
              <Descriptions.Item label="耗时">{data.duration_ms} ms</Descriptions.Item>
              <Descriptions.Item label="样本">
                {Object.entries(data.extra ?? {}).map(([k, val]) => `${k}=${val}`).join(' · ') || '—'}
              </Descriptions.Item>
            </Descriptions>

            <Paragraph type="secondary" style={{ fontSize: 12, marginBottom: 0 }}>
              主指标是「每期均值 + 胜率」，累计与回撤仅作参考。
            </Paragraph>
          </Space>
        )}

        {!runId && editing && (
          <Space direction="vertical" size={12} style={{ width: '100%' }}>
            <Text type="secondary" style={{ fontSize: 12 }}>
              {editing.desc}
            </Text>
            {Object.entries(draft).map(([k, val]) => (
              <ParamField
                key={k}
                name={k}
                value={val}
                onChange={(nv) => setDraft((prev) => ({ ...prev, [k]: nv }))}
              />
            ))}
          </Space>
        )}
      </Modal>
    </Space>
  )
}
