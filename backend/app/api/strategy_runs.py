"""策略回测接口：预设列表、一键运行、执行历史。"""

from __future__ import annotations

import time
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc

from app.db.models import StrategyRun
from app.db.session import session_scope
from app.strategy import runner

router = APIRouter(prefix="/api/strategies")


class RunIn(BaseModel):
    kind: str
    params: dict[str, Any] = Field(default_factory=dict)
    permutations: int = Field(20, ge=5, le=200)


@router.get("/presets")
def list_presets() -> list[dict[str, Any]]:
    return [
        {"kind": k, "label": v["label"], "desc": v["desc"], "params": v["params"]}
        for k, v in runner.PRESETS.items()
    ]


@router.post("/run")
def run_strategy(body: RunIn) -> dict[str, Any]:
    run_id = f"sr_{uuid.uuid4().hex[:10]}"
    t0 = time.time()
    try:
        result = runner.run(body.kind, body.params, permutations=body.permutations)
        status, error = "ok", None
    except Exception as exc:  # noqa: BLE001
        result, status, error = {}, "failed", f"{type(exc).__name__}: {exc}"
    duration = int((time.time() - t0) * 1000)

    with session_scope() as db:
        row = StrategyRun(
            run_id=run_id, kind=body.kind, label=result.get("label", ""),
            params=result.get("params", body.params), status=status,
            metrics=result.get("metrics", {}), random_ctl=result.get("random", {}),
            extra=result.get("extra", {}), duration_ms=duration, error=error,
        )
        db.add(row)

    if status != "ok":
        raise HTTPException(status_code=500, detail=error)
    return {"run_id": run_id, "duration_ms": duration, **result}


@router.get("/runs")
def list_runs(kind: str | None = None, limit: int = 30) -> list[dict[str, Any]]:
    with session_scope() as db:
        q = db.query(StrategyRun)
        if kind:
            q = q.filter(StrategyRun.kind == kind)
        rows = q.order_by(desc(StrategyRun.created_at)).limit(limit).all()
        return [
            {
                "run_id": r.run_id, "kind": r.kind, "label": r.label, "status": r.status,
                "params": r.params, "metrics": r.metrics, "random": r.random_ctl,
                "extra": r.extra, "duration_ms": r.duration_ms, "error": r.error,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
