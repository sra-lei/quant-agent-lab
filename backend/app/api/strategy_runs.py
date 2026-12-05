"""策略回测接口：预设列表、后台运行、执行历史。

回测在后台线程池里跑（串行，避免同时加载多份行情把 2C2G 打爆），
接口立即返回 run_id，前端轮询 `/runs/{run_id}` 拿结果。
"""

from __future__ import annotations

import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc

from app.db.models import StrategyRun
from app.db.session import session_scope
from app.strategy import runner

router = APIRouter(prefix="/api/strategies")

#: 串行执行：一次只跑一个回测，避免多份行情宽表同时驻留内存
_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="strategy-run")


class RunIn(BaseModel):
    kind: str
    params: dict[str, Any] = Field(default_factory=dict)
    permutations: int = Field(20, ge=5, le=200)


def _serialize(r: StrategyRun) -> dict[str, Any]:
    return {
        "run_id": r.run_id, "kind": r.kind, "label": r.label, "status": r.status,
        "params": r.params, "metrics": r.metrics, "random": r.random_ctl,
        "extra": r.extra, "duration_ms": r.duration_ms, "error": r.error,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


def _execute(run_id: str, kind: str, params: dict[str, Any], permutations: int) -> None:
    """后台执行体。任何异常都要落库，不能静默失败。"""
    t0 = time.time()
    try:
        result = runner.run(kind, params, permutations=permutations)
        status, error = "ok", None
    except Exception as exc:  # noqa: BLE001
        result, status, error = {}, "failed", f"{type(exc).__name__}: {exc}"
    duration = int((time.time() - t0) * 1000)

    with session_scope() as db:
        row = db.get(StrategyRun, run_id)
        if row is None:          # 极小概率：记录被删
            return
        row.status = status
        row.duration_ms = duration
        row.error = error
        row.metrics = result.get("metrics", {})
        row.random_ctl = result.get("random", {})
        row.extra = result.get("extra", {})
        if result.get("params"):
            row.params = result["params"]
        if result.get("label"):
            row.label = result["label"]


@router.get("/presets")
def list_presets() -> list[dict[str, Any]]:
    return [
        {"kind": k, "label": v["label"], "desc": v["desc"], "params": v["params"]}
        for k, v in runner.PRESETS.items()
    ]


@router.post("/run")
def run_strategy(body: RunIn) -> dict[str, Any]:
    if body.kind not in runner.PRESETS:
        raise HTTPException(status_code=400, detail=f"未知策略: {body.kind}")

    run_id = f"sr_{uuid.uuid4().hex[:10]}"
    preset = runner.PRESETS[body.kind]
    params = {**preset["params"], **body.params}

    with session_scope() as db:
        db.add(StrategyRun(
            run_id=run_id, kind=body.kind, label=preset["label"], params=params,
            status="running", metrics={}, random_ctl={}, extra={}, duration_ms=0,
        ))

    _EXECUTOR.submit(_execute, run_id, body.kind, body.params, body.permutations)
    return {"run_id": run_id, "status": "running", "kind": body.kind, "label": preset["label"]}


@router.get("/runs")
def list_runs(kind: str | None = None, limit: int = 30) -> list[dict[str, Any]]:
    with session_scope() as db:
        q = db.query(StrategyRun)
        if kind:
            q = q.filter(StrategyRun.kind == kind)
        rows = q.order_by(desc(StrategyRun.created_at)).limit(limit).all()
        return [_serialize(r) for r in rows]


@router.get("/runs/{run_id}")
def get_run(run_id: str) -> dict[str, Any]:
    with session_scope() as db:
        row = db.get(StrategyRun, run_id)
        if row is None:
            raise HTTPException(status_code=404, detail="运行记录不存在")
        return _serialize(row)
