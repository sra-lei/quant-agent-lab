"""SQLAlchemy models.

Design note: agent payloads are stored as JSON columns on purpose. Contracts
evolve faster than table schemas; only fields we actually query get a column.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def _now() -> datetime:
    return datetime.now()


class Run(Base):
    __tablename__ = "runs"

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    goal: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(24), default="pending")
    orchestrator: Mapped[str] = mapped_column(String(24), default="simple")
    started_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    cost_tokens: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class SnapshotRow(Base):
    __tablename__ = "snapshots"

    snapshot_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(64), ForeignKey("runs.run_id"), index=True)
    as_of: Mapped[str] = mapped_column(String(10), index=True)
    source: Mapped[str] = mapped_column(String(64), default="")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    quality: Mapped[dict] = mapped_column(JSON, default=dict)


class ViewRow(Base):
    __tablename__ = "views"

    view_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(64), ForeignKey("runs.run_id"), index=True)
    agent: Mapped[str] = mapped_column(String(48), index=True)
    snapshot_id: Mapped[str] = mapped_column(String(64), default="")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class ConclusionRow(Base):
    __tablename__ = "conclusions"

    conclusion_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(64), ForeignKey("runs.run_id"), index=True)
    as_of: Mapped[str] = mapped_column(String(10), index=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    disagreements: Mapped[list] = mapped_column(JSON, default=list)


class ReviewRow(Base):
    __tablename__ = "reviews"

    review_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    period: Mapped[str] = mapped_column(String(16), index=True)
    as_of: Mapped[str] = mapped_column(String(10), default="")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class Strategy(Base):
    __tablename__ = "strategies"

    strategy_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(48), default="value")
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class StrategyRun(Base):
    """一次策略回测的执行记录。

    回测结果只存指标，不存逐笔明细——明细体积大且可重跑复现。
    """

    __tablename__ = "strategy_runs"

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    kind: Mapped[str] = mapped_column(String(48), index=True)
    label: Mapped[str] = mapped_column(String(120), default="")
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    #: ok / failed
    status: Mapped[str] = mapped_column(String(16), default="ok")
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    random_ctl: Mapped[dict] = mapped_column(JSON, default=dict)
    extra: Mapped[dict] = mapped_column(JSON, default=dict)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class AgentTrace(Base):
    __tablename__ = "agent_traces"

    trace_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(64), index=True)
    agent: Mapped[str] = mapped_column(String(48), index=True)
    step: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(16), default="ok")
    input_digest: Mapped[str] = mapped_column(Text, default="")
    output_digest: Mapped[str] = mapped_column(Text, default="")
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0)
    tokens: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class AgentConfigRow(Base):
    """前端「智能体编辑器」持久化的配置。

    builtin=True 的条目由系统预置，可编辑但不可删除，agent_id 也不允许改。
    """

    __tablename__ = "agent_configs"

    agent_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    #: 一句话定位：你是谁、管什么、不管什么
    role: Mapped[str] = mapped_column(Text, default="")
    #: 角色画像：性格权重、信念、偏好、忌讳（从 role 里拆出来的）
    profile: Mapped[str] = mapped_column(Text, default="")
    #: 任务描述：这次/每天要完成什么，与「输出规范」分开——一个说做什么，一个说长什么样
    task: Mapped[str] = mapped_column(Text, default="")
    workflow: Mapped[list] = mapped_column(JSON, default=list)
    tools: Mapped[list] = mapped_column(JSON, default=list)
    output_format: Mapped[dict] = mapped_column(JSON, default=dict)
    #: 输出规范：报告模板、段落结构、必须出现的要素（自由文本，与 output_format 的类型互补）
    output_spec: Mapped[str] = mapped_column(Text, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    builtin: Mapped[bool] = mapped_column(Boolean, default=False)
    #: 来源标识：空=自建；'TauricResearch/TradingAgents'=外部复刻
    origin: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)


class AgentReport(Base):
    """智能体一次性生成的报告（试运行/手动调用都留档，便于在线回看）。"""

    __tablename__ = "agent_reports"

    report_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    agent_id: Mapped[str] = mapped_column(String(64), index=True)
    agent_name: Mapped[str] = mapped_column(String(120), default="")
    title: Mapped[str] = mapped_column(String(200), default="")
    content: Mapped[str] = mapped_column(Text, default="")
    #: text | json —— 决定前端用什么方式渲染
    format: Mapped[str] = mapped_column(String(16), default="text")
    input_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    tool_calls: Mapped[list] = mapped_column(JSON, default=list)
    tokens: Mapped[int] = mapped_column(Integer, default=0)
    rounds: Mapped[int] = mapped_column(Integer, default=0)
    mock: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class AgentConfigVersion(Base):
    """配置版本快照。

    每次有效修改写一条；回滚也是"写一条新版本"，历史永不覆写。
    """

    __tablename__ = "agent_config_versions"
    __table_args__ = (UniqueConstraint("agent_id", "version", name="uq_agent_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    agent_id: Mapped[str] = mapped_column(String(64), index=True)
    version: Mapped[int] = mapped_column(Integer, index=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    note: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class ErMaiWatch(Base):
    """日线二买信号的人工跟踪记录。

    源信号在 ~/zvt-home/trade_signals.db（只读，由 daily_er_mai.py 写入）。
    这里只存"我对这条信号做了什么"，不复制源数据，避免双写不一致。
    """

    __tablename__ = "er_mai_watch"
    __table_args__ = (UniqueConstraint("trade_date", "stock_code", name="uq_er_mai_watch"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trade_date: Mapped[str] = mapped_column(String(10), index=True)
    stock_code: Mapped[str] = mapped_column(String(10), index=True)
    stock_name: Mapped[str] = mapped_column(String(40), default="")
    #: watch 观察 / held 已买 / closed 已卖 / dropped 放弃
    status: Mapped[str] = mapped_column(String(12), default="watch", index=True)
    entry_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    entry_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    #: 创建时若未指定，由分型低点 × 0.98 自动生成；用户可覆盖
    stop_loss: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    position_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)


class ErMaiDaily(Base):
    """每个交易日的策略运行快照，用于数据健康监控。

    factor_nonnull 是核心健康指标：因子层退化时池 A 会凭空变少，
    但界面看起来只是"今天没机会"。有这条曲线才能提前发现异常。
    """

    __tablename__ = "er_mai_daily"

    trade_date: Mapped[str] = mapped_column(String(10), primary_key=True)
    pool_a: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pool_b: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pool_b2: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pool_c: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pool_d: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pool_e: Mapped[int | None] = mapped_column(Integer, nullable=True)
    factor_nonnull: Mapped[int | None] = mapped_column(Integer, nullable=True)
    market_state: Mapped[str] = mapped_column(String(16), default="")
    #: ok / NO_SIGNAL / COMPUTE_FAIL / DB_WRITE_FAIL / FEISHU_FAIL
    status: Mapped[str] = mapped_column(String(32), default="ok")
    doc_url: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class ScheduledJob(Base):
    """定时任务：到点自动跑某个智能体。

    cron 用标准 5 段表达式（分 时 日 月 周），时区固定 Asia/Shanghai。
    调度器本身不落库（APScheduler 用内存 store），启动时从本表重建。
    """

    __tablename__ = "scheduled_jobs"

    job_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), default="")
    agent_id: Mapped[str] = mapped_column(String(64), index=True)
    cron: Mapped[str] = mapped_column(String(64))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    #: 传给智能体的输入参数
    input_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    #: never / success / failed / busy
    last_status: Mapped[str] = mapped_column(String(16), default="never")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_report_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)


class Position(Base):
    """个股持仓（手动录入，与二买信号解耦）。

    卖出不删除记录：`quantity` 减到 0 时状态转 `closed`，保留完整历史与已实现盈亏，
    这样「卖出后的数据」依然可以复盘，而不是被覆盖掉。
    """

    __tablename__ = "positions"

    position_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    stock_code: Mapped[str] = mapped_column(String(16), index=True)
    stock_name: Mapped[str] = mapped_column(String(64), default="")
    #: holding / closed
    status: Mapped[str] = mapped_column(String(16), default="holding", index=True)
    open_date: Mapped[str] = mapped_column(String(16), default="")
    #: 当前持仓均价（买入时按加权平均滚动计算）
    avg_cost: Mapped[float] = mapped_column(Float, default=0.0)
    #: 当前剩余数量（股）
    quantity: Mapped[int] = mapped_column(Integer, default=0)
    initial_quantity: Mapped[int] = mapped_column(Integer, default=0)
    realized_pnl: Mapped[float] = mapped_column(Float, default=0.0)
    stop_loss: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")
    close_date: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)


class CashFlow(Base):
    """资金转入/取出流水。

    可用余额不再手填，而是由「转入 - 取出 - 买入 + 卖出」实时算出，
    这样任何一笔交易或出入金都会自动反映到余额上。
    """

    __tablename__ = "cash_flows"

    flow_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    #: in（转入）/ out（取出）
    direction: Mapped[str] = mapped_column(String(8))
    amount: Mapped[float] = mapped_column(Float)
    flow_date: Mapped[str] = mapped_column(String(16))
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class AccountState(Base):
    """账户级键值状态，目前只存可用余额。"""

    __tablename__ = "account_state"

    key: Mapped[str] = mapped_column(String(32), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)


class PositionTrade(Base):
    """持仓买卖流水。持仓的均价与已实现盈亏都能由流水重算出来。"""

    __tablename__ = "position_trades"

    trade_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    position_id: Mapped[str] = mapped_column(String(64), index=True)
    #: buy / sell
    side: Mapped[str] = mapped_column(String(8))
    trade_date: Mapped[str] = mapped_column(String(16))
    #: 成交时间 HH:MM:SS，交割单导入时带上；手工录入为空
    trade_time: Mapped[str] = mapped_column(String(8), default="")
    price: Mapped[float] = mapped_column(Float)
    quantity: Mapped[int] = mapped_column(Integer)
    fee: Mapped[float] = mapped_column(Float, default=0.0)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class ScheduledJobRun(Base):
    """定时任务执行历史。每次触发一条，running 先写、结束后更新。"""

    __tablename__ = "scheduled_job_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(String(64), index=True)
    #: schedule（定时触发）/ manual（手动点「立即执行」）
    trigger_type: Mapped[str] = mapped_column(String(16), default="schedule")
    #: running / success / failed / busy
    status: Mapped[str] = mapped_column(String(16), default="running")
    started_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    report_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    tokens: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class StrategySignal(Base):
    """多策略统一信号。一行 = 某策略在某交易日筛出的一个标的。

    同一标的可被多个策略命中，靠 (strategy, trade_date, code) 唯一约束保证幂等；
    跨策略聚合（多标签）在查询层做，不在这里冗余。
    """

    __tablename__ = "strategy_signals"
    __table_args__ = (UniqueConstraint("strategy", "trade_date", "code", name="uq_strategy_signal"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    #: 策略 key，见 app.strategy.catalog.STRATEGIES
    strategy: Mapped[str] = mapped_column(String(32), index=True)
    #: event（事件触发）/ ranking（排序候选）
    kind: Mapped[str] = mapped_column(String(8), default="event")
    trade_date: Mapped[str] = mapped_column(String(16), index=True)
    code: Mapped[str] = mapped_column(String(16), index=True)
    name: Mapped[str] = mapped_column(String(64), default="")
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    percentile: Mapped[float | None] = mapped_column(Float, nullable=True)
    trigger: Mapped[str] = mapped_column(String(64), default="")
    #: 结构化证据（JSON 字符串），前端展开可见——这是「不是黑盒」的落点
    evidence: Mapped[str] = mapped_column(Text, default="{}")
    params: Mapped[str] = mapped_column(Text, default="{}")
    #: 数据截止日，用于复现
    as_of: Mapped[str] = mapped_column(String(16), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class StrategyPerformance(Base):
    """策略历史表现缓存（信号页「这类信号历史上怎么样」）。

    `basis`：signal=逐笔前瞻收益（事件型）；period=回测调仓周期（排序型）。
    两种口径不可直接比较，前端必须分别展示。
    """

    __tablename__ = "strategy_performance"
    __table_args__ = (UniqueConstraint("strategy", "hold", name="uq_strategy_perf"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    strategy: Mapped[str] = mapped_column(String(32), index=True)
    basis: Mapped[str] = mapped_column(String(8), default="signal")
    hold: Mapped[int] = mapped_column(Integer, default=5)
    sample_n: Mapped[int] = mapped_column(Integer, default=0)
    win_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    mean_ret: Mapped[float | None] = mapped_column(Float, nullable=True)
    median_ret: Mapped[float | None] = mapped_column(Float, nullable=True)
    start_date: Mapped[str | None] = mapped_column(String(16), nullable=True)
    end_date: Mapped[str | None] = mapped_column(String(16), nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)


class DeepAnalysisRun(Base):
    """个股深度分析：一次任务跑完多个智能体，结果按步骤存快照。

    `steps` 是 JSON 数组，每项形如：
    {"key","agent_id","label","status","output","error","tokens","rounds","report_id"}
    status: pending / running / done / failed；整单状态：running / done / partial / failed
    """

    __tablename__ = "deep_analysis_runs"

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    code: Mapped[str] = mapped_column(String(16), index=True)
    stock_name: Mapped[str] = mapped_column(String(64), default="")
    question: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="running")
    steps: Mapped[list] = mapped_column(JSON, default=list)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
