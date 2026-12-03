import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Alert, Card, Select, Space, Table, Tabs, Tag, Tooltip, Typography } from 'antd'
import type { ColumnsType } from 'antd/es/table'

import { api, type Signal, type StrategySignal } from '../api/client'

const { Text } = Typography

const stanceColor: Record<string, string> = { long: 'green', watch: 'gold', avoid: 'red' }
const TIER_META: Record<string, { color: string; text: string }> = {
  hot: { color: 'red', text: '🔥 强' },
  warm: { color: 'orange', text: '⚡ 中' },
  normal: { color: 'default', text: '普通' },
}

// ------------------------------------------------------------- 智能体观点列
const opinionColumns: ColumnsType<Signal> = [
  { title: '日期', dataIndex: 'as_of', width: 110 },
  { title: '代码', dataIndex: 'code', width: 100 },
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
  { title: '代码', dataIndex: 'code', width: 90 },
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

export default function Signals() {
  return (
    <Card title="信号" bordered={false}>
      <Tabs
        items={[
          { key: 'strategy', label: '策略信号', children: <StrategyTab /> },
          { key: 'opinion', label: '智能体观点', children: <OpinionTab /> },
        ]}
      />
    </Card>
  )
}
