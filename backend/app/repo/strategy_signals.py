"""多策略信号的读写。

写入按 (strategy, trade_date) 整批替换，保证同一天重跑幂等；
读取提供两种视图：按策略平铺，和按标的聚合（多策略命中 → 多个标签）。
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import func

from app.db.models import StrategySignal
from app.db.session import session_scope
from app.strategy import catalog


def _row_to_dict(r: StrategySignal) -> dict[str, Any]:
    return {
        "id": r.id,
        "strategy": r.strategy,
        "strategy_label": catalog.label(r.strategy),
        "kind": r.kind,
        "status": catalog.status(r.strategy),
        "trade_date": r.trade_date,
        "code": r.code,
        "name": r.name,
        "score": r.score,
        "rank": r.rank,
        "percentile": r.percentile,
        "trigger": r.trigger,
        "evidence": json.loads(r.evidence or "{}"),
        "params": json.loads(r.params or "{}"),
        "as_of": r.as_of,
    }


def replace_day(strategy: str, trade_date: str, rows: list[dict[str, Any]],
                as_of: str | None = None, params: dict[str, Any] | None = None) -> int:
    """整批替换某策略某交易日的信号。返回写入条数。"""
    as_of = as_of or trade_date
    params_json = json.dumps(params or {}, ensure_ascii=False)
    kind = catalog.kind(strategy)
    with session_scope() as db:
        db.query(StrategySignal).filter(
            StrategySignal.strategy == strategy,
            StrategySignal.trade_date == trade_date,
        ).delete(synchronize_session=False)
        for i, row in enumerate(rows):
            db.add(StrategySignal(
                strategy=strategy,
                kind=row.get("kind") or kind,
                trade_date=trade_date,
                code=str(row["code"]),
                name=row.get("name") or "",
                score=row.get("score"),
                rank=row.get("rank", i + 1 if kind == "ranking" else None),
                percentile=row.get("percentile"),
                trigger=row.get("trigger") or "",
                evidence=json.dumps(row.get("evidence") or {}, ensure_ascii=False),
                params=params_json,
                as_of=as_of,
            ))
    return len(rows)


def list_flat(trade_date: str, strategy: str | None = None,
              limit: int = 500) -> list[dict[str, Any]]:
    with session_scope() as db:
        q = db.query(StrategySignal).filter(StrategySignal.trade_date == trade_date)
        if strategy:
            q = q.filter(StrategySignal.strategy == strategy)
        rows = q.order_by(StrategySignal.strategy, StrategySignal.rank, StrategySignal.code).limit(limit).all()
        return [_row_to_dict(r) for r in rows]


def aggregate_by_code(trade_date: str, strategies: list[str] | None = None,
                      limit: int = 300, only_new: bool = False) -> dict[str, Any]:
    """按标的聚合：一个标的可能被多个策略同时命中，返回 tags 列表。

    `is_new` = 该标的没有出现在上一个有信号的交易日的同一个策略集合里，
    用于排序型策略回答「今天新进了谁」。

    排序：命中策略数多的在前，其次取最高分（事件型无分数时用 rank 补位）。
    """
    with session_scope() as db:
        q = db.query(StrategySignal).filter(StrategySignal.trade_date == trade_date)
        if strategies:
            q = q.filter(StrategySignal.strategy.in_(strategies))
        rows = q.all()

        prev_date = (
            db.query(func.max(StrategySignal.trade_date))
            .filter(StrategySignal.trade_date < trade_date)
            .scalar()
        )
        prev_codes: set[str] = set()
        if prev_date:
            pq = db.query(StrategySignal.code).filter(StrategySignal.trade_date == prev_date)
            if strategies:
                pq = pq.filter(StrategySignal.strategy.in_(strategies))
            prev_codes = {c for (c,) in pq.all()}

    groups: dict[str, dict[str, Any]] = {}
    for r in rows:
        item = groups.setdefault(r.code, {
            "code": r.code,
            "name": r.name,
            "trade_date": trade_date,
            "tags": [],
            "strategy_count": 0,
            "best_score": None,
            "best_rank": None,
            "is_new": r.code not in prev_codes,
        })
        item["tags"].append({
            "strategy": r.strategy,
            "label": catalog.label(r.strategy),
            "kind": r.kind,
            "status": catalog.status(r.strategy),
            "score": r.score,
            "rank": r.rank,
            "percentile": r.percentile,
            "trigger": r.trigger,
            "evidence": json.loads(r.evidence or "{}"),
        })
        if r.name and not item["name"]:
            item["name"] = r.name

    out = list(groups.values())
    for item in out:
        item["strategy_count"] = len(item["tags"])
        scores = [t["score"] for t in item["tags"] if t["score"] is not None]
        item["best_score"] = max(scores) if scores else None
        ranks = [t["rank"] for t in item["tags"] if t["rank"] is not None]
        item["best_rank"] = min(ranks) if ranks else None
        item["tags"].sort(key=lambda t: (t["rank"] is None, t["rank"] or 0))
    out.sort(key=lambda x: (-x["strategy_count"], x["best_rank"] if x["best_rank"] is not None else 10**6, x["code"]))
    # 统计在截断前算，避免「列表显示新进 51、按新进筛出 132」这种前后不一致
    stats = {
        "total": len(out),
        "multi_hit": sum(1 for i in out if i["strategy_count"] > 1),
        "new_count": sum(1 for i in out if i["is_new"]),
    }
    if only_new:
        out = [i for i in out if i["is_new"]]
    return {"items": out[:limit], **stats}


def available_dates(limit: int = 30) -> list[dict[str, Any]]:
    with session_scope() as db:
        rows = (
            db.query(StrategySignal.trade_date, func.count(StrategySignal.id).label("cnt"))
            .group_by(StrategySignal.trade_date)
            .order_by(StrategySignal.trade_date.desc())
            .limit(limit)
            .all()
        )
        return [{"trade_date": d, "count": c} for d, c in rows]


def strategies_in(trade_date: str) -> list[dict[str, Any]]:
    """当天各策略的产出条数 + 研究状态，供前端策略筛选器与徽标。"""
    with session_scope() as db:
        rows = (
            db.query(StrategySignal.strategy, func.count(StrategySignal.id))
            .filter(StrategySignal.trade_date == trade_date)
            .group_by(StrategySignal.strategy)
            .all()
        )
        counts = dict(rows)
    out = []
    for key, meta in catalog.STRATEGIES.items():
        out.append({
            "strategy": key,
            "label": meta["label"],
            "kind": meta["kind"],
            "status": meta["status"],
            "note": meta["note"],
            "count": counts.get(key, 0),
        })
    return out


def performance() -> list[dict[str, Any]]:
    """各策略历史表现，按策略聚合成 {strategy, holds[]}。"""
    from app.db.models import StrategyPerformance

    with session_scope() as db:
        rows = db.query(StrategyPerformance).order_by(
            StrategyPerformance.strategy, StrategyPerformance.hold
        ).all()
        data = [
            {
                "strategy": r.strategy,
                "basis": r.basis,
                "hold": r.hold,
                "sample_n": r.sample_n,
                "win_rate": r.win_rate,
                "mean_ret": r.mean_ret,
                "median_ret": r.median_ret,
                "start_date": r.start_date,
                "end_date": r.end_date,
                "note": r.note,
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            }
            for r in rows
        ]

    out: dict[str, dict[str, Any]] = {}
    for d in data:
        item = out.setdefault(d["strategy"], {
            "strategy": d["strategy"],
            "label": catalog.label(d["strategy"]),
            "kind": catalog.kind(d["strategy"]),
            "status": catalog.status(d["strategy"]),
            "basis": d["basis"],
            "holds": [],
        })
        item["holds"].append(d)
    return list(out.values())
