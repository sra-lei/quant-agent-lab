import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Alert,
  Button,
  Card,
  Descriptions,
  InputNumber,
  Modal,
  Space,
  Statistic,
  Table,
  Tag,
  Typography,
  message,
} from 'antd'
import { PlayCircleOutlined } from '@ant-design/icons'

import {
  api,
  type StrategyPreset,
  type StrategyRunResult,
  type StrategyRunSummary,
} from '../api/client'

const { Text, Paragraph } = Typography

function verdict(avg: number | undefined, randAvg: number | null | undefined): { color: string; text: string } {
  if (avg == null) return { color: 'default', text: '—' }
  if (randAvg == null) return { color: 'default', text: '无对照' }
  const diff = avg - randAvg
  if (diff > 0.05) return { color: 'green', text: '跑赢随机' }
  if (diff < -0.05) return { color: 'red', text: '跑输随机' }
  return { color: 'default', text: '与随机持平' }
}

export default function Strategies() {
  const qc = useQueryClient()
  const [result, setResult] = useState<StrategyRunResult | null>(null)
  const [permutations, setPermutations] = useState(20)

  const presets = useQuery({ queryKey: ['strategy-presets'], queryFn: api.strategyPresets })
  const runs = useQuery({ queryKey: ['strategy-runs'], queryFn: () => api.strategyRuns(undefined, 30) })

  const runMutation = useMutation({
    mutationFn: (p: StrategyPreset) => api.runStrategy(p.kind, {}, permutations),
    onSuccess: (r) => {
      setResult(r)
      void qc.invalidateQueries({ queryKey: ['strategy-runs'] })
      message.success(`${r.label} 回测完成（${(r.duration_ms / 1000).toFixed(1)}s）`)
    },
    onError: (e: Error) => message.error(`回测失败：${e.message}`),
  })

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
        <Button
          type="link"
          size="small"
          icon={<PlayCircleOutlined />}
          loading={runMutation.isPending && runMutation.variables?.kind === row.kind}
          onClick={() => runMutation.mutate(row)}
        >
          运行回测
        </Button>
      ),
    },
  ]

  const historyColumns = [
    {
      title: '时间',
      dataIndex: 'created_at',
      width: 130,
      render: (v: string | null) => (v ? v.replace('T', ' ').slice(5, 16) : '—'),
    },
    { title: '策略', dataIndex: 'label', width: 120 },
    {
      title: '周期',
      width: 70,
      render: (_: unknown, r: StrategyRunSummary) => r.metrics?.periods ?? '—',
    },
    {
      title: '胜率',
      width: 80,
      render: (_: unknown, r: StrategyRunSummary) =>
        r.metrics?.win_rate != null ? `${r.metrics.win_rate.toFixed(1)}%` : '—',
    },
    {
      title: '每期均值',
      width: 100,
      render: (_: unknown, r: StrategyRunSummary) =>
        r.metrics?.avg != null ? (
          <Text type={r.metrics.avg >= 0 ? 'success' : 'danger'}>{r.metrics.avg.toFixed(3)}%</Text>
        ) : (
          '—'
        ),
    },
    {
      title: '随机对照',
      width: 100,
      render: (_: unknown, r: StrategyRunSummary) =>
        r.random?.mean_avg != null ? `${(r.random.mean_avg as number).toFixed(3)}%` : '—',
    },
    {
      title: '判定',
      width: 110,
      render: (_: unknown, r: StrategyRunSummary) => {
        const v = verdict(r.metrics?.avg, r.random?.mean_avg)
        return <Tag color={v.color}>{v.text}</Tag>
      },
    },
    {
      title: '耗时',
      dataIndex: 'duration_ms',
      width: 80,
      render: (v: number) => `${(v / 1000).toFixed(1)}s`,
    },
  ]

  const m = result?.metrics
  const randAvg = (result?.random?.mean_avg as number | undefined) ?? null
  const v = verdict(m?.avg, randAvg)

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
          message="每个策略都会跑 N 次随机选股作为对照；只有稳定跑赢随机才值得继续。"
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

      <Card size="small" title="最近运行">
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
        title={result ? `回测结果：${result.label}` : '回测结果'}
        open={Boolean(result)}
        onCancel={() => setResult(null)}
        footer={<Button onClick={() => setResult(null)}>关闭</Button>}
        width={720}
      >
        {result && (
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
              <Descriptions.Item label="策略" span={2}>
                {result.label}（{result.kind}）
              </Descriptions.Item>
              <Descriptions.Item label="参数" span={2}>
                <Text style={{ fontSize: 12 }}>
                  {Object.entries(result.params).map(([k, val]) => `${k}=${val}`).join(' · ')}
                </Text>
              </Descriptions.Item>
              <Descriptions.Item label="累计（参考）">
                {m?.total != null ? `${m.total.toFixed(1)}%` : '—'}
              </Descriptions.Item>
              <Descriptions.Item label="最大回撤">
                {m?.mdd != null ? `${m.mdd.toFixed(1)}%` : '—'}
              </Descriptions.Item>
              <Descriptions.Item label="耗时">{result.duration_ms} ms</Descriptions.Item>
              <Descriptions.Item label="样本">
                {Object.entries(result.extra ?? {}).map(([k, val]) => `${k}=${val}`).join(' · ') || '—'}
              </Descriptions.Item>
            </Descriptions>

            <Paragraph type="secondary" style={{ fontSize: 12, marginBottom: 0 }}>
              主指标是「每期均值 + 胜率」。累计与回撤只在周期不重叠时才有意义，这里仅作参考。
            </Paragraph>
          </Space>
        )}
      </Modal>
    </Space>
  )
}
