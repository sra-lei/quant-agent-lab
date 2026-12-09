const BASE = '/api'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!res.ok) {
    const detail = await res.text()
    throw new Error(`${res.status} ${detail}`)
  }
  return (await res.json()) as T
}

export const get = <T,>(path: string) => request<T>(path)
export const post = <T,>(path: string, body: unknown) =>
  request<T>(path, { method: 'POST', body: JSON.stringify(body) })
export const put = <T,>(path: string, body: unknown) =>
  request<T>(path, { method: 'PUT', body: JSON.stringify(body) })
export const patch = <T,>(path: string, body: unknown) =>
  request<T>(path, { method: 'PATCH', body: JSON.stringify(body) })
export const del = <T,>(path: string) => request<T>(path, { method: 'DELETE' })
// multipart 上传：不能带 Content-Type，交给浏览器补 boundary
export const postForm = <T,>(path: string, form: FormData) =>
  request<T>(path, { method: 'POST', body: form, headers: undefined })

// ---------------------------------------------------------------- types
export type Stance = 'long' | 'watch' | 'avoid'

export interface Health {
  status: string
  orchestrator: string
  provider: { name: string; ok: boolean; detail: string }
  agents: string[]
  demo_mode: boolean
}

export interface Signal {
  as_of: string
  run_id: string
  code: string
  name: string
  stance: Stance
  conviction: number
  sources: string[]
  rationale: string
}

export interface RunSummary {
  run_id: string
  goal: string
  status: string
  orchestrator: string
  started_at: string | null
  error: string | null
}

export interface Strategy {
  strategy_id: number
  name: string
  kind: string
  params: Record<string, unknown>
  enabled: boolean
}

export interface Review {
  review_id: string
  period: string
  samples: number
  hit_rate: number
  avg_return: number
  improvements: string[]
}

export interface Conclusion {
  summary: string
  picks: Array<{
    code: string
    name: string
    stance: Stance
    conviction: number
    sources: string[]
    rationale: string
  }>
  disagreements: Array<{ code: string; agents: string[]; summary: string }>
  risk_notes: string[]
}

export interface RunResult {
  run_id: string
  status: string
  conclusion: Conclusion | null
  snapshot_source: string | null
  traces: Array<{ agent: string; status: string; duration_ms: number }>
}

// ---------------------------------------------------------------- agents
export type OutputFormatType = 'json_schema' | 'markdown_table' | 'text'

export interface AgentTool {
  key: string
  label: string
  description: string
  params: string[]
}

export interface WorkflowStep {
  name: string
  instruction: string
}

export interface AgentOutputFormat {
  type: OutputFormatType
  schema?: Record<string, unknown>
}

export interface AgentConfig {
  agent_id: string
  name: string
  role: string
  profile: string
  task: string
  workflow: WorkflowStep[]
  tools: string[]
  output_format: AgentOutputFormat
  output_spec: string
  enabled: boolean
  builtin: boolean
  /** 来源标识：空=自建；有值=外部复刻 */
  origin: string
  updated_at: string | null
}

export interface AgentMeta {
  tools: AgentTool[]
  output_formats: Array<{ type: OutputFormatType; label: string; description: string }>
  default_schema: Record<string, unknown>
}

export interface AgentToolCallRecord {
  tool: string
  args?: Record<string, unknown>
  result?: unknown
  error?: string
}

export interface AgentRunResult {
  agent_id: string
  output: unknown
  raw: string
  format_ok: boolean
  error: string | null
  tokens: number
  mock: boolean
  tool_calls: AgentToolCallRecord[]
  rounds: number
  prompt_preview: string
  report_id?: string
}

export interface AgentReportSummary {
  report_id: string
  agent_id: string
  agent_name: string
  title: string
  format: 'text' | 'json'
  tokens: number
  rounds: number
  mock: boolean
  tool_calls: AgentToolCallRecord[]
  input: Record<string, unknown>
  created_at: string | null
  length: number
}

export interface AgentReport extends AgentReportSummary {
  content: string
}

// ---------------------------------------------------------------- dashboard
export type ModuleStatus = 'ok' | 'degraded' | 'missing'

export interface DashboardModule<T> {
  status: ModuleStatus
  source: string
  as_of?: string
  note?: string
  //: 后端读取失败时为 null，前端必须显示占位而不是把空数据画成 0
  data: T | null
}

export interface PanoramaData {
  brief: string
  phase: { key: string; label: string; since: string; days: number }
  sentiment_index: { today: number; yesterday: number; delta: number; trend_5d: string }
  core_conflict: {
    text: string
    evidences: Array<{ label: string; value: string; change: string }>
  }
}

export interface FlowItem {
  board: string
  net_inflow_yi?: number
  net_outflow_yi?: number
  change_pct: number
  leader: string
}

export interface CapitalFlowData {
  net_inflow_top: FlowItem[]
  net_outflow_top: FlowItem[]
  note?: string
}

export interface SentimentPoint {
  date: string
  value: number
}

export interface ExtremeItem {
  type: 'stock' | 'board'
  code: string
  name: string
  reason: string
  side: 'hot' | 'cold'
}

export interface SentimentData {
  series: SentimentPoint[]
  ma20: number
  extremes: ExtremeItem[]
}

export interface OpportunityData {
  axes: string[]
  today: number[]
  ma5: number[]
  picks: Array<{ direction: string; conviction: number; reason: string }>
}

export interface RiskItem {
  level: 'high' | 'medium' | 'low'
  title: string
  evidence: string
  source: string
  time: string
}

export interface Position {
  code: string
  name: string
  cost: number
  price: number
  pnl_pct: number
  weight: number
  hot_board: string
}

export interface PortfolioData {
  summary: {
    total_pnl: number
    total_pnl_pct: number
    today_pnl: number
    //: 热点匹配需要板块热度数据，未接入时为 null，页面显示「—」
    match_score: number | null
  }
  positions: Position[]
  advices: Array<{ code: string; action: string; reason: string; trigger: string }>
}

export interface DashboardPayload {
  as_of: string
  generated_at: string
  mock: boolean
  //: 缓存元信息：mode=intraday/closed，hit 表示直接命中缓存
  cache?: {
    mode: string
    hit: boolean
    source: string | null
    age_s: number | null
    ttl_s: number | null
    refreshed: boolean
  }
  degraded_modules: string[]
  pending_modules?: Array<{ key: string; label: string; reason: string }>
  modules: {
    panorama: DashboardModule<PanoramaData>
    sentiment: DashboardModule<SentimentData>
    opportunity: DashboardModule<OpportunityData>
    risks: DashboardModule<{ items: RiskItem[] }>
    portfolio: DashboardModule<PortfolioData>
  }
}

export type AgentConfigPayload = Omit<AgentConfig, 'agent_id' | 'builtin' | 'origin' | 'updated_at'>

export interface AgentVersion {
  version: number
  note: string
  created_at: string | null
  payload: {
    name: string
    role: string
    profile: string
    task: string
    workflow: WorkflowStep[]
    tools: string[]
    output_format: AgentOutputFormat
    output_spec: string
    enabled: boolean
  }
}

export interface AgentVersionDiff {
  before_label: string
  after_label: string
  changes: Array<{ field: string; label: string; before: unknown; after: unknown }>
}

// ---------------------------------------------------------------- er mai
export type ErMaiTier = 'hot' | 'warm' | 'normal'
export type ErMaiWatchStatus = 'watch' | 'held' | 'closed' | 'dropped'

export interface ErMaiDateItem {
  trade_date: string
  count: number
  top_strength: number | null
  status: string
  pools: Record<string, number | null> | null
}

export interface ErMaiWatch {
  id: number
  status: ErMaiWatchStatus
  entry_date: string | null
  entry_price: number | null
  stop_loss: number | null
  target_price: number | null
  position_pct: number | null
  note: string
  updated_at: string | null
}

export interface ErMaiSignal {
  trade_date: string
  code: string
  name: string
  close: number | null
  strength: number | null
  tier: ErMaiTier
  pct_3d: number | null
  amplitude: number | null
  ma5: number | null
  ma20: number | null
  main_tag: string
  signal_source: string
  signal_date: string | null
  vol_shrink: number | null
  vol_expand: number | null
  watch: ErMaiWatch | null
}

export interface ErMaiSignalsResp {
  trade_date: string | null
  count: number
  tags: string[]
  items: ErMaiSignal[]
}

export interface ErMaiWatchRow {
  id: number
  trade_date: string
  code: string
  name: string
  status: ErMaiWatchStatus
  entry_date: string | null
  entry_price: number | null
  stop_loss: number | null
  target_price: number | null
  position_pct: number | null
  note: string
  updated_at: string | null
  last_price: number | null
  pnl_pct: number | null
  to_stop_pct: number | null
  stop_hit: boolean
}

export interface ErMaiReviewGroup {
  samples: number
  win_rate: number
  avg_return: number
  avg_excess: number
  tier?: string
  tag?: string
}

export interface ErMaiReviewDay {
  trade_date: string
  count: number
  win_rate: number
  avg_return: number
  avg_excess: number
  market_median: number
  end_date: string
}

export interface ErMaiReview {
  horizon: number
  samples: number
  days: number
  win_rate: number | null
  avg_return: number | null
  avg_excess: number | null
  win_rate_sample: number | null
  avg_return_sample: number | null
  by_date: ErMaiReviewDay[]
  by_tier: ErMaiReviewGroup[]
  by_tag: ErMaiReviewGroup[]
  note: string
}

export interface ErMaiSnapshot {
  trade_date: string
  generated_at: string
  status: string
  status_raw?: string
  pools: Record<string, number | null>
  doc_url?: string
}

export interface ErMaiHealth {
  signal_db: string
  latest_trade_date: string | null
  latest_count: number
  latest_factor_date?: string
  latest_factor_nonnull?: number
  factor_baseline?: number
  factor_series: Array<{ date: string; nonnull: number }>
  snapshots?: ErMaiSnapshot[]
  latest_snapshot?: ErMaiSnapshot | null
  warnings: string[]
}

export interface ErMaiStopSuggest {
  fractal_low: number | null
  stop_loss: number | null
  source: string
  code?: string
  trade_date?: string
  signal_date?: string
}

// ---------------------------------------------------------------- settings
export interface ProviderInfo {
  name: string
  label: string
  description: string
  limits: string
  configured: boolean
  active: boolean
  ok: boolean | null
  detail: string
  latency_ms: number | null
}

export interface ToolInfo {
  key: string
  label: string
  description: string
  params: string[]
  requires: string | null
  requires_label: string
  status: 'ok' | 'blocked'
  reason: string
  costly: boolean
  sample_args: Record<string, unknown>
}

export interface ToolsResp {
  items: ToolInfo[]
  total: number
  ok_count: number
  dependencies: Record<string, { ok: boolean; detail: string }>
}

export interface ToolTestResult {
  key: string
  ok: boolean
  error: string | null
  latency_ms: number
  preview: string
  sample_args?: Record<string, unknown>
}

export interface ToolTestAllResp {
  results: ToolTestResult[]
  passed: number
  failed: string[]
  skipped: string[]
  total: number
  total_ms: number
}

// ------------------------------------------------------------------ 策略回测
export interface StrategyPreset {
  kind: string
  label: string
  desc: string
  params: Record<string, unknown>
}

export interface StrategyMetrics {
  periods?: number
  avg?: number
  win_rate?: number
  total?: number
  mdd?: number
  best?: number
  worst?: number
}

export interface StrategyRunResult {
  run_id: string
  kind: string
  label: string
  params: Record<string, unknown>
  duration_ms: number
  metrics: StrategyMetrics
  random: Record<string, number | null>
  extra: Record<string, unknown>
}

export interface StrategyRunStart {
  run_id: string
  status: string
  kind: string
  label: string
}

export interface StrategyRunSummary {
  run_id: string
  kind: string
  label: string
  status: string
  params: Record<string, unknown>
  metrics: StrategyMetrics
  random: Record<string, number | null>
  extra: Record<string, unknown>
  duration_ms: number
  error: string | null
  created_at: string | null
}

// ------------------------------------------------------------------ 持仓
export interface ThsImportRow {
  trade_date: string
  stock_code: string
  stock_name: string
  side: 'buy' | 'sell'
  quantity: number
  price: number
  fee: number
  action: 'new_position' | 'add_trade' | 'duplicate' | 'skipped'
  note: string
}

export interface ThsImportResult {
  dry_run: boolean
  summary: {
    total_rows: number
    imported: number
    duplicate: number
    skipped: number
    created_positions: number
    affected_positions: number
    buy: number
    sell: number
    amount: number
  }
  preview: ThsImportRow[]
  preview_truncated: boolean
  skipped_rows: { row: number; code: string; reason: string }[]
  warnings: string[]
  affected_position_ids: string[]
}

export interface Holding {
  position_id: string
  stock_code: string
  stock_name: string
  status: 'holding' | 'closed'
  open_date: string
  avg_cost: number
  quantity: number
  initial_quantity: number
  realized_pnl: number
  stop_loss: number | null
  target_price: number | null
  note: string
  close_date: string | null
  created_at: string | null
  price: number | null
  prev_close: number | null
  price_date: string | null
  cost_value: number
  market_value: number | null
  /** 扣掉预估卖出费用后的浮动盈亏（与同花顺/券商口径一致） */
  pnl: number | null
  /** 毛浮动盈亏：市值 − 成本 */
  pnl_gross: number | null
  /** 预估卖出费用（印花税 + 佣金 + 过户费） */
  est_sell_fee: number | null
  pnl_pct: number | null
  today_pnl: number | null
  to_stop_pct: number | null
}

export interface PositionsSummary {
  holding_count: number
  closed_count: number
  market_value: number
  cash_balance: number | null
  cash_flow_count: number
  total_assets: number | null
  cost_value: number
  unrealized_pnl: number
  unrealized_pnl_gross: number
  est_sell_fee: number
  unrealized_pct: number | null
  today_pnl: number
  realized_pnl: number
  closed_win_rate: number | null
}

export interface PositionsResponse {
  items: Holding[]
  summary: PositionsSummary
}

export interface CashFlow {
  flow_id: string
  direction: 'in' | 'out'
  amount: number
  flow_date: string
  note: string
  created_at: string | null
}

export interface PositionTrade {
  trade_id: string
  side: 'buy' | 'sell'
  trade_date: string
  price: number
  quantity: number
  fee: number
  note: string
}

export interface CreatePositionPayload {
  stock_code: string
  stock_name?: string
  quantity: number
  price: number
  open_date: string
  stop_loss?: number | null
  target_price?: number | null
  fee?: number
  note?: string
}

export interface TradePayload {
  quantity: number
  price: number
  trade_date: string
  fee?: number
  note?: string
}

// ---------------------------------------------------------------- 策略信号
export interface StrategySignal {
  trade_date: string
  code: string
  name: string
  close: number | null
  strength: number | null
  tier: 'hot' | 'warm' | 'normal'
  pct_3d: number | null
  amplitude: number | null
  ma5: number | null
  ma20: number | null
  main_tag: string
  signal_source: string
  signal_date: string | null
}

// ---------------------------------------------------------------- 多策略信号
export type StrategyStatus = 'falsified' | 'partial' | 'unverified'

export interface StrategyTag {
  strategy: string
  label: string
  kind: 'event' | 'ranking'
  status: StrategyStatus
  score: number | null
  rank: number | null
  percentile: number | null
  trigger: string
  evidence: Record<string, unknown>
}

export interface MultiStrategyItem {
  code: string
  name: string
  trade_date: string
  tags: StrategyTag[]
  strategy_count: number
  best_score: number | null
  best_rank: number | null
  is_new: boolean
}

export interface MultiStrategyStrategy {
  strategy: string
  label: string
  kind: 'event' | 'ranking'
  status: StrategyStatus
  note: string
  count: number
}

export interface PerformanceHold {
  strategy: string
  basis: 'signal' | 'period'
  hold: number
  sample_n: number
  win_rate: number | null
  mean_ret: number | null
  median_ret: number | null
  start_date: string | null
  end_date: string | null
  note: string
  updated_at: string | null
}

export interface StrategyPerformance {
  strategy: string
  label: string
  kind: 'event' | 'ranking'
  status: StrategyStatus
  basis: 'signal' | 'period'
  holds: PerformanceHold[]
}

export interface MultiStrategyResponse {
  trade_date: string | null
  view: 'by_code' | 'flat'
  count: number
  total: number
  multi_hit: number
  new_count: number
  items: MultiStrategyItem[]
  strategies: MultiStrategyStrategy[]
}

// ------------------------------------------------------------------ 定时任务
export interface ScheduleItem {
  job_id: string
  name: string
  agent_id: string
  agent_name: string
  cron: string
  enabled: boolean
  input: Record<string, unknown>
  last_run_at: string | null
  last_status: 'never' | 'success' | 'failed' | 'busy' | 'running'
  last_error: string | null
  last_report_id: string | null
  next_run_at: string | null
  created_at: string | null
}

export interface SchedulePayload {
  name?: string
  agent_id: string
  cron: string
  enabled?: boolean
  input?: Record<string, unknown>
}

export interface ScheduleRun {
  id: number
  trigger_type: string
  status: string
  started_at: string | null
  finished_at: string | null
  duration_ms: number | null
  report_id: string | null
  tokens: number
  error: string | null
}


// ------------------------------------------------------- 个股深度分析
export type DeepStepStatus = 'pending' | 'running' | 'done' | 'failed'

export interface DeepStep {
  key: string
  agent_id: string
  label: string
  status: DeepStepStatus
  output: string
  error: string | null
  tokens: number
  rounds: number
  report_id: string | null
  /** 数据快照日：同一快照日 + 同一问题会直接复用旧报告 */
  data_as_of?: string
  /** 综合分析用到的四份报告 id（缓存校验用） */
  source_reports?: string[]
  started_at: string | null
  finished_at: string | null
}

export interface DeepRun {
  run_id: string
  code: string
  stock_name: string
  question: string
  status: 'running' | 'done' | 'partial' | 'failed'
  steps: DeepStep[]
  error: string | null
  created_at: string | null
  finished_at: string | null
}

export interface DeepCreateResponse {
  run_id: string
  code: string
  status: string
}

export const api = {
  // 个股深度分析（复刻的评估流程）
  deepAnalysis: (body: { code: string; question?: string; analysts?: string[]; force?: boolean }) =>
    post<DeepCreateResponse>('/deep-analysis', body),
  deepAnalysisRun: (runId: string) => get<DeepRun>(`/deep-analysis/${runId}`),
  deepAnalysisRuns: (limit = 20, code?: string) =>
    get<DeepRun[]>(`/deep-analysis?limit=${limit}${code ? `&code=${code}` : ''}`),

  health: () => get<Health>('/health'),
  signals: () => get<Signal[]>('/signals'),
  runs: () => get<RunSummary[]>('/runs'),
  strategies: () => get<Strategy[]>('/strategies'),
  reviews: () => get<Review[]>('/reviews'),
  createStrategy: (body: Omit<Strategy, 'strategy_id'>) => post<{ strategy_id: number }>('/strategies', body),
  deleteStrategy: (id: number) => del<{ deleted: number }>(`/strategies/${id}`),
  createRun: (body: { goal: string; universe: string[]; capital: number; risk: string }) =>
    post<RunResult>('/runs', body),

  // 策略信号（当前只有二买一个来源）
  strategySignals: (days = 10, limit = 300) =>
    get<{ count: number; items: StrategySignal[] }>(`/er-mai/signals/recent?days=${days}&limit=${limit}`),

  multiStrategySignals: (params: {
    date?: string
    strategy?: string
    view?: 'by_code' | 'flat'
    onlyNew?: boolean
    limit?: number
  } = {}) => {
    const q = new URLSearchParams()
    if (params.date) q.set('date', params.date)
    if (params.strategy) q.set('strategy', params.strategy)
    if (params.view) q.set('view', params.view)
    if (params.onlyNew) q.set('only_new', 'true')
    q.set('limit', String(params.limit ?? 300))
    return get<MultiStrategyResponse>(`/strategy-signals?${q.toString()}`)
  },

  strategyPerformance: () => get<StrategyPerformance[]>('/strategy-signals/performance'),

  multiStrategyDates: (limit = 30) =>
    get<{ trade_date: string; count: number }[]>(`/strategy-signals/dates?limit=${limit}`),

  agentMeta: () => get<AgentMeta>('/agents/meta'),
  agents: () => get<AgentConfig[]>('/agents'),
  createAgent: (body: AgentConfigPayload) => post<AgentConfig>('/agents', body),
  updateAgent: (id: string, body: AgentConfigPayload) => put<AgentConfig>(`/agents/${id}`, body),
  deleteAgent: (id: string) => del<{ deleted: string }>(`/agents/${id}`),
  runAgent: (id: string, input: Record<string, unknown>) =>
    post<AgentRunResult>(`/agents/${id}/run`, { input }),

  agentVersions: (id: string) => get<AgentVersion[]>(`/agents/${id}/versions`),
  agentVersionDiff: (id: string, version: number, against?: number) =>
    get<AgentVersionDiff>(
      `/agents/${id}/versions/${version}/diff${against ? `?against=${against}` : ''}`,
    ),
  restoreAgentVersion: (id: string, version: number) =>
    post<AgentConfig & { restored_from: number; new_version: number | null }>(
      `/agents/${id}/versions/${version}/restore`,
      {},
    ),

  reports: (agentId?: string) =>
    get<AgentReportSummary[]>(`/reports${agentId ? `?agent_id=${agentId}` : ''}`),
  report: (id: string) => get<AgentReport>(`/reports/${id}`),
  deleteReport: (id: string) => del<{ deleted: string }>(`/reports/${id}`),

  dashboard: (refresh = false) =>
    get<DashboardPayload>(`/dashboard${refresh ? '?refresh=1' : ''}`),

  // ---- 日线二买
  erMaiDates: (limit = 30) => get<ErMaiDateItem[]>(`/er-mai/dates?limit=${limit}`),
  erMaiSignals: (params: { date?: string; tag?: string; minStrength?: number } = {}) => {
    const q = new URLSearchParams()
    if (params.date) q.set('date', params.date)
    if (params.tag) q.set('tag', params.tag)
    if (params.minStrength != null) q.set('min_strength', String(params.minStrength))
    const s = q.toString()
    return get<ErMaiSignalsResp>(`/er-mai/signals${s ? `?${s}` : ''}`)
  },
  erMaiStopSuggest: (code: string, date: string) =>
    get<ErMaiStopSuggest>(`/er-mai/stop-suggest?code=${code}&date=${date}`),
  erMaiWatch: (status?: string) =>
    get<ErMaiWatchRow[]>(`/er-mai/watch${status ? `?status=${status}` : ''}`),
  erMaiCreateWatch: (body: {
    trade_date: string
    stock_code: string
    status?: string
    entry_date?: string | null
    entry_price?: number | null
    stop_loss?: number | null
    target_price?: number | null
    position_pct?: number | null
    note?: string
  }) => post<ErMaiWatch>('/er-mai/watch', body),
  erMaiUpdateWatch: (id: number, body: Record<string, unknown>) =>
    patch<ErMaiWatch>(`/er-mai/watch/${id}`, body),
  erMaiDeleteWatch: (id: number) => del<{ deleted: number }>(`/er-mai/watch/${id}`),
  erMaiReview: (params: { from?: string; to?: string; horizon?: number } = {}) => {
    const q = new URLSearchParams()
    if (params.from) q.set('from', params.from)
    if (params.to) q.set('to', params.to)
    if (params.horizon) q.set('horizon', String(params.horizon))
    const s = q.toString()
    return get<ErMaiReview>(`/er-mai/review${s ? `?${s}` : ''}`)
  },
  erMaiHealth: () => get<ErMaiHealth>('/er-mai/health'),

  // ---- 持仓
  positions: (status: 'all' | 'holding' | 'closed' = 'all') =>
    get<PositionsResponse>(`/positions?status=${status}`),
  createPosition: (body: CreatePositionPayload) => post<{ position_id: string }>('/positions', body),
  updatePosition: (id: string, body: Record<string, unknown>) =>
    put<Holding>(`/positions/${id}`, body),
  buyPosition: (id: string, body: TradePayload) => post<Holding>(`/positions/${id}/buy`, body),
  sellPosition: (id: string, body: TradePayload) => post<Holding>(`/positions/${id}/sell`, body),
  positionTrades: (id: string) => get<PositionTrade[]>(`/positions/${id}/trades`),
  importThs: (file: File, dryRun: boolean) => {
    const form = new FormData()
    form.append('file', file)
    return postForm<ThsImportResult>(`/positions/import/ths?dry_run=${dryRun}`, form)
  },
  updateTrade: (id: string, tradeId: string, body: { fee?: number; note?: string }) =>
    put<Holding>(`/positions/${id}/trades/${tradeId}`, body),
  deletePosition: (id: string) => del<{ deleted: string }>(`/positions/${id}`),
  cashFlows: () =>
    get<{ items: CashFlow[]; cash_balance: number }>('/positions/cash'),
  addCashFlow: (body: { direction: 'in' | 'out'; amount: number; flow_date: string; note?: string }) =>
    post<{ cash_balance: number }>('/positions/cash', body),
  deleteCashFlow: (flowId: string) =>
    del<{ deleted: string; cash_balance: number }>(`/positions/cash/${flowId}`),

  // ---- 策略回测
  strategyPresets: () => get<StrategyPreset[]>('/strategies/presets'),
  runStrategy: (kind: string, params: Record<string, unknown> = {}, permutations = 20) =>
    post<StrategyRunStart>('/strategies/run', { kind, params, permutations }),
  strategyRun: (runId: string) => get<StrategyRunSummary>(`/strategies/runs/${runId}`),
  strategyRuns: (kind?: string, limit = 30) =>
    get<StrategyRunSummary[]>(`/strategies/runs?limit=${limit}${kind ? `&kind=${kind}` : ''}`),

  // ---- 设置：数据源与工具
  settingsProviders: (probe = true) =>
    get<ProviderInfo[]>(`/settings/providers?probe=${probe}`),
  settingsTestProvider: (name: string) =>
    post<{ name: string; ok: boolean; detail: string; latency_ms: number; configured: boolean }>(
      `/settings/providers/${encodeURIComponent(name)}/test`,
      {},
    ),
  settingsTools: (probe = true) => get<ToolsResp>(`/settings/tools?probe=${probe}`),
  settingsTestTool: (key: string) =>
    post<ToolTestResult>(`/settings/tools/${encodeURIComponent(key)}/test`, {}),
  settingsTestAll: (includeCostly = false) =>
    post<ToolTestAllResp>(`/settings/tools/test-all?include_costly=${includeCostly}`, {}),

  // ---- 定时任务
  schedules: () => get<ScheduleItem[]>('/schedules'),
  createSchedule: (body: SchedulePayload) => post<ScheduleItem>('/schedules', body),
  updateSchedule: (id: string, body: Partial<SchedulePayload>) =>
    put<ScheduleItem>(`/schedules/${id}`, body),
  deleteSchedule: (id: string) => del<{ deleted: string }>(`/schedules/${id}`),
  runSchedule: (id: string) =>
    post<{ accepted: string; message: string }>(`/schedules/${id}/run`, {}),
  scheduleRuns: (id: string, limit = 20) =>
    get<ScheduleRun[]>(`/schedules/${id}/runs?limit=${limit}`),
}