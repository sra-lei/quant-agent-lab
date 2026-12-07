import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Alert, Card, Collapse, Select, Space, Switch, Table, Tabs, Tag, Tooltip, Typography } from 'antd'
import type { ColumnsType } from 'antd/es/table'

import {
  api,
  type MultiStrategyItem,
  type MultiStrategyStrategy,
  type Signal,
  type StrategySignal,
  type StrategyPerformance,
  type StrategyStatus,
  type StrategyTag,
} from '../api/client'
import StockCode from '../components/StockCode'

const { Text } = Typography

const stanceColor: Record<string, string> = { long: 'green', watch: 'gold', avoid: 'red' }
const TIER_META: Record<string, { color: string; text: string }> = {
  hot: { color: 'red', text: '🔥 强' },
  warm: { color: 'orange', text: '⚡ 中' },
  normal: { color: 'default', text: '普通' },
}
// 研究结论状态：已证伪的策略即使出信号也要显眼标红，避免当成可用信号
const STATUS_META: Record<StrategyStatus, { color: string; text: string }> = {
  falsified: { color: 'red', text: '已证伪' },
  partial: { color: 'gold', text: '部分成立' },
  unverified: { color: 'default', text: '未验证' },
}

// ------------------------------------------------------------- 智能体观点列
const opinionColumns: ColumnsType<Signal> = [
  { title: '日期', dataIndex: 'as_of', width: 110 },
  { title: '代码', dataIndex: 'code', width: 100, render: (v: string) => <StockCode code={v} /> },
  { title: '名称', dataIndex: 'name', width: 120 },
  {
    title: '方向',
    dataIndex: 'stance',
    width: 90,
    render: (v: string) => <Tag color={stanceColor[v]}>{v}</Tag>,
  },
  {
    title: '置信度',
    dataIndex: 'conviction',
    width: 100,
    render: (v: number) => (typeof v === 'number' ? `${(v * 100).toFixed(0)}%` : '—'),
  },
  {
    title: '来源',
    dataIndex: 'sources',
    width: 220,
    render: (v: string[]) => (v || []).map((s) => <Tag key={s}>{s}</Tag>),
  },
  { title: '理由', dataIndex: 'rationale' },
]

// --------------------------------------------------------------- 策略信号列
const strategyColumns: ColumnsType<StrategySignal> = [
  { title: '交易日', dataIndex: 'trade_date', width: 110 },
  { title: '代码', dataIndex: 'code', width: 90, render: (v: string) => <StockCode code={v} /> },
  { title: '名称', dataIndex: 'name', width: 110, render: (v: string) => v || '—' },
  {
    title: '力度',
    dataIndex: 'strength',
    width: 110,
    render: (v: number | null, row) => {
      const meta = TIER_META[row.tier] || TIER_META.normal
      return (
        <Tooltip title="分型力度：(下影+左右落差)/收盘价">
          <Space size={4}>
            <Tag color={meta.color}>{meta.text}</Tag>
            <Text type="secondary">{v == null ? '—' : v.toFixed(3)}</Text>
          </Space>
        </Tooltip>
      )
    },
  },
  {
    title: '收盘',
    dataIndex: 'close',
    width: 90,
    render: (v: number | null) => (v == null ? '—' : v.toFixed(2)),
  },
  {
    title: '3日涨跌',
    dataIndex: 'pct_3d',
    width: 100,
    render: (v: number | null) =>
      v == null ? '—' : <Text type={v >= 0 ? 'success' : 'danger'}>{v.toFixed(2)}%</Text>,
  },
  { title: '板块', dataIndex: 'main_tag', width: 110, render: (v: string) => v || '—' },
  {
    title: '信号日',
    dataIndex: 'signal_date',
    width: 110,
    render: (v: string | null) => v || '—',
  },
]

const multiColumns: ColumnsType<MultiStrategyItem> = [
  { title: '交易日', dataIndex: 'trade_date', width: 110 },
  { title: '代码', dataIndex: 'code', width: 90, render: (v: string) => <StockCode code={v} /> },
  { title: '名称', dataIndex: 'name', width: 110, render: (v: string) => v || '—' },
  {
    title: '命中策略',
    dataIndex: 'tags',
    render: (tags: StrategyTag[], row) => (
      <Space size={4} wrap>
        {tags.map((t) => {
          const meta = STATUS_META[t.status]
          const detail = [
            t.trigger,
            t.rank != null ? `排名 ${t.rank}` : '',
            t.score != null ? `分数 ${t.score}` : '',
          ]
            .filter(Boolean)
            .join(' · ')
          return (
            <Tooltip key={t.strategy} title={`${meta.text}｜${detail}`}>
              <Tag color={meta.color}>{t.label}</Tag>
            </Tooltip>
          )
        })}
        {row.strategy_count > 1 && <Tag color="blue">共振 ×{row.strategy_count}</Tag>}
        {row.is_new && <Tag color="green">今日新进</Tag>}
      </Space>
    ),
  },
  {
    title: '主分数',
    dataIndex: 'best_score',
    width: 110,
    render: (v: number | null) => (
      <Tooltip title="各策略自己的评分口径，跨策略不可比">
        <Text type="secondary">{v == null ? '—' : v.toFixed(4)}</Text>
      </Tooltip>
    ),
  },
  {
    title: '最佳排名',
    dataIndex: 'best_rank',
    width: 100,
    render: (v: number | null) => (v == null ? '—' : v),
  },
]

function StrategyTab() {
  const [days, setDays] = useState(10)
  const { data, isLoading } = useQuery({
    queryKey: ['strategy-signals', days],
    queryFn: () => api.strategySignals(days, 300),
  })

  return (
    <Space direction="vertical" size={12} style={{ width: '100%' }}>
      <Space>
        <Text type="secondary">时间范围</Text>
        <Select
          size="small"
          value={days}
          style={{ width: 120 }}
          onChange={setDays}
          options={[
            { value: 5, label: '最近 5 个交易日' },
            { value: 10, label: '最近 10 个交易日' },
            { value: 20, label: '最近 20 个交易日' },
            { value: 30, label: '最近 30 个交易日' },
          ]}
        />
        <Text type="secondary">
          共 {data?.count ?? 0} 条 · 来源策略：日线二买（底分型 + 量能确认）
        </Text>
      </Space>
      <Table<StrategySignal>
        rowKey={(r) => `${r.trade_date}-${r.code}`}
        size="small"
        loading={isLoading}
        columns={strategyColumns}
        dataSource={data?.items ?? []}
        pagination={{ pageSize: 20, showSizeChanger: false }}
      />
    </Space>
  )
}

function OpinionTab() {
  const { data, isLoading } = useQuery({ queryKey: ['signals'], queryFn: api.signals })

  return (
    <Space direction="vertical" size={12} style={{ width: '100%' }}>
      <Alert
        type="info"
        showIcon
        message="这里是智能体给出的观点，不是可回算的策略信号"
        description="观点来自多智能体编排的结论快照，含推理链但不承诺可执行；需要可回测的信号请看「策略信号」页签。"
      />
      <Table<Signal>
        rowKey={(r) => `${r.run_id}-${r.code}`}
        loading={isLoading}
        columns={opinionColumns}
        dataSource={data ?? []}
        pagination={{ pageSize: 20, showSizeChanger: false }}
        size="small"
      />
    </Space>
  )
}

function MultiStrategyTab() {
  const [date, setDate] = useState<string | undefined>(undefined)
  const [strategy, setStrategy] = useState<string | undefined>(undefined)
  const [onlyNew, setOnlyNew] = useState(false)

  const dates = useQuery({ queryKey: ['ms-dates'], queryFn: () => api.multiStrategyDates(30) })
  const perf = useQuery({ queryKey: ['ms-perf'], queryFn: () => api.strategyPerformance() })
  const perfByStrategy = new Map<string, StrategyPerformance>(
    (perf.data ?? []).map((x: StrategyPerformance) => [x.strategy, x]),
  )
  const { data, isLoading } = useQuery({
    queryKey: ['ms-signals', date, strategy, onlyNew],
    queryFn: () => api.multiStrategySignals({ date, strategy, onlyNew, limit: 1000 }),
  })

  const strategyOptions: { value: string; label: string }[] = [
    { value: '', label: '全部策略' },
    ...(data?.strategies ?? [])
      .filter((s: MultiStrategyStrategy) => s.count > 0)
      .map((s: MultiStrategyStrategy) => ({
        value: s.strategy,
        label: `${s.label}（${s.count}）`,
      })),
  ]

  return (
    <Space direction="vertical" size={12} style={{ width: '100%' }}>
      <Space wrap>
        <Text type="secondary">交易日</Text>
        <Select
          size="small"
          style={{ width: 150 }}
          value={date ?? data?.trade_date ?? undefined}
          onChange={setDate}
          options={(dates.data ?? []).map((d) => ({
            value: d.trade_date,
            label: `${d.trade_date}（${d.count}）`,
          }))}
        />
        <Text type="secondary">策略</Text>
        <Select
          size="small"
          style={{ width: 170 }}
          value={strategy ?? ''}
          onChange={(v) => setStrategy(v || undefined)}
          options={strategyOptions}
        />
        <Space size={4}>
          <Switch size="small" checked={onlyNew} onChange={setOnlyNew} />
          <Text type="secondary">只看今日新进</Text>
        </Space>
        <Text type="secondary">
          共 {data?.total ?? 0} 个标的 · 多策略命中 {data?.multi_hit ?? 0} 个 · 今日新进{' '}
          {data?.new_count ?? 0} 个
        </Text>
      </Space>

      <Collapse
        size="small"
        items={[{
          key: 'perf',
          label: '各策略历史表现（点开看）',
          children: (
            <Space direction="vertical" size={4} style={{ width: '100%' }}>
              <Text type="secondary" style={{ fontSize: 12 }}>
                事件型是逐笔前瞻收益（T+1 开盘买、持有 N 日收盘卖）；排序型是回测周期口径（每 N 日调仓、等权）。两者不可直接比较。
              </Text>
              {(perf.data ?? []).map((x: StrategyPerformance) => (
                <div key={x.strategy}>
                  <Tag color={STATUS_META[x.status].color}>{x.label}</Tag>
                  <Text style={{ fontSize: 12 }}>
                    {x.holds.map((h) => (
                      <span key={h.hold} style={{ marginRight: 12 }}>
                        持有 {h.hold} 日：胜率 {h.win_rate ?? '—'}% · 均值 {h.mean_ret ?? '—'}% ·{' '}
                        {h.sample_n} {x.basis === 'signal' ? '笔' : '期'}
                        {h.start_date && h.end_date ? `（${h.start_date}~${h.end_date}）` : ''}
                      </span>
                    ))}
                  </Text>
                </div>
              ))}
              {!perf.data?.length && <Text type="secondary">暂无历史表现数据</Text>}
            </Space>
          ),
        }]}
      />

      <Alert
        type="warning"
        showIcon
        message="策略标签的颜色代表研究结论，不代表买入建议"
        description="红色=已证伪（样本外不复现）、金色=部分成立、灰色=未验证。多个策略命中同一标的是「共振」，不等于更强的信号——两个已证伪策略同时命中，仍然是噪声。"
      />

      <Table<MultiStrategyItem>
        rowKey={(r) => `${r.trade_date}-${r.code}`}
        size="small"
        loading={isLoading}
        columns={multiColumns}
        dataSource={data?.items ?? []}
        pagination={{ pageSize: 20, showSizeChanger: false }}
        expandable={{
          expandedRowRender: (row) => (
            <Space direction="vertical" size={6} style={{ width: '100%' }}>
              {row.tags.map((t) => (
                <div key={t.strategy}>
                  <Text strong>{t.label}</Text>{' '}
                  <Tag color={STATUS_META[t.status].color}>{STATUS_META[t.status].text}</Tag>
                  <Text type="secondary">{t.trigger}</Text>
                  {(() => {
                    const pf = perfByStrategy.get(t.strategy)
                    const h = pf?.holds?.[0]
                    if (!h) return null
                    return (
                      <div style={{ marginTop: 4 }}>
                        <Text type="secondary" style={{ fontSize: 12 }}>
                          历史 {h.hold} 日：胜率 {h.win_rate ?? '—'}% · 均值 {h.mean_ret ?? '—'}%（
                          {h.sample_n} {pf?.basis === 'signal' ? '笔' : '期'}）
                        </Text>
                      </div>
                    )
                  })()}
                  <div style={{ marginTop: 4 }}>
                    <Space size={4} wrap>
                      {Object.entries(t.evidence).map(([k, v]) => (
                        <Tag key={k}>
                          {k}: {v == null ? '—' : typeof v === 'number' ? Number(v.toFixed(4)) : String(v)}
                        </Tag>
                      ))}
                    </Space>
                  </div>
                </div>
              ))}
            </Space>
          ),
        }}
      />
    </Space>
  )
}

export default function Signals() {
  return (
    <Card title="信号" bordered={false}>
      <Tabs
        items={[
          { key: 'multi', label: '多策略信号', children: <MultiStrategyTab /> },
          { key: 'strategy', label: '策略信号', children: <StrategyTab /> },
          { key: 'opinion', label: '智能体观点', children: <OpinionTab /> },
        ]}
      />
    </Card>
  )
}
