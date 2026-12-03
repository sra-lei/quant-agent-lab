"""定时任务管理接口。

约定：
- 配置以 ``scheduled_jobs`` 表为准，调度器只是它的投影。
- 任何写操作（增删改、启停）都立刻 ``sync_job``，避免"表改了但没生效"。
- 「立即执行」走 BackgroundTasks，接口立即返回，不阻塞请求线程。
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc

from app.db.models import AgentConfigRow, ScheduledJob, ScheduledJobRun
from app.db.session import session_scope
from app.scheduler import execute_job, next_run_at, sync_job, validate_cron

router = APIRouter(prefix="/api/schedules")


class ScheduleIn(BaseModel):
    name: str = ""
    agent_id: str
    cron: str = Field(..., description="标准 5 段 cron，时区 Asia/Shanghai")
    enabled: bool = True
    input: dict[str, Any] = Field(default_factory=dict)


class ScheduleUpdate(BaseModel):
    name: str | None = None
    agent_id: str | None = None
    cron: str | None = None
    enabled: bool | None = None
    input: dict[str, Any] | None = None


def _serialize(job: ScheduledJob, agent_name: str = "") -> dict[str, Any]:
    return {
        "job_id": job.job_id,
        "name": job.name,
        "agent_id": job.agent_id,
        "agent_name": agent_name,
        "cron": job.cron,
        "enabled": job.enabled,
        "input": job.input_payload or {},
        "last_run_at": job.last_run_at.isoformat() if job.last_run_at else None,
        "last_status": job.last_status or "never",
        "last_error": job.last_error,
        "last_report_id": job.last_report_id,
        "next_run_at": next_run_at(job.job_id),
        "created_at": job.created_at.isoformat() if job.created_at else None,
    }


def _check_cron(expr: str) -> str:
    try:
        return validate_cron(expr)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _agent_name(db: Any, agent_id: str) -> str:
    row = db.get(AgentConfigRow, agent_id)
    return row.name if row is not None else ""


# ------------------------------------------------------------------- endpoints
@router.get("")
def list_schedules() -> list[dict[str, Any]]:
    with session_scope() as db:
        jobs = db.query(ScheduledJob).order_by(ScheduledJob.created_at).all()
        names = {
            row.agent_id: row.name
            for row in db.query(AgentConfigRow).all()
        }
        return [_serialize(job, names.get(job.agent_id, "")) for job in jobs]


@router.post("", status_code=201)
def create_schedule(body: ScheduleIn) -> dict[str, Any]:
    cron = _check_cron(body.cron)
    with session_scope() as db:
        agent = db.get(AgentConfigRow, body.agent_id)
        if agent is None:
            raise HTTPException(status_code=400, detail=f"智能体不存在：{body.agent_id}")
        job = ScheduledJob(
            job_id=f"job_{uuid.uuid4().hex[:8]}",
            name=body.name.strip() or agent.name,
            agent_id=body.agent_id,
            cron=cron,
            enabled=body.enabled,
            input_payload=body.input or {},
            last_status="never",
        )
        db.add(job)
        db.flush()
        result = _serialize(job, agent.name)
    sync_job(result["job_id"])
    with session_scope() as db:
        job = db.get(ScheduledJob, result["job_id"])
        return _serialize(job, result["agent_name"])


@router.put("/{job_id}")
def update_schedule(job_id: str, body: ScheduleUpdate) -> dict[str, Any]:
    with session_scope() as db:
        job = db.get(ScheduledJob, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="定时任务不存在")
        if body.cron is not None:
            job.cron = _check_cron(body.cron)
        if body.agent_id is not None and body.agent_id != job.agent_id:
            if db.get(AgentConfigRow, body.agent_id) is None:
                raise HTTPException(status_code=400, detail=f"智能体不存在：{body.agent_id}")
            job.agent_id = body.agent_id
        if body.name is not None:
            job.name = body.name.strip()
        if body.enabled is not None:
            job.enabled = body.enabled
        if body.input is not None:
            job.input_payload = body.input
        db.flush()
        name = _agent_name(db, job.agent_id)
    sync_job(job_id)
    with session_scope() as db:
        job = db.get(ScheduledJob, job_id)
        return _serialize(job, name)


@router.delete("/{job_id}")
def delete_schedule(job_id: str) -> dict[str, Any]:
    with session_scope() as db:
        job = db.get(ScheduledJob, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="定时任务不存在")
        db.delete(job)
        db.query(ScheduledJobRun).filter(ScheduledJobRun.job_id == job_id).delete()
    sync_job(job_id)
    return {"deleted": job_id}


@router.post("/{job_id}/run")
def run_now(job_id: str, tasks: BackgroundTasks) -> dict[str, Any]:
    with session_scope() as db:
        job = db.get(ScheduledJob, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="定时任务不存在")
    # 立即返回，真正的执行在后台线程里跑（一次运行可能要几十秒）
    tasks.add_task(execute_job, job_id, "manual")
    return {"accepted": job_id, "message": "已提交执行，稍后刷新查看结果"}


@router.get("/{job_id}/runs")
def list_runs(job_id: str, limit: int = 20) -> list[dict[str, Any]]:
    with session_scope() as db:
        rows = (
            db.query(ScheduledJobRun)
            .filter(ScheduledJobRun.job_id == job_id)
            .order_by(desc(ScheduledJobRun.id))
            .limit(limit)
            .all()
        )
        return [
            {
                "id": row.id,
                "trigger_type": row.trigger_type,
                "status": row.status,
                "started_at": row.started_at.isoformat() if row.started_at else None,
                "finished_at": row.finished_at.isoformat() if row.finished_at else None,
                "duration_ms": row.duration_ms,
                "report_id": row.report_id,
                "tokens": row.tokens,
                "error": row.error,
            }
            for row in rows
        ]
