import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Alert,
  Button,
  Card,
  Col,
  Descriptions,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Row,
  Select,
  Space,
  Statistic,
  Table,
  Tabs,
  Tag,
  Typography,
  message,
} from 'antd'
import type { ColumnsType } from 'antd/es/table'
import StockCode from '../components/StockCode'
import { api, type ErMaiSignal, type ErMaiSnapshot, type ErMaiWatchRow } from '../api/client'

const STATUS_META: Record<string, { label: string; color: string }> = {
  watch: { label: '观察', color: 'blue' },
  held: { label: '已买', color: 'green' },
  closed: { label: '已卖', color: 'default' },
  dropped: { label: '放弃', color: 'red' },
}

const TIER_TAG: Record<string, { icon: string; color: string }> = {
  hot: { icon: '🔥', color: 'red' },
  warm: { icon: '⚡', color: 'orange' },
  normal: { icon: '', color: 'default' },
}

const STATUS_OPTIONS = Object.entries(STATUS_META).map(([value, m]) => ({
  value,
  label: m.label,
}))

//: 池子漏斗顺序（B2 只在开启量能确认时出现）
const POOL_ORDER = ['A', 'B', 'B2', 'C', 'D', 'E']
const POOL_LABEL: Record<string, string> = {
  A: '池A 结构初选',
  B: '池B 涨幅过滤',
  B2: '池B2 量能',
  C: '池C 均线',
  D: '池D 振幅+MACD',
  E: '池E 最终',
}

const runStatusColor = (s: string) =>
  s === 'ok' ? 'green' : s === 'NO_SIGNAL' ? 'default' : 'red'

const num = (v: number | null | undefined, digits = 2) =>
  v == null ? '—' : v.toFixed(digits)

const pct = (v: number | null | undefined, digits = 2) =>
  v == null ? '—' : `${v >= 0 ? '+' : ''}${v.toFixed(digits)}%`

const upDown = (v: number | null | undefined) =>
  (v ?? 0) >= 0 ? '#cf1322' : '#3f8600'

type ModalState =
  | { mode: 'create'; signal: ErMaiSignal }
  | { mode: 'edit'; row: ErMaiWatchRow }
  | null

export default function ErMai() {
  const qc = useQueryClient()
  const [date, setDate] = useState<string | undefined>()
  const [tag, setTag] = useState<string | undefined>()
  const [minStrength, setMinStrength] = useState<number | undefined>()
  const [horizon, setHorizon] = useState(5)
  const [modal, setModal] = useState<ModalState>(null)
  const [stopHint, setStopHint] = useState<{ low: number | null; source: string }>({
    low: null,
    source: '',
  })
  const [form] = Form.useForm()

  const datesQ = useQuery({ queryKey: ['ermai', 'dates'], queryFn: () => api.erMaiDates(90) })
  const activeDate = date ?? datesQ.data?.[0]?.trade_date

  const signalsQ = useQuery({
    queryKey: ['ermai', 'signals', activeDate, tag, minStrength],
    queryFn: () => api.erMaiSignals({ date: activeDate, tag, minStrength }),
    enabled: !!activeDate,
  })

  const watchQ = useQuery({ queryKey: ['ermai', 'watch'], queryFn: () => api.erMaiWatch() })
  const reviewQ = useQuery({
    queryKey: ['ermai', 'review', horizon],
    queryFn: () => api.erMaiReview({ horizon }),
  })
  const healthQ = useQuery({ queryKey: ['ermai', 'health'], queryFn: () => api.erMaiHealth() })

  const refresh = () => qc.invalidateQueries({ queryKey: ['ermai'] })

  const createM = useMutation({
    mutationFn: (body: Parameters<typeof api.erMaiCreateWatch>[0]) => api.erMaiCreateWatch(body),
    onSuccess: () => {
      message.success('已加入跟踪')
      setModal(null)
      refresh()
    },
    onError: (e: Error) => message.error(e.message),
  })

  const updateM = useMutation({
    mutationFn: (p: { id: number; body: Record<string, unknown> }) =>
      api.erMaiUpdateWatch(p.id, p.body),
    onSuccess: () => {
      message.success('已更新')
      setModal(null)
      refresh()
    },
    onError: (e: Error) => message.error(e.message),
  })

  const deleteM = useMutation({
    mutationFn: (id: number) => api.erMaiDeleteWatch(id),
    onSuccess: () => {
      message.success('已删除')
      refresh()
    },
    onError: (e: Error) => message.error(e.message),
  })

  const items = signalsQ.data?.items ?? []

  const tierCount = useMemo(
    () => ({
      hot: items.filter((i) => i.tier === 'hot').length,
      warm: items.filter((i) => i.tier === 'warm').length,
    }),
    [items],
  )

  const openCreate = (signal: ErMaiSignal) => {
    setModal({ mode: 'create', signal })
    setStopHint({ low: null, source: '计算中…' })
    form.resetFields()
    form.setFieldsValue({
      status: 'watch',
      entry_price: signal.close,
      position_pct: 10,
      note: '',
    })
    if (!activeDate) return
    api
      .erMaiStopSuggest(signal.code, activeDate)
      .then((s) => {
        form.setFieldsValue({ stop_loss: s.stop_loss })
        setStopHint({ low: s.fractal_low, source: s.source })
      })
      .catch(() => setStopHint({ low: null, source: '自动计算失败，请手动填写' }))
  }

  const openEdit = (row: ErMaiWatchRow) => {
    setModal({ mode: 'edit', row })
    setStopHint({ low: null, source: '手动维护' })
    form.setFieldsValue({
      status: row.status,
      entry_price: row.entry_price,
      stop_loss: row.stop_loss,
      target_price: row.target_price,
      position_pct: row.position_pct,
      note: row.note,
    })
  }

  const submit = async () => {
    const v = await form.validateFields()
    if (!modal) return
    if (modal.mode === 'create') {
      if (!activeDate) return
      createM.mutate({
        trade_date: activeDate,
        stock_code: modal.signal.code,
        status: v.status,
        entry_price: v.entry_price ?? null,
        stop_loss: v.stop_loss ?? null,
        target_price: v.target_price ?? null,
        position_pct: v.position_pct ?? null,
        note: v.note ?? '',
      })
    } else {
      updateM.mutate({
        id: modal.row.id,
        body: {
          status: v.status,
          entry_price: v.entry_price ?? null,
          stop_loss: v.stop_loss ?? null,
          target_price: v.target_price ?? null,
          position_pct: v.position_pct ?? null,
          note: v.note ?? '',
        },
      })
    }
  }

  // ------------------------------------------------------------ 信号表
  const signalColumns: ColumnsType<ErMaiSignal> = [
    {
      title: '代码',
      dataIndex: 'code',
      width: 96,
      render: (v: string) => (
        <a href={`https://stockpage.10jqka.com.cn/${v}/`} target="_blank" rel="noreferrer">
          {v}
        </a>
      ),
    },
    { title: '名称', dataIndex: 'name', width: 110 },
    {
      title: '板块',
      dataIndex: 'main_tag',
      width: 110,
      render: (v: string) => (v ? <Tag>{v}</Tag> : '—'),
    },
    {
      title: '力度',
      dataIndex: 'strength',
      width: 110,
      defaultSortOrder: 'descend',
      sorter: (a, b) => (a.strength ?? 0) - (b.strength ?? 0),
      render: (v: number | null, r) => (
        <Space size={4}>
          {r.tier !== 'normal' && (
            <Tag color={TIER_TAG[r.tier].color}>{TIER_TAG[r.tier].icon}</Tag>
          )}
          <span>{num(v, 3)}</span>
        </Space>
      ),
    },
    { title: '现价', dataIndex: 'close', width: 84, render: (v) => num(v) },
    {
      title: '3日',
      dataIndex: 'pct_3d',
      width: 84,
      render: (v: number | null) => <span style={{ color: upDown(v) }}>{pct(v)}</span>,
    },
    {
      title: '振幅',
      dataIndex: 'amplitude',
      width: 84,
      render: (v: number | null) => pct(v, 1),
    },
    {
      title: '距MA20',
      key: 'ma20gap',
      width: 96,
      render: (_, r) =>
        r.close && r.ma20 ? (
          <span style={{ color: upDown(r.close - r.ma20) }}>
            {pct((r.close / r.ma20 - 1) * 100)}
          </span>
        ) : (
          '—'
        ),
    },
    {
      title: '操作',
      key: 'act',
      width: 96,
      render: (_, r) =>
        r.watch ? (
          <Tag color={STATUS_META[r.watch.status]?.color}>{STATUS_META[r.watch.status]?.label}</Tag>
        ) : (
          <Button size="small" type="link" onClick={() => openCreate(r)}>
            关注
          </Button>
        ),
    },
  ]

  // ------------------------------------------------------------ 持仓表
  const watchColumns: ColumnsType<ErMaiWatchRow> = [
    { title: '信号日', dataIndex: 'trade_date', width: 110 },
    { title: '代码', dataIndex: 'code', width: 96, render: (v: string) => <StockCode code={v} /> },
    { title: '名称', dataIndex: 'name', width: 110 },
    {
      title: '状态',
      dataIndex: 'status',
      width: 84,
      render: (v: string) => <Tag color={STATUS_META[v]?.color}>{STATUS_META[v]?.label}</Tag>,
    },
    { title: '买入价', dataIndex: 'entry_price', width: 90, render: (v) => num(v) },
    { title: '现价', dataIndex: 'last_price', width: 90, render: (v) => num(v) },
    {
      title: '浮盈亏',
      dataIndex: 'pnl_pct',
      width: 96,
      render: (v: number | null) => (
        <span style={{ color: upDown(v), fontWeight: 600 }}>{pct(v)}</span>
      ),
    },
    {
      title: '止损',
      dataIndex: 'stop_loss',
      width: 90,
      render: (v: number | null, r) => (
        <span style={{ color: r.stop_hit ? '#cf1322' : undefined }}>
          {num(v)}
          {r.stop_hit ? ' 已破' : ''}
        </span>
      ),
    },
    {
      title: '距止损',
      dataIndex: 'to_stop_pct',
      width: 96,
      render: (v: number | null) => (v == null ? '—' : `${v.toFixed(1)}%`),
    },
    { title: '备注', dataIndex: 'note', ellipsis: true },
    {
      title: '操作',
      key: 'act',
      width: 130,
      render: (_, r) => (
        <Space size={0}>
          <Button size="small" type="link" onClick={() => openEdit(r)}>
            编辑
          </Button>
          <Popconfirm title="删除这条跟踪记录？" onConfirm={() => deleteM.mutate(r.id)}>
            <Button size="small" type="link" danger>
              删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ]

  // ------------------------------------------------------------ Tab: 信号
  const signalTab = (
    <Card
      size="small"
      title={`${activeDate ?? '—'} 二买候选`}
      extra={
        <Space wrap>
          <Select
            style={{ width: 170 }}
            placeholder="交易日"
            value={activeDate}
            onChange={setDate}
            options={(datesQ.data ?? []).map((d) => ({
              value: d.trade_date,
              label: `${d.trade_date}（${d.count}）`,
            }))}
          />
          <Select
            style={{ width: 150 }}
            allowClear
            placeholder="板块"
            value={tag}
            onChange={setTag}
            options={(signalsQ.data?.tags ?? []).map((t) => ({ value: t, label: t }))}
          />
          <Select
            style={{ width: 130 }}
            allowClear
            placeholder="力度"
            value={minStrength}
            onChange={setMinStrength}
            options={[
              { value: 0.1, label: '🔥 ≥0.10' },
              { value: 0.05, label: '⚡ ≥0.05' },
            ]}
          />
        </Space>
      }
    >
      {signalsQ.error ? (
        <Alert
          type="error"
          showIcon
          message="源数据读取失败"
          description={String(signalsQ.error)}
        />
      ) : (
        <>
          <Row gutter={16} style={{ marginBottom: 12 }}>
            <Col span={6}>
              <Statistic title="候选数" value={items.length} />
            </Col>
            <Col span={6}>
              <Statistic title="🔥 强信号" value={tierCount.hot} valueStyle={{ color: '#cf1322' }} />
            </Col>
            <Col span={6}>
              <Statistic title="⚡ 中信号" value={tierCount.warm} valueStyle={{ color: '#d46b08' }} />
            </Col>
            <Col span={6}>
              <Statistic title="板块数" value={new Set(items.map((i) => i.main_tag).filter(Boolean)).size} />
            </Col>
          </Row>
          <Table
            size="small"
            rowKey="code"
            loading={signalsQ.isLoading}
            dataSource={items}
            columns={signalColumns}
            pagination={{ pageSize: 50, showSizeChanger: false }}
            scroll={{ x: 900 }}
          />
        </>
      )}
    </Card>
  )

  // ------------------------------------------------------------ Tab: 持仓
  const watchRows = watchQ.data ?? []
  const heldCount = watchRows.filter((w) => w.status === 'held').length
  const stopHitCount = watchRows.filter((w) => w.stop_hit).length

  const watchTab = (
    <Card
      size="small"
      title="我的关注与持仓"
      extra={
        <Space>
          <span style={{ color: '#999' }}>
            共 {watchRows.length} 条 · 持仓 {heldCount} 条 · 破止损 {stopHitCount} 条
          </span>
        </Space>
      }
    >
      {watchQ.error ? (
        <Alert type="error" showIcon message="读取失败" description={String(watchQ.error)} />
      ) : watchRows.length === 0 ? (
        <Alert
          type="info"
          showIcon
          message="还没有跟踪记录"
          description="到「今日信号」页点某一行的「关注」，即可加入这里。"
        />
      ) : (
        <Table
          size="small"
          rowKey="id"
          loading={watchQ.isLoading}
          dataSource={watchRows}
          columns={watchColumns}
          pagination={{ pageSize: 20, showSizeChanger: false }}
          scroll={{ x: 1100 }}
        />
      )}
    </Card>
  )

  // ------------------------------------------------------------ Tab: 复盘
  const review = reviewQ.data
  const dayColumns: ColumnsType<NonNullable<typeof review>['by_date'][number]> = [
    { title: '信号日', dataIndex: 'trade_date', width: 110 },
    { title: '数量', dataIndex: 'count', width: 80 },
    {
      title: '胜率',
      dataIndex: 'win_rate',
      width: 90,
      render: (v: number) => `${v.toFixed(1)}%`,
    },
    {
      title: '平均收益',
      dataIndex: 'avg_return',
      width: 110,
      render: (v: number) => <span style={{ color: upDown(v) }}>{pct(v)}</span>,
    },
    {
      title: '平均超额',
      dataIndex: 'avg_excess',
      width: 110,
      render: (v: number) => <span style={{ color: upDown(v) }}>{pct(v)}</span>,
    },
    {
      title: '当日全市场中位',
      dataIndex: 'market_median',
      width: 130,
      render: (v: number) => <span style={{ color: upDown(v) }}>{pct(v)}</span>,
    },
  ]

  const groupColumns = (label: string): ColumnsType<{ samples: number; win_rate: number; avg_return: number; avg_excess: number; tier?: string; tag?: string }> => [
    {
      title: label,
      dataIndex: 'tier',
      render: (_: unknown, r) =>
        r.tier ? (
          <Tag color={TIER_TAG[r.tier]?.color}>{TIER_TAG[r.tier]?.icon} {r.tier}</Tag>
        ) : (
          r.tag || '—'
        ),
    },
    { title: '样本', dataIndex: 'samples', width: 80 },
    { title: '胜率', dataIndex: 'win_rate', width: 90, render: (v: number) => `${v.toFixed(1)}%` },
    {
      title: '平均收益',
      dataIndex: 'avg_return',
      width: 110,
      render: (v: number) => <span style={{ color: upDown(v) }}>{pct(v)}</span>,
    },
    {
      title: '平均超额',
      dataIndex: 'avg_excess',
      width: 110,
      render: (v: number) => <span style={{ color: upDown(v) }}>{pct(v)}</span>,
    },
  ]

  const reviewTab = (
    <Space direction="vertical" style={{ width: '100%' }} size={12}>
      <Card
        size="small"
        title="历史信号后验表现"
        extra={
          <Select
            style={{ width: 120 }}
            value={horizon}
            onChange={setHorizon}
            options={[3, 5, 10].map((n) => ({ value: n, label: `持有 ${n} 日` }))}
          />
        }
      >
        {reviewQ.error ? (
          <Alert type="error" showIcon message="复盘计算失败" description={String(reviewQ.error)} />
        ) : review ? (
          <>
            <Alert type="info" showIcon message={review.note} style={{ marginBottom: 12 }} />
            <Row gutter={16}>
              <Col span={4}>
                <Statistic title="样本" value={review.samples} />
              </Col>
              <Col span={4}>
                <Statistic title="交易日" value={review.days} />
              </Col>
              <Col span={5}>
                <Statistic
                  title="胜率（按日等权）"
                  value={review.win_rate ?? 0}
                  suffix="%"
                  valueStyle={{ color: (review.win_rate ?? 0) >= 50 ? '#cf1322' : '#3f8600' }}
                />
              </Col>
              <Col span={5}>
                <Statistic
                  title="平均收益（按日等权）"
                  value={review.avg_return ?? 0}
                  precision={2}
                  suffix="%"
                  valueStyle={{ color: upDown(review.avg_return) }}
                />
              </Col>
              <Col span={6}>
                <Statistic
                  title="平均超额（vs 全市场）"
                  value={review.avg_excess ?? 0}
                  precision={2}
                  suffix="%"
                  valueStyle={{ color: upDown(review.avg_excess) }}
                />
              </Col>
            </Row>
            <Typography.Paragraph type="secondary" style={{ marginTop: 12, marginBottom: 0 }}>
              对照（按信号条数加权）：胜率 {review.win_rate_sample ?? '—'}% · 平均收益{' '}
              {review.avg_return_sample ?? '—'}%。若两者差异很大，说明结论被某几天的高信号量带偏了。
            </Typography.Paragraph>
          </>
        ) : null}
      </Card>

      {review && (
        <Row gutter={12}>
          <Col span={14}>
            <Card size="small" title="按交易日">
              <Table
                size="small"
                rowKey="trade_date"
                dataSource={review.by_date}
                columns={dayColumns}
                pagination={{ pageSize: 10, showSizeChanger: false }}
              />
            </Card>
          </Col>
          <Col span={10}>
            <Card size="small" title="按力度分档" style={{ marginBottom: 12 }}>
              <Table
                size="small"
                rowKey={(r) => String(r.tier)}
                dataSource={review.by_tier}
                columns={groupColumns('力度档')}
                pagination={false}
              />
            </Card>
            <Card size="small" title="按板块（样本数 Top）">
              <Table
                size="small"
                rowKey={(r) => String(r.tag)}
                dataSource={review.by_tag}
                columns={groupColumns('板块')}
                pagination={{ pageSize: 6, showSizeChanger: false }}
              />
            </Card>
          </Col>
        </Row>
      )}
    </Space>
  )

  // ------------------------------------------------------------ Tab: 健康
  const health = healthQ.data
  const maxFactor = Math.max(1, ...(health?.factor_series ?? []).map((s) => s.nonnull))

  const snapshotColumns: ColumnsType<ErMaiSnapshot> = [
    { title: '交易日', dataIndex: 'trade_date', width: 110 },
    {
      title: '状态',
      dataIndex: 'status',
      width: 130,
      render: (v: string) => <Tag color={runStatusColor(v)}>{v}</Tag>,
    },
    ...POOL_ORDER.map((k) => ({
      title: k,
      key: k,
      width: 64,
      render: (_: unknown, r: ErMaiSnapshot) => {
        const v = r.pools?.[k]
        return v == null ? '—' : v
      },
    })),
    { title: '生成时间', dataIndex: 'generated_at', width: 170 },
  ]

  const healthTab = (
    <Space direction="vertical" style={{ width: '100%' }} size={12}>
      <Card size="small" title="数据健康">
        {healthQ.error ? (
          <Alert type="error" showIcon message="健康检查失败" description={String(healthQ.error)} />
        ) : health ? (
          <>
            {(health.warnings ?? []).length > 0 && (
              <Alert
                type="warning"
                showIcon
                style={{ marginBottom: 12 }}
                message="发现异常"
                description={
                  <ul style={{ margin: 0, paddingLeft: 18 }}>
                    {health.warnings.map((w) => (
                      <li key={w}>{w}</li>
                    ))}
                  </ul>
                }
              />
            )}
            <Descriptions size="small" column={4} bordered>
              <Descriptions.Item label="最新交易日">
                {health.latest_trade_date ?? '—'}
              </Descriptions.Item>
              <Descriptions.Item label="当日信号数">{health.latest_count}</Descriptions.Item>
              <Descriptions.Item label="最近有因子日">
                {health.latest_factor_date ?? '—'}
                {health.latest_factor_nonnull != null && (
                  <Tag
                    style={{ marginLeft: 8 }}
                    color={
                      health.factor_baseline &&
                      health.latest_factor_nonnull < health.factor_baseline * 0.5
                        ? 'red'
                        : 'blue'
                    }
                  >
                    {health.latest_factor_nonnull}
                  </Tag>
                )}
              </Descriptions.Item>
              <Descriptions.Item label="近20日中位">
                {health.factor_baseline ?? '—'}
              </Descriptions.Item>
            </Descriptions>
            <Typography.Paragraph type="secondary" style={{ marginTop: 12 }}>
              最新交易日的 K 线是「进行中的笔」，分型必然为空，属正常现象，所以这里看的是
              <strong>最近一个有分型的交易日</strong>。若它低于近 20 日中位数的一半，说明因子层
              可能退化——那时页面上的「今日无信号」不可信。
            </Typography.Paragraph>
          </>
        ) : null}
      </Card>

      {health?.latest_snapshot && (
        <Card
          size="small"
          title={`当日运行漏斗 · ${health.latest_snapshot.trade_date}`}
          extra={
            <Tag color={runStatusColor(health.latest_snapshot.status)}>
              {health.latest_snapshot.status}
            </Tag>
          }
        >
          <Space size={10} wrap>
            {POOL_ORDER.filter((k) => health.latest_snapshot?.pools?.[k] != null).map(
              (k, i, arr) => (
                <span key={k} style={{ display: 'inline-flex', alignItems: 'center', gap: 10 }}>
                  <span>
                    <div style={{ fontSize: 12, color: '#999' }}>{POOL_LABEL[k]}</div>
                    <div style={{ fontSize: 22, fontWeight: 600 }}>
                      {health.latest_snapshot!.pools[k]}
                    </div>
                  </span>
                  {i < arr.length - 1 && <span style={{ color: '#ccc', fontSize: 18 }}>→</span>}
                </span>
              ),
            )}
          </Space>
          <Typography.Paragraph type="secondary" style={{ marginTop: 12, marginBottom: 0 }}>
            生成于 {health.latest_snapshot.generated_at}。状态不是 ok 的运行，结果不能当作
            「今日无信号」；池A 突然塌陷时优先怀疑因子层。
          </Typography.Paragraph>
        </Card>
      )}

      {health && (health.snapshots ?? []).length > 1 && (
        <Card size="small" title="近 20 次运行 · 池子变化">
          <Table
            size="small"
            rowKey="trade_date"
            dataSource={health.snapshots}
            columns={snapshotColumns}
            pagination={{ pageSize: 10, showSizeChanger: false }}
            scroll={{ x: 760 }}
          />
        </Card>
      )}

      {health && health.factor_series.length > 0 && (
        <Card size="small" title="近 45 天非空分型数">
          <div style={{ display: 'grid', gap: 3 }}>
            {health.factor_series.map((s) => (
              <div key={s.date} style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <span style={{ width: 72, fontSize: 12, color: '#999' }}>{s.date}</span>
                <div style={{ flex: 1, background: '#f0f0f0', height: 12, borderRadius: 2 }}>
                  <div
                    style={{
                      width: `${Math.min(100, (s.nonnull / maxFactor) * 100)}%`,
                      height: 12,
                      borderRadius: 2,
                      background: s.nonnull < 500 ? '#ff4d4f' : '#1677ff',
                    }}
                  />
                </div>
                <span style={{ width: 56, textAlign: 'right', fontSize: 12 }}>{s.nonnull}</span>
              </div>
            ))}
          </div>
        </Card>
      )}
    </Space>
  )

  // ------------------------------------------------------------ 渲染
  return (
    <>
      <Tabs
        defaultActiveKey="signals"
        items={[
          { key: 'signals', label: '今日信号', children: signalTab },
          { key: 'watch', label: '我的持仓', children: watchTab },
          { key: 'review', label: '复盘', children: reviewTab },
          { key: 'health', label: '数据健康', children: healthTab },
        ]}
      />

      <Modal
        forceRender
        open={!!modal}
        title={
          modal?.mode === 'create'
            ? `关注 ${modal.signal.code} ${modal.signal.name}`
            : modal?.mode === 'edit'
              ? `编辑 ${modal.row.code} ${modal.row.name}`
              : ''
        }
        onCancel={() => setModal(null)}
        onOk={submit}
        okText="保存"
        confirmLoading={createM.isPending || updateM.isPending}
      >
        <Form form={form} layout="vertical" style={{ marginTop: 12 }}>
          <Form.Item name="status" label="状态" rules={[{ required: true }]}>
            <Select options={STATUS_OPTIONS} />
          </Form.Item>
          <Row gutter={12}>
            <Col span={12}>
              <Form.Item name="entry_price" label="买入价">
                <InputNumber style={{ width: '100%' }} step={0.01} />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="position_pct" label="仓位 %">
                <InputNumber style={{ width: '100%' }} min={0} max={100} step={5} />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={12}>
            <Col span={12}>
              <Form.Item
                name="stop_loss"
                label="止损价"
                extra={
                  modal?.mode === 'create' && stopHint.source
                    ? `${stopHint.source}${stopHint.low != null ? `（分型低点 ${stopHint.low}）` : ''}`
                    : '可手动修改'
                }
              >
                <InputNumber style={{ width: '100%' }} step={0.01} />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="target_price" label="目标价">
                <InputNumber style={{ width: '100%' }} step={0.01} />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item name="note" label="备注">
            <Input.TextArea rows={2} placeholder="买入理由、观察点…" />
          </Form.Item>
        </Form>
      </Modal>
    </>
  )
}
