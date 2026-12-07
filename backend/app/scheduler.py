"""定时任务调度服务。

设计要点
--------
1. 用 ``BackgroundScheduler`` 而不是 ``AsyncIOScheduler``：``run_config_agent`` 是
   同步阻塞的（含 LLM 网络调用 + 本地 sqlite 查询），塞进事件循环会把整个 API 拖住。
2. 全局 ``_RUN_LOCK`` 保证同一时间只跑一个定时任务。2C2G 的机器上并发跑重任务，
   CPU 和本地库 IO 都会被抢光。
3. APScheduler 的 job store 用内存，配置以 ``scheduled_jobs`` 表为准：进程启动时
   从表里重建，改配置后立即 ``_apply``，两者不会出现"表改了调度器没改"的漂移。
4. 每次执行先写一条 ``running`` 记录再跑，跑完更新；进程中途挂掉也能在历史里看到
   一条卡住的 running，而不是凭空消失。
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from apscheduler.executors.pool import ThreadPoolExecutor
from apscheduler.jobstores.memory import MemoryJobStore
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app.agents.config_agent import run_config_agent
from app.core.trading_calendar import is_trading_day
from app.api.reports import save_report
from app.db.models import AgentConfigRow, ScheduledJob, ScheduledJobRun
from app.db.session import session_scope

log = logging.getLogger(__name__)

TZ_NAME = "Asia/Shanghai"
TZ = ZoneInfo(TZ_NAME)

#: 全局串行锁：同一时刻只允许一个定时任务在跑
_RUN_LOCK = threading.Lock()

_scheduler: BackgroundScheduler | None = None

#: 标准 cron 的周字段从周日=0 开始；APScheduler 从周一=0 开始。
#: 直接 from_crontab 会让 `1-5` 变成「周二~周六」——周六照跑、周一不跑。
_UNIX_TO_APS_WEEKDAY = {0: 6, 1: 0, 2: 1, 3: 2, 4: 3, 5: 4, 6: 5}
_WEEKDAY_NAMES = {"sun": 0, "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6}


def _dow_to_unix_set(field: str) -> set[int] | None:
    """把 cron 周字段展开成「周日=0」的集合；`*` 返回 None 表示不过滤。"""
    if field.strip() == "*":
        return None
    days: set[int] = set()
    for token in field.split(","):
        token = token.strip().lower()
        if not token:
            continue
        step = 1
        if "/" in token:
            token, step_s = token.split("/", 1)
            step = int(step_s)
        def _num(s: str) -> int:
            s = s.strip()
            return int(s) if s.isdigit() else _WEEKDAY_NAMES[s]
        if token in ("*", "?"):
            lo, hi = 0, 6
        elif "-" in token:
            a, b = token.split("-", 1)
            lo, hi = _num(a), _num(b)
        else:
            lo = hi = _num(token)
        if lo <= hi:
            days.update(range(lo, hi + 1, step))
        else:  # 跨周范围，如 fri-sun
            days.update(list(range(lo, 7)) + list(range(0, hi + 1))[::step])
    return days


def cron_trigger(expr: str) -> CronTrigger:
    """标准 5 段 cron（时区 Asia/Shanghai）→ APScheduler 触发器。

    唯一差异是周字段的编号起点，这里显式换算，其余字段原样交给 APScheduler。
    """
    parts = (expr or "").strip().split()
    if len(parts) != 5:
        raise ValueError("cron 需要 5 段：分 时 日 月 周，例如 30 15 * * 1-5")
    days = _dow_to_unix_set(parts[4])
    if days is None:
        dow = "*"
    else:
        dow = ",".join(str(_UNIX_TO_APS_WEEKDAY[d]) for d in sorted(days))
    return CronTrigger.from_crontab(
        f"{parts[0]} {parts[1]} {parts[2]} {parts[3]} {dow}", timezone=TZ
    )


# ------------------------------------------------------------------ validation
def validate_cron(expr: str) -> str:
    """校验标准 5 段 cron（分 时 日 月 周），返回规范化表达式；非法抛 ValueError。"""
    expr = (expr or "").strip()
    if len(expr.split()) != 5:
        raise ValueError("cron 需要 5 段：分 时 日 月 周，例如 30 15 * * 1-5")
    try:
        cron_trigger(expr)
    except ValueError:
        raise
    except Exception as exc:  # noqa: BLE001 - 统一转成可读错误
        raise ValueError(f"cron 表达式不合法：{exc}") from exc
    return expr


def _agent_config(row: AgentConfigRow) -> dict[str, Any]:
    """把 ORM 行转成 ``run_config_agent`` 需要的配置字典。"""
    return {
        "agent_id": row.agent_id,
        "name": row.name,
        "role": row.role,
        "profile": row.profile or "",
        "task": row.task or "",
        "workflow": row.workflow or [],
        "tools": row.tools or [],
        "output_format": row.output_format or {"type": "text"},
        "output_spec": row.output_spec or "",
        "enabled": row.enabled,
        "builtin": row.builtin,
    }


# -------------------------------------------------------------------- executor
def _finish(
    run_id: int | None,
    job_id: str,
    status: str,
    started: datetime,
    *,
    error: str | None = None,
    report_id: str | None = None,
    tokens: int = 0,
) -> None:
    finished = datetime.now()
    try:
        with session_scope() as db:
            if run_id is not None:
                record = db.get(ScheduledJobRun, run_id)
                if record is not None:
                    record.status = status
                    record.finished_at = finished
                    record.duration_ms = int((finished - started).total_seconds() * 1000)
                    record.error = error
                    record.report_id = report_id
                    record.tokens = tokens
            job = db.get(ScheduledJob, job_id)
            if job is not None:
                job.last_run_at = finished
                job.last_status = status
                job.last_error = error
                job.last_report_id = report_id
    except Exception:  # noqa: BLE001 - 记录失败不能反过来炸掉调度线程
        log.exception("写入执行历史失败 job=%s", job_id)


def execute_job(job_id: str, trigger_type: str = "schedule") -> None:
    """执行一次定时任务。任何异常都落在执行历史里，不向调度器抛出。"""
    started = datetime.now()
    run_id: int | None = None
    try:
        with session_scope() as db:
            job = db.get(ScheduledJob, job_id)
            if job is None:
                log.warning("定时任务不存在，跳过 job=%s", job_id)
                return
            agent = db.get(AgentConfigRow, job.agent_id)
            if agent is None:
                raise RuntimeError(f"智能体不存在：{job.agent_id}")
            config = _agent_config(agent)
            payload = dict(job.input_payload or {})
            record = ScheduledJobRun(
                job_id=job_id,
                trigger_type=trigger_type,
                status="running",
                started_at=started,
            )
            db.add(record)
            db.flush()
            run_id = record.id

        # 智能体被下线后，即便任务还挂着也不再执行
        if not agent.enabled:
            _finish(run_id, job_id, "skipped", started, error=f"智能体已下线：{agent.name}")
            log.info("智能体已下线，跳过 job=%s agent=%s", job_id, job.agent_id)
            return

        # 定时触发（非手动）只允许在交易日执行：周末与法定节假日直接跳过，
        # 既不烧 token，也不会在历史里留下「周六跑过」的记录。
        if trigger_type == "schedule" and not is_trading_day(started.date().isoformat()):
            log.info("非交易日，跳过 job=%s date=%s", job_id, started.date())
            _finish(run_id, job_id, "skipped", started, error="非交易日，跳过")
            return

        if not _RUN_LOCK.acquire(blocking=False):
            log.info("已有任务在执行，跳过 job=%s", job_id)
            _finish(run_id, job_id, "busy", started, error="另一个定时任务正在执行，本次跳过")
            return

        try:
            result = run_config_agent(config, payload)
        finally:
            _RUN_LOCK.release()

        output = result.get("output")
        error = result.get("error")
        tokens = int(result.get("tokens") or 0)

        report_id: str | None = None
        if output and not error:
            with session_scope() as db:
                report = save_report(
                    db,
                    agent_id=config["agent_id"],
                    agent_name=config["name"],
                    output=output,
                    input_payload=payload,
                    tool_calls=result.get("tool_calls") or [],
                    tokens=tokens,
                    rounds=int(result.get("rounds") or 0),
                    mock=bool(result.get("mock")),
                )
                report_id = report.report_id if report is not None else None

        status = "failed" if error else "success"
        _finish(
            run_id,
            job_id,
            status,
            started,
            error=str(error) if error else None,
            report_id=report_id,
            tokens=tokens,
        )
        log.info("定时任务完成 job=%s status=%s report=%s", job_id, status, report_id)

    except Exception as exc:  # noqa: BLE001 - 兜底，避免调度线程静默死掉
        log.exception("定时任务执行异常 job=%s", job_id)
        _finish(run_id, job_id, "failed", started, error=f"{type(exc).__name__}: {exc}")


# ------------------------------------------------------------------- scheduler
def _apply(job: ScheduledJob) -> None:
    """把一条配置同步进调度器（新增/更新/停用/删除都走这里）。"""
    if _scheduler is None:
        return
    if not job.enabled:
        if _scheduler.get_job(job.job_id):
            _scheduler.remove_job(job.job_id)
        return
    try:
        trigger = cron_trigger(job.cron)
    except Exception:  # noqa: BLE001 - 脏数据不该让启动失败
        log.exception("cron 不合法，跳过 job=%s cron=%s", job.job_id, job.cron)
        return
    _scheduler.add_job(
        execute_job,
        trigger=trigger,
        args=[job.job_id, "schedule"],
        id=job.job_id,
        name=job.name or job.job_id,
        replace_existing=True,
        max_instances=1,
        coalesce=True,
        misfire_grace_time=1800,
    )


def reload_jobs() -> None:
    """从数据库重建全部调度项（启动时调用）。"""
    if _scheduler is None:
        return
    for existing in _scheduler.get_jobs():
        _scheduler.remove_job(existing.id)
    with session_scope() as db:
        jobs = db.query(ScheduledJob).all()
        for job in jobs:
            _apply(job)
    log.info("定时任务已加载 %d 条", len(_scheduler.get_jobs()))


def sync_job(job_id: str) -> None:
    """单条配置变更后同步调度器。"""
    if _scheduler is None:
        return
    with session_scope() as db:
        job = db.get(ScheduledJob, job_id)
        if job is None:
            if _scheduler.get_job(job_id):
                _scheduler.remove_job(job_id)
            return
        _apply(job)


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        return
    _scheduler = BackgroundScheduler(
        jobstores={"default": MemoryJobStore()},
        executors={"default": ThreadPoolExecutor(max_workers=2)},
        timezone=TZ,
    )
    _scheduler.start()
    reload_jobs()


def shutdown_scheduler() -> None:
    global _scheduler
    if _scheduler is None:
        return
    _scheduler.shutdown(wait=False)
    _scheduler = None


def next_run_at(job_id: str) -> str | None:
    """下次触发时间；进程刚启动未加载或任务已停用时返回 None。"""
    if _scheduler is None:
        return None
    job = _scheduler.get_job(job_id)
    if job is None or job.next_run_time is None:
        return None
    return job.next_run_time.isoformat()
