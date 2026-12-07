"""多策略统一信号接口。"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query

from app.repo import strategy_signals as repo
from app.strategy import catalog

router = APIRouter(prefix="/api/strategy-signals", tags=["strategy-signals"])


@router.get("")
def list_signals(
    date: str | None = None,
    strategy: str | None = None,
    view: Literal["by_code", "flat"] = "by_code",
    only_new: bool = False,
    limit: int = Query(300, ge=1, le=2000),
) -> dict[str, Any]:
    """默认按标的聚合（多策略命中 → 多个标签）；view=flat 返回逐策略平铺。"""
    dates = repo.available_dates(1)
    if not date:
        if not dates:
            return {"trade_date": None, "count": 0, "items": [], "strategies": []}
        date = dates[0]["trade_date"]

    if strategy and strategy not in catalog.STRATEGIES:
        raise HTTPException(status_code=400, detail=f"未知策略: {strategy}")

    if view == "by_code":
        agg = repo.aggregate_by_code(date, [strategy] if strategy else None, limit, only_new)
        items = agg["items"]
        stats = {k: agg[k] for k in ("total", "multi_hit", "new_count")}
    else:
        items = repo.list_flat(date, strategy, limit)
        stats = {"total": len(items), "multi_hit": 0, "new_count": 0}

    return {
        "trade_date": date,
        "view": view,
        "count": len(items),
        "total": stats["total"],
        "multi_hit": stats["multi_hit"],
        "new_count": stats["new_count"],
        "items": items,
        "strategies": repo.strategies_in(date),
    }


@router.get("/performance")
def list_performance() -> list[dict[str, Any]]:
    """各策略历史表现。事件型是逐笔前瞻收益，排序型是回测周期口径，两者不可直接比较。"""
    return repo.performance()


@router.get("/dates")
def list_dates(limit: int = Query(30, ge=1, le=200)) -> list[dict[str, Any]]:
    return repo.available_dates(limit)


@router.get("/strategies")
def list_strategies() -> list[dict[str, Any]]:
    """全部策略的元信息（名称、类型、研究状态），不依赖当天是否有信号。"""
    return [
        {"strategy": k, "label": v["label"], "kind": v["kind"],
         "status": v["status"], "note": v["note"]}
        for k, v in catalog.STRATEGIES.items()
    ]
