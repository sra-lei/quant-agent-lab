import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Alert,
  Button,
  Card,
  DatePicker,
  Drawer,
  Form,
  Input,
  InputNumber,
  Modal,
  Tooltip,
  Popconfirm,
  Space,
  Statistic,
  Table,
  Tabs,
  Tag,
  Typography,
  Upload,
  message,
} from 'antd'
import dayjs, { type Dayjs } from 'dayjs'
import { PlusOutlined, SwapOutlined, UploadOutlined } from '@ant-design/icons'

import StockCode from '../components/StockCode'
import { api, type CashFlow, type Holding, type PositionTrade, type ThsImportResult } from '../api/client'

const { Text } = Typography
const UP = '#f5222d'
const DOWN = '#52c41a'

const money = (v: number | null | undefined) =>
  v == null ? '—' : `${v >= 0 ? '' : '-'}¥${Math.abs(v).toLocaleString(undefined, { maximumFractionDigits: 0 })}`
const pct = (v: number | null | undefined) => (v == null ? '—' : `${v >= 0 ? '+' : ''}${v.toFixed(2)}%`)
const color = (v: number | null | undefined) => (v == null ? undefined : v >= 0 ? UP : DOWN)

export default function Positions() {
  const qc = useQueryClient()
  const [createOpen, setCreateOpen] = useState(false)
  const [tradeTarget, setTradeTarget] = useState<{ pos: Holding; side: 'buy' | 'sell' } | null>(null)
  const [editTarget, setEditTarget] = useState<Holding | null>(null)
  const [tradesOf, setTradesOf] = useState<Holding | null>(null)
  const [editTrade, setEditTrade] = useState<{ posId: string; trade: PositionTrade } | null>(null)
  const [flowOpen, setFlowOpen] = useState<'in' | 'out' | null>(null)
  const [flowListOpen, setFlowListOpen] = useState(false)

  const [createForm] = Form.useForm()
  const [tradeForm] = Form.useForm()
  const [editForm] = Form.useForm()
  const [tradeEditForm] = Form.useForm()
  const [flowForm] = Form.useForm()

  const { data, isLoading } = useQuery({ queryKey: ['positions'], queryFn: () => api.positions('all') })
  const flows = useQuery({
    queryKey: ['cash-flows'],
    queryFn: api.cashFlows,
    enabled: flowListOpen,
  })

  const trades = useQuery({
    queryKey: ['position-trades', tradesOf?.position_id],
    queryFn: () => api.positionTrades(tradesOf!.position_id),
    enabled: Boolean(tradesOf),
  })

  const refresh = () => qc.invalidateQueries({ queryKey: ['positions'] })

  const create = useMutation({
    mutationFn: api.createPosition,
    onSuccess: () => {
      refresh()
      setCreateOpen(false)
      createForm.resetFields()
      message.success('持仓已添加')
    },
    onError: (e: Error) => message.error(`添加失败：${e.message}`),
  })

  const trade = useMutation({
    mutationFn: (args: { id: string; side: 'buy' | 'sell'; body: Parameters<typeof api.buyPosition>[1] }) =>
      args.side === 'buy' ? api.buyPosition(args.id, args.body) : api.sellPosition(args.id, args.body),
    onSuccess: (_d, v) => {
      refresh()
      setTradeTarget(null)
      tradeForm.resetFields()
      message.success(v.side === 'buy' ? '加仓成功' : '卖出成功')
    },
    onError: (e: Error) => message.error(`操作失败：${e.message}`),
  })

  const update = useMutation({
    mutationFn: (args: { id: string; body: Record<string, unknown> }) =>
      api.updatePosition(args.id, args.body),
    onSuccess: () => {
      refresh()
      setEditTarget(null)
      message.success('已更新')
    },
  })

  const updateTrade = useMutation({
    mutationFn: (args: { posId: string; tradeId: string; body: { fee?: number; note?: string } }) =>
      api.updateTrade(args.posId, args.tradeId, args.body),
    onSuccess: () => {
      refresh()
      void qc.invalidateQueries({ queryKey: ['position-trades', tradesOf?.position_id] })
      setEditTrade(null)
      message.success('手续费已更新，持仓成本与盈亏已重算')
    },
    onError: (e: Error) => message.error(`更新失败：${e.message}`),
  })

  const addFlow = useMutation({
    mutationFn: (body: { direction: 'in' | 'out'; amount: number; flow_date: string; note?: string }) =>
      api.addCashFlow(body),
    onSuccess: (_d, v) => {
      refresh()
      void qc.invalidateQueries({ queryKey: ['cash-flows'] })
      setFlowOpen(null)
      flowForm.resetFields()
      message.success(v.direction === 'in' ? '转入已记录' : '取出已记录')
    },
    onError: (e: Error) => message.error(`记录失败：${e.message}`),
  })

  const removeFlow = useMutation({
    mutationFn: (flowId: string) => api.deleteCashFlow(flowId),
    onSuccess: () => {
      refresh()
      void qc.invalidateQueries({ queryKey: ['cash-flows'] })
      message.success('流水已删除')
    },
  })

  const [importOpen, setImportOpen] = useState(false)
  const [importFile, setImportFile] = useState<File | null>(null)
  const [importResult, setImportResult] = useState<ThsImportResult | null>(null)

  const previewImport = useMutation({
    mutationFn: (file: File) => api.importThs(file, true),
    onSuccess: (r) => setImportResult(r),
    onError: (e: Error) => message.error(`解析失败：${e.message}`),
  })

  const commitImport = useMutation({
    mutationFn: (file: File) => api.importThs(file, false),
    onSuccess: (r) => {
      message.success(
        `已导入 ${r.summary.imported} 笔流水，涉及 ${r.summary.affected_positions} 个持仓`,
      )
      setImportOpen(false)
      setImportFile(null)
      setImportResult(null)
      refresh()
    },
    onError: (e: Error) => message.error(`导入失败：${e.message}`),
  })

  const remove = useMutation({
    mutationFn: api.deletePosition,
    onSuccess: () => {
      refresh()
      message.success('已删除')
    },
  })

  const holding = (data?.items ?? []).filter((p) => p.status === 'holding')
  const closed = (data?.items ?? []).filter((p) => p.status === 'closed')
  const s = data?.summary

  const openTrade = (pos: Holding, side: 'buy' | 'sell') => {
    setTradeTarget({ pos, side })
    tradeForm.setFieldsValue({
      quantity: side === 'sell' ? pos.quantity : 100,
      price: pos.price ?? undefined,
      trade_date: dayjs(),
      fee: 5,
    })
  }

  const openEdit = (pos: Holding) => {
    setEditTarget(pos)
    editForm.setFieldsValue({
      stop_loss: pos.stop_loss ?? undefined,
      target_price: pos.target_price ?? undefined,
      note: pos.note,
    })
  }

  const holdingColumns = [
    {
      title: '标的',
      width: 150,
      render: (_: unknown, r: Holding) => (
        <div>
          <Text strong>{r.stock_name || r.stock_code}</Text>
          <div>
            <Text type="secondary" style={{ fontSize: 11 }}>
              <StockCode code={r.stock_code} /> · {r.open_date} 建仓
            </Text>
          </div>
        </div>
      ),
    },
    {
      title: '成本 / 现价',
      width: 120,
      render: (_: unknown, r: Holding) => (
        <div>
          <div>{r.avg_cost.toFixed(3)}</div>
          <Text type="secondary" style={{ fontSize: 11 }}>
            {r.price == null ? '无行情' : r.price.toFixed(2)}
          </Text>
        </div>
      ),
    },
    { title: '数量', dataIndex: 'quantity', width: 80 },
    {
      title: '浮动盈亏',
      width: 140,
      render: (_: unknown, r: Holding) => (
        <div>
          <Tooltip
            title={`毛浮动盈亏 ${money(r.pnl_gross)} − 预估卖出费用 ${money(r.est_sell_fee)} = ${money(r.pnl)}`}
          >
            <div style={{ color: color(r.pnl) }}>{money(r.pnl)}</div>
          </Tooltip>
          <Text style={{ fontSize: 11, color: color(r.pnl_pct) }}>{pct(r.pnl_pct)}</Text>
        </div>
      ),
    },
    {
      title: '市值',
      width: 110,
      render: (_: unknown, r: Holding) => money(r.market_value),
    },
    {
      title: '止损',
      width: 110,
      render: (_: unknown, r: Holding) =>
        r.stop_loss == null ? (
          <Text type="secondary">未设</Text>
        ) : (
          <div>
            <div>{r.stop_loss.toFixed(2)}</div>
            <Text
              style={{ fontSize: 11 }}
              type={r.to_stop_pct != null && r.to_stop_pct < 3 ? 'danger' : 'secondary'}
            >
              距 {pct(r.to_stop_pct)}
            </Text>
          </div>
        ),
    },
    {
      title: '操作',
      width: 240,
      render: (_: unknown, r: Holding) => (
        <Space size={4}>
          <Button size="small" type="link" onClick={() => openTrade(r, 'sell')}>
            卖出
          </Button>
          <Button size="small" type="link" onClick={() => openTrade(r, 'buy')}>
            加仓
          </Button>
          <Button size="small" type="link" onClick={() => openEdit(r)}>
            编辑
          </Button>
          <Button size="small" type="link" onClick={() => setTradesOf(r)}>
            流水
          </Button>
          <Popconfirm
            title="删除这条持仓（流水一并删除）？"
            description="正常卖出请用「卖出」，不要删除"
            onConfirm={() => remove.mutate(r.position_id)}
          >
            <Button size="small" type="link" danger>
              删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ]

  const closedColumns = [
    {
      title: '标的',
      width: 150,
      render: (_: unknown, r: Holding) => (
        <div>
          <Text strong>{r.stock_name || r.stock_code}</Text>
          <div>
            <Text type="secondary" style={{ fontSize: 11 }}>
              <StockCode code={r.stock_code} />
            </Text>
          </div>
        </div>
      ),
    },
    {
      title: '持有区间',
      width: 170,
      render: (_: unknown, r: Holding) => (
        <Text style={{ fontSize: 12 }}>
          {r.open_date} → {r.close_date ?? '—'}
        </Text>
      ),
    },
    { title: '成本', dataIndex: 'avg_cost', width: 100, render: (v: number) => v.toFixed(3) },
    { title: '数量', dataIndex: 'initial_quantity', width: 80 },
    {
      title: '已实现盈亏',
      width: 140,
      render: (_: unknown, r: Holding) => (
        <Text strong style={{ color: color(r.realized_pnl) }}>
          {money(r.realized_pnl)}
        </Text>
      ),
    },
    {
      title: '收益率',
      width: 90,
      render: (_: unknown, r: Holding) => {
        const base = r.avg_cost * r.initial_quantity
        const rate = base ? (r.realized_pnl / base) * 100 : null
        return <Text style={{ color: color(rate) }}>{pct(rate)}</Text>
      },
    },
    { title: '备注', dataIndex: 'note', render: (v: string) => <Text type="secondary">{v || '—'}</Text> },
    {
      title: '操作',
      width: 80,
      render: (_: unknown, r: Holding) => (
        <Button size="small" type="link" onClick={() => setTradesOf(r)}>
          流水
        </Button>
      ),
    },
  ]

  const tradeModal = tradeTarget && (
    <Modal
      title={`${tradeTarget.side === 'buy' ? '加仓' : '卖出'}：${tradeTarget.pos.stock_name}`}
      open={Boolean(tradeTarget)}
      onCancel={() => setTradeTarget(null)}
      onOk={() => tradeForm.submit()}
      confirmLoading={trade.isPending}
      okText={tradeTarget.side === 'buy' ? '确认加仓' : '确认卖出'}
    >
      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 12 }}
        message={
          tradeTarget.side === 'sell'
            ? `当前持仓 ${tradeTarget.pos.quantity} 股，均价 ${tradeTarget.pos.avg_cost.toFixed(3)}。可部分卖出，卖完自动转为已清仓。`
            : `当前持仓 ${tradeTarget.pos.quantity} 股，均价 ${tradeTarget.pos.avg_cost.toFixed(3)}。`
        }
      />
      <Form
        form={tradeForm}
        layout="vertical"
        onFinish={(v) =>
          trade.mutate({
            id: tradeTarget.pos.position_id,
            side: tradeTarget.side,
            body: {
              quantity: v.quantity,
              price: v.price,
              trade_date: (v.trade_date as Dayjs).format('YYYY-MM-DD'),
              fee: v.fee ?? 0,
              note: v.note ?? '',
            },
          })
        }
      >
        <Space size={12} style={{ width: '100%' }}>
          <Form.Item
            name="quantity"
            label="数量（股，1 手 = 100 股）"
            rules={[{ required: true }]}
            style={{ flex: 1 }}
          >
            <InputNumber
              min={tradeTarget.side === 'sell' ? 1 : 100}
              max={tradeTarget.side === 'sell' ? tradeTarget.pos.quantity : undefined}
              step={100}
              style={{ width: '100%' }}
            />
          </Form.Item>
          <Form.Item name="price" label="成交价" rules={[{ required: true }]} style={{ flex: 1 }}>
            <InputNumber min={0.01} step={0.01} style={{ width: '100%' }} />
          </Form.Item>
        </Space>
        <Space size={12} style={{ width: '100%' }}>
          <Form.Item name="trade_date" label="成交日期" rules={[{ required: true }]} style={{ flex: 1 }}>
            <DatePicker style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item name="fee" label="手续费" style={{ flex: 1 }}>
            <InputNumber min={0} step={0.01} style={{ width: '100%' }} />
          </Form.Item>
        </Space>
        <Form.Item name="note" label="备注">
          <Input placeholder="可选" />
        </Form.Item>
      </Form>
    </Modal>
  )

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      <Card size="small">
        <Space size={40} wrap>
          <Statistic
            title="总资产"
            value={s?.total_assets == null ? '—' : s.total_assets.toLocaleString(undefined, { maximumFractionDigits: 2 })}
            prefix={s?.total_assets == null ? '' : '¥'}
            valueStyle={{ fontSize: 22, fontWeight: 600 }}
          />
          <div>
            <Statistic
              title="可用余额"
              value={s?.cash_balance == null ? '—' : s.cash_balance.toLocaleString(undefined, { maximumFractionDigits: 2 })}
              prefix={s?.cash_balance == null ? '' : '¥'}
              valueStyle={{ fontSize: 20 }}
            />
            <Space size={4}>
              <Button
                type="link"
                size="small"
                style={{ padding: 0, height: 18, fontSize: 12 }}
                onClick={() => {
                  flowForm.setFieldsValue({ flow_date: dayjs(), amount: undefined, note: '' })
                  setFlowOpen('in')
                }}
              >
                转入
              </Button>
              <Button
                type="link"
                size="small"
                style={{ padding: 0, height: 18, fontSize: 12 }}
                onClick={() => {
                  flowForm.setFieldsValue({ flow_date: dayjs(), amount: undefined, note: '' })
                  setFlowOpen('out')
                }}
              >
                取出
              </Button>
              <Button
                type="link"
                size="small"
                style={{ padding: 0, height: 18, fontSize: 12, color: '#8c8c8c' }}
                onClick={() => setFlowListOpen(true)}
              >
                流水
              </Button>
            </Space>
          </div>
          <Statistic title="持仓市值" value={s?.market_value ?? 0} precision={2} prefix="¥" />
          <Statistic
            title={
              <Tooltip
                title={`毛 ${money(s?.unrealized_pnl_gross ?? 0)} − 预估卖出费用 ${money(s?.est_sell_fee ?? 0)}（与同花顺口径一致）`}
              >
                <span>浮动盈亏</span>
              </Tooltip>
            }
            value={s?.unrealized_pnl ?? 0}
            precision={0}
            prefix="¥"
            valueStyle={{ color: color(s?.unrealized_pnl) }}
          />
          <Statistic
            title="今日盈亏"
            value={s?.today_pnl ?? 0}
            precision={0}
            prefix="¥"
            valueStyle={{ color: color(s?.today_pnl) }}
          />
          <Statistic
            title="已实现盈亏"
            value={s?.realized_pnl ?? 0}
            precision={0}
            prefix="¥"
            valueStyle={{ color: color(s?.realized_pnl) }}
          />
          <Statistic
            title="清仓胜率"
            value={s?.closed_win_rate == null ? '—' : `${s.closed_win_rate.toFixed(1)}%`}
            valueStyle={{ fontSize: 20 }}
          />
          <Button icon={<UploadOutlined />} onClick={() => setImportOpen(true)}>
            导入交割单
          </Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateOpen(true)}>
            添加持仓
          </Button>
        </Space>
      </Card>

      {s && s.cash_flow_count === 0 && s.holding_count > 0 && (
        <Alert
          type="warning"
          showIcon
          message="还没有记录任何资金转入，可用余额为负属于正常"
          description="点「可用余额」下方的「转入」补录初始入金，余额与总资产会自动重算。"
        />
      )}

      <Card size="small">
        <Tabs
          items={[
            {
              key: 'holding',
              label: `当前持仓（${holding.length}）`,
              children: (
                <Table<Holding>
                  rowKey="position_id"
                  size="small"
                  loading={isLoading}
                  dataSource={holding}
                  columns={holdingColumns}
                  pagination={false}
                  locale={{ emptyText: '还没有持仓，点右上角「添加持仓」录入' }}
                />
              ),
            },
            {
              key: 'closed',
              label: `已清仓（${closed.length}）`,
              children: (
                <Table<Holding>
                  rowKey="position_id"
                  size="small"
                  loading={isLoading}
                  dataSource={closed}
                  columns={closedColumns}
                  pagination={{ pageSize: 10, showSizeChanger: false }}
                  locale={{ emptyText: '还没有清仓记录' }}
                />
              ),
            },
          ]}
        />
      </Card>

      <Modal
        title="添加持仓"
        open={createOpen}
        onCancel={() => setCreateOpen(false)}
        onOk={() => createForm.submit()}
        confirmLoading={create.isPending}
      >
        <Form
          form={createForm}
          layout="vertical"
          initialValues={{ quantity: 100, open_date: dayjs(), fee: 5 }}
          onFinish={(v) =>
            create.mutate({
              stock_code: String(v.stock_code).trim(),
              stock_name: v.stock_name ?? '',
              quantity: v.quantity,
              price: v.price,
              open_date: (v.open_date as Dayjs).format('YYYY-MM-DD'),
              stop_loss: v.stop_loss ?? null,
              target_price: v.target_price ?? null,
              fee: v.fee ?? 0,
              note: v.note ?? '',
            })
          }
        >
          <Space size={12} style={{ width: '100%' }}>
            <Form.Item
              name="stock_code"
              label="股票代码"
              rules={[{ required: true, pattern: /^\d{6}$/, message: '6 位数字' }]}
              style={{ flex: 1 }}
            >
              <Input placeholder="600519" maxLength={6} />
            </Form.Item>
            <Form.Item name="stock_name" label="名称（留空自动补）" style={{ flex: 1 }}>
              <Input placeholder="贵州茅台" />
            </Form.Item>
          </Space>
          <Space size={12} style={{ width: '100%' }}>
            <Form.Item
              name="quantity"
              label="数量（股，1 手 = 100 股）"
              rules={[{ required: true }]}
              style={{ flex: 1 }}
            >
              <InputNumber min={100} step={100} style={{ width: '100%' }} />
            </Form.Item>
            <Form.Item name="price" label="成本价" rules={[{ required: true }]} style={{ flex: 1 }}>
              <InputNumber min={0.01} step={0.01} style={{ width: '100%' }} />
            </Form.Item>
          </Space>
          <Space size={12} style={{ width: '100%' }}>
            <Form.Item name="open_date" label="建仓日期" rules={[{ required: true }]} style={{ flex: 1 }}>
              <DatePicker style={{ width: '100%' }} />
            </Form.Item>
            <Form.Item name="fee" label="手续费" style={{ flex: 1 }}>
              <InputNumber min={0} step={0.01} style={{ width: '100%' }} />
            </Form.Item>
          </Space>
          <Space size={12} style={{ width: '100%' }}>
            <Form.Item name="stop_loss" label="止损价" style={{ flex: 1 }}>
              <InputNumber min={0} step={0.01} style={{ width: '100%' }} />
            </Form.Item>
            <Form.Item name="target_price" label="目标价" style={{ flex: 1 }}>
              <InputNumber min={0} step={0.01} style={{ width: '100%' }} />
            </Form.Item>
          </Space>
          <Form.Item name="note" label="备注">
            <Input placeholder="可选，例如买入理由" />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="编辑持仓"
        open={Boolean(editTarget)}
        onCancel={() => setEditTarget(null)}
        onOk={() => editForm.submit()}
        confirmLoading={update.isPending}
      >
        <Form
          form={editForm}
          layout="vertical"
          onFinish={(v) =>
            editTarget &&
            update.mutate({
              id: editTarget.position_id,
              body: { stop_loss: v.stop_loss, target_price: v.target_price, note: v.note },
            })
          }
        >
          <Space size={12} style={{ width: '100%' }}>
            <Form.Item name="stop_loss" label="止损价" style={{ flex: 1 }}>
              <InputNumber min={0} step={0.01} style={{ width: '100%' }} />
            </Form.Item>
            <Form.Item name="target_price" label="目标价" style={{ flex: 1 }}>
              <InputNumber min={0} step={0.01} style={{ width: '100%' }} />
            </Form.Item>
          </Space>
          <Form.Item name="note" label="备注">
            <Input />
          </Form.Item>
        </Form>
      </Modal>

      {tradeModal}

      <Modal
        title={flowOpen === 'out' ? '取出资金' : '转入资金'}
        open={Boolean(flowOpen)}
        onCancel={() => setFlowOpen(null)}
        onOk={() => flowForm.submit()}
        confirmLoading={addFlow.isPending}
        okText={flowOpen === 'out' ? '确认取出' : '确认转入'}
        width={420}
      >
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          message="可用余额 = 转入 − 取出 − 买入金额 + 卖出金额，自动计算，无需手动维护。"
        />
        <Form
          form={flowForm}
          layout="vertical"
          onFinish={(v) =>
            flowOpen &&
            addFlow.mutate({
              direction: flowOpen,
              amount: Number(v.amount),
              flow_date: (v.flow_date as Dayjs).format('YYYY-MM-DD'),
              note: v.note ?? '',
            })
          }
        >
          <Form.Item label="金额（元）" name="amount" rules={[{ required: true }]}>
            <InputNumber min={0.01} step={1000} style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item label="日期" name="flow_date" rules={[{ required: true }]}>
            <DatePicker style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item label="备注" name="note">
            <Input placeholder="可选，例如：银证转入" />
          </Form.Item>
        </Form>
      </Modal>

      <Drawer
        title="资金流水"
        open={flowListOpen}
        onClose={() => setFlowListOpen(false)}
        width={460}
      >
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          message={`当前可用余额 ¥${(flows.data?.cash_balance ?? 0).toLocaleString(undefined, { maximumFractionDigits: 2 })}`}
        />
        <Table<CashFlow>
          rowKey="flow_id"
          size="small"
          loading={flows.isLoading}
          dataSource={flows.data?.items ?? []}
          pagination={false}
          locale={{ emptyText: '还没有出入金记录' }}
          columns={[
            { title: '日期', dataIndex: 'flow_date', width: 100 },
            {
              title: '方向',
              dataIndex: 'direction',
              width: 70,
              render: (v: string) => (v === 'in' ? <Tag color="red">转入</Tag> : <Tag color="green">取出</Tag>),
            },
            {
              title: '金额',
              dataIndex: 'amount',
              width: 110,
              render: (v: number, r: CashFlow) => (
                <Text style={{ color: r.direction === 'in' ? UP : DOWN }}>
                  {r.direction === 'in' ? '+' : '-'}¥{v.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                </Text>
              ),
            },
            { title: '备注', dataIndex: 'note' },
            {
              title: '',
              width: 50,
              render: (_: unknown, r: CashFlow) => (
                <Popconfirm title="删除这笔流水？" onConfirm={() => removeFlow.mutate(r.flow_id)}>
                  <Button size="small" type="link" danger>
                    删
                  </Button>
                </Popconfirm>
              ),
            },
          ]}
        />
      </Drawer>

      <Modal
        title="编辑流水"
        open={Boolean(editTrade)}
        onCancel={() => setEditTrade(null)}
        onOk={() => tradeEditForm.submit()}
        confirmLoading={updateTrade.isPending}
        width={420}
      >
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          message="修改手续费后，系统会按全部流水重算均价与已实现盈亏。"
        />
        <Form
          form={tradeEditForm}
          layout="vertical"
          onFinish={(v) =>
            editTrade &&
            updateTrade.mutate({
              posId: editTrade.posId,
              tradeId: editTrade.trade.trade_id,
              body: { fee: v.fee ?? 0, note: v.note ?? '' },
            })
          }
        >
          <Form.Item label="方向 / 日期 / 价格 / 数量">
            <Text type="secondary">
              {editTrade
                ? `${editTrade.trade.side === 'buy' ? '买入' : '卖出'} ${editTrade.trade.trade_date} · ${editTrade.trade.price} × ${editTrade.trade.quantity}`
                : '—'}
            </Text>
          </Form.Item>
          <Form.Item label="手续费" name="fee">
            <InputNumber min={0} step={0.01} style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item label="备注" name="note">
            <Input />
          </Form.Item>
        </Form>
      </Modal>

      <Drawer
        title={tradesOf ? `交易流水：${tradesOf.stock_name}` : '交易流水'}
        open={Boolean(tradesOf)}
        onClose={() => setTradesOf(null)}
        width={420}
      >
        <Table<PositionTrade>
          rowKey="trade_id"
          size="small"
          loading={trades.isLoading}
          dataSource={trades.data ?? []}
          pagination={false}
          columns={[
            { title: '日期', dataIndex: 'trade_date', width: 100 },
            {
              title: '方向',
              dataIndex: 'side',
              width: 70,
              render: (v: string) =>
                v === 'buy' ? <Tag color="red">买</Tag> : <Tag color="green">卖</Tag>,
            },
            { title: '价格', dataIndex: 'price', width: 80 },
            { title: '数量', dataIndex: 'quantity', width: 70 },
            { title: '费用', dataIndex: 'fee', width: 60 },
            { title: '备注', dataIndex: 'note' },
            {
              title: '操作',
              width: 60,
              render: (_: unknown, t: PositionTrade) => (
                <Button
                  size="small"
                  type="link"
                  onClick={() => {
                    setEditTrade({ posId: tradesOf!.position_id, trade: t })
                    tradeEditForm.setFieldsValue({ fee: t.fee, note: t.note })
                  }}
                >
                  编辑
                </Button>
              ),
            },
          ]}
        />
        <div style={{ marginTop: 12 }}>
          <Text type="secondary" style={{ fontSize: 12 }}>
            <SwapOutlined /> 持仓的均价与已实现盈亏都由这些流水计算得出。
          </Text>
        </div>
      </Drawer>

      <Modal
        title="导入同花顺交割单"
        open={importOpen}
        width={860}
        okText={importResult ? `确认导入（${importResult.summary.imported} 笔）` : '请先选择文件'}
        okButtonProps={{ disabled: !importResult || importResult.summary.imported === 0 }}
        confirmLoading={commitImport.isPending}
        onOk={() => importFile && commitImport.mutate(importFile)}
        onCancel={() => {
          setImportOpen(false)
          setImportFile(null)
          setImportResult(null)
        }}
        destroyOnHidden
      >
        <Space direction="vertical" size={12} style={{ width: '100%' }}>
          <Text type="secondary" style={{ fontSize: 12 }}>
            支持券商导出的 CSV / TXT / XLSX（交割单，需含成交日期、证券代码、买卖方向、成交数量）。
            先预览再确认，重复导入同一个文件不会产生重复流水。
          </Text>

          <Upload
            accept=".csv,.txt,.xlsx,.xls"
            maxCount={1}
            showUploadList={false}
            beforeUpload={(file) => {
              setImportFile(file)
              setImportResult(null)
              previewImport.mutate(file)
              return false
            }}
          >
            <Button icon={<UploadOutlined />} loading={previewImport.isPending}>
              {importFile ? importFile.name : '选择交割单文件'}
            </Button>
          </Upload>

          {importResult && (
            <>
              <Space size={24} wrap>
                <Statistic title="解析行数" value={importResult.summary.total_rows} />
                <Statistic title="可导入" value={importResult.summary.imported} />
                <Statistic title="重复跳过" value={importResult.summary.duplicate} />
                <Statistic title="新建持仓" value={importResult.summary.created_positions} />
                <Statistic title="涉及持仓" value={importResult.summary.affected_positions} />
              </Space>

              {importResult.summary.skipped > 0 && (
                <Alert
                  type="warning"
                  showIcon
                  message={`有 ${importResult.summary.skipped} 行未导入`}
                  description={
                    <div style={{ maxHeight: 96, overflowY: 'auto', fontSize: 12 }}>
                      {importResult.skipped_rows.map((r, i) => (
                        <div key={i}>
                          第 {r.row} 行 {r.code}：{r.reason}
                        </div>
                      ))}
                      {importResult.warnings.map((w, i) => (
                        <div key={`w-${i}`}>{w}</div>
                      ))}
                    </div>
                  }
                />
              )}

              <Table
                size="small"
                rowKey={(r, i) => `${r.trade_date}-${r.stock_code}-${i}`}
                dataSource={importResult.preview.slice(0, 50)}
                pagination={false}
                scroll={{ y: 260 }}
                columns={[
                  { title: '日期', dataIndex: 'trade_date', width: 100 },
                  { title: '代码', dataIndex: 'stock_code', width: 84 },
                  { title: '名称', dataIndex: 'stock_name', width: 90 },
                  {
                    title: '方向',
                    dataIndex: 'side',
                    width: 64,
                    render: (v: string) =>
                      v === 'buy' ? <Tag color="red">买入</Tag> : <Tag color="green">卖出</Tag>,
                  },
                  { title: '数量', dataIndex: 'quantity', width: 80 },
                  {
                    title: '价格',
                    dataIndex: 'price',
                    width: 90,
                    render: (v: number) => v.toFixed(3),
                  },
                  {
                    title: '费用',
                    dataIndex: 'fee',
                    width: 80,
                    render: (v: number) => v.toFixed(2),
                  },
                  {
                    title: '处理',
                    dataIndex: 'action',
                    width: 110,
                    render: (v: string, r) =>
                      v === 'duplicate' ? (
                        <Tag>已存在</Tag>
                      ) : v === 'skipped' ? (
                        <Tooltip title={r.note}>
                          <Tag color="orange">跳过</Tag>
                        </Tooltip>
                      ) : v === 'new_position' ? (
                        <Tag color="blue">新建持仓</Tag>
                      ) : (
                        <Tag color="green">追加流水</Tag>
                      ),
                  },
                ]}
              />
              {importResult.preview_truncated && (
                <Text type="secondary" style={{ fontSize: 12 }}>
                  仅预览前 50 行，实际导入 {importResult.summary.imported} 笔。
                </Text>
              )}
            </>
          )}
        </Space>
      </Modal>
    </Space>
  )
}
